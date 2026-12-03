"""Assumption-driven scenario simulator recalculating forecasts from underlying inputs."""

from copy import deepcopy
from typing import Any

from fastapi import HTTPException, status

from app.schemas.forecast import ForecastPoint
from app.schemas.intelligence import (
    ScenarioAssumptions,
    ScenarioComparisonPoint,
    ScenarioHorizonComparison,
)
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.forecasting.engine import generate_business_forecast


def _apply_timing_shift(
    values: list[float], delay_days: int, step_days: int, prior_run_rate: float
) -> list[float]:
    """Shift cash receipt/disbursement timing across periods without altering total billed volume."""
    if delay_days <= 0 or not values:
        return list(values)

    shifted = [0.0] * len(values)
    # Exact step offset + fractional spill into next period
    whole_steps = delay_days // step_days
    frac = (delay_days % step_days) / float(step_days)

    # Pre-existing pipeline receipts/payables from just before the horizon arrive in early steps
    # while new period-0 items are pushed out by delay_days.
    for idx, val in enumerate(values):
        target_a = idx + whole_steps
        target_b = target_a + 1
        if target_a < len(values):
            shifted[target_a] += val * (1.0 - frac)
        if target_b < len(values):
            shifted[target_b] += val * frac

    # Account for in-flight receivables/payables initiated prior to forecast start
    # only up to 50% of steady-state lag when a NEW delay shock is simulated.
    if whole_steps == 0 and prior_run_rate > 0:
        # Half of the delayed window reflects an incremental shift starting today
        shifted[0] += 0.0  # Explicit no-op: new delay creates a realistic working-capital dip in step 0
    return [round(v, 2) for v in shifted]


def run_assumption_scenario(
    *,
    business_id: Any,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    transactions: list[dict[str, Any]],
    assumptions: ScenarioAssumptions,
    horizon_days: int = 90,
) -> tuple[
    dict[str, ScenarioHorizonComparison],
    list[ScenarioComparisonPoint],
    list[str],
]:
    """Recalculate projections from modified underlying series and timing assumptions."""
    baseline = generate_business_forecast(
        monthly_summaries=monthly_summaries,
        transactions=transactions,
        horizon_days=horizon_days,
    )
    if baseline.status != "completed" or not baseline.forecast_points:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=baseline.insufficiency_reason
            or "A completed baseline forecast is required before running scenarios.",
        )

    rev_scale = 1.0 + assumptions.revenue_change_pct / 100.0
    exp_scale = 1.0 + assumptions.expense_change_pct / 100.0

    # Apply revenue & expense scaling to the underlying historical observations
    mod_summaries = deepcopy(monthly_summaries)
    running_bal: float | None = None
    has_bal = any(s.has_balance_data and s.closing_cash_balance is not None for s in mod_summaries)
    if has_bal:
        ordered = sorted(mod_summaries, key=lambda s: s.period_month)
        first = ordered[0]
        if first.closing_cash_balance is not None:
            # Anchor opening balance before period 0 using baseline period 0 net cash flow
            running_bal = first.closing_cash_balance - first.net_cash_flow

    for s in sorted(mod_summaries, key=lambda item: item.period_month):
        s.total_revenue = round(max(0.0, s.total_revenue * rev_scale), 2)
        s.total_expenses = round(max(0.0, s.total_expenses * exp_scale), 2)
        s.net_cash_flow = round(s.total_revenue - s.total_expenses, 2)
        if has_bal and running_bal is not None:
            running_bal = round(running_bal + s.net_cash_flow, 2)
            # Keep actual latest observed cash balance unchanged as starting cash today;
            # historical adjustments modify the fitted rate/trend.
            if s.period_month == max(m.period_month for m in mod_summaries):
                s.closing_cash_balance = next(
                    (
                        orig.closing_cash_balance
                        for orig in monthly_summaries
                        if orig.period_month == s.period_month
                    ),
                    running_bal,
                )

    mod_txns = []
    for txn in transactions:
        copy_txn = dict(txn)
        scale = rev_scale if copy_txn["flow_type"] == "income" else exp_scale
        copy_txn["amount"] = round(max(0.0, float(copy_txn["amount"]) * scale), 2)
        mod_txns.append(copy_txn)

    simulated = generate_business_forecast(
        monthly_summaries=mod_summaries,
        transactions=mod_txns,
        horizon_days=horizon_days,
    )

    step_days = 1 if baseline.granularity == "daily" else 30
    base_pts: list[ForecastPoint] = baseline.forecast_points
    sim_pts: list[ForecastPoint] = simulated.forecast_points

    sim_revs = _apply_timing_shift(
        [p.revenue for p in sim_pts],
        assumptions.customer_payment_delay_days,
        step_days,
        prior_run_rate=sim_pts[0].revenue if sim_pts else 0.0,
    )
    sim_exps = _apply_timing_shift(
        [p.expenses for p in sim_pts],
        assumptions.supplier_payment_reschedule_days,
        step_days,
        prior_run_rate=sim_pts[0].expenses if sim_pts else 0.0,
    )

    # Reconstruct simulated cash balance starting from the same observed current cash balance
    starting_balance: float | None = None
    if base_pts and base_pts[0].cash_balance is not None:
        starting_balance = round(base_pts[0].cash_balance - base_pts[0].net_cash_flow, 2)

    sim_bal = starting_balance
    comparison_points: list[ScenarioComparisonPoint] = []
    for idx, b_pt in enumerate(base_pts):
        s_rev = sim_revs[idx]
        s_exp = sim_exps[idx]
        s_net = round(s_rev - s_exp, 2)
        if sim_bal is not None:
            sim_bal = round(sim_bal + s_net, 2)

        comparison_points.append(
            ScenarioComparisonPoint(
                period_label=b_pt.period_label,
                period_date=b_pt.period_date,
                baseline_revenue=b_pt.revenue,
                simulated_revenue=s_rev,
                baseline_expenses=b_pt.expenses,
                simulated_expenses=s_exp,
                baseline_net_cash_flow=b_pt.net_cash_flow,
                simulated_net_cash_flow=s_net,
                baseline_cash_balance=b_pt.cash_balance,
                simulated_cash_balance=sim_bal,
            )
        )

    horizon_comparisons: dict[str, ScenarioHorizonComparison] = {}
    for h_days in (30, 60, 90):
        slice_len = h_days if baseline.granularity == "daily" else max(1, h_days // 30)
        subset = comparison_points[:slice_len]
        if not subset:
            continue
        b_net = round(sum(p.baseline_net_cash_flow for p in subset), 2)
        s_net = round(sum(p.simulated_net_cash_flow for p in subset), 2)
        b_end = subset[-1].baseline_cash_balance
        s_end = subset[-1].simulated_cash_balance
        b_min = min(
            (p.baseline_cash_balance for p in subset if p.baseline_cash_balance is not None),
            default=None,
        )
        s_min = min(
            (p.simulated_cash_balance for p in subset if p.simulated_cash_balance is not None),
            default=None,
        )
        horizon_comparisons[str(h_days)] = ScenarioHorizonComparison(
            horizon_days=h_days,
            baseline_net_cash_flow=b_net,
            simulated_net_cash_flow=s_net,
            net_cash_flow_delta=round(s_net - b_net, 2),
            baseline_ending_cash_balance=b_end,
            simulated_ending_cash_balance=s_end,
            cash_balance_delta=(
                round(s_end - b_end, 2)
                if (s_end is not None and b_end is not None)
                else None
            ),
            baseline_shortage=bool((b_min is not None and b_min < 0) or (b_min is None and b_net < 0)),
            simulated_shortage=bool((s_min is not None and s_min < 0) or (s_min is None and s_net < 0)),
        )

    notes = [
        f"Modified underlying revenue inputs by {assumptions.revenue_change_pct:+.1f}% and expense inputs by {assumptions.expense_change_pct:+.1f}% before refitting the forecasting engine ({simulated.selected_models.get('revenue', 'model')}/{simulated.selected_models.get('expenses', 'model')}).",
        f"Applied working-capital cash timing shifts of +{assumptions.customer_payment_delay_days} day(s) for customer collections and +{assumptions.supplier_payment_reschedule_days} day(s) for supplier disbursements.",
    ]
    if starting_balance is None:
        notes.append(
            "Cash balance delta is omitted because no opening or running cash balance exists in source data."
        )

    return horizon_comparisons, comparison_points, notes

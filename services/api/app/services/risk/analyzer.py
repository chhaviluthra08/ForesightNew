"""Deterministic, rule-documented financial risk detection."""

import numpy as np

from app.schemas.forecast import ForecastResponse
from app.schemas.intelligence import RiskAlertResponse, RiskSeverity
from app.schemas.processing import FinancialOverviewResponse, MonthlyFinancialSummaryResponse


def analyze_financial_risks(
    *,
    overview: FinancialOverviewResponse,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    forecast: ForecastResponse | None,
) -> list[RiskAlertResponse]:
    """Evaluate documented risk rules strictly from observed and forecasted figures."""
    if not overview.has_data or not monthly_summaries:
        return []

    ordered = sorted(monthly_summaries, key=lambda m: m.period_month)
    alerts: list[RiskAlertResponse] = []

    # 1. Projected cash shortage (from 30/60/90d forecast)
    if forecast and forecast.status == "completed" and forecast.forecast_points:
        negative_balance_pts = [
            pt for pt in forecast.forecast_points if pt.cash_balance is not None and pt.cash_balance < 0
        ]
        if negative_balance_pts:
            first_neg = negative_balance_pts[0]
            min_bal = min(pt.cash_balance for pt in negative_balance_pts if pt.cash_balance is not None)
            horizon_30 = forecast.horizon_summaries.get("30")
            severity: RiskSeverity = (
                "critical"
                if (horizon_30 and horizon_30.cash_shortage_projected)
                else "high"
            )
            alerts.append(
                RiskAlertResponse(
                    risk_type="projected_cash_shortage",
                    title="Projected cash balance shortfall",
                    description=(
                        f"Projected cash balance drops below zero starting {first_neg.period_label}, "
                        f"reaching a low of {min_bal:,.2f}."
                    ),
                    severity=severity,
                    financial_evidence={
                        "current_cash_balance": overview.current_cash_balance,
                        "first_negative_period": first_neg.period_label,
                        "minimum_projected_balance": round(min_bal, 2),
                    },
                    relevant_period=f"{first_neg.period_label} – {forecast.forecast_points[-1].period_label}",
                    potential_impact="Risk of missed payroll, supplier defaults, or forced short-term borrowing.",
                    suggested_action="Accelerate receivable collections, pause discretionary outlays, or arrange a credit buffer before the deficit window.",
                    rule_logic="Triggered when forecasted cumulative cash_balance < 0 at any step in the 30/60/90-day horizon.",
                )
            )
        else:
            h90 = forecast.horizon_summaries.get("90")
            if h90 and h90.projected_net_cash_flow < 0:
                alerts.append(
                    RiskAlertResponse(
                        risk_type="projected_net_outflow",
                        title="Projected 90-day net cash deficit",
                        description=(
                            f"Projected outflows exceed inflows by {abs(h90.projected_net_cash_flow):,.2f} "
                            "over the next 90 days."
                        ),
                        severity="high" if h90.projected_net_cash_flow < -0.15 * max(h90.projected_revenue, 1.0) else "medium",
                        financial_evidence={
                            "projected_90d_revenue": h90.projected_revenue,
                            "projected_90d_expenses": h90.projected_expenses,
                            "projected_90d_net_cash_flow": h90.projected_net_cash_flow,
                        },
                        relevant_period="Next 90 days",
                        potential_impact="Sustained negative net cash flow erodes operating cash reserves.",
                        suggested_action="Review recurring operating commitments and adjust pricing or payment timing to close the deficit.",
                        rule_logic="Triggered when projected 90-day cumulative net_cash_flow < 0.",
                    )
                )

    # 2. Liquidity runway warning (only when observed cash balance exists)
    recent_window = ordered[-min(3, len(ordered)) :]
    avg_recent_net = float(np.mean([m.net_cash_flow for m in recent_window]))
    if (
        overview.has_balance_data
        and overview.current_cash_balance is not None
        and avg_recent_net < 0
    ):
        monthly_burn = abs(avg_recent_net)
        runway_months = overview.current_cash_balance / monthly_burn if monthly_burn > 0 else 999.0
        if runway_months < 3.0:
            sev: RiskSeverity = (
                "critical"
                if runway_months < 1.0
                else ("high" if runway_months < 2.0 else "medium")
            )
            alerts.append(
                RiskAlertResponse(
                    risk_type="liquidity_runway",
                    title="Low operating cash runway",
                    description=(
                        f"At the trailing {len(recent_window)}-month average burn of {monthly_burn:,.2f}/month, "
                        f"current cash ({overview.current_cash_balance:,.2f}) covers approximately {runway_months:.1f} month(s)."
                    ),
                    severity=sev,
                    financial_evidence={
                        "current_cash_balance": overview.current_cash_balance,
                        "trailing_monthly_net_burn": round(monthly_burn, 2),
                        "estimated_runway_months": round(runway_months, 2),
                    },
                    relevant_period=f"{recent_window[0].period_month.strftime('%Y-%m')} to {recent_window[-1].period_month.strftime('%Y-%m')}",
                    potential_impact="Limited liquidity buffer leaves little margin for late customer payments or unexpected costs.",
                    suggested_action="Target at least 2–3 months of operating expense reserve by tightening outflows and speeding up collections.",
                    rule_logic="Triggered when current_cash_balance / abs(trailing_avg_net_cash_flow) < 3.0 months while trailing_avg_net_cash_flow < 0.",
                )
            )

    # 3. Declining revenue trend
    if len(ordered) >= 4:
        split = min(3, len(ordered) // 2)
        prior_rev = float(np.mean([m.total_revenue for m in ordered[-2 * split : -split]]))
        curr_rev = float(np.mean([m.total_revenue for m in ordered[-split:]]))
        if prior_rev > 0:
            pct_change = (curr_rev - prior_rev) / prior_rev
            if pct_change <= -0.10:
                alerts.append(
                    RiskAlertResponse(
                        risk_type="declining_revenue",
                        title="Sustained revenue contraction",
                        description=(
                            f"Average monthly inflows fell by {abs(pct_change) * 100:.1f}% "
                            f"from {prior_rev:,.2f} to {curr_rev:,.2f} across the last {split} month(s)."
                        ),
                        severity="high" if pct_change <= -0.20 else "medium",
                        financial_evidence={
                            "prior_window_avg_revenue": round(prior_rev, 2),
                            "recent_window_avg_revenue": round(curr_rev, 2),
                            "percentage_change": round(pct_change * 100, 2),
                        },
                        relevant_period=f"{ordered[-split].period_month.strftime('%Y-%m')} to {ordered[-1].period_month.strftime('%Y-%m')}",
                        potential_impact="Lower top-line inflows compress cash generation against fixed overhead.",
                        suggested_action="Audit customer retention, pricing realization, and overdue invoice aging to stabilize inflows.",
                        rule_logic="Triggered when trailing window mean revenue drops >= 10% vs immediately preceding window of equal length.",
                    )
                )

    # 4. Increasing operating costs
    if len(ordered) >= 4:
        split = min(3, len(ordered) // 2)
        prior_exp = float(np.mean([m.total_expenses for m in ordered[-2 * split : -split]]))
        curr_exp = float(np.mean([m.total_expenses for m in ordered[-split:]]))
        if prior_exp > 0:
            exp_change = (curr_exp - prior_exp) / prior_exp
            if exp_change >= 0.12:
                alerts.append(
                    RiskAlertResponse(
                        risk_type="increasing_operating_costs",
                        title="Rising monthly expenditure",
                        description=(
                            f"Average monthly outflows increased by {exp_change * 100:.1f}% "
                            f"from {prior_exp:,.2f} to {curr_exp:,.2f}."
                        ),
                        severity="high" if exp_change >= 0.25 else "medium",
                        financial_evidence={
                            "prior_window_avg_expenses": round(prior_exp, 2),
                            "recent_window_avg_expenses": round(curr_exp, 2),
                            "percentage_increase": round(exp_change * 100, 2),
                        },
                        relevant_period=f"{ordered[-split].period_month.strftime('%Y-%m')} to {ordered[-1].period_month.strftime('%Y-%m')}",
                        potential_impact="Cost creep reduces net cash flow and raises monthly break-even volume.",
                        suggested_action="Review vendor contracts and fastest-growing expense categories for renegotiation or cuts.",
                        rule_logic="Triggered when trailing window mean expenses rise >= 12% vs immediately preceding equal window.",
                    )
                )

    # 5. Unusually high expense anomaly (Modified Z-score / IQR)
    if len(ordered) >= 5:
        exp_vals = np.array([m.total_expenses for m in ordered], dtype=float)
        median = float(np.median(exp_vals))
        mad = float(np.median(np.abs(exp_vals - median)))
        q1, q3 = float(np.percentile(exp_vals, 25)), float(np.percentile(exp_vals, 75))
        iqr_upper = q3 + 1.5 * (q3 - q1)

        anomalous_months: list[tuple[MonthlyFinancialSummaryResponse, float]] = []
        for m in ordered:
            if mad > 1e-6:
                mod_z = 0.6745 * (m.total_expenses - median) / mad
                if mod_z >= 2.5:
                    anomalous_months.append((m, mod_z))
            elif m.total_expenses > iqr_upper and iqr_upper > 0:
                anomalous_months.append((m, 2.5))

        if anomalous_months:
            peak_month, peak_score = max(anomalous_months, key=lambda item: item[0].total_expenses)
            top_cat = (
                next(iter(peak_month.expense_breakdown.items()))
                if peak_month.expense_breakdown
                else ("Uncategorized", peak_month.total_expenses)
            )
            alerts.append(
                RiskAlertResponse(
                    risk_type="expense_anomaly",
                    title="Unusually high expenditure spike detected",
                    description=(
                        f"Expenses in {peak_month.period_month.strftime('%Y-%m')} reached {peak_month.total_expenses:,.2f} "
                        f"against a historical median of {median:,.2f} (largest category: {top_cat[0]})."
                    ),
                    severity="high" if peak_month.total_expenses > median * 1.6 else "medium",
                    financial_evidence={
                        "anomaly_month": peak_month.period_month.strftime("%Y-%m"),
                        "month_expenses": peak_month.total_expenses,
                        "historical_median_expenses": round(median, 2),
                        "modified_z_score": round(peak_score, 2),
                        "top_category": top_cat[0],
                        "top_category_amount": top_cat[1],
                    },
                    relevant_period=peak_month.period_month.strftime("%Y-%m"),
                    potential_impact="One-off or recurring cost spikes distort cash reserves if left unreviewed.",
                    suggested_action=f"Audit {top_cat[0]} transactions in {peak_month.period_month.strftime('%Y-%m')} to confirm whether the spike was one-time or recurring.",
                    rule_logic="Triggered when monthly expenses exhibit modified Z-score >= 2.5 (via MAD) or exceed Q3 + 1.5 * IQR.",
                )
            )

    # 6. Consecutive negative cash-flow pattern / volatility shift
    neg_streak = 0
    for m in reversed(ordered):
        if m.net_cash_flow < 0:
            neg_streak += 1
        else:
            break
    if neg_streak >= 2:
        alerts.append(
            RiskAlertResponse(
                risk_type="consecutive_negative_cash_flow",
                title="Consecutive net cash-flow deficits",
                description=(
                    f"The business recorded {neg_streak} consecutive month(s) of negative net cash flow "
                    f"ending {ordered[-1].period_month.strftime('%Y-%m')}."
                ),
                severity="high" if neg_streak >= 3 else "medium",
                financial_evidence={
                    "consecutive_deficit_months": neg_streak,
                    "latest_month_net_cash_flow": ordered[-1].net_cash_flow,
                },
                relevant_period=f"{ordered[-neg_streak].period_month.strftime('%Y-%m')} to {ordered[-1].period_month.strftime('%Y-%m')}",
                potential_impact="Repeated monthly deficits steadily deplete liquidity even if individual sales appear stable.",
                suggested_action="Identify fixed overhead vs. variable cost drivers and align payment schedules with cash collection cycles.",
                rule_logic="Triggered when >= 2 consecutive trailing months have net_cash_flow < 0.",
            )
        )

    # 7. Seasonal fluctuations
    if len(ordered) >= 6:
        rev_vals = np.array([m.total_revenue for m in ordered], dtype=float)
        mean_rev = float(np.mean(rev_vals))
        std_rev = float(np.std(rev_vals, ddof=1))
        if mean_rev > 0:
            cv = std_rev / mean_rev
            if cv >= 0.25:
                peak_m = max(ordered, key=lambda m: m.total_revenue)
                trough_m = min(ordered, key=lambda m: m.total_revenue)
                alerts.append(
                    RiskAlertResponse(
                        risk_type="seasonal_fluctuation",
                        title="High revenue seasonality detected",
                        description=(
                            f"Monthly inflows vary substantially (CV = {cv:.2f}), ranging from {trough_m.total_revenue:,.2f} "
                            f"in {trough_m.period_month.strftime('%Y-%m')} to {peak_m.total_revenue:,.2f} in {peak_m.period_month.strftime('%Y-%m')}."
                        ),
                        severity="low" if overview.net_cash_flow > 0 else "medium",
                        financial_evidence={
                            "coefficient_of_variation": round(cv, 3),
                            "trough_month": trough_m.period_month.strftime("%Y-%m"),
                            "trough_revenue": trough_m.total_revenue,
                            "peak_month": peak_m.period_month.strftime("%Y-%m"),
                            "peak_revenue": peak_m.total_revenue,
                        },
                        relevant_period=f"{ordered[0].period_month.strftime('%Y-%m')} to {ordered[-1].period_month.strftime('%Y-%m')}",
                        potential_impact="Fixed monthly costs during trough periods can create seasonal cash crunches.",
                        suggested_action="Retain surplus cash from peak months to pre-fund fixed obligations during slow periods.",
                        rule_logic="Triggered when coefficient of variation (std / mean) of monthly revenue >= 0.25 over >= 6 observed months.",
                    )
                )

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    alerts.sort(key=lambda a: severity_rank[a.severity])
    return alerts

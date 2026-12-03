"""High-level forecasting engine coordinating frequency selection, backtesting, and cash balance."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from app.schemas.forecast import (
    BacktestMetricRow,
    ForecastGranularity,
    ForecastPoint,
    ForecastStatus,
    HorizonSummary,
    IntervalType,
    ShapFeatureAttribution,
)
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.forecasting.backtester import (
    evaluate_models_chronologically,
    fit_selected_model,
)
from app.services.forecasting.eligibility import assess_series_eligibility
from app.services.forecasting.models import forecast_xgboost


@dataclass
class ForecastComputationResult:
    status: ForecastStatus
    granularity: ForecastGranularity
    horizon_days: int
    selected_models: dict[str, str]
    backtest_metrics: dict[str, list[BacktestMetricRow]]
    forecast_points: list[ForecastPoint]
    horizon_summaries: dict[str, HorizonSummary]
    shap_explanations: list[ShapFeatureAttribution]
    limitations: list[str]
    insufficiency_reason: str | None
    observations_used: int


def _as_date(val: Any) -> date:
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def _prepare_daily_series(
    transactions: list[dict[str, Any]],
) -> tuple[pd.Series, pd.Series, float | None] | None:
    """Aggregate daily revenue, expenses, and latest running balance if dense daily data exists."""
    if not transactions:
        return None

    dates = [_as_date(t["transaction_date"]) for t in transactions]
    min_d, max_d = min(dates), max(dates)
    span_days = (max_d - min_d).days + 1
    distinct_days = len(set(dates))

    # Require genuine multi-day transaction span (>= 21 calendar days and >= 14 active days)
    if span_days < 21 or distinct_days < 14:
        return None

    df = pd.DataFrame(
        {
            "date": pd.to_datetime([t["transaction_date"] for t in transactions]),
            "flow_type": [t["flow_type"] for t in transactions],
            "amount": [float(t["amount"]) for t in transactions],
            "running_balance": [
                float(t["running_balance"])
                if t.get("running_balance") is not None
                else np.nan
                for t in transactions
            ],
        }
    )

    daily_rev = (
        df[df["flow_type"] == "income"].groupby("date")["amount"].sum()
    )
    daily_exp = (
        df[df["flow_type"] == "expense"].groupby("date")["amount"].sum()
    )

    full_idx = pd.date_range(start=min_d, end=max_d, freq="D")
    rev_series = daily_rev.reindex(full_idx, fill_value=0.0).astype(float)
    exp_series = daily_exp.reindex(full_idx, fill_value=0.0).astype(float)

    bal_rows = df.dropna(subset=["running_balance"])
    latest_balance = (
        round(float(bal_rows.iloc[-1]["running_balance"]), 2)
        if not bal_rows.empty
        else None
    )
    return rev_series, exp_series, latest_balance


def _prepare_monthly_series(
    summaries: list[MonthlyFinancialSummaryResponse],
) -> tuple[pd.Series, pd.Series, float | None]:
    ordered = sorted(summaries, key=lambda s: s.period_month)
    idx = pd.DatetimeIndex([pd.Timestamp(s.period_month) for s in ordered])
    rev_series = pd.Series(
        [float(s.total_revenue) for s in ordered], index=idx, dtype=float
    )
    exp_series = pd.Series(
        [float(s.total_expenses) for s in ordered], index=idx, dtype=float
    )

    balance_rows = [
        s for s in ordered if s.has_balance_data and s.closing_cash_balance is not None
    ]
    latest_balance = (
        float(balance_rows[-1].closing_cash_balance) if balance_rows else None
    )
    return rev_series, exp_series, latest_balance


def _add_months(dt: date, months: int) -> date:
    year = dt.year + (dt.month - 1 + months) // 12
    month = (dt.month - 1 + months) % 12 + 1
    return date(year, month, 1)


def _combine_interval_type(a: IntervalType, b: IntervalType) -> IntervalType:
    return "statistical" if a == "statistical" and b == "statistical" else "heuristic"


def generate_business_forecast(
    *,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    transactions: list[dict[str, Any]],
    horizon_days: int = 90,
) -> ForecastComputationResult:
    """Evaluate models chronologically and generate 30/60/90-day financial projections."""
    if not monthly_summaries:
        return ForecastComputationResult(
            status="insufficient_data",
            granularity="monthly",
            horizon_days=horizon_days,
            selected_models={},
            backtest_metrics={},
            forecast_points=[],
            horizon_summaries={},
            shap_explanations=[],
            limitations=["No processed financial history is available yet."],
            insufficiency_reason="Upload and process historical financial records before generating a forecast.",
            observations_used=0,
        )

    ordered_summaries = sorted(monthly_summaries, key=lambda s: s.period_month)
    use_daily = (
        ordered_summaries[-1].granularity == "daily_transactions"
        and _prepare_daily_series(transactions) is not None
    )

    if use_daily:
        daily_prepared = _prepare_daily_series(transactions)
        assert daily_prepared is not None
        rev_series, exp_series, latest_balance = daily_prepared
        granularity: ForecastGranularity = "daily"
        steps = horizon_days
    else:
        rev_series, exp_series, latest_balance = _prepare_monthly_series(ordered_summaries)
        granularity = "monthly"
        steps = max(1, round(horizon_days / 30))

    eligibility = assess_series_eligibility(len(rev_series), granularity)
    if not eligibility.can_forecast:
        return ForecastComputationResult(
            status="insufficient_data",
            granularity=granularity,
            horizon_days=horizon_days,
            selected_models={},
            backtest_metrics={},
            forecast_points=[],
            horizon_summaries={},
            shap_explanations=[],
            limitations=[
                eligibility.insufficiency_reason
                or "Insufficient observations for forecasting."
            ],
            insufficiency_reason=eligibility.insufficiency_reason,
            observations_used=len(rev_series),
        )

    rev_backtest, rev_model_name = evaluate_models_chronologically(
        rev_series, eligibility
    )
    exp_backtest, exp_model_name = evaluate_models_chronologically(
        exp_series, eligibility
    )

    rev_pred = fit_selected_model(rev_model_name, rev_series, steps, granularity)
    exp_pred = fit_selected_model(exp_model_name, exp_series, steps, granularity)

    shap_attributions: list[ShapFeatureAttribution] = []
    for target_name, series_ref, pred_obj in (
        ("revenue", rev_series, rev_pred),
        ("expenses", exp_series, exp_pred),
    ):
        feats = pred_obj.shap_features
        model_for_shap = pred_obj.model_name
        if feats is None and eligibility.eligible_models.get("xgboost", (False,))[0]:
            xgb_probe = forecast_xgboost(
                series_ref, steps, granularity, compute_shap=True
            )
            feats = xgb_probe.shap_features
            model_for_shap = "xgboost"
        if feats:
            for item in feats:
                shap_attributions.append(
                    ShapFeatureAttribution(
                        target=target_name,  # type: ignore[arg-type]
                        model_name=model_for_shap,
                        feature=str(item["feature"]),
                        feature_value=float(item["feature_value"]),  # type: ignore[arg-type]
                        shap_value=float(item["shap_value"]),  # type: ignore[arg-type]
                        direction=str(item["direction"]),  # type: ignore[arg-type]
                    )
                )

    interval_type = _combine_interval_type(
        rev_pred.interval_type, exp_pred.interval_type
    )
    last_date = pd.Timestamp(rev_series.index[-1]).date()

    forecast_points: list[ForecastPoint] = []
    running_bal = latest_balance
    running_bal_low = latest_balance
    running_bal_high = latest_balance

    for step_idx in range(steps):
        r_val = round(float(rev_pred.point[step_idx]), 2)
        r_low = round(float(rev_pred.lower[step_idx]), 2)
        r_high = round(float(rev_pred.upper[step_idx]), 2)

        e_val = round(float(exp_pred.point[step_idx]), 2)
        e_low = round(float(exp_pred.lower[step_idx]), 2)
        e_high = round(float(exp_pred.upper[step_idx]), 2)

        net_val = round(r_val - e_val, 2)
        net_low = round(r_low - e_high, 2)
        net_high = round(r_high - e_low, 2)

        if running_bal is not None and running_bal_low is not None and running_bal_high is not None:
            running_bal = round(running_bal + net_val, 2)
            running_bal_low = round(running_bal_low + net_low, 2)
            running_bal_high = round(running_bal_high + net_high, 2)

        if granularity == "daily":
            step_date = last_date + timedelta(days=step_idx + 1)
            label = step_date.strftime("%b %d")
        else:
            step_date = _add_months(last_date, step_idx + 1)
            label = step_date.strftime("%b %Y")

        forecast_points.append(
            ForecastPoint(
                period_label=label,
                period_date=step_date.isoformat(),
                revenue=r_val,
                revenue_lower=r_low,
                revenue_upper=r_high,
                expenses=e_val,
                expenses_lower=e_low,
                expenses_upper=e_high,
                net_cash_flow=net_val,
                net_cash_flow_lower=net_low,
                net_cash_flow_upper=net_high,
                cash_balance=running_bal,
                cash_balance_lower=running_bal_low,
                cash_balance_upper=running_bal_high,
                interval_type=interval_type,
            )
        )

    # Compute 30, 60, and 90-day horizon rollups
    horizon_summaries: dict[str, HorizonSummary] = {}
    for h_days in (30, 60, 90):
        slice_len = h_days if granularity == "daily" else max(1, h_days // 30)
        subset = forecast_points[:slice_len]
        if not subset:
            continue
        proj_rev = round(sum(p.revenue for p in subset), 2)
        proj_exp = round(sum(p.expenses for p in subset), 2)
        proj_net = round(sum(p.net_cash_flow for p in subset), 2)
        end_bal = subset[-1].cash_balance
        min_bal = (
            min(p.cash_balance for p in subset if p.cash_balance is not None)
            if end_bal is not None
            else None
        )
        shortage = bool(
            (min_bal is not None and min_bal < 0)
            or (min_bal is None and proj_net < 0)
        )
        horizon_summaries[str(h_days)] = HorizonSummary(
            horizon_days=h_days,
            projected_revenue=proj_rev,
            projected_expenses=proj_exp,
            projected_net_cash_flow=proj_net,
            projected_ending_cash_balance=end_bal,
            cash_shortage_projected=shortage,
            interval_type=interval_type,
        )

    limitations: list[str] = []
    if granularity == "monthly":
        limitations.append(
            "Historical records are aggregated at monthly granularity; 30, 60, and 90-day forecasts correspond to months +1, +2, and +3."
        )
    if interval_type == "heuristic":
        limitations.append(
            "Prediction bounds are heuristic dispersion estimates rather than asymptotic statistical intervals because the selected model or sample size does not support formal statistical bounds."
        )
    else:
        limitations.append(
            "Prediction intervals represent 90% statistical uncertainty bounds estimated from model residuals."
        )
    if latest_balance is None:
        limitations.append(
            "Projected cash balance is omitted because no opening or running cash balance was supplied in the source records."
        )
    if len(rev_series) < (24 if granularity == "monthly" else 45):
        limitations.append(
            f"Only {len(rev_series)} historical {'months' if granularity == 'monthly' else 'days'} were available; long-horizon seasonality and complex ML models were withheld to prevent overfitting."
        )

    return ForecastComputationResult(
        status="completed",
        granularity=granularity,
        horizon_days=horizon_days,
        selected_models={
            "revenue": rev_model_name,
            "expenses": exp_model_name,
        },
        backtest_metrics={
            "revenue": rev_backtest,
            "expenses": exp_backtest,
        },
        forecast_points=forecast_points,
        horizon_summaries=horizon_summaries,
        shap_explanations=shap_attributions,
        limitations=limitations,
        insufficiency_reason=None,
        observations_used=len(rev_series),
    )

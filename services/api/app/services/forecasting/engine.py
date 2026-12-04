"""High-level forecasting engine coordinating preprocessing, backtesting, and conformal bounds."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

from app.schemas.forecast import (
    BacktestMetricRow,
    ConformalDiagnostics,
    ForecastGranularity,
    ForecastPoint,
    ForecastStatus,
    HorizonConformalInfo,
    HorizonSummary,
    IntervalType,
    ShapFeatureAttribution,
    TargetConformalDiagnostics,
)
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.forecasting.backtester import (
    MODEL_REGISTRY,
    _bucket_for_daily_step,
    calibrate_net_cash_flow_conformal,
    evaluate_and_calibrate_target,
    fit_selected_model,
)
from app.services.forecasting.conformal import (
    CONFORMAL_TEMPORAL_LIMITATION,
    HorizonConformalCalibration,
    build_conformal_bounds,
)
from app.services.forecasting.eligibility import assess_series_eligibility
from app.services.forecasting.models import forecast_xgboost
from app.services.forecasting.preprocessing import prepare_forecast_inputs


@dataclass
class ForecastComputationResult:
    status: ForecastStatus
    granularity: ForecastGranularity
    horizon_days: int
    selected_models: dict[str, str]
    backtest_metrics: dict[str, list[BacktestMetricRow]]
    test_metrics: dict[str, BacktestMetricRow]
    conformal_diagnostics: ConformalDiagnostics
    forecast_points: list[ForecastPoint]
    horizon_summaries: dict[str, HorizonSummary]
    shap_explanations: list[ShapFeatureAttribution]
    limitations: list[str]
    insufficiency_reason: str | None
    observations_used: int
    data_notes: list[str] = field(default_factory=list)


def _add_months(dt: date, months: int) -> date:
    year = dt.year + (dt.month - 1 + months) // 12
    month = (dt.month - 1 + months) % 12 + 1
    return date(year, month, 1)


def _to_horizon_info(hc: HorizonConformalCalibration) -> HorizonConformalInfo:
    return HorizonConformalInfo(
        bucket_key=hc.bucket_key,
        horizon_label=hc.horizon_label,
        available=hc.available,
        nominal_coverage=hc.nominal_coverage,
        n_cal=hc.n_cal,
        k_rank=hc.k_rank,
        quantile=hc.quantile,
        interval_source=hc.interval_source,
        fallback_reason=hc.fallback_reason,
    )


def generate_business_forecast(
    *,
    monthly_summaries: list[MonthlyFinancialSummaryResponse],
    transactions: list[dict[str, Any]],
    horizon_days: int = 90,
    nominal_coverage: float = 0.90,
) -> ForecastComputationResult:
    """Evaluate models chronologically and generate 30/60/90-day conformal/heuristic projections."""
    alpha = round(1.0 - nominal_coverage, 4)

    if not monthly_summaries:
        return ForecastComputationResult(
            status="insufficient_data",
            granularity="monthly",
            horizon_days=horizon_days,
            selected_models={},
            backtest_metrics={},
            test_metrics={},
            conformal_diagnostics=ConformalDiagnostics(
                nominal_coverage=nominal_coverage,
                conformal_available=False,
                fallback_reason="No processed financial history is available yet.",
            ),
            forecast_points=[],
            horizon_summaries={},
            shap_explanations=[],
            limitations=["No processed financial history is available yet."],
            insufficiency_reason="Upload and process historical financial records before generating a forecast.",
            observations_used=0,
        )

    prepared = prepare_forecast_inputs(
        monthly_summaries=monthly_summaries,
        transactions=transactions,
    )
    granularity = prepared.granularity
    rev_series = prepared.rev_series
    exp_series = prepared.exp_series
    latest_balance = prepared.latest_balance
    steps = horizon_days if granularity == "daily" else max(1, round(horizon_days / 30))

    eligibility = assess_series_eligibility(
        len(rev_series),
        granularity,
        active_obs=prepared.active_days_count,
    )
    if not eligibility.can_forecast:
        return ForecastComputationResult(
            status="insufficient_data",
            granularity=granularity,
            horizon_days=horizon_days,
            selected_models={},
            backtest_metrics={},
            test_metrics={},
            conformal_diagnostics=ConformalDiagnostics(
                nominal_coverage=nominal_coverage,
                conformal_available=False,
                fallback_reason=eligibility.insufficiency_reason,
            ),
            forecast_points=[],
            horizon_summaries={},
            shap_explanations=[],
            limitations=[
                *prepared.notes,
                eligibility.insufficiency_reason
                or "Insufficient observations for forecasting.",
            ],
            insufficiency_reason=eligibility.insufficiency_reason,
            observations_used=len(rev_series),
        )

    # Disjoint chronological Train -> Selection Validation -> Calibration -> Untouched Test
    rev_eval = evaluate_and_calibrate_target(rev_series, eligibility, alpha=alpha)
    exp_eval = evaluate_and_calibrate_target(exp_series, eligibility, alpha=alpha)

    rev_model_name = rev_eval.selected_model
    exp_model_name = exp_eval.selected_model

    min_train_by_model = {
        m[0]: (m[4] if granularity == "daily" else m[3]) for m in MODEL_REGISTRY
    }
    assert rev_eval.split_plan is not None
    net_calibrations, net_cov, net_width, net_test_pts = calibrate_net_cash_flow_conformal(
        rev_series=rev_series,
        exp_series=exp_series,
        rev_model=rev_model_name,
        exp_model=exp_model_name,
        granularity=granularity,
        plan=rev_eval.split_plan,
        min_train_rev=min_train_by_model.get(rev_model_name, 2),
        min_train_exp=min_train_by_model.get(exp_model_name, 2),
        alpha=alpha,
    )

    # Final production refit of selected models on full cleaned contiguous history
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

    # Precompute conservative heuristic net dispersion fallback when conformal net quantile is absent
    hist_net = (rev_series - exp_series).to_numpy(dtype=float)
    net_fallback_sigma = (
        float(np.std(np.diff(hist_net), ddof=1))
        if len(hist_net) >= 4
        else (float(np.std(hist_net, ddof=1)) if len(hist_net) >= 2 else 0.0)
    )

    last_date = pd.Timestamp(rev_series.index[-1]).date()
    forecast_points: list[ForecastPoint] = []
    running_bal = latest_balance
    running_bal_low = latest_balance
    running_bal_high = latest_balance

    for step_idx in range(steps):
        step_1 = step_idx + 1
        b_key = (
            _bucket_for_daily_step(step_1)
            if granularity == "daily"
            else ("30d", "60d", "90d")[min(step_idx, 2)]
        )

        r_val = round(float(rev_pred.point[step_idx]), 2)
        rev_cal = rev_eval.horizon_calibrations[b_key]
        if rev_cal.available and rev_cal.quantile is not None:
            r_lo_arr, r_hi_arr = build_conformal_bounds(
                [r_val], rev_cal.quantile, clip_non_negative=True
            )
            r_low, r_high = round(float(r_lo_arr[0]), 2), round(float(r_hi_arr[0]), 2)
            rev_step_type: IntervalType = "conformal"
        else:
            r_low = round(float(rev_pred.lower[step_idx]), 2)
            r_high = round(float(rev_pred.upper[step_idx]), 2)
            rev_step_type = "statistical" if rev_pred.interval_type == "statistical" else "heuristic"

        e_val = round(float(exp_pred.point[step_idx]), 2)
        exp_cal = exp_eval.horizon_calibrations[b_key]
        if exp_cal.available and exp_cal.quantile is not None:
            e_lo_arr, e_hi_arr = build_conformal_bounds(
                [e_val], exp_cal.quantile, clip_non_negative=True
            )
            e_low, e_high = round(float(e_lo_arr[0]), 2), round(float(e_hi_arr[0]), 2)
            exp_step_type: IntervalType = "conformal"
        else:
            e_low = round(float(exp_pred.lower[step_idx]), 2)
            e_high = round(float(exp_pred.upper[step_idx]), 2)
            exp_step_type = "statistical" if exp_pred.interval_type == "statistical" else "heuristic"

        net_val = round(r_val - e_val, 2)
        net_cal = net_calibrations[b_key]
        if net_cal.available and net_cal.quantile is not None:
            n_lo_arr, n_hi_arr = build_conformal_bounds(
                [net_val], net_cal.quantile, clip_non_negative=False
            )
            net_low, net_high = round(float(n_lo_arr[0]), 2), round(float(n_hi_arr[0]), 2)
            net_step_type: IntervalType = "conformal"
        else:
            sigma_eff = max(net_fallback_sigma, abs(net_val) * 0.15)
            margin = 1.645 * sigma_eff * float(np.sqrt(step_1))
            net_low = round(net_val - margin, 2)
            net_high = round(net_val + margin, 2)
            net_step_type = "heuristic"

        # Never label a step conformal unless conformal calibration succeeded for all components
        if rev_step_type == "conformal" and exp_step_type == "conformal" and net_step_type == "conformal":
            point_interval_type: IntervalType = "conformal"
        elif rev_step_type == "statistical" and exp_step_type == "statistical" and net_step_type != "heuristic":
            point_interval_type = "statistical"
        else:
            point_interval_type = "heuristic"

        if running_bal is not None and running_bal_low is not None and running_bal_high is not None:
            running_bal = round(running_bal + net_val, 2)
            running_bal_low = round(running_bal_low + net_low, 2)
            running_bal_high = round(running_bal_high + net_high, 2)

        if granularity == "daily":
            step_date = last_date + timedelta(days=step_1)
            label = step_date.strftime("%b %d")
        else:
            step_date = _add_months(last_date, step_1)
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
                interval_type=point_interval_type,
            )
        )

    # 30, 60, and 90-day horizon rollups with strict interval labeling
    horizon_summaries: dict[str, HorizonSummary] = {}
    for h_days in (30, 60, 90):
        slice_len = h_days if granularity == "daily" else max(1, h_days // 30)
        subset = forecast_points[:slice_len]
        if not subset:
            continue
        b_key = f"{h_days}d"
        proj_rev = round(sum(p.revenue for p in subset), 2)
        proj_rev_low = round(sum(p.revenue_lower for p in subset), 2)
        proj_rev_high = round(sum(p.revenue_upper for p in subset), 2)
        proj_exp = round(sum(p.expenses for p in subset), 2)
        proj_exp_low = round(sum(p.expenses_lower for p in subset), 2)
        proj_exp_high = round(sum(p.expenses_upper for p in subset), 2)
        proj_net = round(sum(p.net_cash_flow for p in subset), 2)
        proj_net_low = round(sum(p.net_cash_flow_lower for p in subset), 2)
        proj_net_high = round(sum(p.net_cash_flow_upper for p in subset), 2)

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

        # Horizon interval is conformal ONLY if every point in that horizon slice is conformal
        if all(p.interval_type == "conformal" for p in subset):
            h_interval_type: IntervalType = "conformal"
        else:
            h_interval_type = "heuristic"

        n_cal_horizon = min(
            rev_eval.horizon_calibrations[b_key].n_cal,
            exp_eval.horizon_calibrations[b_key].n_cal,
            net_calibrations[b_key].n_cal,
        )

        horizon_summaries[str(h_days)] = HorizonSummary(
            horizon_days=h_days,
            projected_revenue=proj_rev,
            projected_revenue_lower=proj_rev_low,
            projected_revenue_upper=proj_rev_high,
            projected_expenses=proj_exp,
            projected_expenses_lower=proj_exp_low,
            projected_expenses_upper=proj_exp_high,
            projected_net_cash_flow=proj_net,
            projected_net_cash_flow_lower=proj_net_low,
            projected_net_cash_flow_upper=proj_net_high,
            projected_ending_cash_balance=end_bal,
            cash_shortage_projected=shortage,
            calibration_sample_count=n_cal_horizon,
            nominal_coverage=nominal_coverage,
            interval_type=h_interval_type,
        )

    plan = rev_eval.split_plan
    any_net_conformal = any(hc.available for hc in net_calibrations.values())
    any_conformal = (
        rev_eval.conformal_available
        and exp_eval.conformal_available
        and any_net_conformal
    )

    conformal_diag = ConformalDiagnostics(
        method="split_conformal_horizon_aware",
        nominal_coverage=nominal_coverage,
        conformal_available=any_conformal,
        has_untouched_test_set=plan.has_disjoint_test,
        split_summary={
            "total_observations": plan.n,
            "active_observations": prepared.active_days_count,
            "train_end_idx": plan.val_start,
            "validation_points": max(0, plan.cal_start - plan.val_start),
            "calibration_span_points": max(0, plan.test_start - plan.cal_start),
            "test_points": max(0, plan.n - plan.test_start),
        },
        fallback_reason=(
            None
            if any_conformal
            else (
                rev_eval.conformal_fallback_reason
                or exp_eval.conformal_fallback_reason
                or plan.split_note
                or "Insufficient out-of-sample calibration observations for 90% finite-sample conformal bounds."
            )
        ),
        temporal_limitation=CONFORMAL_TEMPORAL_LIMITATION,
        targets={
            "revenue": TargetConformalDiagnostics(
                target="revenue",
                nominal_coverage=nominal_coverage,
                conformal_available=rev_eval.conformal_available,
                empirical_coverage=rev_eval.empirical_coverage,
                average_interval_width=rev_eval.average_interval_width,
                test_points_evaluated=rev_eval.test_points_evaluated,
                fallback_reason=rev_eval.conformal_fallback_reason,
                horizons={k: _to_horizon_info(v) for k, v in rev_eval.horizon_calibrations.items()},
            ),
            "expenses": TargetConformalDiagnostics(
                target="expenses",
                nominal_coverage=nominal_coverage,
                conformal_available=exp_eval.conformal_available,
                empirical_coverage=exp_eval.empirical_coverage,
                average_interval_width=exp_eval.average_interval_width,
                test_points_evaluated=exp_eval.test_points_evaluated,
                fallback_reason=exp_eval.conformal_fallback_reason,
                horizons={k: _to_horizon_info(v) for k, v in exp_eval.horizon_calibrations.items()},
            ),
            "net_cash_flow": TargetConformalDiagnostics(
                target="net_cash_flow",
                nominal_coverage=nominal_coverage,
                conformal_available=any_net_conformal,
                empirical_coverage=net_cov,
                average_interval_width=net_width,
                test_points_evaluated=net_test_pts,
                fallback_reason=(
                    None
                    if any_net_conformal
                    else (plan.split_note or "Insufficient calibration residuals for net cash flow.")
                ),
                horizons={k: _to_horizon_info(v) for k, v in net_calibrations.items()},
            ),
        },
    )

    test_metrics_dict: dict[str, BacktestMetricRow] = {}
    if rev_eval.test_metrics is not None:
        test_metrics_dict["revenue"] = rev_eval.test_metrics
    if exp_eval.test_metrics is not None:
        test_metrics_dict["expenses"] = exp_eval.test_metrics

    limitations: list[str] = [*prepared.notes]
    if granularity == "monthly":
        limitations.append(
            "Historical records are modeled at monthly granularity; 30, 60, and 90-day forecasts correspond to months +1, +2, and +3."
        )
    limitations.append(CONFORMAL_TEMPORAL_LIMITATION)
    if not any_conformal and conformal_diag.fallback_reason:
        limitations.append(
            f"Conformal calibration unavailable ({conformal_diag.fallback_reason}); bounds use heuristic dispersion estimates and are explicitly labeled 'heuristic'."
        )
    if latest_balance is None:
        limitations.append(
            "Projected cash balance and balance uncertainty bands are omitted because no opening or running cash balance was supplied in the source records."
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
            "revenue": rev_eval.validation_metrics,
            "expenses": exp_eval.validation_metrics,
        },
        test_metrics=test_metrics_dict,
        conformal_diagnostics=conformal_diag,
        forecast_points=forecast_points,
        horizon_summaries=horizon_summaries,
        shap_explanations=shap_attributions,
        limitations=limitations,
        insufficiency_reason=None,
        observations_used=len(rev_series),
        data_notes=prepared.notes,
    )

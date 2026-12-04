"""Chronological 4-way time-series evaluator: Train | Selection Val | Conformal Cal | Test."""

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import pandas as pd

from app.schemas.forecast import BacktestMetricRow
from app.services.forecasting.conformal import (
    HorizonConformalCalibration,
    build_conformal_bounds,
    compute_conformity_scores,
    evaluate_empirical_coverage_and_width,
    finite_sample_conformal_quantile,
)
from app.services.forecasting.eligibility import (
    EligibilityProfile,
    ForecastGranularity,
    compute_error_metrics,
)
from app.services.forecasting.models import (
    ModelPrediction,
    _heuristic_band,
    forecast_holt_winters,
    forecast_moving_average,
    forecast_sarimax,
    forecast_xgboost,
)

MODEL_REGISTRY: list[
    tuple[
        str,
        str,
        Callable[[pd.Series, int, ForecastGranularity], ModelPrediction],
        int,
        int,
    ]
] = [
    ("moving_average", "Moving Average Baseline", forecast_moving_average, 2, 7),
    ("holt_winters", "Holt-Winters Exponential Smoothing", forecast_holt_winters, 4, 14),
    ("sarimax", "ARIMA / SARIMAX", forecast_sarimax, 7, 21),
    ("xgboost", "XGBoost Regressor", forecast_xgboost, 12, 35),
]


@dataclass
class ChronologicalSplitPlan:
    n: int
    granularity: ForecastGranularity
    val_start: int
    cal_start: int
    test_start: int
    has_disjoint_test: bool
    has_calibration_window: bool
    split_note: str | None = None


@dataclass
class TargetEvaluationResult:
    validation_metrics: list[BacktestMetricRow]
    selected_model: str
    test_metrics: BacktestMetricRow | None
    horizon_calibrations: dict[str, HorizonConformalCalibration] = field(default_factory=dict)
    empirical_coverage: float | None = None
    average_interval_width: float | None = None
    test_points_evaluated: int = 0
    conformal_available: bool = False
    conformal_fallback_reason: str | None = None
    split_plan: ChronologicalSplitPlan | None = None


def _run_model(
    model_name: str,
    series: pd.Series,
    horizon: int,
    granularity: ForecastGranularity,
    *,
    compute_shap: bool = False,
) -> ModelPrediction:
    if model_name == "moving_average":
        return forecast_moving_average(series, horizon, granularity)
    if model_name == "holt_winters":
        return forecast_holt_winters(series, horizon, granularity)
    if model_name == "sarimax":
        return forecast_sarimax(series, horizon, granularity)
    if model_name == "xgboost":
        return forecast_xgboost(series, horizon, granularity, compute_shap=compute_shap)
    raise ValueError(f"Unknown model: {model_name}")


def build_chronological_split_plan(
    n: int, granularity: ForecastGranularity
) -> ChronologicalSplitPlan:
    """Partition [0..n) into disjoint Train | Model-Selection Val | Calibration | Untouched Test."""
    if granularity == "monthly":
        if n >= 18:
            test_len = min(4, max(3, n // 6))
            cal_len = max(11, n // 3)
            val_len = max(2, n // 6)
            train_len = n - val_len - cal_len - test_len
            if train_len >= 4:
                return ChronologicalSplitPlan(
                    n=n,
                    granularity=granularity,
                    val_start=train_len,
                    cal_start=train_len + val_len,
                    test_start=n - test_len,
                    has_disjoint_test=True,
                    has_calibration_window=True,
                )
        if n >= 6:
            test_len = max(2, n // 4)
            val_len = max(2, n // 4)
            train_len = n - val_len - test_len
            return ChronologicalSplitPlan(
                n=n,
                granularity=granularity,
                val_start=train_len,
                cal_start=n - test_len,
                test_start=n - test_len,
                has_disjoint_test=True,
                has_calibration_window=False,
                split_note=(
                    f"Only {n} complete monthly observations available; insufficient history "
                    "to hold out a separate >=9-point conformal calibration window alongside "
                    "training, model-selection validation, and untouched test splits."
                ),
            )
        val_len = max(1, n // 3)
        return ChronologicalSplitPlan(
            n=n,
            granularity=granularity,
            val_start=n - val_len,
            cal_start=n,
            test_start=n,
            has_disjoint_test=False,
            has_calibration_window=False,
            split_note=(
                f"Only {n} monthly observations available; insufficient history for a separate "
                "untouched test set or conformal calibration window."
            ),
        )

    # Daily granularity
    if n >= 160:
        test_len = min(90, max(21, round(n * 0.15)))
        val_len = min(42, max(14, round(n * 0.12)))
        min_train = max(35, round(n * 0.30))
        cal_len = n - min_train - val_len - test_len
        if cal_len >= 60:
            return ChronologicalSplitPlan(
                n=n,
                granularity=granularity,
                val_start=min_train,
                cal_start=min_train + val_len,
                test_start=n - test_len,
                has_disjoint_test=True,
                has_calibration_window=True,
            )

    if n >= 42:
        test_len = min(21, max(7, n // 5))
        val_len = min(21, max(7, n // 5))
        train_len = n - val_len - test_len
        if train_len >= 14:
            return ChronologicalSplitPlan(
                n=n,
                granularity=granularity,
                val_start=train_len,
                cal_start=n - test_len,
                test_start=n - test_len,
                has_disjoint_test=True,
                has_calibration_window=False,
                split_note=(
                    f"Only {n} contiguous observed days available; separated Train ({train_len}d), "
                    f"Model-Selection Validation ({val_len}d), and Untouched Test ({test_len}d), "
                    "leaving insufficient remaining history for an independent out-of-sample conformal calibration split."
                ),
            )

    val_len = max(7, n // 4)
    return ChronologicalSplitPlan(
        n=n,
        granularity=granularity,
        val_start=max(7, n - val_len),
        cal_start=n,
        test_start=n,
        has_disjoint_test=False,
        has_calibration_window=False,
        split_note=(
            f"Only {n} contiguous observed days available; insufficient history for separate "
            "validation, conformal calibration, and untouched test periods."
        ),
    )


def _bucket_for_daily_step(step_1based: int) -> str:
    if step_1based <= 30:
        return "30d"
    if step_1based <= 60:
        return "60d"
    return "90d"


def _collect_horizon_conformity_scores(
    *,
    model_name: str,
    series: pd.Series,
    granularity: ForecastGranularity,
    cal_start: int,
    test_start: int,
    min_train: int,
) -> dict[str, list[float]]:
    """Collect genuinely out-of-sample rolling conformity scores inside [cal_start, test_start)."""
    scores_by_bucket: dict[str, list[float]] = {"30d": [], "60d": [], "90d": []}
    if cal_start >= test_start:
        return scores_by_bucket

    values = series.to_numpy(dtype=float)

    if granularity == "monthly":
        # Horizon h=1 (30d), h=2 (60d), h=3 (90d) strictly within [cal_start, test_start)
        for origin in range(max(cal_start, min_train), test_start):
            max_h = min(3, test_start - origin)
            if max_h < 1:
                continue
            pred = _run_model(
                model_name, series.iloc[:origin], max_h, granularity, compute_shap=False
            )
            for h_idx in range(max_h):
                key = ("30d", "60d", "90d")[h_idx]
                actual_val = float(values[origin + h_idx])
                pred_val = float(pred.point[h_idx])
                scores_by_bucket[key].append(abs(actual_val - pred_val))
        return scores_by_bucket

    # Daily: sample rolling origins every 7 days so each origin contributes at most 1 error per bucket
    # (preventing 30 correlated consecutive daily errors from one origin inflating n_cal).
    stride = 7
    bucket_targets = [("30d", 30, 1, 30), ("60d", 60, 31, 60), ("90d", 90, 61, 90)]

    start_origin = max(cal_start, min_train)
    for origin in range(start_origin, test_start, stride):
        max_h = min(90, test_start - origin)
        if max_h < 1:
            break
        pred = _run_model(
            model_name, series.iloc[:origin], max_h, granularity, compute_shap=False
        )
        for b_key, rep_h, b_low, b_high in bucket_targets:
            if max_h >= rep_h:
                target_idx = origin + rep_h - 1
                pred_val = float(pred.point[rep_h - 1])
                scores_by_bucket[b_key].append(abs(float(values[target_idx]) - pred_val))
            elif max_h >= b_low:
                # Use highest available lead inside bucket when partial horizon remains before test_start
                h_use = min(max_h, b_high)
                target_idx = origin + h_use - 1
                pred_val = float(pred.point[h_use - 1])
                scores_by_bucket[b_key].append(abs(float(values[target_idx]) - pred_val))

    return scores_by_bucket


def evaluate_and_calibrate_target(
    series: pd.Series,
    eligibility: EligibilityProfile,
    *,
    alpha: float = 0.10,
) -> TargetEvaluationResult:
    """Run disjoint chronological model selection, split conformal calibration, and test evaluation."""
    n = len(series)
    granularity = eligibility.granularity
    plan = build_chronological_split_plan(n, granularity)

    val_end = plan.cal_start
    step_size = 7 if granularity == "daily" else 1
    validation_rows: list[BacktestMetricRow] = []
    eligible_candidates: list[tuple[str, float, float, int]] = []
    min_train_by_model = {m[0]: (m[4] if granularity == "daily" else m[3]) for m in MODEL_REGISTRY}

    # 1. Model-selection validation ONLY on [val_start, cal_start)
    for model_name, display_name, _, min_train_monthly, min_train_daily in MODEL_REGISTRY:
        is_eligible, reason = eligibility.eligible_models.get(
            model_name, (False, "Not eligible for this series length.")
        )
        if not is_eligible:
            validation_rows.append(
                BacktestMetricRow(
                    model_name=model_name,
                    display_name=display_name,
                    eligible=False,
                    ineligible_reason=reason,
                )
            )
            continue

        min_train = min_train_daily if granularity == "daily" else min_train_monthly
        model_val_start = max(plan.val_start, min_train)
        if model_val_start >= val_end:
            validation_rows.append(
                BacktestMetricRow(
                    model_name=model_name,
                    display_name=display_name,
                    eligible=False,
                    ineligible_reason="Insufficient training observations before validation window.",
                )
            )
            continue

        actuals_val: list[float] = []
        preds_val: list[float] = []
        origin = model_val_start
        while origin < val_end:
            h = min(step_size, val_end - origin)
            pred = _run_model(model_name, series.iloc[:origin], h, granularity, compute_shap=False)
            actuals_val.extend(series.iloc[origin : origin + h].to_numpy(dtype=float).tolist())
            preds_val.extend(pred.point[:h].tolist())
            origin += h

        metrics = compute_error_metrics(
            np.asarray(actuals_val, dtype=float),
            np.asarray(preds_val, dtype=float),
        )
        validation_rows.append(
            BacktestMetricRow(
                model_name=model_name,
                display_name=display_name,
                eligible=True,
                mae=metrics["mae"],
                rmse=metrics["rmse"],
                wape=metrics["wape"],
                forecast_bias=metrics["forecast_bias"],
                validation_points=len(actuals_val),
                selected=False,
            )
        )
        eligible_candidates.append((model_name, metrics["wape"], metrics["rmse"], min_train))

    if not eligible_candidates:
        selected_model = "moving_average"
        for row in validation_rows:
            if row.model_name == selected_model:
                row.selected = True
    else:
        eligible_candidates.sort(key=lambda item: (item[1], item[2]))
        selected_model = eligible_candidates[0][0]
        for row in validation_rows:
            if row.model_name == selected_model:
                row.selected = True

    selected_display = next(
        (m[1] for m in MODEL_REGISTRY if m[0] == selected_model), selected_model
    )
    selected_min_train = min_train_by_model.get(selected_model, 2)

    # 2. Out-of-sample Conformal Calibration ONLY on [cal_start, test_start)
    scores_by_bucket = (
        _collect_horizon_conformity_scores(
            model_name=selected_model,
            series=series,
            granularity=granularity,
            cal_start=plan.cal_start,
            test_start=plan.test_start,
            min_train=selected_min_train,
        )
        if plan.has_calibration_window
        else {"30d": [], "60d": [], "90d": []}
    )

    horizon_calibrations: dict[str, HorizonConformalCalibration] = {}
    nominal = round(1.0 - alpha, 4)
    bucket_labels = {
        "30d": "1-30 days" if granularity == "daily" else "Month +1 (30d)",
        "60d": "31-60 days" if granularity == "daily" else "Month +2 (60d)",
        "90d": "61-90 days" if granularity == "daily" else "Month +3 (90d)",
    }

    for b_key in ("30d", "60d", "90d"):
        q_res = finite_sample_conformal_quantile(scores_by_bucket[b_key], alpha=alpha)
        reason = q_res.fallback_reason or plan.split_note
        if not plan.has_calibration_window and plan.split_note:
            reason = plan.split_note
        horizon_calibrations[b_key] = HorizonConformalCalibration(
            bucket_key=b_key,
            horizon_label=bucket_labels[b_key],
            available=q_res.available,
            nominal_coverage=nominal,
            n_cal=q_res.n_cal,
            k_rank=q_res.k_rank,
            quantile=q_res.quantile,
            interval_source="conformal" if q_res.available else "heuristic",
            fallback_reason=reason if not q_res.available else None,
        )

    any_conformal = any(hc.available for hc in horizon_calibrations.values())
    fallback_reasons = [
        f"{hc.bucket_key}: {hc.fallback_reason}"
        for hc in horizon_calibrations.values()
        if not hc.available and hc.fallback_reason
    ]
    overall_fallback = (
        plan.split_note
        if (not plan.has_calibration_window and plan.split_note)
        else ("; ".join(fallback_reasons) if fallback_reasons else None)
    )

    # 3. Untouched Final Test Set ONLY on [test_start, n)
    test_metrics_row: BacktestMetricRow | None = None
    emp_cov: float | None = None
    avg_width: float | None = None
    test_pts = 0

    if plan.has_disjoint_test and plan.test_start < n:
        test_horizon = n - plan.test_start
        train_through_cal = series.iloc[: plan.test_start]
        test_actuals = series.iloc[plan.test_start : n].to_numpy(dtype=float)

        if len(train_through_cal) >= selected_min_train:
            test_pred = _run_model(
                selected_model,
                train_through_cal,
                test_horizon,
                granularity,
                compute_shap=False,
            )
            t_metrics = compute_error_metrics(test_actuals, test_pred.point[:test_horizon])
            test_pts = len(test_actuals)
            test_metrics_row = BacktestMetricRow(
                model_name=selected_model,
                display_name=selected_display,
                eligible=True,
                mae=t_metrics["mae"],
                rmse=t_metrics["rmse"],
                wape=t_metrics["wape"],
                forecast_bias=t_metrics["forecast_bias"],
                validation_points=test_pts,
                selected=True,
            )

            # Construct test intervals using ONLY pre-test calibration quantiles (or heuristic fallback)
            test_lower = np.zeros(test_horizon, dtype=float)
            test_upper = np.zeros(test_horizon, dtype=float)
            for idx in range(test_horizon):
                step_1 = idx + 1
                b_key = (
                    _bucket_for_daily_step(step_1)
                    if granularity == "daily"
                    else ("30d", "60d", "90d")[min(idx, 2)]
                )
                hc = horizon_calibrations[b_key]
                if hc.available and hc.quantile is not None:
                    lo_arr, hi_arr = build_conformal_bounds(
                        [test_pred.point[idx]], hc.quantile, clip_non_negative=True
                    )
                    test_lower[idx] = float(lo_arr[0])
                    test_upper[idx] = float(hi_arr[0])
                else:
                    test_lower[idx] = float(test_pred.lower[idx])
                    test_upper[idx] = float(test_pred.upper[idx])

            emp_cov, avg_width = evaluate_empirical_coverage_and_width(
                test_actuals, test_lower, test_upper
            )

    return TargetEvaluationResult(
        validation_metrics=validation_rows,
        selected_model=selected_model,
        test_metrics=test_metrics_row,
        horizon_calibrations=horizon_calibrations,
        empirical_coverage=emp_cov,
        average_interval_width=avg_width,
        test_points_evaluated=test_pts,
        conformal_available=any_conformal,
        conformal_fallback_reason=overall_fallback,
        split_plan=plan,
    )


def evaluate_models_chronologically(
    series: pd.Series,
    eligibility: EligibilityProfile,
) -> tuple[list[BacktestMetricRow], str]:
    """Backward-compatible wrapper returning model-selection validation rows and winner."""
    res = evaluate_and_calibrate_target(series, eligibility)
    return res.validation_metrics, res.selected_model


def fit_selected_model(
    model_name: str,
    series: pd.Series,
    horizon: int,
    granularity: ForecastGranularity,
) -> ModelPrediction:
    """Fit the selected model on the full historical series and project future steps."""
    return _run_model(
        model_name,
        series,
        horizon,
        granularity,
        compute_shap=(model_name == "xgboost"),
    )


def calibrate_net_cash_flow_conformal(
    *,
    rev_series: pd.Series,
    exp_series: pd.Series,
    rev_model: str,
    exp_model: str,
    granularity: ForecastGranularity,
    plan: ChronologicalSplitPlan,
    min_train_rev: int,
    min_train_exp: int,
    alpha: float = 0.10,
) -> tuple[
    dict[str, HorizonConformalCalibration],
    float | None,
    float | None,
    int,
]:
    """Calibrate net cash-flow conformity scores directly without assuming independence.

    At each out-of-sample rolling origin inside [cal_start, test_start), computes
    net_hat = rev_hat - exp_hat and collects s_net = |(rev_actual - exp_actual) - net_hat|.
    """
    net_actual_series = rev_series - exp_series
    n = len(net_actual_series)
    nominal = round(1.0 - alpha, 4)
    min_train = max(min_train_rev, min_train_exp)

    scores_by_bucket: dict[str, list[float]] = {"30d": [], "60d": [], "90d": []}
    if plan.has_calibration_window and plan.cal_start < plan.test_start:
        net_vals = net_actual_series.to_numpy(dtype=float)
        start_origin = max(plan.cal_start, min_train)
        if granularity == "monthly":
            for origin in range(start_origin, plan.test_start):
                max_h = min(3, plan.test_start - origin)
                r_p = _run_model(rev_model, rev_series.iloc[:origin], max_h, granularity)
                e_p = _run_model(exp_model, exp_series.iloc[:origin], max_h, granularity)
                for h_idx in range(max_h):
                    key = ("30d", "60d", "90d")[h_idx]
                    net_hat = float(r_p.point[h_idx] - e_p.point[h_idx])
                    scores_by_bucket[key].append(abs(float(net_vals[origin + h_idx]) - net_hat))
        else:
            stride = 7
            bucket_targets = [("30d", 30, 1, 30), ("60d", 60, 31, 60), ("90d", 90, 61, 90)]
            for origin in range(start_origin, plan.test_start, stride):
                max_h = min(90, plan.test_start - origin)
                if max_h < 1:
                    break
                r_p = _run_model(rev_model, rev_series.iloc[:origin], max_h, granularity)
                e_p = _run_model(exp_model, exp_series.iloc[:origin], max_h, granularity)
                for b_key, rep_h, b_low, b_high in bucket_targets:
                    if max_h >= rep_h:
                        h_use = rep_h
                    elif max_h >= b_low:
                        h_use = min(max_h, b_high)
                    else:
                        continue
                    net_hat = float(r_p.point[h_use - 1] - e_p.point[h_use - 1])
                    scores_by_bucket[b_key].append(
                        abs(float(net_vals[origin + h_use - 1]) - net_hat)
                    )

    bucket_labels = {
        "30d": "1-30 days" if granularity == "daily" else "Month +1 (30d)",
        "60d": "31-60 days" if granularity == "daily" else "Month +2 (60d)",
        "90d": "61-90 days" if granularity == "daily" else "Month +3 (90d)",
    }
    net_calibrations: dict[str, HorizonConformalCalibration] = {}
    for b_key in ("30d", "60d", "90d"):
        q_res = finite_sample_conformal_quantile(scores_by_bucket[b_key], alpha=alpha)
        net_calibrations[b_key] = HorizonConformalCalibration(
            bucket_key=b_key,
            horizon_label=bucket_labels[b_key],
            available=q_res.available,
            nominal_coverage=nominal,
            n_cal=q_res.n_cal,
            k_rank=q_res.k_rank,
            quantile=q_res.quantile,
            interval_source="conformal" if q_res.available else "heuristic",
            fallback_reason=q_res.fallback_reason or plan.split_note if not q_res.available else None,
        )

    # Evaluate net cash flow empirical coverage & average width on untouched test slice
    emp_cov: float | None = None
    avg_width: float | None = None
    test_pts = 0
    if plan.has_disjoint_test and plan.test_start < n and plan.test_start >= min_train:
        test_horizon = n - plan.test_start
        r_test = _run_model(rev_model, rev_series.iloc[: plan.test_start], test_horizon, granularity)
        e_test = _run_model(exp_model, exp_series.iloc[: plan.test_start], test_horizon, granularity)
        net_actuals = net_actual_series.iloc[plan.test_start : n].to_numpy(dtype=float)
        net_preds = r_test.point[:test_horizon] - e_test.point[:test_horizon]
        test_lower = np.zeros(test_horizon, dtype=float)
        test_upper = np.zeros(test_horizon, dtype=float)

        for idx in range(test_horizon):
            b_key = (
                _bucket_for_daily_step(idx + 1)
                if granularity == "daily"
                else ("30d", "60d", "90d")[min(idx, 2)]
            )
            hc = net_calibrations[b_key]
            if hc.available and hc.quantile is not None:
                lo_arr, hi_arr = build_conformal_bounds(
                    [net_preds[idx]], hc.quantile, clip_non_negative=False
                )
                test_lower[idx] = float(lo_arr[0])
                test_upper[idx] = float(hi_arr[0])
            else:
                # Conservative heuristic dispersion from pre-test net residuals
                hist_net = net_actual_series.iloc[: plan.test_start].to_numpy(dtype=float)
                sigma = float(np.std(np.diff(hist_net), ddof=1)) if len(hist_net) >= 4 else max(abs(float(net_preds[idx])) * 0.2, 1.0)
                margin = 1.645 * sigma * np.sqrt(idx + 1)
                test_lower[idx] = float(net_preds[idx]) - margin
                test_upper[idx] = float(net_preds[idx]) + margin

        test_pts = len(net_actuals)
        emp_cov, avg_width = evaluate_empirical_coverage_and_width(
            net_actuals, test_lower, test_upper
        )

    return net_calibrations, emp_cov, avg_width, test_pts

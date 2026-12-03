"""Chronological expanding-window / rolling-origin time-series backtester."""

from typing import Callable

import numpy as np
import pandas as pd

from app.schemas.forecast import BacktestMetricRow
from app.services.forecasting.eligibility import (
    EligibilityProfile,
    ForecastGranularity,
    compute_error_metrics,
)
from app.services.forecasting.models import (
    ModelPrediction,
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


def evaluate_models_chronologically(
    series: pd.Series,
    eligibility: EligibilityProfile,
) -> tuple[list[BacktestMetricRow], str]:
    """Evaluate all eligible models via strictly chronological expanding-window splits.

    Never shuffles observations and never uses validation targets during training.
    Returns (comparison_rows, selected_model_name).
    """
    n = len(series)
    granularity = eligibility.granularity
    results: list[BacktestMetricRow] = []

    val_window = min(21, max(7, n // 4)) if granularity == "daily" else min(6, max(1, n // 3))
    step_size = 7 if granularity == "daily" else 1
    first_origin = max(2 if granularity == "monthly" else 7, n - val_window)

    eligible_candidates: list[tuple[str, float, float]] = []

    for model_name, display_name, _, min_train_monthly, min_train_daily in MODEL_REGISTRY:
        is_eligible, reason = eligibility.eligible_models.get(
            model_name, (False, "Not eligible for this series length.")
        )
        if not is_eligible:
            results.append(
                BacktestMetricRow(
                    model_name=model_name,
                    display_name=display_name,
                    eligible=False,
                    ineligible_reason=reason,
                )
            )
            continue

        min_train = min_train_daily if granularity == "daily" else min_train_monthly
        model_start = max(first_origin, min_train)
        if model_start >= n:
            results.append(
                BacktestMetricRow(
                    model_name=model_name,
                    display_name=display_name,
                    eligible=False,
                    ineligible_reason="Insufficient training rows prior to validation window.",
                )
            )
            continue

        actuals_all: list[float] = []
        preds_all: list[float] = []

        origin = model_start
        while origin < n:
            horizon = min(step_size, n - origin)
            train_slice = series.iloc[:origin]
            test_slice = series.iloc[origin : origin + horizon]

            pred = _run_model(
                model_name,
                train_slice,
                horizon,
                granularity,
                compute_shap=False,
            )
            actuals_all.extend(test_slice.to_numpy(dtype=float).tolist())
            preds_all.extend(pred.point[:horizon].tolist())
            origin += horizon

        metrics = compute_error_metrics(
            np.asarray(actuals_all, dtype=float),
            np.asarray(preds_all, dtype=float),
        )
        results.append(
            BacktestMetricRow(
                model_name=model_name,
                display_name=display_name,
                eligible=True,
                mae=metrics["mae"],
                rmse=metrics["rmse"],
                wape=metrics["wape"],
                forecast_bias=metrics["forecast_bias"],
                validation_points=len(actuals_all),
                selected=False,
            )
        )
        eligible_candidates.append((model_name, metrics["wape"], metrics["rmse"]))

    if not eligible_candidates:
        selected = "moving_average"
        for row in results:
            if row.model_name == selected:
                row.selected = True
        return results, selected

    # Select lowest out-of-sample WAPE (tie-break by RMSE)
    eligible_candidates.sort(key=lambda item: (item[1], item[2]))
    selected_model = eligible_candidates[0][0]
    for row in results:
        if row.model_name == selected_model:
            row.selected = True

    return results, selected_model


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

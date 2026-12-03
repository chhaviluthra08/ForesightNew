"""Time-series error metrics and dataset eligibility checks."""

from dataclasses import dataclass
from typing import Literal

import numpy as np

ForecastGranularity = Literal["daily", "monthly"]


def compute_error_metrics(
    actuals: np.ndarray, predictions: np.ndarray
) -> dict[str, float]:
    """Compute MAE, RMSE, WAPE, and signed Forecast Bias on out-of-sample predictions."""
    y_true = np.asarray(actuals, dtype=float)
    y_pred = np.asarray(predictions, dtype=float)
    errors = y_pred - y_true  # positive bias => over-forecasting
    abs_errors = np.abs(errors)

    mae = float(np.mean(abs_errors))
    rmse = float(np.sqrt(np.mean(errors**2)))
    denom = float(np.sum(np.abs(y_true)))
    wape = float(np.sum(abs_errors) / denom) if denom > 1e-9 else 0.0
    bias = float(np.mean(errors))

    return {
        "mae": round(mae, 2),
        "rmse": round(rmse, 2),
        "wape": round(wape, 4),
        "forecast_bias": round(bias, 2),
    }


@dataclass
class EligibilityProfile:
    granularity: ForecastGranularity
    n_obs: int
    can_forecast: bool
    insufficiency_reason: str | None
    eligible_models: dict[str, tuple[bool, str | None]]


def assess_series_eligibility(
    n_obs: int, granularity: ForecastGranularity
) -> EligibilityProfile:
    """Determine which models are statistically defensible for the observed sample size."""
    min_obs = 14 if granularity == "daily" else 3
    if n_obs < min_obs:
        unit = "daily observations" if granularity == "daily" else "monthly periods"
        return EligibilityProfile(
            granularity=granularity,
            n_obs=n_obs,
            can_forecast=False,
            insufficiency_reason=(
                f"Only {n_obs} {unit} available. At least {min_obs} {unit} are required "
                "to produce an out-of-sample validated forecast without fabricating trends."
            ),
            eligible_models={},
        )

    if granularity == "monthly":
        models: dict[str, tuple[bool, str | None]] = {
            "moving_average": (True, None),
            "holt_winters": (
                n_obs >= 5,
                None if n_obs >= 5 else "Requires at least 5 monthly observations.",
            ),
            "sarimax": (
                n_obs >= 8,
                None if n_obs >= 8 else "Requires at least 8 monthly observations.",
            ),
            "xgboost": (
                n_obs >= 15,
                None if n_obs >= 15 else "Requires at least 15 monthly observations for lag features without overfitting.",
            ),
        }
    else:
        models = {
            "moving_average": (True, None),
            "holt_winters": (
                n_obs >= 21,
                None if n_obs >= 21 else "Requires at least 21 daily observations.",
            ),
            "sarimax": (
                n_obs >= 28,
                None if n_obs >= 28 else "Requires at least 28 daily observations.",
            ),
            "xgboost": (
                n_obs >= 45,
                None if n_obs >= 45 else "Requires at least 45 daily observations for weekly lag & rolling features.",
            ),
        }

    return EligibilityProfile(
        granularity=granularity,
        n_obs=n_obs,
        can_forecast=True,
        insufficiency_reason=None,
        eligible_models=models,
    )

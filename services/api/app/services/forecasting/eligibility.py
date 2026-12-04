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
    active_obs: int
    can_forecast: bool
    insufficiency_reason: str | None
    eligible_models: dict[str, tuple[bool, str | None]]


def assess_series_eligibility(
    n_obs: int,
    granularity: ForecastGranularity,
    *,
    active_obs: int | None = None,
) -> EligibilityProfile:
    """Determine which models are defensible from genuine observed history.

    For daily data, checks both observed calendar days (without missing-month padding)
    and active transaction days so sparse ledgers cannot qualify via zero-filled days.
    """
    effective_active = n_obs if active_obs is None else active_obs
    min_obs = 14 if granularity == "daily" else 3
    min_active = 10 if granularity == "daily" else 3

    if n_obs < min_obs or effective_active < min_active:
        unit = "daily observations" if granularity == "daily" else "complete monthly periods"
        return EligibilityProfile(
            granularity=granularity,
            n_obs=n_obs,
            active_obs=effective_active,
            can_forecast=False,
            insufficiency_reason=(
                f"Only {n_obs} {unit} ({effective_active} active) available after excluding "
                f"missing or incomplete periods. At least {min_obs} {unit} ({min_active} active) "
                "are required to produce an out-of-sample validated forecast without fabricating trends."
            ),
            eligible_models={},
        )

    if granularity == "monthly":
        models: dict[str, tuple[bool, str | None]] = {
            "moving_average": (True, None),
            "holt_winters": (
                n_obs >= 5,
                None if n_obs >= 5 else "Requires at least 5 complete monthly observations.",
            ),
            "sarimax": (
                n_obs >= 8,
                None if n_obs >= 8 else "Requires at least 8 complete monthly observations.",
            ),
            "xgboost": (
                n_obs >= 15,
                None
                if n_obs >= 15
                else "Requires at least 15 complete monthly observations for lag features without overfitting.",
            ),
        }
    else:
        models = {
            "moving_average": (True, None),
            "holt_winters": (
                n_obs >= 21 and effective_active >= 12,
                None
                if (n_obs >= 21 and effective_active >= 12)
                else "Requires at least 21 observed days and 12 active transaction days.",
            ),
            "sarimax": (
                n_obs >= 28 and effective_active >= 15,
                None
                if (n_obs >= 28 and effective_active >= 15)
                else "Requires at least 28 observed days and 15 active transaction days.",
            ),
            "xgboost": (
                n_obs >= 45 and effective_active >= 28,
                None
                if (n_obs >= 45 and effective_active >= 28)
                else "Requires at least 45 contiguous observed days and 28 active transaction days.",
            ),
        }

    return EligibilityProfile(
        granularity=granularity,
        n_obs=n_obs,
        active_obs=effective_active,
        can_forecast=True,
        insufficiency_reason=None,
        eligible_models=models,
    )

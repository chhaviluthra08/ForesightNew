"""Modular time-series forecasting, chronological backtesting, and SHAP explainability."""

from app.services.forecasting.backtester import evaluate_models_chronologically
from app.services.forecasting.eligibility import (
    assess_series_eligibility,
    compute_error_metrics,
)
from app.services.forecasting.engine import (
    ForecastComputationResult,
    generate_business_forecast,
)

__all__ = [
    "ForecastComputationResult",
    "assess_series_eligibility",
    "compute_error_metrics",
    "evaluate_models_chronologically",
    "generate_business_forecast",
]

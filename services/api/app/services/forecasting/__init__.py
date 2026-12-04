"""Modular time-series forecasting, chronological backtesting, conformal bounds, and SHAP."""

from app.services.forecasting.backtester import (
    evaluate_and_calibrate_target,
    evaluate_models_chronologically,
)
from app.services.forecasting.conformal import (
    compute_conformity_scores,
    evaluate_empirical_coverage_and_width,
    finite_sample_conformal_quantile,
)
from app.services.forecasting.eligibility import (
    assess_series_eligibility,
    compute_error_metrics,
)
from app.services.forecasting.engine import (
    ForecastComputationResult,
    generate_business_forecast,
)
from app.services.forecasting.preprocessing import prepare_forecast_inputs

__all__ = [
    "ForecastComputationResult",
    "assess_series_eligibility",
    "compute_conformity_scores",
    "compute_error_metrics",
    "evaluate_and_calibrate_target",
    "evaluate_empirical_coverage_and_width",
    "evaluate_models_chronologically",
    "finite_sample_conformal_quantile",
    "generate_business_forecast",
    "prepare_forecast_inputs",
]

"""Pydantic schemas for forecasting, chronological backtesting, and SHAP explainability."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

ForecastStatus = Literal["completed", "insufficient_data", "failed"]
ForecastGranularity = Literal["daily", "monthly"]
IntervalType = Literal["statistical", "heuristic"]


class BacktestMetricRow(BaseModel):
    model_name: str
    display_name: str
    eligible: bool
    ineligible_reason: str | None = None
    mae: float | None = None
    rmse: float | None = None
    wape: float | None = None
    forecast_bias: float | None = None
    validation_points: int = 0
    selected: bool = False


class ForecastPoint(BaseModel):
    period_label: str
    period_date: str
    revenue: float
    revenue_lower: float
    revenue_upper: float
    expenses: float
    expenses_lower: float
    expenses_upper: float
    net_cash_flow: float
    net_cash_flow_lower: float
    net_cash_flow_upper: float
    cash_balance: float | None = None
    cash_balance_lower: float | None = None
    cash_balance_upper: float | None = None
    interval_type: IntervalType


class HorizonSummary(BaseModel):
    horizon_days: int
    projected_revenue: float
    projected_expenses: float
    projected_net_cash_flow: float
    projected_ending_cash_balance: float | None = None
    cash_shortage_projected: bool = False
    interval_type: IntervalType


class ShapFeatureAttribution(BaseModel):
    target: Literal["revenue", "expenses"]
    model_name: str
    feature: str
    feature_value: float
    shap_value: float
    direction: Literal["increases", "decreases"]


class ForecastResponse(BaseModel):
    id: UUID
    business_id: UUID
    user_id: UUID
    status: ForecastStatus
    granularity: ForecastGranularity
    horizon_days: int = 90
    selected_models: dict[str, str] = Field(default_factory=dict)
    backtest_metrics: dict[str, list[BacktestMetricRow]] = Field(default_factory=dict)
    forecast_points: list[ForecastPoint] = Field(default_factory=list)
    horizon_summaries: dict[str, HorizonSummary] = Field(default_factory=dict)
    shap_explanations: list[ShapFeatureAttribution] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    insufficiency_reason: str | None = None
    observations_used: int = 0
    created_at: datetime
    updated_at: datetime

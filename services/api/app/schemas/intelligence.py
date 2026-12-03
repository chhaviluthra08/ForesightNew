"""Pydantic schemas for risk intelligence, recommendations, Gemini narrative, and scenarios."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

RiskSeverity = Literal["low", "medium", "high", "critical"]
RecommendationPriority = Literal["high", "medium", "low"]
ExplanationSource = Literal["gemini", "deterministic"]


class RiskAlertResponse(BaseModel):
    id: UUID | None = None
    risk_type: str
    title: str
    description: str
    severity: RiskSeverity
    financial_evidence: dict[str, Any] = Field(default_factory=dict)
    relevant_period: str
    potential_impact: str
    suggested_action: str
    rule_logic: str
    created_at: datetime | None = None


class RecommendationResponse(BaseModel):
    id: UUID | None = None
    priority: RecommendationPriority
    title: str
    action: str
    rationale: str
    supporting_figures: dict[str, Any] = Field(default_factory=dict)
    estimated_impact: str
    assumptions_and_limitations: str
    llm_explanation: str | None = None
    explanation_source: ExplanationSource = "deterministic"
    created_at: datetime | None = None


class IntelligenceReportResponse(BaseModel):
    business_id: UUID
    risk_alerts: list[RiskAlertResponse] = Field(default_factory=list)
    recommendations: list[RecommendationResponse] = Field(default_factory=list)
    executive_summary: str | None = None
    explanation_source: ExplanationSource = "deterministic"
    gemini_status: str = "not_configured"
    analyzed_at: datetime | None = None


class ScenarioAssumptions(BaseModel):
    name: str = Field(default="Custom scenario", min_length=1, max_length=100)
    revenue_change_pct: float = Field(default=0.0, ge=-80.0, le=200.0)
    expense_change_pct: float = Field(default=0.0, ge=-80.0, le=200.0)
    customer_payment_delay_days: int = Field(default=0, ge=0, le=90)
    supplier_payment_reschedule_days: int = Field(default=0, ge=0, le=90)
    save_run: bool = False


class ScenarioComparisonPoint(BaseModel):
    period_label: str
    period_date: str
    baseline_revenue: float
    simulated_revenue: float
    baseline_expenses: float
    simulated_expenses: float
    baseline_net_cash_flow: float
    simulated_net_cash_flow: float
    baseline_cash_balance: float | None = None
    simulated_cash_balance: float | None = None


class ScenarioHorizonComparison(BaseModel):
    horizon_days: int
    baseline_net_cash_flow: float
    simulated_net_cash_flow: float
    net_cash_flow_delta: float
    baseline_ending_cash_balance: float | None = None
    simulated_ending_cash_balance: float | None = None
    cash_balance_delta: float | None = None
    baseline_shortage: bool
    simulated_shortage: bool


class ScenarioResponse(BaseModel):
    id: UUID | None = None
    business_id: UUID
    name: str
    assumptions: ScenarioAssumptions
    baseline_summary: dict[str, ScenarioHorizonComparison] = Field(default_factory=dict)
    comparison_points: list[ScenarioComparisonPoint] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)
    created_at: datetime | None = None

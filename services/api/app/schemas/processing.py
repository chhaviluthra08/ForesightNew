"""Pydantic schemas for financial processing jobs and aggregated metrics."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

JobType = Literal["financial_processing", "forecast_generation", "full_pipeline"]
JobStatus = Literal["queued", "running", "completed", "failed"]
Granularity = Literal["daily_transactions", "monthly_summary"]


class ProcessingJobResponse(BaseModel):
    id: UUID
    business_id: UUID
    user_id: UUID
    uploaded_file_id: UUID | None = None
    job_type: JobType
    status: JobStatus
    attempts: int = 0
    max_attempts: int = 3
    result_summary: dict[str, Any] = Field(default_factory=dict)
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MonthlyFinancialSummaryResponse(BaseModel):
    period_month: date
    total_revenue: float
    total_expenses: float
    net_cash_flow: float
    closing_cash_balance: float | None = None
    transaction_count: int
    income_count: int
    expense_count: int
    expense_breakdown: dict[str, float] = Field(default_factory=dict)
    income_breakdown: dict[str, float] = Field(default_factory=dict)
    has_balance_data: bool = False
    granularity: Granularity = "monthly_summary"


class FinancialTransactionResponse(BaseModel):
    id: UUID | None = None
    transaction_date: date
    flow_type: Literal["income", "expense"]
    amount: float
    signed_amount: float
    category: str
    category_source: Literal["source", "keyword_rule", "uncategorized"]
    description: str | None = None
    running_balance: float | None = None
    row_number: int


class FinancialOverviewResponse(BaseModel):
    business_id: UUID
    has_data: bool
    granularity: Granularity | None = None
    total_revenue: float = 0.0
    total_expenses: float = 0.0
    net_cash_flow: float = 0.0
    current_cash_balance: float | None = None
    has_balance_data: bool = False
    expense_to_revenue_ratio: float | None = None
    average_monthly_revenue: float | None = None
    average_monthly_expenses: float | None = None
    average_monthly_net_cash_flow: float | None = None
    months_covered: int = 0
    missing_months: list[str] = Field(default_factory=list)
    unsupported_metrics: list[str] = Field(default_factory=list)
    methodology_notes: list[str] = Field(default_factory=list)
    monthly_summaries: list[MonthlyFinancialSummaryResponse] = Field(default_factory=list)
    top_expense_categories: dict[str, float] = Field(default_factory=dict)
    top_income_categories: dict[str, float] = Field(default_factory=dict)
    recent_transactions: list[FinancialTransactionResponse] = Field(default_factory=list)

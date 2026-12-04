"""Forecast persistence and orchestration for authenticated businesses."""

from uuid import UUID

from fastapi import HTTPException, status

from app.core.supabase_client import SupabaseAdminClient
from app.schemas.forecast import ForecastResponse
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.business_service import BusinessService
from app.services.forecasting.engine import generate_business_forecast

_FORECAST_COLUMNS = (
    "id,business_id,user_id,status,granularity,horizon_days,selected_models,"
    "backtest_metrics,test_metrics,conformal_diagnostics,forecast_points,horizon_summaries,"
    "shap_explanations,limitations,insufficiency_reason,observations_used,created_at,updated_at"
)
_SUMMARY_COLUMNS = (
    "period_month,total_revenue,total_expenses,net_cash_flow,closing_cash_balance,"
    "transaction_count,income_count,expense_count,expense_breakdown,income_breakdown,"
    "has_balance_data,granularity"
)
_TXN_COLUMNS = "transaction_date,flow_type,amount,running_balance,row_number"


class ForecastService:
    """Computes and persists 30/60/90-day forecasts scoped to one business."""

    def __init__(self, db: SupabaseAdminClient) -> None:
        self.db = db
        self.businesses = BusinessService(db)

    async def generate_and_save(
        self, user_id: UUID, business_id: UUID, *, horizon_days: int = 90
    ) -> ForecastResponse:
        await self.businesses.get_owned(user_id, business_id)

        summary_rows = await self.db.select(
            "monthly_financial_summaries",
            columns=_SUMMARY_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="period_month.asc",
        )
        txn_rows = await self.db.select(
            "financial_transactions",
            columns=_TXN_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="transaction_date.asc,row_number.asc",
        )
        summaries = [
            MonthlyFinancialSummaryResponse.model_validate(r) for r in summary_rows
        ]

        result = generate_business_forecast(
            monthly_summaries=summaries,
            transactions=txn_rows,
            horizon_days=horizon_days,
        )

        payload = {
            "business_id": str(business_id),
            "user_id": str(user_id),
            "status": result.status,
            "granularity": result.granularity,
            "horizon_days": result.horizon_days,
            "selected_models": result.selected_models,
            "backtest_metrics": {
                target: [row.model_dump() for row in rows]
                for target, rows in result.backtest_metrics.items()
            },
            "test_metrics": {
                target: row.model_dump()
                for target, row in result.test_metrics.items()
            },
            "conformal_diagnostics": result.conformal_diagnostics.model_dump(),
            "forecast_points": [pt.model_dump() for pt in result.forecast_points],
            "horizon_summaries": {
                key: summary.model_dump()
                for key, summary in result.horizon_summaries.items()
            },
            "shap_explanations": [s.model_dump() for s in result.shap_explanations],
            "limitations": result.limitations,
            "insufficiency_reason": result.insufficiency_reason,
            "observations_used": result.observations_used,
        }
        inserted = await self.db.insert("forecasts", payload)
        if not inserted:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to save generated forecast.",
            )
        return ForecastResponse.model_validate(inserted[0])

    async def get_latest(self, user_id: UUID, business_id: UUID) -> ForecastResponse:
        await self.businesses.get_owned(user_id, business_id)
        rows = await self.db.select(
            "forecasts",
            columns=_FORECAST_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="created_at.desc",
            limit=1,
        )
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No forecast has been generated for this business yet.",
            )
        return ForecastResponse.model_validate(rows[0])

    async def list_forecasts(
        self, user_id: UUID, business_id: UUID
    ) -> list[ForecastResponse]:
        await self.businesses.get_owned(user_id, business_id)
        rows = await self.db.select(
            "forecasts",
            columns=_FORECAST_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="created_at.desc",
            limit=10,
        )
        return [ForecastResponse.model_validate(r) for r in rows]

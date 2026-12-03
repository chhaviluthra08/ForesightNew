"""Scenario simulation orchestration and saved-run persistence."""

from datetime import datetime
from uuid import UUID

from app.core.supabase_client import SupabaseAdminClient
from app.schemas.intelligence import ScenarioAssumptions, ScenarioResponse
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.business_service import BusinessService
from app.services.forecasting.scenario import run_assumption_scenario

_SCENARIO_COLUMNS = (
    "id,business_id,name,assumptions,baseline_summary,comparison_points,"
    "methodology_notes,created_at"
)


class ScenarioService:
    """Runs assumption-based simulations scoped to an owned business."""

    def __init__(self, db: SupabaseAdminClient) -> None:
        self.db = db
        self.businesses = BusinessService(db)

    async def simulate(
        self,
        user_id: UUID,
        business_id: UUID,
        assumptions: ScenarioAssumptions,
        *,
        horizon_days: int = 90,
    ) -> ScenarioResponse:
        await self.businesses.get_owned(user_id, business_id)

        summary_rows = await self.db.select(
            "monthly_financial_summaries",
            columns=(
                "period_month,total_revenue,total_expenses,net_cash_flow,"
                "closing_cash_balance,transaction_count,income_count,expense_count,"
                "expense_breakdown,income_breakdown,has_balance_data,granularity"
            ),
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
            order="period_month.asc",
        )
        txn_rows = await self.db.select(
            "financial_transactions",
            columns="transaction_date,flow_type,amount,running_balance,row_number",
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
            order="transaction_date.asc,row_number.asc",
        )
        summaries = [
            MonthlyFinancialSummaryResponse.model_validate(r) for r in summary_rows
        ]

        horizon_comp, comp_points, notes = run_assumption_scenario(
            business_id=business_id,
            monthly_summaries=summaries,
            transactions=txn_rows,
            assumptions=assumptions,
            horizon_days=horizon_days,
        )

        response = ScenarioResponse(
            business_id=business_id,
            name=assumptions.name,
            assumptions=assumptions,
            baseline_summary=horizon_comp,
            comparison_points=comp_points,
            methodology_notes=notes,
        )

        if assumptions.save_run:
            inserted = await self.db.insert(
                "scenario_runs",
                {
                    "business_id": str(business_id),
                    "user_id": str(user_id),
                    "name": assumptions.name,
                    "assumptions": assumptions.model_dump(),
                    "baseline_summary": {
                        k: v.model_dump() for k, v in horizon_comp.items()
                    },
                    "simulated_summary": {
                        k: v.model_dump() for k, v in horizon_comp.items()
                    },
                    "comparison_points": [pt.model_dump() for pt in comp_points],
                    "methodology_notes": notes,
                },
            )
            if inserted:
                raw_id = inserted[0].get("id")
                raw_created = inserted[0].get("created_at")
                response.id = UUID(str(raw_id)) if raw_id else None
                if isinstance(raw_created, str):
                    response.created_at = datetime.fromisoformat(raw_created)
                elif isinstance(raw_created, datetime):
                    response.created_at = raw_created

        return response

    async def list_scenarios(
        self, user_id: UUID, business_id: UUID
    ) -> list[ScenarioResponse]:
        await self.businesses.get_owned(user_id, business_id)
        rows = await self.db.select(
            "scenario_runs",
            columns=_SCENARIO_COLUMNS,
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
            order="created_at.desc",
            limit=10,
        )
        return [ScenarioResponse.model_validate(r) for r in rows]

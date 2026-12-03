"""Risk intelligence and Gemini-grounded recommendation orchestration."""

from datetime import datetime, timezone
from uuid import UUID

from app.core.config import Settings
from app.core.supabase_client import SupabaseAdminClient
from app.schemas.forecast import ForecastResponse
from app.schemas.intelligence import (
    ExplanationSource,
    IntelligenceReportResponse,
    RecommendationResponse,
    RiskAlertResponse,
)
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.business_service import BusinessService
from app.services.forecast_service import ForecastService
from app.services.processing_service import ProcessingService
from app.services.recommendations import (
    generate_grounded_explanations,
    generate_recommendations,
)
from app.services.risk import analyze_financial_risks

_RISK_COLUMNS = (
    "id,risk_type,title,description,severity,financial_evidence,relevant_period,"
    "potential_impact,suggested_action,rule_logic,created_at"
)
_REC_COLUMNS = (
    "id,priority,title,action,rationale,supporting_figures,estimated_impact,"
    "assumptions_and_limitations,llm_explanation,explanation_source,executive_summary,created_at"
)


class IntelligenceService:
    """Computes, explains, and persists risk alerts and recommendations."""

    def __init__(self, db: SupabaseAdminClient, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.businesses = BusinessService(db)
        self.processing = ProcessingService(db)
        self.forecasts = ForecastService(db)

    async def analyze_and_save(
        self, user_id: UUID, business_id: UUID
    ) -> IntelligenceReportResponse:
        business = await self.businesses.get_owned(user_id, business_id)
        currency = business.currency or "USD"

        overview = await self.processing.get_financial_overview(user_id, business_id)
        summary_rows = await self.db.select(
            "monthly_financial_summaries",
            columns=(
                "period_month,total_revenue,total_expenses,net_cash_flow,"
                "closing_cash_balance,transaction_count,income_count,expense_count,"
                "expense_breakdown,income_breakdown,has_balance_data,granularity"
            ),
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="period_month.asc",
        )
        summaries = [
            MonthlyFinancialSummaryResponse.model_validate(r) for r in summary_rows
        ]

        latest_forecast: ForecastResponse | None = None
        forecast_rows = await self.db.select(
            "forecasts",
            columns=(
                "id,business_id,user_id,status,granularity,horizon_days,selected_models,"
                "backtest_metrics,forecast_points,horizon_summaries,shap_explanations,"
                "limitations,insufficiency_reason,observations_used,created_at,updated_at"
            ),
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="created_at.desc",
            limit=1,
        )
        if forecast_rows:
            latest_forecast = ForecastResponse.model_validate(forecast_rows[0])

        risk_alerts = analyze_financial_risks(
            overview=overview,
            monthly_summaries=summaries,
            forecast=latest_forecast,
        )
        recommendations = generate_recommendations(
            overview=overview,
            monthly_summaries=summaries,
            forecast=latest_forecast,
            risk_alerts=risk_alerts,
            currency=currency,
        )

        exec_summary, recommendations, source, gemini_status = (
            await generate_grounded_explanations(
                settings=self.settings,
                business_name=business.name,
                currency=currency,
                overview=overview,
                forecast=latest_forecast,
                risk_alerts=risk_alerts,
                recommendations=recommendations,
            )
        )

        # Replace previous alerts & recommendations for this business
        await self.db.delete(
            "risk_alerts",
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
        )
        await self.db.delete(
            "recommendations",
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
        )

        saved_alerts: list[RiskAlertResponse] = []
        if risk_alerts:
            inserted_alerts = await self.db.insert(
                "risk_alerts",
                [
                    {
                        "business_id": str(business_id),
                        "user_id": str(user_id),
                        "risk_type": a.risk_type,
                        "title": a.title,
                        "description": a.description,
                        "severity": a.severity,
                        "financial_evidence": a.financial_evidence,
                        "relevant_period": a.relevant_period,
                        "potential_impact": a.potential_impact,
                        "suggested_action": a.suggested_action,
                        "rule_logic": a.rule_logic,
                    }
                    for a in risk_alerts
                ],
            )
            saved_alerts = [RiskAlertResponse.model_validate(r) for r in inserted_alerts]

        saved_recs: list[RecommendationResponse] = []
        if recommendations:
            inserted_recs = await self.db.insert(
                "recommendations",
                [
                    {
                        "business_id": str(business_id),
                        "user_id": str(user_id),
                        "priority": r.priority,
                        "title": r.title,
                        "action": r.action,
                        "rationale": r.rationale,
                        "supporting_figures": r.supporting_figures,
                        "estimated_impact": r.estimated_impact,
                        "assumptions_and_limitations": r.assumptions_and_limitations,
                        "llm_explanation": r.llm_explanation,
                        "explanation_source": r.explanation_source,
                        "executive_summary": exec_summary,
                    }
                    for r in recommendations
                ],
            )
            saved_recs = [RecommendationResponse.model_validate(r) for r in inserted_recs]

        return IntelligenceReportResponse(
            business_id=business_id,
            risk_alerts=saved_alerts,
            recommendations=saved_recs,
            executive_summary=exec_summary if overview.has_data else None,
            explanation_source=source,
            gemini_status=gemini_status,
            analyzed_at=datetime.now(timezone.utc),
        )

    async def get_latest(
        self, user_id: UUID, business_id: UUID
    ) -> IntelligenceReportResponse:
        await self.businesses.get_owned(user_id, business_id)
        alert_rows = await self.db.select(
            "risk_alerts",
            columns=_RISK_COLUMNS,
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
            order="created_at.desc",
        )
        rec_rows = await self.db.select(
            "recommendations",
            columns=_REC_COLUMNS,
            filters={"business_id": f"eq.{business_id}", "user_id": f"eq.{user_id}"},
            order="created_at.desc",
        )
        alerts = [RiskAlertResponse.model_validate(r) for r in alert_rows]
        recs = [RecommendationResponse.model_validate(r) for r in rec_rows]

        exec_summary = rec_rows[0].get("executive_summary") if rec_rows else None
        source: ExplanationSource = (
            rec_rows[0].get("explanation_source", "deterministic")
            if rec_rows
            else "deterministic"
        )
        analyzed_at = rec_rows[0].get("created_at") if rec_rows else None
        api_key = (self.settings.gemini_api_key or "").strip()
        gemini_status = (
            "connected"
            if api_key and api_key not in ("server-only", "your-gemini-api-key")
            else "not_configured"
        )

        return IntelligenceReportResponse(
            business_id=business_id,
            risk_alerts=alerts,
            recommendations=recs,
            executive_summary=exec_summary,
            explanation_source=source,
            gemini_status=gemini_status,
            analyzed_at=analyzed_at,
        )

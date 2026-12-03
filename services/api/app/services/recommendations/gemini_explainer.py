"""Server-side Gemini API narrative generator strictly grounded in calculated JSON."""

import json
import logging
from typing import Any

import httpx

from app.core.config import Settings
from app.schemas.forecast import ForecastResponse
from app.schemas.intelligence import (
    ExplanationSource,
    RecommendationResponse,
    RiskAlertResponse,
)
from app.schemas.processing import FinancialOverviewResponse

logger = logging.getLogger("foresight.gemini")

_GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


def _deterministic_summary(
    *,
    business_name: str,
    currency: str,
    overview: FinancialOverviewResponse,
    forecast: ForecastResponse | None,
    risk_alerts: list[RiskAlertResponse],
) -> str:
    parts = [
        f"Across {overview.months_covered} observed month(s), {business_name} recorded "
        f"{currency} {overview.total_revenue:,.2f} in inflows, {currency} {overview.total_expenses:,.2f} in outflows, "
        f"and {currency} {overview.net_cash_flow:,.2f} in net cash flow."
    ]
    if forecast and forecast.status == "completed" and "90" in forecast.horizon_summaries:
        h90 = forecast.horizon_summaries["90"]
        parts.append(
            f"Over the next 90 days, selected models project {currency} {h90.projected_revenue:,.2f} in inflows "
            f"and {currency} {h90.projected_net_cash_flow:,.2f} in net cash flow ({h90.interval_type} uncertainty bounds)."
        )
    if risk_alerts:
        parts.append(
            f"{len(risk_alerts)} risk alert(s) were flagged; highest severity is '{risk_alerts[0].severity}' ({risk_alerts[0].title})."
        )
    return " ".join(parts)


async def generate_grounded_explanations(
    *,
    settings: Settings,
    business_name: str,
    currency: str,
    overview: FinancialOverviewResponse,
    forecast: ForecastResponse | None,
    risk_alerts: list[RiskAlertResponse],
    recommendations: list[RecommendationResponse],
) -> tuple[str, list[RecommendationResponse], ExplanationSource, str]:
    """Use Gemini API to explain calculated findings, with deterministic fallback."""
    fallback_summary = _deterministic_summary(
        business_name=business_name,
        currency=currency,
        overview=overview,
        forecast=forecast,
        risk_alerts=risk_alerts,
    )

    api_key = (settings.gemini_api_key or "").strip()
    if not api_key or api_key in ("server-only", "your-gemini-api-key"):
        for rec in recommendations:
            rec.llm_explanation = f"{rec.rationale} {rec.estimated_impact}"
            rec.explanation_source = "deterministic"
        return fallback_summary, recommendations, "deterministic", "not_configured"

    structured_context: dict[str, Any] = {
        "business_name": business_name,
        "currency": currency,
        "historical_overview": {
            "months_covered": overview.months_covered,
            "total_revenue": overview.total_revenue,
            "total_expenses": overview.total_expenses,
            "net_cash_flow": overview.net_cash_flow,
            "current_cash_balance": overview.current_cash_balance,
            "expense_to_revenue_ratio": overview.expense_to_revenue_ratio,
            "top_expense_categories": overview.top_expense_categories,
            "unsupported_metrics": overview.unsupported_metrics,
        },
        "forecast_summary": {
            "status": forecast.status if forecast else "none",
            "selected_models": forecast.selected_models if forecast else {},
            "horizon_summaries": (
                {k: v.model_dump() for k, v in forecast.horizon_summaries.items()}
                if forecast
                else {}
            ),
            "limitations": forecast.limitations if forecast else [],
        },
        "risk_alerts": [
            {
                "title": a.title,
                "severity": a.severity,
                "relevant_period": a.relevant_period,
                "financial_evidence": a.financial_evidence,
            }
            for a in risk_alerts
        ],
        "recommendations": [
            {
                "index": idx,
                "title": r.title,
                "action": r.action,
                "supporting_figures": r.supporting_figures,
                "estimated_impact": r.estimated_impact,
                "assumptions_and_limitations": r.assumptions_and_limitations,
            }
            for idx, r in enumerate(recommendations)
        ],
    }

    prompt = (
        "You are Foresight's financial analyst assistant. Convert the calculated JSON data below "
        "into clear, plain-English explanations for a small business owner.\n"
        "STRICT RULES:\n"
        "1. Use ONLY the financial figures present in the JSON context. Never invent numbers or alter projections.\n"
        "2. Do not claim certainty beyond what the forecast interval_type and limitations allow.\n"
        "3. Return valid JSON with keys: "
        '"executive_summary" (2-4 concise sentences) and '
        '"recommendation_explanations" (array of strings matching recommendations in exact order).\n\n'
        f"CONTEXT JSON:\n{json.dumps(structured_context, default=str)}"
    )

    url = _GEMINI_ENDPOINT.format(model=settings.gemini_model)
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, params={"key": api_key}, json=body)
        if not response.is_success:
            logger.warning(
                "Gemini API returned non-200 status",
                extra={"status_code": response.status_code},
            )
            raise RuntimeError(f"Gemini HTTP {response.status_code}")

        raw_json = response.json()
        text = raw_json["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)

        exec_summary = str(parsed.get("executive_summary") or "").strip() or fallback_summary
        explanations = parsed.get("recommendation_explanations") or []

        for idx, rec in enumerate(recommendations):
            if idx < len(explanations) and str(explanations[idx]).strip():
                rec.llm_explanation = str(explanations[idx]).strip()
                rec.explanation_source = "gemini"
            else:
                rec.llm_explanation = f"{rec.rationale} {rec.estimated_impact}"
                rec.explanation_source = "deterministic"

        return exec_summary, recommendations, "gemini", "connected"
    except Exception as exc:
        logger.warning("Gemini explanation fallback activated", extra={"error": str(exc)})
        for rec in recommendations:
            rec.llm_explanation = f"{rec.rationale} {rec.estimated_impact}"
            rec.explanation_source = "deterministic"
        return fallback_summary, recommendations, "deterministic", "fallback_on_error"

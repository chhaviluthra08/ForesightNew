"""Tests for risk intelligence rules, evidence-backed recommendations, Gemini fallback, and scenarios."""

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import jwt
import pytest

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin
from app.main import app
from app.ml_lab.synthetic_generator import generate_synthetic_business
from app.schemas.intelligence import ScenarioAssumptions
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.forecasting import generate_business_forecast
from app.services.forecasting.scenario import run_assumption_scenario
from app.services.processing import build_financial_overview
from app.services.recommendations import generate_recommendations
from app.services.risk import analyze_financial_risks

TEST_JWT_SECRET = "test-supabase-jwt-secret-with-sufficient-length-32chars"


def _make_token(user_id: UUID) -> str:
    payload = {
        "sub": str(user_id),
        "email": "owner@example.com",
        "role": "authenticated",
        "aud": "authenticated",
        "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


class InMemoryIntelligenceStub:
    """In-memory PostgREST stand-in for Phase 6 routes."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "businesses": [],
            "monthly_financial_summaries": [],
            "financial_transactions": [],
            "forecasts": [],
            "risk_alerts": [],
            "recommendations": [],
            "scenario_runs": [],
        }

    @staticmethod
    def _matches(row: dict[str, Any], filters: dict[str, str] | None) -> bool:
        if not filters:
            return True
        for col, expr in filters.items():
            assert expr.startswith("eq.")
            if str(row.get(col)) != expr[3:]:
                return False
        return True

    async def select(
        self,
        table: str,
        *,
        columns: str = "*",
        filters: dict[str, str] | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        rows = [
            dict(r)
            for r in self.tables.get(table, [])
            if self._matches(r, filters)
        ]
        if order:
            first_key = order.split(",")[0].strip()
            col, _, direction = first_key.partition(".")
            rows.sort(
                key=lambda r: str(r.get(col, "")),
                reverse=(direction.lower() == "desc"),
            )
        if limit is not None:
            rows = rows[:limit]
        return rows

    async def insert(
        self,
        table: str,
        payload: dict[str, Any] | list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        items = payload if isinstance(payload, list) else [payload]
        now = datetime.now(timezone.utc).isoformat()
        created: list[dict[str, Any]] = []
        for item in items:
            row = {
                "id": item.get("id") or str(uuid4()),
                "created_at": now,
                "updated_at": now,
                **item,
            }
            self.tables.setdefault(table, []).append(row)
            created.append(dict(row))
        return created

    async def update(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return []

    async def delete(
        self,
        table: str,
        *,
        filters: dict[str, str],
    ) -> list[dict[str, Any]]:
        kept: list[dict[str, Any]] = []
        removed: list[dict[str, Any]] = []
        for row in self.tables.get(table, []):
            if self._matches(row, filters):
                removed.append(dict(row))
            else:
                kept.append(row)
        self.tables[table] = kept
        return removed


def _crisis_summaries() -> list[MonthlyFinancialSummaryResponse]:
    return [
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 1, 1),
            total_revenue=20000.0,
            total_expenses=14000.0,
            net_cash_flow=6000.0,
            closing_cash_balance=22000.0,
            transaction_count=10,
            income_count=4,
            expense_count=6,
            expense_breakdown={"Inventory & Suppliers": 9000.0, "Payroll & Wages": 5000.0},
            income_breakdown={"Sales & Customer Receipts": 20000.0},
            has_balance_data=True,
            granularity="monthly_summary",
        ),
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 2, 1),
            total_revenue=19500.0,
            total_expenses=14200.0,
            net_cash_flow=5300.0,
            closing_cash_balance=27300.0,
            transaction_count=10,
            income_count=4,
            expense_count=6,
            expense_breakdown={"Inventory & Suppliers": 9200.0, "Payroll & Wages": 5000.0},
            income_breakdown={"Sales & Customer Receipts": 19500.0},
            has_balance_data=True,
            granularity="monthly_summary",
        ),
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 3, 1),
            total_revenue=19000.0,
            total_expenses=14500.0,
            net_cash_flow=4500.0,
            closing_cash_balance=31800.0,
            transaction_count=10,
            income_count=4,
            expense_count=6,
            expense_breakdown={"Inventory & Suppliers": 9500.0, "Payroll & Wages": 5000.0},
            income_breakdown={"Sales & Customer Receipts": 19000.0},
            has_balance_data=True,
            granularity="monthly_summary",
        ),
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 4, 1),
            total_revenue=14000.0,
            total_expenses=29000.0,
            net_cash_flow=-15000.0,
            closing_cash_balance=16800.0,
            transaction_count=12,
            income_count=4,
            expense_count=8,
            expense_breakdown={"Inventory & Suppliers": 23000.0, "Payroll & Wages": 6000.0},
            income_breakdown={"Sales & Customer Receipts": 14000.0},
            has_balance_data=True,
            granularity="monthly_summary",
        ),
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 5, 1),
            total_revenue=11000.0,
            total_expenses=21000.0,
            net_cash_flow=-10000.0,
            closing_cash_balance=6800.0,
            transaction_count=12,
            income_count=4,
            expense_count=8,
            expense_breakdown={"Inventory & Suppliers": 15000.0, "Payroll & Wages": 6000.0},
            income_breakdown={"Sales & Customer Receipts": 11000.0},
            has_balance_data=True,
            granularity="monthly_summary",
        ),
    ]


def test_risk_analyzer_and_recommendations_produce_evidence_backed_outputs() -> None:
    summaries = _crisis_summaries()
    overview = build_financial_overview(
        business_id=uuid4(), monthly_summaries=summaries, recent_transactions=[]
    )
    forecast_calc = generate_business_forecast(
        monthly_summaries=summaries, transactions=[], horizon_days=90
    )
    from app.schemas.forecast import ForecastResponse

    forecast = ForecastResponse(
        id=uuid4(),
        business_id=overview.business_id,
        user_id=uuid4(),
        status=forecast_calc.status,
        granularity=forecast_calc.granularity,
        horizon_days=forecast_calc.horizon_days,
        selected_models=forecast_calc.selected_models,
        backtest_metrics=forecast_calc.backtest_metrics,
        forecast_points=forecast_calc.forecast_points,
        horizon_summaries=forecast_calc.horizon_summaries,
        shap_explanations=forecast_calc.shap_explanations,
        limitations=forecast_calc.limitations,
        insufficiency_reason=forecast_calc.insufficiency_reason,
        observations_used=forecast_calc.observations_used,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )

    alerts = analyze_financial_risks(
        overview=overview, monthly_summaries=summaries, forecast=forecast
    )
    alert_types = {a.risk_type for a in alerts}
    assert "declining_revenue" in alert_types
    assert "increasing_operating_costs" in alert_types
    assert "expense_anomaly" in alert_types
    assert "consecutive_negative_cash_flow" in alert_types
    assert "liquidity_runway" in alert_types
    assert all(a.rule_logic and a.financial_evidence and a.relevant_period for a in alerts)

    recs = generate_recommendations(
        overview=overview,
        monthly_summaries=summaries,
        forecast=forecast,
        risk_alerts=alerts,
        currency="USD",
    )
    assert len(recs) >= 3
    assert any("Inventory & Suppliers" in r.title for r in recs)
    assert all(r.supporting_figures and r.estimated_impact and r.assumptions_and_limitations for r in recs)


def test_assumption_driven_scenario_recalculates_from_inputs() -> None:
    syn = generate_synthetic_business(scenario="normal_operations", months=12, seed=42)
    summaries = [
        MonthlyFinancialSummaryResponse(
            period_month=row["period_month"].date(),
            total_revenue=float(row["revenue"]),
            total_expenses=float(row["expenses"]),
            net_cash_flow=float(row["net_cash_flow"]),
            closing_cash_balance=float(row["closing_cash_balance"]),
            transaction_count=30,
            income_count=15,
            expense_count=15,
            has_balance_data=True,
            granularity="monthly_summary",
        )
        for _, row in syn.monthly_df.iterrows()
    ]

    horizon_comp, points, notes = run_assumption_scenario(
        business_id=uuid4(),
        monthly_summaries=summaries,
        transactions=[],
        assumptions=ScenarioAssumptions(
            name="Downside stress",
            revenue_change_pct=-20.0,
            expense_change_pct=15.0,
            customer_payment_delay_days=15,
            supplier_payment_reschedule_days=0,
        ),
    )

    assert len(points) == 3
    assert horizon_comp["90"].net_cash_flow_delta < 0
    assert horizon_comp["90"].simulated_ending_cash_balance is not None
    assert horizon_comp["90"].cash_balance_delta is not None
    assert horizon_comp["90"].cash_balance_delta < 0
    assert len(notes) >= 2


def test_intelligence_and_scenario_endpoints_with_deterministic_fallback_and_isolation() -> None:
    stub = InMemoryIntelligenceStub()
    owner_id = uuid4()
    biz_id = str(uuid4())
    stub.tables["businesses"].append(
        {
            "id": biz_id,
            "user_id": str(owner_id),
            "name": "Cedar Workshop",
            "currency": "INR",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    for m in _crisis_summaries():
        stub.tables["monthly_financial_summaries"].append(
            {
                "business_id": biz_id,
                "user_id": str(owner_id),
                "period_month": m.period_month.isoformat(),
                "total_revenue": m.total_revenue,
                "total_expenses": m.total_expenses,
                "net_cash_flow": m.net_cash_flow,
                "closing_cash_balance": m.closing_cash_balance,
                "transaction_count": m.transaction_count,
                "income_count": m.income_count,
                "expense_count": m.expense_count,
                "expense_breakdown": m.expense_breakdown,
                "income_breakdown": m.income_breakdown,
                "has_balance_data": m.has_balance_data,
                "granularity": m.granularity,
            }
        )

    settings = Settings(
        cors_origins="http://localhost:3000",
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="stub-key",
        supabase_jwt_secret=TEST_JWT_SECRET,
        gemini_api_key="server-only",
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_supabase_admin] = lambda: stub

    try:
        client = TestClient(app)
        headers = {"Authorization": f"Bearer {_make_token(owner_id)}"}
        other_headers = {"Authorization": f"Bearer {_make_token(uuid4())}"}

        # Generate forecast first, then run intelligence
        assert (
            client.post(f"/api/v1/businesses/{biz_id}/forecasts", headers=headers).status_code
            == 201
        )
        analyze_res = client.post(
            f"/api/v1/businesses/{biz_id}/intelligence/analyze", headers=headers
        )
        assert analyze_res.status_code == 201
        intel = analyze_res.json()
        assert intel["explanation_source"] == "deterministic"
        assert intel["gemini_status"] == "not_configured"
        assert len(intel["risk_alerts"]) >= 4
        assert len(intel["recommendations"]) >= 3
        assert intel["executive_summary"]

        # Retrieve saved intelligence and check isolation
        assert (
            client.get(f"/api/v1/businesses/{biz_id}/intelligence", headers=headers).status_code
            == 200
        )
        assert (
            client.get(f"/api/v1/businesses/{biz_id}/intelligence", headers=other_headers).status_code
            == 404
        )

        # Simulate and save a scenario
        sim_res = client.post(
            f"/api/v1/businesses/{biz_id}/scenarios/simulate",
            headers=headers,
            json={
                "name": "Receivables delay",
                "revenue_change_pct": -10,
                "expense_change_pct": 0,
                "customer_payment_delay_days": 15,
                "supplier_payment_reschedule_days": 10,
                "save_run": True,
            },
        )
        assert sim_res.status_code == 200
        sim_body = sim_res.json()
        assert sim_body["id"] is not None
        assert len(client.get(f"/api/v1/businesses/{biz_id}/scenarios", headers=headers).json()) == 1
    finally:
        app.dependency_overrides.clear()

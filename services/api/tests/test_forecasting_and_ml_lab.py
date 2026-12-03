"""Tests for forecasting engine, chronological backtesting, SHAP, and synthetic ML lab."""

from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import jwt
import numpy as np
import pandas as pd
import pytest

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin
from app.main import app
from app.ml_lab.synthetic_generator import ALL_SCENARIOS, generate_synthetic_business
from app.schemas.processing import MonthlyFinancialSummaryResponse
from app.services.forecasting import (
    assess_series_eligibility,
    compute_error_metrics,
    generate_business_forecast,
)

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


class InMemoryForecastStub:
    """In-memory PostgREST stand-in for forecast endpoint tests."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "businesses": [],
            "monthly_financial_summaries": [],
            "financial_transactions": [],
            "forecasts": [],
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

    async def delete(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        return []


def test_error_metrics_and_eligibility_boundaries() -> None:
    metrics = compute_error_metrics(
        np.array([100.0, 200.0, 300.0]), np.array([110.0, 190.0, 330.0])
    )
    assert metrics["mae"] == 16.67
    assert metrics["wape"] == round(50.0 / 600.0, 4)
    assert metrics["forecast_bias"] == 10.0

    too_short = assess_series_eligibility(2, "monthly")
    assert too_short.can_forecast is False
    assert too_short.insufficiency_reason is not None

    small_monthly = assess_series_eligibility(6, "monthly")
    assert small_monthly.can_forecast is True
    assert small_monthly.eligible_models["moving_average"][0] is True
    assert small_monthly.eligible_models["holt_winters"][0] is True
    assert small_monthly.eligible_models["xgboost"][0] is False


def test_insufficient_history_returns_honest_status_without_fake_numbers() -> None:
    summaries = [
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 1, 1),
            total_revenue=5000.0,
            total_expenses=3000.0,
            net_cash_flow=2000.0,
            closing_cash_balance=None,
            transaction_count=1,
            income_count=1,
            expense_count=0,
            has_balance_data=False,
            granularity="monthly_summary",
        ),
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, 2, 1),
            total_revenue=5400.0,
            total_expenses=3100.0,
            net_cash_flow=2300.0,
            closing_cash_balance=None,
            transaction_count=1,
            income_count=1,
            expense_count=0,
            has_balance_data=False,
            granularity="monthly_summary",
        ),
    ]
    result = generate_business_forecast(
        monthly_summaries=summaries, transactions=[], horizon_days=90
    )
    assert result.status == "insufficient_data"
    assert result.forecast_points == []
    assert result.insufficiency_reason is not None


def test_monthly_forecast_on_24_month_synthetic_data_includes_shap_and_balance() -> None:
    syn = generate_synthetic_business(scenario="seasonality", months=24, seed=7)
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

    result = generate_business_forecast(
        monthly_summaries=summaries, transactions=[], horizon_days=90
    )
    assert result.status == "completed"
    assert result.granularity == "monthly"
    assert len(result.forecast_points) == 3
    assert set(result.horizon_summaries.keys()) == {"30", "60", "90"}
    assert result.selected_models["revenue"] in {
        "moving_average",
        "holt_winters",
        "sarimax",
        "xgboost",
    }
    assert all(pt.cash_balance is not None for pt in result.forecast_points)
    # XGBoost is eligible at 24 months so SHAP explanations should be populated
    assert len(result.shap_explanations) > 0

    # Verify SARIMAX fits natively (no silent fallback to Holt-Winters)
    from app.services.forecasting.models import forecast_sarimax

    idx = pd.DatetimeIndex([pd.Timestamp(r["period_month"]) for _, r in syn.monthly_df.iterrows()])
    rev_series = pd.Series(syn.monthly_df["revenue"].to_numpy(dtype=float), index=idx)
    sarimax_pred = forecast_sarimax(rev_series, 3, "monthly")
    assert sarimax_pred.model_name == "sarimax"
    assert sarimax_pred.interval_type == "statistical"


def test_daily_forecast_selected_when_daily_transactions_exist() -> None:
    syn = generate_synthetic_business(scenario="business_growth", months=3, seed=11)
    txns: list[dict[str, Any]] = []
    for _, row in syn.daily_df.iterrows():
        d_str = row["date"].date().isoformat()
        txns.append(
            {
                "transaction_date": d_str,
                "flow_type": "income",
                "amount": float(row["revenue"]),
                "running_balance": None,
                "row_number": 1,
            }
        )
        txns.append(
            {
                "transaction_date": d_str,
                "flow_type": "expense",
                "amount": float(row["expenses"]),
                "running_balance": None,
                "row_number": 2,
            }
        )

    summaries = [
        MonthlyFinancialSummaryResponse(
            period_month=row["period_month"].date(),
            total_revenue=float(row["revenue"]),
            total_expenses=float(row["expenses"]),
            net_cash_flow=float(row["net_cash_flow"]),
            closing_cash_balance=None,
            transaction_count=60,
            income_count=30,
            expense_count=30,
            has_balance_data=False,
            granularity="daily_transactions",
        )
        for _, row in syn.monthly_df.iterrows()
    ]

    result = generate_business_forecast(
        monthly_summaries=summaries, transactions=txns, horizon_days=90
    )
    assert result.status == "completed"
    assert result.granularity == "daily"
    assert len(result.forecast_points) == 90
    assert all(pt.cash_balance is None for pt in result.forecast_points)


def test_synthetic_generator_reproducibility_and_all_scenarios() -> None:
    d1 = generate_synthetic_business(scenario="cash_flow_crisis", months=18, seed=99)
    d2 = generate_synthetic_business(scenario="cash_flow_crisis", months=18, seed=99)
    assert d1.is_synthetic is True
    assert d1.monthly_df.equals(d2.monthly_df)
    assert len(ALL_SCENARIOS) == 7


def test_forecast_api_endpoints_and_isolation() -> None:
    stub = InMemoryForecastStub()
    owner_id = uuid4()
    biz_id = str(uuid4())
    stub.tables["businesses"].append(
        {
            "id": biz_id,
            "user_id": str(owner_id),
            "name": "Horizon Shop",
            "currency": "USD",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    syn = generate_synthetic_business(scenario="normal_operations", months=12, seed=42)
    for _, row in syn.monthly_df.iterrows():
        stub.tables["monthly_financial_summaries"].append(
            {
                "business_id": biz_id,
                "user_id": str(owner_id),
                "period_month": row["period_month"].date().isoformat(),
                "total_revenue": float(row["revenue"]),
                "total_expenses": float(row["expenses"]),
                "net_cash_flow": float(row["net_cash_flow"]),
                "closing_cash_balance": float(row["closing_cash_balance"]),
                "transaction_count": 30,
                "income_count": 15,
                "expense_count": 15,
                "has_balance_data": True,
                "granularity": "monthly_summary",
            }
        )

    settings = Settings(
        cors_origins="http://localhost:3000",
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="stub-key",
        supabase_jwt_secret=TEST_JWT_SECRET,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_supabase_admin] = lambda: stub

    try:
        client = TestClient(app)
        headers = {"Authorization": f"Bearer {_make_token(owner_id)}"}
        other_headers = {"Authorization": f"Bearer {_make_token(uuid4())}"}

        res = client.post(
            f"/api/v1/businesses/{biz_id}/forecasts?horizon_days=90",
            headers=headers,
        )
        assert res.status_code == 201
        body = res.json()
        assert body["status"] == "completed"
        assert len(body["forecast_points"]) == 3

        latest = client.get(
            f"/api/v1/businesses/{biz_id}/forecasts/latest", headers=headers
        )
        assert latest.status_code == 200
        assert latest.json()["id"] == body["id"]

        assert (
            client.get(
                f"/api/v1/businesses/{biz_id}/forecasts/latest",
                headers=other_headers,
            ).status_code
            == 404
        )
    finally:
        app.dependency_overrides.clear()

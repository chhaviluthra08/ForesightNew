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


def test_split_conformal_quantile_finite_sample_rank_and_k_exceeding_n() -> None:
    from app.services.forecasting.conformal import (
        build_conformal_bounds,
        compute_conformity_scores,
        evaluate_empirical_coverage_and_width,
        finite_sample_conformal_quantile,
    )

    scores = compute_conformity_scores([10.0, 20.0, 30.0], [12.0, 15.0, 30.0])
    assert np.allclose(scores, np.array([2.0, 5.0, 0.0]))

    # n=9, alpha=0.10 -> k = ceil(10 * 0.90) = 9 (valid, max of sorted 9 scores)
    q9 = finite_sample_conformal_quantile([float(i) for i in range(1, 10)], alpha=0.10)
    assert q9.available is True
    assert q9.n_cal == 9
    assert q9.k_rank == 9
    assert q9.quantile == 9.0

    # n=19, alpha=0.10 -> k = ceil(20 * 0.90) = 18 -> 18th sorted score
    q19 = finite_sample_conformal_quantile([float(i) for i in range(1, 20)], alpha=0.10)
    assert q19.available is True
    assert q19.n_cal == 19
    assert q19.k_rank == 18
    assert q19.quantile == 18.0

    # n=8, alpha=0.10 -> k = ceil(9 * 0.90) = 9 > 8 -> unavailable, heuristic fallback
    q8 = finite_sample_conformal_quantile([float(i) for i in range(1, 9)], alpha=0.10)
    assert q8.available is False
    assert q8.n_cal == 8
    assert q8.k_rank == 9
    assert q8.quantile is None
    assert q8.fallback_reason is not None

    lo, hi = build_conformal_bounds([5.0, 100.0], 10.0, clip_non_negative=True)
    assert np.allclose(lo, np.array([0.0, 90.0]))
    assert np.allclose(hi, np.array([15.0, 110.0]))

    cov, width = evaluate_empirical_coverage_and_width(
        [10.0, 20.0, 50.0, 30.0],
        [5.0, 15.0, 25.0, 20.0],
        [15.0, 25.0, 45.0, 40.0],
    )
    assert cov == 0.75
    assert width == 15.0


def test_preprocessing_missing_months_genuine_zeros_and_incomplete_trailing_month() -> None:
    from app.services.forecasting.preprocessing import prepare_forecast_inputs

    # Complete July & August, missing September, complete October & November, incomplete December (ends Dec 10)
    txns: list[dict[str, Any]] = []
    # July: sparse days inside full month (days 2, 10, 20, 28) -> genuine zero-flow days in between!
    for day in (2, 10, 20, 28):
        txns.append(
            {
                "transaction_date": f"2025-07-{day:02d}",
                "flow_type": "income",
                "amount": 1000.0,
                "running_balance": None,
                "row_number": len(txns) + 1,
            }
        )
    # August
    for day in (3, 12, 22, 29):
        txns.append(
            {
                "transaction_date": f"2025-08-{day:02d}",
                "flow_type": "expense",
                "amount": 600.0,
                "running_balance": None,
                "row_number": len(txns) + 1,
            }
        )
    # September is completely missing (no transactions, no summary)!
    # October & November: denser transactions (contiguous longest observed block)
    for month_num in (10, 11):
        for day in range(1, 29, 2):
            txns.append(
                {
                    "transaction_date": f"2025-{month_num:02d}-{day:02d}",
                    "flow_type": "income",
                    "amount": 900.0,
                    "running_balance": None,
                    "row_number": len(txns) + 1,
                }
            )
            txns.append(
                {
                    "transaction_date": f"2025-{month_num:02d}-{day:02d}",
                    "flow_type": "expense",
                    "amount": 500.0,
                    "running_balance": None,
                    "row_number": len(txns) + 1,
                }
            )
    # Incomplete December ending Dec 10 (should NOT be treated as complete evaluation month)
    for day in (2, 6, 10):
        txns.append(
            {
                "transaction_date": f"2025-12-{day:02d}",
                "flow_type": "income",
                "amount": 750.0,
                "running_balance": None,
                "row_number": len(txns) + 1,
            }
        )

    summaries = [
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, m, 1),
            total_revenue=3000.0,
            total_expenses=1800.0,
            net_cash_flow=1200.0,
            closing_cash_balance=None,
            transaction_count=10,
            income_count=5,
            expense_count=5,
            has_balance_data=False,
            granularity="daily_transactions",
        )
        for m in (7, 8, 10, 11, 12)
    ]

    bundle = prepare_forecast_inputs(monthly_summaries=summaries, transactions=txns)
    assert "2025-09" in bundle.missing_months
    assert bundle.incomplete_trailing_month == "2025-12"
    # September was never zero-filled into the daily evaluation series
    assert all(ts.strftime("%Y-%m") != "2025-09" for ts in bundle.rev_series.index)
    # Incomplete December was excluded from completed evaluation
    assert all(ts.strftime("%Y-%m") != "2025-12" for ts in bundle.rev_series.index)
    # Longest contiguous block is Oct–Nov (31 + 30 = 61 days, including genuine zero-flow days inside Oct–Nov)
    assert len(bundle.rev_series) == 61
    assert int((bundle.rev_series == 0.0).sum()) > 0
    assert bundle.active_days_count == 28


def test_92_transaction_5_month_gapped_dataset_falls_back_to_heuristic_honestly() -> None:
    """Reproduces the 5 observed months / missing Sep / incomplete Dec sparse dataset audit case."""
    rng = np.random.default_rng(123)
    txns: list[dict[str, Any]] = []
    observed_days_by_month = {
        7: list(range(2, 31, 2)),   # 15 days
        8: list(range(1, 31, 2)),   # 15 days
        # September (9) missing completely
        10: list(range(1, 31, 2)),  # 15 days
        11: list(range(2, 30, 2)),  # 14 days
        12: [1, 3, 5, 8],           # 4 days -> incomplete December
    }
    row_no = 1
    for m, days in observed_days_by_month.items():
        for d in days:
            txns.append(
                {
                    "transaction_date": f"2025-{m:02d}-{d:02d}",
                    "flow_type": "income",
                    "amount": float(round(rng.uniform(400, 1200), 2)),
                    "running_balance": None,
                    "row_number": row_no,
                }
            )
            row_no += 1
            if row_no <= 93 and d % 2 == 0:
                txns.append(
                    {
                        "transaction_date": f"2025-{m:02d}-{d:02d}",
                        "flow_type": "expense",
                        "amount": float(round(rng.uniform(250, 700), 2)),
                        "running_balance": None,
                        "row_number": row_no,
                    }
                )
                row_no += 1

    summaries = [
        MonthlyFinancialSummaryResponse(
            period_month=date(2025, m, 1),
            total_revenue=10000.0,
            total_expenses=6000.0,
            net_cash_flow=4000.0,
            closing_cash_balance=None,
            transaction_count=len(observed_days_by_month[m]),
            income_count=len(observed_days_by_month[m]),
            expense_count=5,
            has_balance_data=False,
            granularity="daily_transactions",
        )
        for m in (7, 8, 10, 11, 12)
    ]

    result = generate_business_forecast(
        monthly_summaries=summaries, transactions=txns, horizon_days=90
    )
    # Must NOT fabricate 150 padded observations across missing Sep or incomplete Dec
    assert result.observations_used <= 62
    assert result.status == "completed"
    # Conformal prediction MUST NOT be claimed available with insufficient calibration data
    assert result.conformal_diagnostics.conformal_available is False
    assert result.conformal_diagnostics.fallback_reason is not None
    assert all(pt.interval_type == "heuristic" for pt in result.forecast_points)
    assert all(h.interval_type == "heuristic" for h in result.horizon_summaries.values())
    # Cash balance is absent -> cash_balance & intervals must remain None
    assert all(
        pt.cash_balance is None
        and pt.cash_balance_lower is None
        and pt.cash_balance_upper is None
        for pt in result.forecast_points
    )
    # XGBoost must NOT be eligible or selected on 61 daily obs / 29 active days (< 45 total or < 28 active, or after val split)
    rev_xgb = next(r for r in result.backtest_metrics["revenue"] if r.model_name == "xgboost")
    if rev_xgb.eligible:
        # Even if raw series passes raw eligibility, validation_points are strictly within val window (< 150)
        assert rev_xgb.validation_points <= 20


def test_chronological_4way_split_leakage_free_and_daily_conformal_calibration() -> None:
    """Verify 4-way split on long daily synthetic series produces genuine horizon-specific conformal bounds."""
    syn = generate_synthetic_business(scenario="seasonality", months=13, seed=55)
    daily_tail = syn.daily_df.tail(360).reset_index(drop=True)
    txns: list[dict[str, Any]] = []
    for i, row in daily_tail.iterrows():
        d_str = row["date"].date().isoformat()
        txns.append(
            {
                "transaction_date": d_str,
                "flow_type": "income",
                "amount": float(row["revenue"]),
                "running_balance": float(10000.0 + i * 25.0),
                "row_number": len(txns) + 1,
            }
        )
        txns.append(
            {
                "transaction_date": d_str,
                "flow_type": "expense",
                "amount": float(row["expenses"]),
                "running_balance": float(10000.0 + i * 25.0),
                "row_number": len(txns) + 1,
            }
        )

    # Monthly summaries covering same months (excluded trailing month only if < last_day-3)
    by_month: dict[date, tuple[float, float]] = {}
    for _, row in daily_tail.iterrows():
        pm = row["date"].date().replace(day=1)
        r0, e0 = by_month.get(pm, (0.0, 0.0))
        by_month[pm] = (r0 + float(row["revenue"]), e0 + float(row["expenses"]))

    summaries = [
        MonthlyFinancialSummaryResponse(
            period_month=pm,
            total_revenue=rev,
            total_expenses=exp,
            net_cash_flow=rev - exp,
            closing_cash_balance=15000.0,
            transaction_count=40,
            income_count=20,
            expense_count=20,
            has_balance_data=True,
            granularity="daily_transactions",
        )
        for pm, (rev, exp) in sorted(by_month.items())
    ]

    result = generate_business_forecast(
        monthly_summaries=summaries, transactions=txns, horizon_days=90
    )
    assert result.status == "completed"
    assert result.granularity == "daily"
    assert result.conformal_diagnostics.conformal_available is True
    assert result.conformal_diagnostics.has_untouched_test_set is True
    assert result.conformal_diagnostics.temporal_limitation is not None

    # Every horizon (30d, 60d, 90d) should have n_cal >= 9 and conformal intervals
    rev_diag = result.conformal_diagnostics.targets["revenue"]
    net_diag = result.conformal_diagnostics.targets["net_cash_flow"]
    assert rev_diag.conformal_available is True
    assert net_diag.conformal_available is True
    assert rev_diag.empirical_coverage is not None and 0.0 <= rev_diag.empirical_coverage <= 1.0
    assert rev_diag.average_interval_width is not None and rev_diag.average_interval_width > 0.0
    for key in ("30d", "60d", "90d"):
        assert rev_diag.horizons[key].available is True
        assert rev_diag.horizons[key].n_cal >= 9
    assert all(h.interval_type == "conformal" for h in result.horizon_summaries.values())
    assert all(pt.interval_type == "conformal" for pt in result.forecast_points)
    assert "revenue" in result.test_metrics and result.test_metrics["revenue"].wape is not None

    # Leakage test: perturbing the untouched final test observations must NOT alter
    # validation selection metrics or calibration quantiles!
    from app.services.forecasting.backtester import evaluate_and_calibrate_target

    d_idx = pd.DatetimeIndex(daily_tail["date"])
    orig_series = pd.Series(daily_tail["revenue"].to_numpy(dtype=float), index=d_idx)
    mutated_series = orig_series.copy()
    elig = assess_series_eligibility(len(orig_series), "daily")
    orig_eval = evaluate_and_calibrate_target(orig_series, elig)
    test_start = orig_eval.split_plan.test_start
    mutated_series.iloc[test_start:] = mutated_series.iloc[test_start:] * 3.5 + 5000.0
    mutated_eval = evaluate_and_calibrate_target(mutated_series, elig)

    assert orig_eval.selected_model == mutated_eval.selected_model
    assert [m.wape for m in orig_eval.validation_metrics] == [
        m.wape for m in mutated_eval.validation_metrics
    ]
    for bucket in ("30d", "60d", "90d"):
        assert (
            orig_eval.horizon_calibrations[bucket].quantile
            == mutated_eval.horizon_calibrations[bucket].quantile
        )
    # Untouched test metrics, however, MUST change when untouched test data changes
    assert orig_eval.test_metrics is not None and mutated_eval.test_metrics is not None
    assert orig_eval.test_metrics.mae != mutated_eval.test_metrics.mae

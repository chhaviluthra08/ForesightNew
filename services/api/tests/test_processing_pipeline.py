"""Tests for financial categorization, normalization, aggregation, and processing jobs."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import jwt
import pytest

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin
from app.main import app
from app.schemas.upload import ColumnMapping
from app.services.processing import (
    build_financial_overview,
    build_monthly_summaries,
    categorize_transaction,
    normalize_file_rows,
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


class InMemoryProcessingStub:
    """In-memory PostgREST + Storage stand-in supporting Phase 4 processing tables."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "businesses": [],
            "uploaded_files": [],
            "processing_jobs": [],
            "financial_transactions": [],
            "monthly_financial_summaries": [],
        }
        self.objects: dict[tuple[str, str], bytes] = {}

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

    async def update(
        self,
        table: str,
        payload: dict[str, Any],
        *,
        filters: dict[str, str],
    ) -> list[dict[str, Any]]:
        updated: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc).isoformat()
        for row in self.tables.get(table, []):
            if self._matches(row, filters):
                row.update(payload)
                row["updated_at"] = now
                updated.append(dict(row))
        return updated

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

    async def upload_storage_object(
        self, bucket: str, path: str, content: bytes, content_type: str
    ) -> None:
        self.objects[(bucket, path)] = content

    async def download_storage_object(self, bucket: str, path: str) -> bytes:
        return self.objects[(bucket, path)]

    async def create_signed_url(
        self, bucket: str, path: str, expires_in: int = 300
    ) -> str:
        return f"https://example.supabase.co/storage/v1/object/sign/{bucket}/{path}?token=test"

    async def delete_storage_object(self, bucket: str, path: str) -> None:
        self.objects.pop((bucket, path), None)


@pytest.fixture()
def processing_client() -> tuple[TestClient, InMemoryProcessingStub, UUID, str]:
    stub = InMemoryProcessingStub()
    owner_id = uuid4()
    biz_id = str(uuid4())
    stub.tables["businesses"].append(
        {
            "id": biz_id,
            "user_id": str(owner_id),
            "name": "Apex Logistics",
            "currency": "USD",
            "reporting_frequency": "monthly",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    settings = Settings(
        cors_origins="http://localhost:3000",
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="stub-key",
        supabase_jwt_secret=TEST_JWT_SECRET,
        max_upload_bytes=1024 * 1024,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_supabase_admin] = lambda: stub
    yield TestClient(app), stub, owner_id, biz_id
    app.dependency_overrides.clear()


def test_categorizer_preserves_source_and_uses_keyword_rules() -> None:
    cat, src = categorize_transaction(
        flow_type="expense", source_category="Custom Ops", description="AWS Cloud"
    )
    assert (cat, src) == ("Custom Ops", "source")

    cat2, src2 = categorize_transaction(
        flow_type="expense", source_category=None, description="AWS Cloud Hosting"
    )
    assert (cat2, src2) == ("Software & Cloud", "keyword_rule")

    cat3, src3 = categorize_transaction(
        flow_type="income", source_category=None, description="Misc transfer"
    )
    assert (cat3, src3) == ("Uncategorized Income", "uncategorized")


def test_normalization_and_summary_respect_missing_balance_and_missing_months() -> None:
    rows = [
        {"date": "2025-01-05", "amt": "5000", "desc": "Client Invoice #12"},
        {"date": "2025-01-12", "amt": "-2000", "desc": "Office Rent"},
        {"date": "2025-01-12", "amt": "-2000", "desc": "Office Rent"},  # duplicate
        {"date": "2025-03-04", "amt": "7500", "desc": "Shopify POS Sales"},
        {"date": "2025-03-20", "amt": "bad", "desc": "Corrupted"},
    ]
    mapping = ColumnMapping(date="date", amount="amt", description="desc")
    norm = normalize_file_rows(rows, mapping)

    assert len(norm.transactions) == 3
    assert norm.skipped_duplicate_rows == 1
    assert norm.skipped_invalid_rows == 1
    assert norm.has_balance_data is False

    txn_dicts = [
        {
            "transaction_date": t.transaction_date,
            "flow_type": t.flow_type,
            "amount": t.amount,
            "signed_amount": t.signed_amount,
            "category": t.category,
            "category_source": t.category_source,
            "description": t.description,
            "running_balance": t.running_balance,
            "row_number": t.row_number,
        }
        for t in norm.transactions
    ]
    summaries = build_monthly_summaries(txn_dicts)
    assert len(summaries) == 2
    assert summaries[0].granularity == "daily_transactions"
    assert summaries[0].net_cash_flow == 3000.0

    overview = build_financial_overview(
        business_id=uuid4(),
        monthly_summaries=summaries,
        recent_transactions=[],
    )
    assert overview.total_revenue == 12500.0
    assert overview.total_expenses == 2000.0
    assert overview.net_cash_flow == 10500.0
    assert overview.current_cash_balance is None
    assert overview.has_balance_data is False
    assert overview.missing_months == ["2025-02"]
    assert any("cash balance" in note.lower() for note in overview.unsupported_metrics)


def test_end_to_end_processing_job_and_financial_overview(
    processing_client: tuple[TestClient, InMemoryProcessingStub, UUID, str],
) -> None:
    client, stub, owner_id, biz_id = processing_client
    headers = {"Authorization": f"Bearer {_make_token(owner_id)}"}
    other_headers = {"Authorization": f"Bearer {_make_token(uuid4())}"}

    csv_content = (
        "Date,Description,Amount,Balance\n"
        "2025-01-05,Client Retainer,8000,18000\n"
        "2025-01-10,Payroll Run,-3500,14500\n"
        "2025-02-07,Client Retainer,9000,23500\n"
        "2025-02-15,Rent Lease,-2500,21000\n"
    ).encode("utf-8")

    up = client.post(
        f"/api/v1/businesses/{biz_id}/uploads",
        headers=headers,
        files={"file": ("jan_feb.csv", csv_content, "text/csv")},
    )
    assert up.status_code == 201
    file_id = up.json()["id"]

    # Unconfirmed upload cannot be processed
    premature = client.post(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}/process",
        headers=headers,
    )
    assert premature.status_code == 400

    assert (
        client.post(
            f"/api/v1/businesses/{biz_id}/uploads/{file_id}/confirm",
            headers=headers,
        ).status_code
        == 200
    )

    # Trigger background processing (TestClient executes BackgroundTasks synchronously before returning)
    proc = client.post(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}/process",
        headers=headers,
    )
    assert proc.status_code == 202
    job_id = proc.json()["id"]

    job_res = client.get(
        f"/api/v1/businesses/{biz_id}/jobs/{job_id}",
        headers=headers,
    )
    assert job_res.status_code == 200
    job_body = job_res.json()
    assert job_body["status"] == "completed"
    assert job_body["result_summary"]["transactions_stored"] == 4
    assert job_body["result_summary"]["months_reconstructed"] == 2
    assert job_body["result_summary"]["has_balance_data"] is True

    # Financial overview reflects calculated values
    fin = client.get(f"/api/v1/businesses/{biz_id}/financials", headers=headers)
    assert fin.status_code == 200
    fin_body = fin.json()
    assert fin_body["has_data"] is True
    assert fin_body["total_revenue"] == 17000.0
    assert fin_body["total_expenses"] == 6000.0
    assert fin_body["net_cash_flow"] == 11000.0
    assert fin_body["current_cash_balance"] == 21000.0
    assert len(fin_body["monthly_summaries"]) == 2

    # User isolation enforced
    assert (
        client.get(
            f"/api/v1/businesses/{biz_id}/financials", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/businesses/{biz_id}/jobs/{job_id}", headers=other_headers
        ).status_code
        == 404
    )

    # Reprocessing is idempotent (row count stays 4)
    reproc = client.post(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}/process",
        headers=headers,
    )
    assert reproc.status_code == 202
    assert len(stub.tables["financial_transactions"]) == 4

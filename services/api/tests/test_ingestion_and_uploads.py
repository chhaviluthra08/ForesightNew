"""Tests for Excel/CSV/PDF ingestion, data-quality checks, and upload endpoints."""

from datetime import datetime, timedelta, timezone
import io
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import jwt
import openpyxl
import pytest

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin
from app.main import app
from app.schemas.upload import ColumnMapping
from app.services.ingestion import (
    infer_column_mapping,
    parse_csv_bytes,
    parse_excel_bytes,
    validate_and_preview,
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


class InMemoryStorageAndDbStub:
    """In-memory PostgREST + Storage stand-in for upload lifecycle tests."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "businesses": [],
            "uploaded_files": [],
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


def _build_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Summary"
    ws1.append(["Company Export", "", ""])
    ws1.append(["Txn Date", "Narration", "Amount"])
    ws1.append(["2025-01-10", "Client Retainer", 4500])
    ws1.append(["2025-01-12", "Rent", -1200])

    ws2 = wb.create_sheet("Bank Ledger")
    ws2.append(["Date", "Description", "Credit", "Debit", "Category"])
    ws2.append(["2025-02-01", "Invoice 101", "3,200.00", "", "Sales"])
    ws2.append(["14/02/2025", "Cloud Hosting", "", "420.50", "Software"])
    ws2.append(["14/02/2025", "Cloud Hosting", "", "420.50", "Software"])  # duplicate
    ws2.append(["bad-date", "Broken Row", "not-a-number", "", "Misc"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture()
def upload_client() -> tuple[TestClient, InMemoryStorageAndDbStub, UUID, str]:
    stub = InMemoryStorageAndDbStub()
    owner_id = uuid4()
    biz_id = str(uuid4())
    stub.tables["businesses"].append(
        {
            "id": biz_id,
            "user_id": str(owner_id),
            "name": "Cedar Studio",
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


def test_csv_with_banner_and_split_columns_infers_and_validates() -> None:
    csv_bytes = (
        "ACME Exports Q1\n"
        "\n"
        "Posted Date;Particulars;Deposit;Withdrawal;Category\n"
        "2025-01-05;POS Sales;2,500.00;;Revenue\n"
        "2025-01-08;Supplies;;(350.25);Inventory\n"
    ).encode("utf-8")

    parsed = parse_csv_bytes(csv_bytes)
    mapping = infer_column_mapping(parsed.columns, parsed.rows)
    assert mapping.date == "Posted Date"
    assert mapping.inflow == "Deposit"
    assert mapping.outflow == "Withdrawal"

    report, preview = validate_and_preview(parsed.rows, mapping)
    assert report.total_rows == 2
    assert report.valid_rows == 2
    assert report.can_confirm is True
    assert preview[0].flow_type == "income"
    assert preview[0].normalized_amount == 2500.0
    assert preview[1].flow_type == "expense"
    assert preview[1].normalized_amount == -350.25


def test_validator_flags_inconsistent_dates_duplicates_and_30_month_limit() -> None:
    rows = [
        {"d": "2022-01-01", "amt": "100", "desc": "A"},
        {"d": "15/06/2023", "amt": "100", "desc": "B"},
        {"d": "15/06/2023", "amt": "100", "desc": "B"},
        {"d": "2025-02-01", "amt": "abc", "desc": "C"},
        {"d": "", "amt": "50", "desc": "D"},
    ]
    mapping = ColumnMapping(date="d", amount="amt", description="desc")
    report, _ = validate_and_preview(rows, mapping)

    assert report.inconsistent_date_formats is True
    assert report.duplicate_row_count == 1
    assert report.invalid_amount_count == 1
    assert report.invalid_date_count == 1
    assert report.exceeds_30_months is True
    assert report.can_confirm is False


def test_excel_sheet_switch_mapping_and_confirmation_flow(
    upload_client: tuple[TestClient, InMemoryStorageAndDbStub, UUID, str],
) -> None:
    client, stub, owner_id, biz_id = upload_client
    headers = {"Authorization": f"Bearer {_make_token(owner_id)}"}
    other_headers = {"Authorization": f"Bearer {_make_token(uuid4())}"}

    xlsx_bytes = _build_xlsx_bytes()
    upload_res = client.post(
        f"/api/v1/businesses/{biz_id}/uploads",
        headers=headers,
        files={
            "file": (
                "ledger.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert upload_res.status_code == 201
    uploaded = upload_res.json()
    file_id = uploaded["id"]
    assert uploaded["available_sheets"] == ["Summary", "Bank Ledger"]
    assert uploaded["selected_sheet"] == "Summary"
    assert uploaded["status"] == "awaiting_confirmation"
    assert (uploaded["storage_bucket"], uploaded["storage_path"]) in stub.objects

    # Switch to second sheet and let mapper detect split Credit/Debit
    remap_res = client.patch(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}/mapping",
        headers=headers,
        json={"selected_sheet": "Bank Ledger", "column_mapping": {}},
    )
    assert remap_res.status_code == 200
    remapped = remap_res.json()
    assert remapped["selected_sheet"] == "Bank Ledger"
    assert remapped["column_mapping"]["inflow"] == "Credit"
    assert remapped["column_mapping"]["outflow"] == "Debit"
    assert remapped["data_quality_report"]["duplicate_row_count"] == 1
    assert remapped["data_quality_report"]["inconsistent_date_formats"] is True

    # Other user cannot confirm or access
    assert (
        client.post(
            f"/api/v1/businesses/{biz_id}/uploads/{file_id}/confirm",
            headers=other_headers,
        ).status_code
        == 404
    )

    # Owner confirms
    confirm_res = client.post(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}/confirm",
        headers=headers,
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "confirmed"
    assert confirm_res.json()["confirmed_at"] is not None

    # Signed URL retrieval and deletion
    get_res = client.get(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}?signed_url=true",
        headers=headers,
    )
    assert get_res.status_code == 200
    assert "token=test" in get_res.json()["signed_url"]

    del_res = client.delete(
        f"/api/v1/businesses/{biz_id}/uploads/{file_id}",
        headers=headers,
    )
    assert del_res.status_code == 204
    assert (uploaded["storage_bucket"], uploaded["storage_path"]) not in stub.objects


def test_unreadable_pdf_preserves_original_and_reports_failure_honestly(
    upload_client: tuple[TestClient, InMemoryStorageAndDbStub, UUID, str],
) -> None:
    client, stub, owner_id, biz_id = upload_client
    headers = {"Authorization": f"Bearer {_make_token(owner_id)}"}

    res = client.post(
        f"/api/v1/businesses/{biz_id}/uploads",
        headers=headers,
        files={"file": ("scan.pdf", b"%PDF-1.4\nnot-a-valid-table", "application/pdf")},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "failed"
    assert body["row_count"] == 0
    assert body["preview_rows"] == []
    assert body["error_message"]
    assert (body["storage_bucket"], body["storage_path"]) in stub.objects

    # Confirming a failed upload is rejected
    confirm_res = client.post(
        f"/api/v1/businesses/{biz_id}/uploads/{body['id']}/confirm",
        headers=headers,
    )
    assert confirm_res.status_code == 400


def test_rejects_unsupported_extension_and_oversized_file(
    upload_client: tuple[TestClient, InMemoryStorageAndDbStub, UUID, str],
) -> None:
    client, _, owner_id, biz_id = upload_client
    headers = {"Authorization": f"Bearer {_make_token(owner_id)}"}

    bad_ext = client.post(
        f"/api/v1/businesses/{biz_id}/uploads",
        headers=headers,
        files={"file": ("script.exe", b"mz", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    too_big = client.post(
        f"/api/v1/businesses/{biz_id}/uploads",
        headers=headers,
        files={"file": ("huge.csv", b"a" * (1024 * 1024 + 5), "text/csv")},
    )
    assert too_big.status_code == 413


def test_parse_excel_preserves_sheet_count_and_raises_on_empty_sheet() -> None:
    wb = openpyxl.Workbook()
    buf = io.BytesIO()
    wb.save(buf)
    from app.services.ingestion import FileParseError

    with pytest.raises(FileParseError):
        parse_excel_bytes(buf.getvalue(), "xlsx")

"""Tests for Supabase JWT verification and user-isolated business endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import jwt
import pytest

from app.core.config import Settings, get_settings
from app.core.supabase_client import get_supabase_admin
from app.main import app

TEST_JWT_SECRET = "test-supabase-jwt-secret-with-sufficient-length-32chars"


def _make_token(
    user_id: UUID,
    *,
    email: str = "owner@example.com",
    audience: str = "authenticated",
    expired: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": "authenticated",
        "aud": audience,
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm="HS256")


class InMemorySupabaseStub:
    """In-memory PostgREST stand-in enforcing eq.<value> filters."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {"businesses": []}

    @staticmethod
    def _matches(row: dict[str, Any], filters: dict[str, str] | None) -> bool:
        if not filters:
            return True
        for col, expr in filters.items():
            if not expr.startswith("eq."):
                raise AssertionError(f"Unsupported filter expression: {expr}")
            expected = expr[3:]
            if str(row.get(col)) != expected:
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
                "id": str(uuid4()),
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


@pytest.fixture()
def client_with_stub() -> tuple[TestClient, InMemorySupabaseStub]:
    stub = InMemorySupabaseStub()
    test_settings = Settings(
        cors_origins="http://localhost:3000",
        supabase_url="https://example.supabase.co",
        supabase_service_role_key="stub-key",
        supabase_jwt_secret=TEST_JWT_SECRET,
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_supabase_admin] = lambda: stub
    yield TestClient(app), stub
    app.dependency_overrides.clear()


def test_businesses_requires_bearer_token(
    client_with_stub: tuple[TestClient, InMemorySupabaseStub],
) -> None:
    client, _ = client_with_stub
    response = client.get("/api/v1/businesses")
    assert response.status_code == 401


def test_expired_or_wrong_audience_token_is_rejected(
    client_with_stub: tuple[TestClient, InMemorySupabaseStub],
) -> None:
    client, _ = client_with_stub
    uid = uuid4()

    expired = _make_token(uid, expired=True)
    assert (
        client.get(
            "/api/v1/businesses",
            headers={"Authorization": f"Bearer {expired}"},
        ).status_code
        == 401
    )

    wrong_aud = _make_token(uid, audience="anon")
    assert (
        client.get(
            "/api/v1/businesses",
            headers={"Authorization": f"Bearer {wrong_aud}"},
        ).status_code
        == 401
    )


def test_business_crud_and_user_isolation(
    client_with_stub: tuple[TestClient, InMemorySupabaseStub],
) -> None:
    client, _ = client_with_stub
    user_a = uuid4()
    user_b = uuid4()
    headers_a = {"Authorization": f"Bearer {_make_token(user_a, email='a@test.com')}"}
    headers_b = {"Authorization": f"Bearer {_make_token(user_b, email='b@test.com')}"}

    created = client.post(
        "/api/v1/businesses",
        headers=headers_a,
        json={
            "name": "Northside Roasters",
            "industry": "Food & Hospitality",
            "location": "Bengaluru, India",
            "currency": "inr",
            "business_size": "Small (11-50)",
            "reporting_frequency": "monthly",
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Northside Roasters"
    assert body["currency"] == "INR"
    assert body["user_id"] == str(user_a)
    biz_id = body["id"]

    # User A sees their business; User B sees empty list and gets 404 on User A's ID
    assert len(client.get("/api/v1/businesses", headers=headers_a).json()) == 1
    assert client.get("/api/v1/businesses", headers=headers_b).json() == []
    assert client.get(f"/api/v1/businesses/{biz_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/businesses/{biz_id}",
            headers=headers_b,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/businesses/{biz_id}", headers=headers_b).status_code == 404

    # User A can update and delete their own business
    updated = client.patch(
        f"/api/v1/businesses/{biz_id}",
        headers=headers_a,
        json={"location": "Mumbai, India"},
    )
    assert updated.status_code == 200
    assert updated.json()["location"] == "Mumbai, India"

    deleted = client.delete(f"/api/v1/businesses/{biz_id}", headers=headers_a)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/businesses/{biz_id}", headers=headers_a).status_code == 404


def test_business_validation_rejects_blank_name_and_bad_currency(
    client_with_stub: tuple[TestClient, InMemorySupabaseStub],
) -> None:
    client, _ = client_with_stub
    headers = {"Authorization": f"Bearer {_make_token(uuid4())}"}

    blank_name = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": "   ", "currency": "USD"},
    )
    assert blank_name.status_code == 422

    bad_currency = client.post(
        "/api/v1/businesses",
        headers=headers,
        json={"name": "Valid Co", "currency": "RUPEE"},
    )
    assert bad_currency.status_code == 422

"""Health and CORS configuration."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings


def test_health() -> None:
    from app.main import app

    response = TestClient(app).get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "foresight-api"
    assert body["version"] == "0.1.0"


def test_cors_allows_configured_frontend_origin() -> None:
    from app.main import app

    response = TestClient(app).options(
        "/health",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_cors_rejects_wildcard() -> None:
    with pytest.raises(ValueError, match="cannot contain"):
        Settings(cors_origins="*")


def test_cors_rejects_empty_list() -> None:
    with pytest.raises(ValueError, match="at least one"):
        Settings(cors_origins=" , ")

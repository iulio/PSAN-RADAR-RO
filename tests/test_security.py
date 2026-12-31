"""Authentication, authorization, CORS, and operational endpoint checks."""

from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

import httpx
import jwt
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from main import app


def _token(role: str) -> str:
    return jwt.encode(
        {
            "sub": "test-user",
            "role": role,
            "exp": datetime.now(timezone.utc) + timedelta(minutes=5),
            "iss": "psan-radar",
            "aud": "psan-radar-api",
        },
        "test-secret-for-hs256-with-at-least-32-bytes",
        algorithm="HS256",
    )


async def _post_sync(headers: dict | None = None) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        return await client.post("/api/v1/surveys/sync-batch", json={}, headers=headers)


@pytest.mark.asyncio
async def test_writes_fail_closed_without_jwt_secret(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    response = await _post_sync()
    assert response.status_code == 503
    assert response.json()["title"] == "Service Unavailable"


@pytest.mark.asyncio
async def test_writes_require_valid_token_and_engineer_role(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("JWT_SECRET", "test-secret-for-hs256-with-at-least-32-bytes")
    missing = await _post_sync()
    viewer = await _post_sync({"Authorization": f"Bearer {_token('VIEWER')}"})
    engineer = await _post_sync({"Authorization": f"Bearer {_token('FIELD_ENGINEER')}"})
    assert missing.status_code == 401
    assert viewer.status_code == 403
    # Authentication and authorization pass before Pydantic validates the body.
    assert engineer.status_code == 422


@pytest.mark.asyncio
async def test_observability_and_security_headers(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        live = await client.get("/api/v1/health/live")
        metrics = await client.get("/metrics")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    assert live.headers["X-Content-Type-Options"] == "nosniff"
    assert live.headers["X-Frame-Options"] == "DENY"
    assert "psan_http_requests_total" in metrics.text

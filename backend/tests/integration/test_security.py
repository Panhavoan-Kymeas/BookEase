"""Phase 7 security hardening: response headers, request size, input bounds, production config."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.core.middleware import MAX_BODY_BYTES
from app.main import create_app
from tests.factories import auth_headers


def test_security_headers_on_api_responses(client: TestClient):
    response = client.get("/api/v1/users/me")  # 401, still gets the headers
    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"  # private data must not be stored
    assert "strict-transport-security" not in response.headers  # production only


def test_public_responses_may_be_cached_and_docs_keep_working(client: TestClient):
    public = client.get("/api/v1/public/businesses")
    assert public.status_code == 200 and "cache-control" not in public.headers
    docs = client.get("/docs")
    assert docs.status_code == 200 and "content-security-policy" not in docs.headers


def test_oversized_request_body_is_rejected(client: TestClient):
    response = client.post(
        "/api/v1/auth/login",
        content=b"x" * (MAX_BODY_BYTES + 1),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_input_bounds(client: TestClient, shop: dict):
    biz = shop["business"].id
    headers = auth_headers(shop["admin"])
    search = client.get(
        f"/api/v1/businesses/{biz}/customers", params={"q": "a" * 101}, headers=headers
    )
    assert search.status_code == 422
    services = client.put(
        f"/api/v1/businesses/{biz}/employees/{shop['anna'].id}/services",
        json={"service_ids": [str(uuid.uuid4()) for _ in range(501)]},
        headers=headers,
    )
    assert services.status_code == 422
    timezone = client.patch(
        f"/api/v1/businesses/{biz}", json={"timezone": "A" * 65}, headers=headers
    )
    assert timezone.status_code == 422


def test_production_hides_docs_and_sends_hsts(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 64)
    config.get_settings.cache_clear()
    try:
        with TestClient(create_app()) as prod:
            assert prod.get("/docs").status_code == 404
            assert prod.get("/api/v1/openapi.json").status_code == 404
            response = prod.get("/api/v1/health")
            assert response.headers["strict-transport-security"].startswith("max-age=")
    finally:
        config.get_settings.cache_clear()

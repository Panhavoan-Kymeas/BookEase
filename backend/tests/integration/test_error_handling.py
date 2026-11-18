"""The error envelope, request ids, and the guarantee that internals are never leaked."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.errors import ConflictError, NotFoundError, RateLimitedError
from app.main import create_app


class Payload(BaseModel):
    email: str = Field(min_length=5)
    password: str = Field(min_length=12)


@pytest.fixture
def app_client() -> Iterator[TestClient]:
    """An app instance with extra routes that trigger each error path."""
    app: FastAPI = create_app()

    @app.post("/_test/validate")
    def validate(payload: Payload) -> dict[str, str]:
        return {"email": payload.email}

    @app.get("/_test/not-found")
    def not_found() -> None:
        raise NotFoundError()

    @app.get("/_test/conflict")
    def conflict() -> None:
        raise ConflictError("Slot taken.", code="SLOT_UNAVAILABLE")

    @app.get("/_test/rate-limited")
    def rate_limited() -> None:
        raise RateLimitedError(retry_after_seconds=30)

    @app.get("/_test/crash")
    def crash() -> None:
        raise RuntimeError("database password is hunter2")

    with TestClient(app) as client:
        yield client


def assert_envelope(response, status: int, code: str) -> dict:
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == response.headers["x-request-id"]
    return error


def test_unknown_route_returns_404_envelope(app_client: TestClient):
    assert_envelope(app_client.get("/api/v1/does-not-exist"), 404, "NOT_FOUND")


def test_method_not_allowed_envelope(app_client: TestClient):
    assert_envelope(app_client.delete("/api/v1/health"), 405, "METHOD_NOT_ALLOWED")


def test_validation_error_lists_fields_without_echoing_values(app_client: TestClient):
    response = app_client.post("/_test/validate", json={"email": "a@b", "password": "tooshort-pw"})
    error = assert_envelope(response, 422, "VALIDATION_ERROR")
    assert {d["field"] for d in error["details"]} == {"email", "password"}
    assert "tooshort-pw" not in response.text


def test_app_errors_map_to_status_and_code(app_client: TestClient):
    assert_envelope(app_client.get("/_test/not-found"), 404, "NOT_FOUND")
    error = assert_envelope(app_client.get("/_test/conflict"), 409, "SLOT_UNAVAILABLE")
    assert error["message"] == "Slot taken."


def test_rate_limited_sets_retry_after(app_client: TestClient):
    response = app_client.get("/_test/rate-limited")
    assert_envelope(response, 429, "RATE_LIMITED")
    assert response.headers["retry-after"] == "30"


def test_unhandled_exception_hides_internal_details(app_client: TestClient):
    response = app_client.get("/_test/crash")
    error = assert_envelope(response, 500, "INTERNAL_ERROR")
    assert "hunter2" not in response.text
    assert error["message"] == "An unexpected error occurred."


def test_valid_client_request_id_is_propagated(app_client: TestClient):
    response = app_client.get("/api/v1/health", headers={"X-Request-ID": "client-abc.123"})
    assert response.headers["x-request-id"] == "client-abc.123"


def test_unsafe_client_request_id_is_replaced(app_client: TestClient):
    response = app_client.get("/api/v1/health", headers={"X-Request-ID": "bad id\nInjected: 1"})
    assert response.headers["x-request-id"] != "bad id\nInjected: 1"
    assert len(response.headers["x-request-id"]) == 32

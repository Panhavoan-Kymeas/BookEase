"""Shared booking-test helpers: a Monday in a UTC business, slot grid of 30 minutes."""

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from tests.factories import auth_headers

NOW = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)


def at(h: int, m: int = 0, day: int = 7) -> datetime:  # 2026-12-07 is a Monday; business is UTC
    return datetime(2026, 12, day, h, m, tzinfo=UTC)


def book(client: TestClient, shop: dict, start: datetime, employee=None, user=None, key=None):
    body = {
        "business_id": str(shop["business"].id),
        "service_id": str(shop["service"].id),
        "start_at": start.isoformat(),
    }
    if employee is not None:
        body["employee_id"] = str(employee.id)
    headers = {
        **auth_headers(user or shop["customer"]),
        "Idempotency-Key": key or str(uuid.uuid4()),
    }
    return client.post("/api/v1/appointments", json=body, headers=headers)

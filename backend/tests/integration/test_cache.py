import uuid
from datetime import UTC, datetime, time

import pytest
from fastapi.testclient import TestClient
from redis import RedisError
from sqlalchemy.orm import Session

from app.core import cache, clock
from app.core.config import get_settings
from app.modules.availability import service as availability
from app.modules.schedules.models import EmployeeWorkingHours
from tests.factories import assign, auth_headers, make_business, make_employee, make_service

NOW = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.fixture(autouse=True)
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "cache_enabled", True)
    monkeypatch.setattr(cache, "KEY_PREFIX", f"cachetest:{uuid.uuid4()}")
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def shop(db_session: Session, team: dict):
    business = team["business"]
    service = make_service(db_session, business, duration_minutes=60)
    employee = make_employee(db_session, business, display_name="Anna")
    assign(db_session, employee, service)
    db_session.add(
        EmployeeWorkingHours(
            employee_id=employee.id, weekday=1, start_time=time(9), end_time=time(11)
        )
    )
    db_session.commit()
    return team, business, service, employee


def get(client: TestClient, business, service):
    return client.get(
        f"/api/v1/public/businesses/{business.id}/availability",
        params={"service_id": str(service.id), "date_from": "2026-12-07", "days": 1},
    )


def test_second_read_is_served_from_cache(client: TestClient, shop, count_queries):
    _, business, service, _ = shop
    first = get(client, business, service).json()
    with count_queries() as counter:
        second = get(client, business, service).json()
    assert second == first
    assert counter.count <= 1  # only the public business lookup; no schedule queries


def test_schedule_change_invalidates_after_commit(client: TestClient, shop):
    team, business, service, employee = shop
    assert len(get(client, business, service).json()["slots"]) > 0
    url = f"/api/v1/businesses/{business.id}/employees/{employee.id}/working-hours"
    client.put(url, json={"intervals": []}, headers=auth_headers(team["owner"]))
    assert get(client, business, service).json()["slots"] == []


def test_booking_invalidates(client: TestClient, shop):
    team, business, service, _ = shop
    before = get(client, business, service).json()["slots"]
    response = client.post(
        "/api/v1/appointments",
        headers={**auth_headers(team["outsider"]), "Idempotency-Key": "c1"},
        json={
            "business_id": str(business.id),
            "service_id": str(service.id),
            "start_at": before[0]["start_at"],
        },
    )
    assert response.status_code == 201
    after = get(client, business, service).json()["slots"]
    assert before[0] not in after


def test_rolled_back_change_does_not_bump(db_session: Session):
    business = make_business(db_session)
    version = cache.availability_version(business.id)
    business.name = "Changed"
    db_session.flush()  # a change is in progress, as in real service code
    cache.invalidate_availability(db_session, business.id)
    db_session.rollback()
    db_session.commit()
    assert cache.availability_version(business.id) == version


def test_cache_fails_open(client: TestClient, shop, monkeypatch: pytest.MonkeyPatch):
    _, business, service, _ = shop

    class Broken:
        def __getattr__(self, _name: str):
            def fail(*_a: object, **_k: object):
                raise RedisError("down")

            return fail

    monkeypatch.setattr(cache, "get_redis", lambda: Broken())
    assert get(client, business, service).status_code == 200
    assert availability.CACHE_TTL_SECONDS == 60


def test_public_profile_and_services_cached_and_invalidated(
    client: TestClient, shop, count_queries
):
    team, business, service, _ = shop
    profile_url = f"/api/v1/public/businesses/{business.id}"
    services_url = f"{profile_url}/services"
    assert client.get(profile_url).status_code == 200
    first_services = client.get(services_url).json()
    with count_queries() as counter:
        client.get(profile_url)
    assert counter.count == 0

    owner = auth_headers(team["owner"])
    client.patch(f"/api/v1/businesses/{business.id}", json={"name": "Renamed"}, headers=owner)
    assert client.get(profile_url).json()["name"] == "Renamed"
    client.patch(
        f"/api/v1/businesses/{business.id}/services/{service.id}",
        json={"name": "New name"},
        headers=owner,
    )
    assert client.get(services_url).json()[0]["name"] == "New name" != first_services[0]["name"]

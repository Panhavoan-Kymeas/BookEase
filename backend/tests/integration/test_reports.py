from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.payments.models import Payment
from tests.booking import NOW, at, book
from tests.factories import auth_headers


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


def url(shop: dict, kind: str) -> str:
    return f"/api/v1/businesses/{shop['business'].id}/reports/{kind}"


def test_summary_counts_and_utilization(client: TestClient, db_session: Session, shop: dict):
    customer = auth_headers(shop["customer"])
    book(client, shop, at(10), shop["anna"])
    cancelled = book(client, shop, at(14), shop["anna"]).json()
    client.patch(f"/api/v1/appointments/{cancelled['id']}/cancel", json={}, headers=customer)
    book(client, shop, at(9), shop["ben"])
    report = client.get(
        url(shop, "summary"),
        params={"date_from": "2026-12-07", "date_to": "2026-12-07"},
        headers=auth_headers(shop["admin"]),
    ).json()
    assert report["total"] == 3
    assert report["by_status"]["CONFIRMED"] == 2 and report["by_status"]["CANCELLED"] == 1
    anna = next(e for e in report["by_employee"] if e["name"] == "Anna")
    # Anna works 9-17 minus a 1 h break = 420 min; one active 30-min booking (buffer excluded).
    assert anna["working_minutes"] == 420 and anna["booked_minutes"] == 30
    assert anna["appointments"] == 2 and anna["cancelled"] == 1
    assert anna["utilization"] == round(30 / 420, 4)


def test_reports_require_admin_and_valid_range(client: TestClient, shop: dict):
    params = {"date_from": "2026-12-07", "date_to": "2026-12-07"}
    assert (
        client.get(
            url(shop, "summary"), params=params, headers=auth_headers(shop["staff"])
        ).status_code
        == 403
    )
    bad = client.get(
        url(shop, "summary"),
        params={"date_from": "2026-12-07", "date_to": "2026-12-01"},
        headers=auth_headers(shop["owner"]),
    )
    assert bad.status_code == 422


def test_revenue_gross_refunds_net_in_business_timezone(
    client: TestClient, db_session: Session, shop: dict
):
    shop["business"].timezone = "Asia/Phnom_Penh"  # UTC+7
    db_session.commit()
    customer = auth_headers(shop["customer"])
    first = book(client, shop, at(3), shop["anna"]).json()  # 10:00 local
    second = book(client, shop, at(4), shop["anna"]).json()
    for appointment in (first, second):
        client.post(
            "/api/v1/payments",
            json={"appointment_id": appointment["id"], "card_token": "tok_success"},
            headers=customer,
        )
    # Make the payment times explicit: one on Dec 1 local, one at 23:30 UTC on Dec 1 which is
    # already Dec 2 in Phnom Penh; the second is refunded on Dec 3 local.
    payments = sorted(db_session.query(Payment).all(), key=lambda p: str(p.appointment_id))
    by_appt = {str(p.appointment_id): p for p in payments}
    by_appt[first["id"]].created_at = datetime(2026, 12, 1, 5, 0, tzinfo=UTC)
    by_appt[second["id"]].created_at = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
    db_session.commit()
    client.post(
        f"/api/v1/businesses/{shop['business'].id}/payments/{by_appt[second['id']].id}/refund",
        headers=auth_headers(shop["admin"]),
    )
    by_appt[second["id"]].refunded_at = datetime(2026, 12, 3, 2, 0, tzinfo=UTC)
    db_session.commit()

    report = client.get(
        url(shop, "revenue"),
        params={"date_from": "2026-12-01", "date_to": "2026-12-31", "group_by": "day"},
        headers=auth_headers(shop["owner"]),
    ).json()
    periods = {p["period_start"]: (p["gross"], p["refunds"], p["net"]) for p in report["periods"]}
    assert periods == {
        "2026-12-01": ("20.00", "0.00", "20.00"),
        "2026-12-02": ("20.00", "0.00", "20.00"),  # 23:30 UTC = Dec 2 local
        "2026-12-03": ("0.00", "20.00", "-20.00"),
    }
    assert report["total_net"] == "20.00"
    monthly = client.get(
        url(shop, "revenue"),
        params={"date_from": "2026-12-01", "date_to": "2026-12-31", "group_by": "month"},
        headers=auth_headers(shop["owner"]),
    ).json()
    assert [(p["period_start"], p["net"]) for p in monthly["periods"]] == [("2026-12-01", "20.00")]

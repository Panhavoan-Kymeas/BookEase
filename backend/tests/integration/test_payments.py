import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.modules.payments.models import Payment, PaymentStatus
from tests.booking import NOW, at, book
from tests.factories import auth_headers

PAY = "/api/v1/payments"


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


@pytest.fixture
def appointment(client: TestClient, shop: dict) -> dict:
    return book(client, shop, at(10), shop["anna"]).json()


def pay(client: TestClient, user, appointment_id: str, token: str = "tok_success", key=None):  # noqa: S107
    headers = auth_headers(user)
    if key:
        headers["Idempotency-Key"] = key
    return client.post(
        PAY, json={"appointment_id": appointment_id, "card_token": token}, headers=headers
    )


def events(client: TestClient, user, appointment_id: str) -> list[str]:
    response = client.get(
        f"/api/v1/appointments/{appointment_id}/events", headers=auth_headers(user)
    )
    return [e["event_type"] for e in response.json()]


def test_customer_pays_price_snapshot(client: TestClient, shop: dict, appointment: dict):
    response = pay(client, shop["customer"], appointment["id"])
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "SUCCEEDED" and body["amount"] == "20.00"
    assert body["provider_reference"].startswith("sim_")
    detail = client.get(
        f"/api/v1/appointments/{appointment['id']}", headers=auth_headers(shop["customer"])
    ).json()
    assert detail["paid"] is True
    assert events(client, shop["customer"], appointment["id"])[-1] == "PAYMENT_SUCCEEDED"


def test_decline_is_recorded_and_returns_402(
    client: TestClient, db_session: Session, shop: dict, appointment: dict
):
    declined = pay(client, shop["customer"], appointment["id"], "tok_decline")
    assert declined.status_code == 402
    assert declined.json()["error"]["code"] == "CARD_DECLINED"
    failed = db_session.get(Payment, declined.json()["error"]["details"]["payment_id"])
    assert failed.status is PaymentStatus.FAILED and failed.failure_reason == "card_declined"
    assert pay(client, shop["customer"], appointment["id"]).status_code == 201  # retry works


def test_cannot_pay_twice(client: TestClient, shop: dict, appointment: dict):
    assert pay(client, shop["customer"], appointment["id"]).status_code == 201
    again = pay(client, shop["staff"], appointment["id"])
    assert again.status_code == 409 and again.json()["error"]["code"] == "ALREADY_PAID"


def test_database_rejects_second_successful_payment(
    db_session: Session, shop: dict, client: TestClient, appointment: dict
):
    pay(client, shop["customer"], appointment["id"])
    duplicate = Payment(
        business_id=shop["business"].id,
        appointment_id=appointment["id"],
        amount=20,
        currency="USD",
        status=PaymentStatus.SUCCEEDED,
        provider_reference="sim_x",
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(duplicate)


def test_payment_permissions_and_validation(client: TestClient, shop: dict, appointment: dict):
    assert pay(client, shop["outsider"], appointment["id"]).status_code == 404
    bad = pay(client, shop["customer"], appointment["id"], "4242424242424242")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "INVALID_CARD_TOKEN"
    client.patch(
        f"/api/v1/appointments/{appointment['id']}/cancel",
        json={},
        headers=auth_headers(shop["customer"]),
    )
    cancelled = pay(client, shop["customer"], appointment["id"])
    assert cancelled.status_code == 409 and cancelled.json()["error"]["code"] == "NOT_PAYABLE"


def test_cancelling_a_paid_appointment_refunds_it(
    client: TestClient, db_session: Session, shop: dict, appointment: dict
):
    payment = pay(client, shop["customer"], appointment["id"]).json()
    client.patch(
        f"/api/v1/appointments/{appointment['id']}/cancel",
        json={},
        headers=auth_headers(shop["customer"]),
    )
    refunded = db_session.get(Payment, payment["id"])
    db_session.refresh(refunded)
    assert refunded.status is PaymentStatus.REFUNDED and refunded.refunded_at == NOW
    assert events(client, shop["customer"], appointment["id"])[-2:] == ["CANCELLED", "REFUNDED"]


def test_admin_refund_and_rules(client: TestClient, shop: dict, appointment: dict):
    payment = pay(client, shop["customer"], appointment["id"]).json()
    url = f"/api/v1/businesses/{shop['business'].id}/payments/{payment['id']}/refund"
    assert client.post(url, headers=auth_headers(shop["staff"])).status_code == 403
    refunded = client.post(url, headers=auth_headers(shop["admin"]))
    assert refunded.status_code == 200 and refunded.json()["status"] == "REFUNDED"
    again = client.post(url, headers=auth_headers(shop["admin"]))
    assert again.status_code == 409 and again.json()["error"]["code"] == "NOT_REFUNDABLE"
    # After a refund the appointment can be paid again.
    assert pay(client, shop["customer"], appointment["id"]).status_code == 201


def test_payment_idempotency(
    client: TestClient, db_session: Session, shop: dict, appointment: dict
):
    first = pay(client, shop["customer"], appointment["id"], key="pay-1")
    replay = pay(client, shop["customer"], appointment["id"], key="pay-1")
    assert replay.status_code == 201 and replay.headers["Idempotent-Replayed"] == "true"
    assert replay.json()["id"] == first.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(Payment)) == 1


def test_declined_payment_does_not_consume_idempotency_key(
    client: TestClient, shop: dict, appointment: dict
):
    assert (
        pay(client, shop["customer"], appointment["id"], "tok_decline", key="k").status_code == 402
    )
    # Same key, same body -> processed again (declined again), not replayed as success.
    assert (
        pay(client, shop["customer"], appointment["id"], "tok_decline", key="k").status_code == 402
    )


def test_payment_history(client: TestClient, shop: dict, appointment: dict):
    pay(client, shop["customer"], appointment["id"], "tok_decline")
    pay(client, shop["customer"], appointment["id"])
    mine = client.get(PAY, headers=auth_headers(shop["customer"])).json()
    assert mine["total"] == 2
    url = f"/api/v1/businesses/{shop['business'].id}/payments"
    succeeded = client.get(
        url, params={"status": "SUCCEEDED"}, headers=auth_headers(shop["owner"])
    ).json()
    assert succeeded["total"] == 1
    assert client.get(url, headers=auth_headers(shop["staff"])).status_code == 403

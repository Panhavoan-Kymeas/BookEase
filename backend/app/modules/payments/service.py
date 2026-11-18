"""Simulated payments — docs/BUSINESS_LOGIC.md §11. No real money moves: a test card token decides
the outcome. Correctness mechanisms are real: row locks, a partial unique index against double
charging, idempotency keys, audit events, refund-on-cancel in the same transaction."""

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    NotFoundError,
    PaymentRequiredError,
)
from app.core.pagination import PageParams, paginate
from app.modules.appointments.models import (
    Appointment,
    AppointmentEvent,
    AppointmentStatus,
    EventType,
)
from app.modules.customers.models import Customer
from app.modules.idempotency import service as idempotency
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.schemas import PaymentCreate, PaymentRead
from app.modules.users.models import User

log = logging.getLogger(__name__)

PAYABLE = {AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED, AppointmentStatus.COMPLETED}
SCOPE = "payments.create"


@dataclass(frozen=True)
class GatewayResult:
    succeeded: bool
    reference: str
    failure_reason: str | None = None


def simulated_gateway(card_token: str) -> GatewayResult:
    reference = "sim_" + secrets.token_hex(12)
    if card_token == "tok_success":  # noqa: S105 - public test token, not a secret
        return GatewayResult(True, reference)
    if card_token == "tok_decline":  # noqa: S105 - public test token, not a secret
        return GatewayResult(False, reference, "card_declined")
    raise BusinessRuleError(
        "Unknown test card token. Use tok_success or tok_decline.", code="INVALID_CARD_TOKEN"
    )


def _event(
    db: Session, appointment: Appointment, event_type: EventType, actor: User | None, data: dict
) -> None:  # type: ignore[type-arg]
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=event_type,
            from_status=appointment.status.value,
            to_status=appointment.status.value,
            actor_user_id=actor.id if actor else None,
            data=data,
        )
    )


def already_paid() -> ConflictError:
    return ConflictError("This appointment has already been paid.", code="ALREADY_PAID")


def pay(
    db: Session, user: User, data: PaymentCreate, idempotency_key: str | None = None
) -> PaymentRead | idempotency.Replay:
    from app.modules.appointments.service import get_access  # avoid an import cycle

    record = None
    if idempotency_key is not None:
        claimed = idempotency.claim(
            db, user.id, SCOPE, idempotency_key, idempotency.request_hash(data.model_dump_json())
        )
        if isinstance(claimed, idempotency.Replay):
            db.rollback()
            return claimed
        record = claimed

    # Owning customer or any business member may pay; the row lock serializes payment attempts
    # for this appointment (and against cancellation, which takes the same lock).
    appointment = get_access(db, user, data.appointment_id, for_update=True).appointment
    if appointment.status not in PAYABLE:
        raise ConflictError(
            f"A {appointment.status} appointment cannot be paid.", code="NOT_PAYABLE"
        )
    if db.scalar(
        select(Payment.id).where(
            Payment.appointment_id == appointment.id, Payment.status == PaymentStatus.SUCCEEDED
        )
    ):
        raise already_paid()

    result = simulated_gateway(data.card_token)
    payment = Payment(
        business_id=appointment.business_id,
        appointment_id=appointment.id,
        amount=appointment.price,
        currency=appointment.currency,
        status=PaymentStatus.SUCCEEDED if result.succeeded else PaymentStatus.FAILED,
        failure_reason=result.failure_reason,
        provider_reference=result.reference,
        created_by_user_id=user.id,
    )
    try:
        with db.begin_nested():
            db.add(payment)
    except IntegrityError:  # partial unique index: a concurrent payment succeeded first
        db.rollback()
        raise already_paid() from None

    _event(
        db,
        appointment,
        EventType.PAYMENT_SUCCEEDED if result.succeeded else EventType.PAYMENT_FAILED,
        user,
        {"payment_id": str(payment.id), "amount": f"{payment.amount:.2f}"},
    )
    if not result.succeeded:
        # The failed attempt is kept as history; the key is not consumed so a retry is processed.
        if record is not None:
            db.delete(record)
        db.commit()
        log.info("payment.failed", extra={"payment_id": str(payment.id)})
        raise PaymentRequiredError(
            "The card was declined.", code="CARD_DECLINED", details={"payment_id": str(payment.id)}
        )
    read = PaymentRead.model_validate(payment)
    if record is not None:
        idempotency.complete(record, 201, read.model_dump(mode="json"), payment.id)
    db.commit()
    log.info("payment.succeeded", extra={"payment_id": str(payment.id)})
    return read


def _refund(
    db: Session, payment: Payment, appointment: Appointment, actor: User | None, reason: str
) -> None:
    payment.status = PaymentStatus.REFUNDED
    payment.refunded_at = clock.now()
    _event(
        db,
        appointment,
        EventType.REFUNDED,
        actor,
        {"payment_id": str(payment.id), "amount": f"{payment.amount:.2f}", "reason": reason},
    )


def refund(db: Session, business_id: uuid.UUID, payment_id: uuid.UUID, actor: User) -> PaymentRead:
    """ADMIN+ (checked by the router). Only a SUCCEEDED payment can be refunded."""
    payment = db.scalar(
        select(Payment)
        .where(Payment.id == payment_id, Payment.business_id == business_id)
        .with_for_update()
    )
    if payment is None:
        raise NotFoundError("Payment not found.")
    if payment.status is not PaymentStatus.SUCCEEDED:
        raise ConflictError(
            f"A {payment.status} payment cannot be refunded.", code="NOT_REFUNDABLE"
        )
    appointment = db.get_one(Appointment, payment.appointment_id)
    _refund(db, payment, appointment, actor, "manual")
    db.commit()
    log.info("payment.refunded", extra={"payment_id": str(payment.id)})
    return PaymentRead.model_validate(payment)


def refund_on_cancel(db: Session, appointment: Appointment, actor: User | None) -> bool:
    """Called inside the cancellation transaction (appointment row already locked)."""
    payment = db.scalar(
        select(Payment)
        .where(Payment.appointment_id == appointment.id, Payment.status == PaymentStatus.SUCCEEDED)
        .with_for_update()
    )
    if payment is None:
        return False
    _refund(db, payment, appointment, actor, "appointment_cancelled")
    return True


def paid_appointment_ids(db: Session, appointment_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    if not appointment_ids:
        return set()
    return set(
        db.scalars(
            select(Payment.appointment_id).where(
                Payment.appointment_id.in_(appointment_ids),
                Payment.status == PaymentStatus.SUCCEEDED,
            )
        )
    )


def list_my_payments(db: Session, user: User, params: PageParams) -> tuple[list[Payment], int]:
    stmt = (
        select(Payment)
        .join(Appointment, Appointment.id == Payment.appointment_id)
        .join(Customer, Customer.id == Appointment.customer_id)
        .where(Customer.user_id == user.id)
        .order_by(Payment.created_at.desc(), Payment.id)
    )
    return paginate(db, stmt, params)


def list_business_payments(
    db: Session,
    business_id: uuid.UUID,
    date_from: datetime | None,
    date_to: datetime | None,
    status: PaymentStatus | None,
    params: PageParams,
) -> tuple[list[Payment], int]:
    stmt: Select = select(Payment).where(Payment.business_id == business_id)  # type: ignore[type-arg]
    if date_from is not None:
        stmt = stmt.where(Payment.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Payment.created_at < date_to)
    if status is not None:
        stmt = stmt.where(Payment.status == status)
    return paginate(db, stmt.order_by(Payment.created_at.desc(), Payment.id), params)

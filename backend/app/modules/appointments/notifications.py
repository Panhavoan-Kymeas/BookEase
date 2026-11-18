"""Builds appointment notifications. Values are rendered to strings at creation time (times in
the business timezone) so delivery needs no further queries."""

import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.modules.appointments.models import Appointment, AppointmentStatus
from app.modules.notifications import service as notifications
from app.modules.notifications.models import NotificationType


def format_when(appointment: Appointment) -> str:
    tz = appointment.business.timezone
    local = appointment.start_at.astimezone(ZoneInfo(tz))
    return f"{local:%a %d %b %Y, %H:%M} ({tz})"


def payload_for(appointment: Appointment, reason: str | None = None) -> dict[str, str]:
    confirmed = appointment.status is AppointmentStatus.CONFIRMED
    return {
        "customer": appointment.customer.full_name,
        "business": appointment.business.name,
        "service": appointment.service.name,
        "employee": appointment.employee.display_name,
        "when": format_when(appointment),
        "status_word": "Confirmed" if confirmed else "Booking received",
        "status_lower": "confirmed" if confirmed else "awaiting confirmation by the business",
        "reason_line": f"\nReason: {reason}" if reason else "",
        "url": f"{get_settings().frontend_url}/appointments",
    }


def load_with_refs(db: Session, appointment_id: uuid.UUID) -> Appointment:
    return db.scalars(
        select(Appointment)
        .options(
            joinedload(Appointment.business),
            joinedload(Appointment.service),
            joinedload(Appointment.employee),
            joinedload(Appointment.customer),
        )
        .where(Appointment.id == appointment_id)
    ).one()


def notify(
    db: Session,
    appointment: Appointment,
    type_: NotificationType,
    dedupe_key: str,
    reason: str | None = None,
) -> uuid.UUID | None:
    """Queue an email to the customer (walk-in customers without an email are skipped).

    `appointment` must have business/service/employee/customer loaded (see `load_with_refs`).
    """
    if not appointment.customer.email:
        return None
    return notifications.queue(
        db,
        business_id=appointment.business_id,
        appointment_id=appointment.id,
        type_=type_,
        recipient=appointment.customer.email,
        payload=payload_for(appointment, reason),
        dedupe_key=dedupe_key,
    )

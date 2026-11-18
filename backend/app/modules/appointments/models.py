import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    column,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin, str_enum

if TYPE_CHECKING:
    from app.modules.businesses.models import Business
    from app.modules.customers.models import Customer
    from app.modules.employees.models import Employee
    from app.modules.service_catalog.models import Service


class AppointmentStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    NO_SHOW = "NO_SHOW"


ACTIVE_STATUSES = (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED)
ACTIVE_PREDICATE = "status IN ('PENDING', 'CONFIRMED')"


class CancelledBy(StrEnum):
    CUSTOMER = "CUSTOMER"
    BUSINESS = "BUSINESS"
    SYSTEM = "SYSTEM"


class Appointment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "appointments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["employee_id", "business_id"],
            ["employees.id", "employees.business_id"],
            ondelete="RESTRICT",
            name="fk_appointments_employee_business",
        ),
        ForeignKeyConstraint(
            ["service_id", "business_id"],
            ["services.id", "services.business_id"],
            ondelete="RESTRICT",
            name="fk_appointments_service_business",
        ),
        ForeignKeyConstraint(
            ["customer_id", "business_id"],
            ["customers.id", "customers.business_id"],
            ondelete="RESTRICT",
            name="fk_appointments_customer_business",
        ),
        UniqueConstraint("id", "business_id"),  # target of payments' tenant-safe composite FK
        CheckConstraint("end_at > start_at", name="end_after_start"),
        CheckConstraint("blocked_until >= end_at", name="blocked_until_after_end"),
        CheckConstraint("price >= 0", name="price_non_negative"),
        # The core integrity guarantee: no overlapping active appointments per employee,
        # enforced by PostgreSQL even under concurrent transactions (docs/DATABASE.md).
        ExcludeConstraint(
            (column("employee_id"), "="),
            (func.tstzrange(column("start_at"), column("blocked_until"), text("'[)'")), "&&"),
            name="appointments_no_overlap",
            using="gist",
            where=text(ACTIVE_PREDICATE),
        ),
        Index("ix_appointments_business_id_start_at", "business_id", "start_at"),
        Index("ix_appointments_customer_id_start_at", "customer_id", "start_at"),
        Index("ix_appointments_employee_id_start_at", "employee_id", "start_at"),
        Index(
            "ix_appointments_active_start_at", "start_at", postgresql_where=text(ACTIVE_PREDICATE)
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="RESTRICT"))
    employee_id: Mapped[uuid.UUID]
    service_id: Mapped[uuid.UUID]
    customer_id: Mapped[uuid.UUID]
    booked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    start_at: Mapped[datetime]
    end_at: Mapped[datetime]
    blocked_until: Mapped[datetime]
    status: Mapped[AppointmentStatus] = mapped_column(
        str_enum(AppointmentStatus, "appointment_status")
    )
    price: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(String(3))
    customer_note: Mapped[str | None] = mapped_column(Text)
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))
    cancelled_by: Mapped[CancelledBy | None] = mapped_column(str_enum(CancelledBy, "cancelled_by"))
    cancelled_at: Mapped[datetime | None]

    # Read-only navigation for responses. Always eager-loaded explicitly: lazy loading raises, so
    # an accidental N+1 fails loudly. Joins use only the id column because `business_id` is shared
    # by several composite foreign keys.
    business: Mapped["Business"] = relationship(
        primaryjoin="Appointment.business_id == Business.id", viewonly=True, lazy="raise"
    )
    service: Mapped["Service"] = relationship(
        primaryjoin="foreign(Appointment.service_id) == Service.id", viewonly=True, lazy="raise"
    )
    employee: Mapped["Employee"] = relationship(
        primaryjoin="foreign(Appointment.employee_id) == Employee.id", viewonly=True, lazy="raise"
    )
    customer: Mapped["Customer"] = relationship(
        primaryjoin="foreign(Appointment.customer_id) == Customer.id", viewonly=True, lazy="raise"
    )


class EventType(StrEnum):
    CREATED = "CREATED"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"
    RESCHEDULED = "RESCHEDULED"
    COMPLETED = "COMPLETED"
    NO_SHOW = "NO_SHOW"
    PAYMENT_SUCCEEDED = "PAYMENT_SUCCEEDED"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    REFUNDED = "REFUNDED"


class AppointmentEvent(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Append-only audit trail."""

    __tablename__ = "appointment_events"
    __table_args__ = (
        Index("ix_appointment_events_appointment_id_created_at", "appointment_id", "created_at"),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE")
    )
    event_type: Mapped[EventType] = mapped_column(str_enum(EventType, "appointment_event_type"))
    from_status: Mapped[str | None] = mapped_column(String(16))
    to_status: Mapped[str | None] = mapped_column(String(16))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # clock_timestamp() (not now()): several events written in one transaction stay ordered.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())

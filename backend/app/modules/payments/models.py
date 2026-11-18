import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum


class PaymentStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A *simulated* card payment (no real money moves; see docs/BUSINESS_LOGIC.md §11)."""

    __tablename__ = "payments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["appointment_id", "business_id"],
            ["appointments.id", "appointments.business_id"],
            ondelete="RESTRICT",
            name="fk_payments_appointment_business",
        ),
        CheckConstraint("amount > 0", name="amount_positive"),
        # The hard guarantee against double charging, even under concurrent requests.
        Index(
            "uq_payments_appointment_id_succeeded",
            "appointment_id",
            unique=True,
            postgresql_where=text("status = 'SUCCEEDED'"),
        ),
        Index("ix_payments_appointment_id", "appointment_id"),
        Index("ix_payments_business_id_created_at", "business_id", "created_at"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="RESTRICT"))
    appointment_id: Mapped[uuid.UUID]
    amount: Mapped[Decimal]
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[PaymentStatus] = mapped_column(str_enum(PaymentStatus, "payment_status"))
    method: Mapped[str] = mapped_column(
        String(32), default="SIMULATED_CARD", server_default="SIMULATED_CARD"
    )
    failure_reason: Mapped[str | None] = mapped_column(String(100))
    provider_reference: Mapped[str] = mapped_column(String(64))
    refunded_at: Mapped[datetime | None]
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

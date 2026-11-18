import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, str_enum


class NotificationType(StrEnum):
    BOOKING_CONFIRMATION = "BOOKING_CONFIRMATION"
    CANCELLATION = "CANCELLATION"
    RESCHEDULE = "RESCHEDULE"
    REMINDER = "REMINDER"
    INVITATION = "INVITATION"


class NotificationStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Transactional outbox: written in the same transaction as the change, delivered by Celery."""

    __tablename__ = "notifications"
    __table_args__ = (
        Index(
            "ix_notifications_pending_scheduled_for",
            "scheduled_for",
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("appointments.id", ondelete="CASCADE")
    )
    type: Mapped[NotificationType] = mapped_column(str_enum(NotificationType, "notification_type"))
    channel: Mapped[str] = mapped_column(String(16), default="EMAIL", server_default="EMAIL")
    recipient: Mapped[str] = mapped_column(String(320))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    status: Mapped[NotificationStatus] = mapped_column(
        str_enum(NotificationStatus, "notification_status"),
        default=NotificationStatus.PENDING,
        server_default=NotificationStatus.PENDING.value,
    )
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500))
    scheduled_for: Mapped[datetime]
    sent_at: Mapped[datetime | None]

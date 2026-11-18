import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import (
    Base,
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    str_enum,
)
from app.modules.users.models import User


class BusinessStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class MemberRole(StrEnum):
    OWNER = "OWNER"
    ADMIN = "ADMIN"
    STAFF = "STAFF"

    @property
    def rank(self) -> int:
        return {"STAFF": 1, "ADMIN": 2, "OWNER": 3}[self.value]

    def at_least(self, other: "MemberRole") -> bool:
        return self.rank >= other.rank


SLOT_INTERVALS = (5, 10, 15, 20, 30, 60)


class Business(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "businesses"
    __table_args__ = (
        CheckConstraint("booking_min_notice_minutes >= 0", name="min_notice_non_negative"),
        CheckConstraint("booking_max_advance_days BETWEEN 1 AND 365", name="max_advance_range"),
        CheckConstraint(f"slot_interval_minutes IN {SLOT_INTERVALS}", name="slot_interval_allowed"),
        CheckConstraint("cancellation_notice_minutes >= 0", name="cancel_notice_non_negative"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency_iso"),
    )

    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)

    address_line1: Mapped[str | None] = mapped_column(String(200))
    address_line2: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(100))
    region: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    country: Mapped[str | None] = mapped_column(String(2))

    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(320))
    website: Mapped[str | None] = mapped_column(String(300))

    timezone: Mapped[str] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(3), default="USD", server_default="USD")
    status: Mapped[BusinessStatus] = mapped_column(
        str_enum(BusinessStatus, "business_status"),
        default=BusinessStatus.ACTIVE,
        server_default=BusinessStatus.ACTIVE.value,
    )

    booking_min_notice_minutes: Mapped[int] = mapped_column(default=60, server_default="60")
    booking_max_advance_days: Mapped[int] = mapped_column(default=60, server_default="60")
    slot_interval_minutes: Mapped[int] = mapped_column(default=15, server_default="15")
    cancellation_notice_minutes: Mapped[int] = mapped_column(default=120, server_default="120")
    auto_confirm_bookings: Mapped[bool] = mapped_column(default=True, server_default=true())


class BusinessMember(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "business_members"
    __table_args__ = (
        # One role per user per business; also the index behind every authorization check.
        UniqueConstraint("business_id", "user_id"),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    # Indexed for "businesses I belong to".
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MemberRole] = mapped_column(str_enum(MemberRole, "member_role"))

    business: Mapped[Business] = relationship(lazy="raise")
    user: Mapped[User] = relationship(lazy="raise")


class BusinessInvitation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Invitation to join a business. The token is stored hashed; status is derived."""

    __tablename__ = "business_invitations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["employee_id", "business_id"],
            ["employees.id", "employees.business_id"],
            ondelete="CASCADE",
            name="fk_business_invitations_employee_business",
        ),
        CheckConstraint("role IN ('ADMIN', 'STAFF')", name="invitable_role"),
        # At most one open invitation per email per business.
        Index(
            "uq_business_invitations_open_email",
            "business_id",
            "email",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[MemberRole] = mapped_column(str_enum(MemberRole, "invitation_role"))
    employee_id: Mapped[uuid.UUID | None]
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]

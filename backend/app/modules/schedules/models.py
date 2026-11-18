import uuid
from datetime import date, time
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAtMixin, UUIDPrimaryKeyMixin, str_enum


class _WeeklyInterval(UUIDPrimaryKeyMixin):
    """Recurring business-local wall-clock interval on an ISO weekday (1 = Monday)."""

    employee_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    weekday: Mapped[int] = mapped_column(SmallInteger)
    start_time: Mapped[time]
    end_time: Mapped[time]


class EmployeeWorkingHours(_WeeklyInterval, Base):
    __tablename__ = "employee_working_hours"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 1 AND 7", name="weekday_iso"),
        CheckConstraint("start_time < end_time", name="start_before_end"),
        Index("ix_employee_working_hours_employee_id_weekday", "employee_id", "weekday"),
    )


class EmployeeBreak(_WeeklyInterval, Base):
    __tablename__ = "employee_breaks"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 1 AND 7", name="weekday_iso"),
        CheckConstraint("start_time < end_time", name="start_before_end"),
        Index("ix_employee_breaks_employee_id_weekday", "employee_id", "weekday"),
    )


class ExceptionKind(StrEnum):
    UNAVAILABLE = "UNAVAILABLE"  # day off, holiday, vacation, or a blocked time window
    CUSTOM_HOURS = "CUSTOM_HOURS"  # replaces the weekly hours on those dates


class AvailabilityException(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    __tablename__ = "availability_exceptions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["employee_id", "business_id"],
            ["employees.id", "employees.business_id"],
            ondelete="CASCADE",
            name="fk_availability_exceptions_employee_business",
        ),
        CheckConstraint("start_date <= end_date", name="date_order"),
        CheckConstraint("(start_time IS NULL) = (end_time IS NULL)", name="times_both_or_neither"),
        CheckConstraint("start_time IS NULL OR start_time < end_time", name="time_order"),
        CheckConstraint(
            "kind <> 'CUSTOM_HOURS' OR (start_time IS NOT NULL AND employee_id IS NOT NULL)",
            name="custom_hours_requires_times_and_employee",
        ),
        Index(
            "ix_availability_exceptions_business_id_dates", "business_id", "start_date", "end_date"
        ),
    )

    business_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("businesses.id", ondelete="CASCADE"))
    employee_id: Mapped[uuid.UUID | None]  # NULL = whole business (holiday / closure)
    kind: Mapped[ExceptionKind] = mapped_column(str_enum(ExceptionKind, "exception_kind"))
    start_date: Mapped[date]
    end_date: Mapped[date]
    start_time: Mapped[time | None]
    end_time: Mapped[time | None]
    reason: Mapped[str | None] = mapped_column(String(200))

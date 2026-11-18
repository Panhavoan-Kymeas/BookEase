"""Loads schedule data in a fixed number of queries and runs the pure engine."""

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.core import cache, clock
from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.availability.engine import (
    ExceptionRule,
    Interval,
    ScheduleData,
    Slot,
    WeeklyRule,
    compute_slots,
    subtract,
    to_utc,
    working_intervals,
)
from app.modules.availability.schemas import (
    AvailabilityRead,
    IntervalRead,
    ScheduleDay,
    SlotRead,
)
from app.modules.businesses.models import Business
from app.modules.businesses.service import get_public_business
from app.modules.employees.models import Employee, EmployeeService
from app.modules.schedules.models import AvailabilityException, EmployeeBreak, EmployeeWorkingHours
from app.modules.service_catalog.models import Service

MAX_DAYS = 31


def eligible_employee_ids(
    db: Session, business_id: uuid.UUID, service_id: uuid.UUID
) -> list[uuid.UUID]:
    stmt = (
        select(Employee.id)
        .join(EmployeeService, EmployeeService.employee_id == Employee.id)
        .where(
            Employee.business_id == business_id,
            Employee.is_active.is_(True),
            EmployeeService.service_id == service_id,
        )
        .order_by(Employee.display_name, Employee.id)
    )
    return list(db.scalars(stmt))


def busy_intervals_stmt(employee_ids: list[uuid.UUID], start: datetime, end: datetime):  # type: ignore[no-untyped-def]
    """Active appointments overlapping [start, end).

    Written with the same expression as the `appointments_no_overlap` exclusion constraint
    (`tstzrange(start_at, blocked_until, '[)') && ...`) so its GiST index serves both the employee
    and the time range (EXPLAIN on 584k rows: 11.5 ms -> 0.4 ms; see docs/DATABASE.md).
    The '[)' bound must be a SQL literal, not a bind parameter, or the expression no longer
    matches the index.
    """
    from app.modules.appointments.models import ACTIVE_STATUSES, Appointment

    bounds = literal_column("'[)'")
    return select(Appointment.employee_id, Appointment.start_at, Appointment.blocked_until).where(
        Appointment.employee_id.in_(employee_ids),
        Appointment.status.in_(ACTIVE_STATUSES),
        func.tstzrange(Appointment.start_at, Appointment.blocked_until, bounds).op("&&")(
            func.tstzrange(start, end, bounds)
        ),
    )


def load_busy(
    db: Session, employee_ids: list[uuid.UUID], start: datetime, end: datetime
) -> dict[uuid.UUID, list[Interval]]:
    """[start_at, blocked_until) of active appointments overlapping the window — one query."""
    busy: dict[uuid.UUID, list[Interval]] = {}
    for employee_id, start_at, blocked_until in db.execute(
        busy_intervals_stmt(employee_ids, start, end)
    ):
        busy.setdefault(employee_id, []).append((start_at, blocked_until))
    return busy


def load_schedule_data(
    db: Session,
    business: Business,
    employee_ids: list[uuid.UUID],
    first_day: date,
    last_day: date,
) -> ScheduleData:
    data = ScheduleData(timezone=ZoneInfo(business.timezone))
    if not employee_ids:
        return data
    for model, target in ((EmployeeWorkingHours, data.hours), (EmployeeBreak, data.breaks)):
        for row in db.scalars(select(model).where(model.employee_id.in_(employee_ids))):
            target[row.employee_id].append(WeeklyRule(row.weekday, row.start_time, row.end_time))
    exceptions = db.scalars(
        select(AvailabilityException).where(
            AvailabilityException.business_id == business.id,
            or_(
                AvailabilityException.employee_id.is_(None),
                AvailabilityException.employee_id.in_(employee_ids),
            ),
            AvailabilityException.start_date <= last_day,
            AvailabilityException.end_date >= first_day,
        )
    )
    data.exceptions = [
        ExceptionRule(e.employee_id, e.kind, e.start_date, e.end_date, e.start_time, e.end_time)
        for e in exceptions
    ]
    # One day of margin on both sides covers any timezone offset.
    window_start = datetime.combine(first_day - timedelta(days=1), datetime.min.time(), UTC)
    window_end = datetime.combine(last_day + timedelta(days=2), datetime.min.time(), UTC)
    data.busy.update(load_busy(db, employee_ids, window_start, window_end))
    return data


def booking_window(business: Business) -> tuple[datetime, datetime]:
    now = clock.now()
    return (
        now + timedelta(minutes=business.booking_min_notice_minutes),
        now + timedelta(days=business.booking_max_advance_days),
    )


def get_bookable_service(db: Session, business_id: uuid.UUID, service_id: uuid.UUID) -> Service:
    service = db.scalar(
        select(Service).where(
            Service.id == service_id, Service.business_id == business_id, Service.is_active
        )
    )
    if service is None:
        raise NotFoundError("Service not found.")
    return service


def get_availability(
    db: Session,
    business_id: uuid.UUID,
    service_id: uuid.UUID,
    employee_id: uuid.UUID | None,
    date_from: date | None,
    days: int,
) -> tuple[Business, list[Slot], date]:
    business = get_public_business(db, business_id)  # 404 unless ACTIVE
    slots, first_day = compute_availability(db, business, service_id, employee_id, date_from, days)
    return business, slots, first_day


def compute_availability(
    db: Session,
    business: Business,
    service_id: uuid.UUID,
    employee_id: uuid.UUID | None,
    date_from: date | None,
    days: int,
    min_notice: bool = True,
) -> tuple[list[Slot], date]:
    """Free slots. min_notice=False is the staff view: any future slot, like staff booking."""
    business_id = business.id
    service = get_bookable_service(db, business_id, service_id)
    if not 1 <= days <= MAX_DAYS:
        raise BusinessRuleError(f"days must be between 1 and {MAX_DAYS}.", code="INVALID_RANGE")
    tz = ZoneInfo(business.timezone)
    first_day = date_from or clock.now().astimezone(tz).date()

    employees = eligible_employee_ids(db, business_id, service_id)
    if employee_id is not None:
        if employee_id not in employees:
            raise BusinessRuleError(
                "This employee does not offer the selected service.", code="EMPLOYEE_NOT_ELIGIBLE"
            )
        employees = [employee_id]

    last_day = first_day + timedelta(days=days - 1)
    data = load_schedule_data(db, business, employees, first_day, last_day)
    earliest, latest = booking_window(business)
    if not min_notice:
        earliest = clock.now()
    slots = compute_slots(
        data,
        employees,
        first_day,
        days,
        timedelta(minutes=service.duration_minutes),
        timedelta(minutes=service.buffer_minutes),
        business.slot_interval_minutes,
        earliest,
        latest,
    )
    return slots, first_day


def staff_availability(
    db: Session,
    business: Business,
    service_id: uuid.UUID,
    employee_id: uuid.UUID | None,
    date_from: date | None,
    days: int,
) -> AvailabilityRead:
    """For business members booking on behalf of a customer: no minimum notice, not cached."""
    slots, first_day = compute_availability(
        db, business, service_id, employee_id, date_from, days, min_notice=False
    )
    return _read(business, service_id, first_day, days, slots)


def _read(
    business: Business, service_id: uuid.UUID, first_day: date, days: int, slots: list[Slot]
) -> AvailabilityRead:
    return AvailabilityRead(
        service_id=service_id,
        timezone=business.timezone,
        date_from=first_day,
        days=days,
        slots=[
            SlotRead(start_at=s.start_at, end_at=s.end_at, employee_ids=list(s.employee_ids))
            for s in slots
        ],
    )


CACHE_TTL_SECONDS = 60


def get_availability_cached(
    db: Session,
    business_id: uuid.UUID,
    service_id: uuid.UUID,
    employee_id: uuid.UUID | None,
    date_from: date | None,
    days: int,
) -> AvailabilityRead:
    """Cache-aside around `get_availability`. Display only: booking always re-validates."""
    business = get_public_business(db, business_id)
    first_day = date_from or clock.now().astimezone(ZoneInfo(business.timezone)).date()
    version = cache.availability_version(business_id)
    key = f"avail:{business_id}:v{version}:{service_id}:{employee_id or 'any'}:{first_day}:{days}"
    cached = cache.get_json(key)
    if cached is not None:
        return AvailabilityRead.model_validate(cached)
    _, slots, first_day = get_availability(
        db, business_id, service_id, employee_id, first_day, days
    )
    result = _read(business, service_id, first_day, days, slots)
    cache.set_json(key, result.model_dump(mode="json"), CACHE_TTL_SECONDS)
    return result


def effective_schedule(
    db: Session, business: Business, employee_id: uuid.UUID, date_from: date, date_to: date
) -> list[ScheduleDay]:
    """Per local day: computed working, busy and free time (same engine as availability)."""
    if date_to < date_from or (date_to - date_from).days >= MAX_DAYS:
        raise BusinessRuleError(
            f"date_to must be on or after date_from, at most {MAX_DAYS} days.", code="INVALID_RANGE"
        )
    data = load_schedule_data(db, business, [employee_id], date_from, date_to)
    busy_all = data.busy.get(employee_id, [])
    days = []
    for offset in range((date_to - date_from).days + 1):
        day = date_from + timedelta(days=offset)
        working = working_intervals(data, employee_id, day)
        start = to_utc(day, datetime.min.time(), data.timezone)
        end = to_utc(day + timedelta(days=1), datetime.min.time(), data.timezone)
        busy = [(max(s, start), min(e, end)) for s, e in busy_all if s < end and e > start]
        days.append(
            ScheduleDay(
                date=day,
                working=[IntervalRead(start_at=s, end_at=e) for s, e in working],
                busy=[IntervalRead(start_at=s, end_at=e) for s, e in busy],
                free=[IntervalRead(start_at=s, end_at=e) for s, e in subtract(working, busy)],
            )
        )
    return days

"""Booking, transitions, cancellation and rescheduling — docs/BUSINESS_LOGIC.md §7-10.

The PostgreSQL exclusion constraint `appointments_no_overlap` is the final authority on conflicts;
the checks here only produce precise error messages and choose candidates.
"""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core import cache, clock
from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)
from app.core.pagination import PageParams, paginate
from app.modules.appointments.models import (
    ACTIVE_STATUSES,
    Appointment,
    AppointmentEvent,
    AppointmentStatus,
    CancelledBy,
    EventType,
)
from app.modules.appointments.notifications import load_with_refs, notify
from app.modules.appointments.schemas import (
    AppointmentCreate,
    AppointmentRead,
    NamedRef,
    StaffAppointmentCreate,
)
from app.modules.availability import engine
from app.modules.availability.service import (
    booking_window,
    eligible_employee_ids,
    get_bookable_service,
    load_schedule_data,
)
from app.modules.businesses.models import Business, BusinessMember, MemberRole
from app.modules.businesses.service import get_public_business
from app.modules.customers import service as customers
from app.modules.customers.models import Customer
from app.modules.employees.models import Employee
from app.modules.idempotency import service as idempotency
from app.modules.idempotency.models import IdempotencyRecord
from app.modules.notifications.models import NotificationType
from app.modules.payments.service import paid_appointment_ids
from app.modules.service_catalog.models import Service
from app.modules.users.models import User

log = logging.getLogger(__name__)

EXCLUSION_VIOLATION = "23P01"

S = AppointmentStatus
TRANSITIONS: dict[AppointmentStatus, set[AppointmentStatus]] = {
    S.PENDING: {S.CONFIRMED, S.CANCELLED},
    S.CONFIRMED: {S.CANCELLED, S.COMPLETED, S.NO_SHOW},
}
EVENT_FOR_STATUS = {
    S.CONFIRMED: EventType.CONFIRMED,
    S.CANCELLED: EventType.CANCELLED,
    S.COMPLETED: EventType.COMPLETED,
    S.NO_SHOW: EventType.NO_SHOW,
}


def slot_unavailable() -> ConflictError:
    return ConflictError("The selected time is no longer available.", code="SLOT_UNAVAILABLE")


def is_exclusion_violation(error: IntegrityError) -> bool:
    return getattr(error.orig, "sqlstate", None) == EXCLUSION_VIOLATION


# --- Reading -----------------------------------------------------------------------------------


def _with_refs(stmt: Select[Any]) -> Select[Any]:
    """All names needed by AppointmentRead in the same query (no N+1)."""
    return stmt.options(
        joinedload(Appointment.business),
        joinedload(Appointment.service),
        joinedload(Appointment.employee),
        joinedload(Appointment.customer),
    )


def to_read(a: Appointment, paid: bool = False) -> AppointmentRead:
    return AppointmentRead(
        id=a.id,
        business=NamedRef(id=a.business.id, name=a.business.name),
        business_timezone=a.business.timezone,
        service=NamedRef(id=a.service.id, name=a.service.name),
        employee=NamedRef(id=a.employee.id, name=a.employee.display_name),
        customer=NamedRef(id=a.customer.id, name=a.customer.full_name),
        start_at=a.start_at,
        end_at=a.end_at,
        status=a.status,
        price=a.price,
        currency=a.currency,
        customer_note=a.customer_note,
        cancellation_reason=a.cancellation_reason,
        cancelled_by=a.cancelled_by,
        cancelled_at=a.cancelled_at,
        created_at=a.created_at,
        paid=paid,
    )


def reload(db: Session, appointment_id: uuid.UUID) -> AppointmentRead:
    appointment = db.scalars(
        _with_refs(select(Appointment)).where(Appointment.id == appointment_id)
    ).one()
    return to_read(appointment, appointment.id in paid_appointment_ids(db, [appointment.id]))


class Actor(StrEnum):
    CUSTOMER = "CUSTOMER"
    STAFF = "STAFF"  # member without rights over this appointment's employee
    STAFF_OWN = "STAFF_OWN"  # STAFF whose employee profile is on the appointment
    ADMIN = "ADMIN"  # ADMIN or OWNER


@dataclass
class Access:
    appointment: Appointment
    actor: Actor


def get_access(
    db: Session, user: User, appointment_id: uuid.UUID, *, for_update: bool = False
) -> Access:
    """Owning customer or business member may see it; anyone else gets 404 (no existence leak)."""
    stmt = select(Appointment).where(Appointment.id == appointment_id)
    if for_update:
        stmt = stmt.with_for_update(of=Appointment)
    appointment = db.scalar(stmt)
    if appointment is None:
        raise NotFoundError("Appointment not found.")
    membership = db.scalar(
        select(BusinessMember).where(
            BusinessMember.business_id == appointment.business_id,
            BusinessMember.user_id == user.id,
        )
    )
    if membership is not None:
        if membership.role.at_least(MemberRole.ADMIN):
            return Access(appointment, Actor.ADMIN)
        own = db.scalar(
            select(Employee.id).where(
                Employee.id == appointment.employee_id, Employee.user_id == user.id
            )
        )
        return Access(appointment, Actor.STAFF_OWN if own else Actor.STAFF)
    customer_user = db.scalar(
        select(Customer.user_id).where(Customer.id == appointment.customer_id)
    )
    if customer_user == user.id:
        return Access(appointment, Actor.CUSTOMER)
    raise NotFoundError("Appointment not found.")


def list_my_appointments(
    db: Session, user: User, scope: str, status: AppointmentStatus | None, params: PageParams
) -> tuple[list[AppointmentRead], int]:
    now = clock.now()
    stmt = (
        select(Appointment)
        .join(Customer, Customer.id == Appointment.customer_id)
        .where(Customer.user_id == user.id)
    )
    if scope == "upcoming":
        stmt = stmt.where(Appointment.start_at >= now).order_by(Appointment.start_at)
    else:
        stmt = stmt.where(Appointment.start_at < now).order_by(Appointment.start_at.desc())
    if status is not None:
        stmt = stmt.where(Appointment.status == status)
    items, total = paginate(db, _with_refs(stmt.order_by(Appointment.id)), params)
    paid = paid_appointment_ids(db, [a.id for a in items])  # one query per page
    return [to_read(a, a.id in paid) for a in items], total


@dataclass
class BusinessFilters:
    date_from: datetime | None = None
    date_to: datetime | None = None
    employee_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    status: AppointmentStatus | None = None
    descending: bool = False


def list_business_appointments(
    db: Session, business_id: uuid.UUID, filters: BusinessFilters, params: PageParams
) -> tuple[list[AppointmentRead], int]:
    stmt = select(Appointment).where(Appointment.business_id == business_id)
    if filters.date_from is not None:
        stmt = stmt.where(Appointment.start_at >= filters.date_from)
    if filters.date_to is not None:
        stmt = stmt.where(Appointment.start_at < filters.date_to)
    if filters.employee_id is not None:
        stmt = stmt.where(Appointment.employee_id == filters.employee_id)
    if filters.customer_id is not None:
        stmt = stmt.where(Appointment.customer_id == filters.customer_id)
    if filters.status is not None:
        stmt = stmt.where(Appointment.status == filters.status)
    order = Appointment.start_at.desc() if filters.descending else Appointment.start_at
    items, total = paginate(db, _with_refs(stmt.order_by(order, Appointment.id)), params)
    paid = paid_appointment_ids(db, [a.id for a in items])  # one query per page
    return [to_read(a, a.id in paid) for a in items], total


def list_events(db: Session, appointment_id: uuid.UUID) -> list[AppointmentEvent]:
    return list(
        db.scalars(
            select(AppointmentEvent)
            .where(AppointmentEvent.appointment_id == appointment_id)
            .order_by(AppointmentEvent.created_at, AppointmentEvent.id)
        )
    )


# --- Validation shared by booking and rescheduling ----------------------------------------------


def _validate_start(business: Business, start_at: datetime, min_notice: bool = True) -> None:
    tz = ZoneInfo(business.timezone)
    if not engine.is_aligned(start_at, tz, business.slot_interval_minutes):
        raise BusinessRuleError(
            f"Start time must be on a {business.slot_interval_minutes}-minute boundary.",
            code="INVALID_START_TIME",
        )
    earliest, latest = booking_window(business)
    if not min_notice:  # staff booking a walk-in: any future slot, no online notice period
        earliest = clock.now()
    if not earliest <= start_at <= latest:
        raise BusinessRuleError(
            "This time is outside the business's booking window.", code="OUTSIDE_BOOKING_WINDOW"
        )


def _schedulable(
    db: Session,
    business: Business,
    employee_ids: list[uuid.UUID],
    start_at: datetime,
    blocked_until: datetime,
) -> list[uuid.UUID]:
    """Candidates whose effective schedule covers [start, blocked_until), in load-balancing order.

    Employee rows are locked FOR SHARE first: schedule edits take FOR UPDATE on the same rows, so
    the schedule we validate against cannot change before this transaction commits.
    """
    if not employee_ids:
        return []
    db.execute(
        select(Employee.id)
        .where(Employee.id.in_(employee_ids))
        .order_by(Employee.id)
        .with_for_update(read=True)
    )
    tz = ZoneInfo(business.timezone)
    day = start_at.astimezone(tz).date()
    data = load_schedule_data(db, business, employee_ids, day, day)
    fitting = [
        e
        for e in employee_ids
        if engine.fits(engine.working_intervals(data, e, day), start_at, blocked_until)
    ]
    if len(fitting) <= 1:
        return fitting
    # Fewest active appointments on that local day first, then id (deterministic).
    day_start = engine.to_utc(day, datetime.min.time(), tz)
    day_end = engine.to_utc(day + timedelta(days=1), datetime.min.time(), tz)
    counts = dict(
        db.execute(
            select(Appointment.employee_id, func.count())
            .where(
                Appointment.employee_id.in_(fitting),
                Appointment.status.in_(ACTIVE_STATUSES),
                Appointment.start_at >= day_start,
                Appointment.start_at < day_end,
            )
            .group_by(Appointment.employee_id)
        ).all()
    )
    return sorted(fitting, key=lambda e: (counts.get(e, 0), str(e)))


def _resolve_candidates(
    db: Session,
    business: Business,
    service: Service,
    requested: uuid.UUID | None,
    start_at: datetime,
    blocked_until: datetime,
) -> list[uuid.UUID]:
    eligible = eligible_employee_ids(db, business.id, service.id)
    if requested is not None:
        if requested not in eligible:
            raise BusinessRuleError(
                "This employee does not offer the selected service.",
                code="EMPLOYEE_NOT_ELIGIBLE",
            )
        if not _schedulable(db, business, [requested], start_at, blocked_until):
            raise BusinessRuleError(
                "The employee is not working at this time.", code="OUTSIDE_WORKING_HOURS"
            )
        return [requested]
    candidates = _schedulable(db, business, eligible, start_at, blocked_until)
    if not candidates:
        raise slot_unavailable()
    return candidates


def _event(
    db: Session,
    appointment: Appointment,
    event_type: EventType,
    actor: User | None,
    from_status: str | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=event_type,
            from_status=from_status,
            to_status=appointment.status.value,
            actor_user_id=actor.id if actor else None,
            data=data or {},
        )
    )


# --- Booking -----------------------------------------------------------------------------------


BOOKING_SCOPE = "appointments.create"


def book(
    db: Session, user: User, data: AppointmentCreate, idempotency_key: str | None = None
) -> AppointmentRead | idempotency.Replay:
    """Returns the new appointment, or a Replay of the first response for a repeated key."""
    record: IdempotencyRecord | None = None
    if idempotency_key is not None:
        claimed = idempotency.claim(
            db,
            user.id,
            BOOKING_SCOPE,
            idempotency_key,
            idempotency.request_hash(data.model_dump_json()),
        )
        if isinstance(claimed, idempotency.Replay):
            db.rollback()
            return claimed
        record = claimed
    business = get_public_business(db, data.business_id)  # 404 unless ACTIVE
    return _place(
        db,
        user,
        business,
        data,
        customer=lambda: customers.get_or_create_for_user(db, business.id, user),
        status=S.CONFIRMED if business.auto_confirm_bookings else S.PENDING,
        record=record,
    )


def _place(
    db: Session,
    user: User,
    business: Business,
    data: AppointmentCreate | StaffAppointmentCreate,
    customer: Callable[[], Customer],
    status: AppointmentStatus,
    record: IdempotencyRecord | None,
    min_notice: bool = True,
    on_behalf: bool = False,
) -> AppointmentRead:
    """Shared core of customer and staff booking (docs/BUSINESS_LOGIC.md §7 steps 3-12)."""
    service = get_bookable_service(db, business.id, data.service_id)
    start_at = data.start_at.astimezone(UTC)
    end_at = start_at + timedelta(minutes=service.duration_minutes)
    blocked_until = end_at + timedelta(minutes=service.buffer_minutes)
    _validate_start(business, start_at, min_notice)
    candidates = _resolve_candidates(
        db, business, service, data.employee_id, start_at, blocked_until
    )
    booked_for = customer()

    for employee_id in candidates:
        appointment = Appointment(
            business_id=business.id,
            employee_id=employee_id,
            service_id=service.id,
            customer_id=booked_for.id,
            booked_by_user_id=user.id,
            start_at=start_at,
            end_at=end_at,
            blocked_until=blocked_until,
            status=status,
            price=service.price,
            currency=business.currency,
            customer_note=data.customer_note,
        )
        try:
            with db.begin_nested():  # SAVEPOINT: a conflict only discards this attempt
                db.add(appointment)
                db.flush()
        except IntegrityError as error:
            if not is_exclusion_violation(error):
                raise
            log.info("booking.conflict", extra={"employee_id": str(employee_id)})
            continue
        _event(
            db,
            appointment,
            EventType.CREATED,
            user,
            data={"auto_assigned": data.employee_id is None, "on_behalf": on_behalf},
        )
        result = reload(db, appointment.id)
        if record is not None:
            idempotency.complete(record, 201, result.model_dump(mode="json"), appointment.id)
        notify(
            db,
            load_with_refs(db, appointment.id),
            NotificationType.BOOKING_CONFIRMATION,
            f"booking:{appointment.id}",
        )
        cache.invalidate_availability(db, business.id)
        db.commit()  # appointment, event and consumed key become visible atomically
        log.info("appointment.created", extra={"appointment_id": str(appointment.id)})
        return result

    db.rollback()
    raise slot_unavailable()


STAFF_BOOKING_SCOPE = "appointments.create_on_behalf"


def book_on_behalf(
    db: Session,
    user: User,
    business: Business,
    role: MemberRole,
    data: StaffAppointmentCreate,
    idempotency_key: str | None = None,
) -> AppointmentRead | idempotency.Replay:
    """A business member books for an existing customer record (e.g. a walk-in or phone call).

    Always CONFIRMED (the business itself made it) and without the online minimum notice. STAFF may
    only book into their own calendar (consistent with "STAFF manage own appointments only");
    ADMIN+ may pick any employee or let the system assign one.
    """
    record: IdempotencyRecord | None = None
    if idempotency_key is not None:
        claimed = idempotency.claim(
            db,
            user.id,
            STAFF_BOOKING_SCOPE,
            idempotency_key,
            idempotency.request_hash(data.model_dump_json() + str(business.id)),
        )
        if isinstance(claimed, idempotency.Replay):
            db.rollback()
            return claimed
        record = claimed
    if role is MemberRole.STAFF:
        own = db.scalar(
            select(Employee.id).where(
                Employee.business_id == business.id, Employee.user_id == user.id
            )
        )
        if own is None or (data.employee_id is not None and data.employee_id != own):
            raise ForbiddenError("Staff can only book appointments into their own calendar.")
        data = data.model_copy(update={"employee_id": own})
    customer = customers.get_customer(db, business.id, data.customer_id)  # tenant-scoped 404
    return _place(
        db,
        user,
        business,
        data,
        customer=lambda: customer,
        status=S.CONFIRMED,
        record=record,
        min_notice=False,
        on_behalf=True,
    )


# --- Transitions -------------------------------------------------------------------------------


def _ensure_transition(appointment: Appointment, target: AppointmentStatus) -> None:
    if target not in TRANSITIONS.get(appointment.status, set()):
        raise ConflictError(
            f"Cannot change status from {appointment.status} to {target}.",
            code="INVALID_STATUS_TRANSITION",
        )


def _ensure_can_manage(access: Access) -> None:
    """Business-side actions: STAFF only on their own appointments, ADMIN+ on all."""
    if access.actor not in (Actor.ADMIN, Actor.STAFF_OWN):
        raise ForbiddenError("You can only manage your own appointments.")


def _ensure_customer_notice(db: Session, appointment: Appointment, action: str) -> None:
    notice = db.scalar(
        select(Business.cancellation_notice_minutes).where(Business.id == appointment.business_id)
    )
    if clock.now() > appointment.start_at - timedelta(minutes=notice or 0):
        raise BusinessRuleError(
            f"It is too late to {action} this appointment online; please contact the business.",
            code="CANCELLATION_WINDOW_PASSED",
        )


def update_status(
    db: Session, user: User, appointment_id: uuid.UUID, target: AppointmentStatus
) -> AppointmentRead:
    access = get_access(db, user, appointment_id, for_update=True)
    _ensure_can_manage(access)
    appointment = access.appointment
    _ensure_transition(appointment, target)
    if target in (S.COMPLETED, S.NO_SHOW) and clock.now() < appointment.start_at:
        raise BusinessRuleError(
            "An appointment can only be completed or marked as no-show after it starts.",
            code="APPOINTMENT_NOT_STARTED",
        )
    previous = appointment.status
    appointment.status = target
    _event(db, appointment, EVENT_FOR_STATUS[target], user, previous.value)
    if target is S.CONFIRMED:
        notify(
            db,
            load_with_refs(db, appointment.id),
            NotificationType.BOOKING_CONFIRMATION,
            f"confirmed:{appointment.id}",
        )
    cache.invalidate_availability(db, appointment.business_id)
    db.commit()
    return reload(db, appointment.id)


def cancel(
    db: Session, user: User, appointment_id: uuid.UUID, reason: str | None
) -> AppointmentRead:
    access = get_access(db, user, appointment_id, for_update=True)
    appointment = access.appointment
    if access.actor == Actor.CUSTOMER:
        _ensure_customer_notice(db, appointment, "cancel")
    else:
        _ensure_can_manage(access)
    _ensure_transition(appointment, S.CANCELLED)
    previous = appointment.status
    appointment.status = S.CANCELLED
    appointment.cancelled_at = clock.now()
    appointment.cancelled_by = (
        CancelledBy.CUSTOMER if access.actor == Actor.CUSTOMER else CancelledBy.BUSINESS
    )
    appointment.cancellation_reason = reason
    _event(db, appointment, EventType.CANCELLED, user, previous.value, {"reason": reason})
    from app.modules.payments.service import refund_on_cancel  # avoid an import cycle

    refund_on_cancel(db, appointment, user)  # simulated refund, same transaction
    notify(
        db,
        load_with_refs(db, appointment.id),
        NotificationType.CANCELLATION,
        f"cancelled:{appointment.id}",
        reason=reason,
    )
    cache.invalidate_availability(db, appointment.business_id)
    db.commit()
    log.info("appointment.cancelled", extra={"appointment_id": str(appointment.id)})
    return reload(db, appointment.id)


def reschedule(
    db: Session,
    user: User,
    appointment_id: uuid.UUID,
    new_start: datetime,
    employee_id: uuid.UUID | None,
) -> AppointmentRead:
    access = get_access(db, user, appointment_id, for_update=True)
    appointment = access.appointment
    if access.actor == Actor.CUSTOMER:
        _ensure_customer_notice(db, appointment, "reschedule")
    else:
        _ensure_can_manage(access)
    if appointment.status not in ACTIVE_STATUSES:
        raise ConflictError(
            f"A {appointment.status} appointment cannot be rescheduled.",
            code="INVALID_STATUS_TRANSITION",
        )
    business = get_public_business(db, appointment.business_id)
    service = db.get_one(Service, appointment.service_id)
    new_start = new_start.astimezone(UTC)
    # Duration and buffer stay as booked (the price snapshot is kept too).
    new_end = new_start + (appointment.end_at - appointment.start_at)
    new_blocked = new_end + (appointment.blocked_until - appointment.end_at)
    _validate_start(business, new_start)
    target_employee = employee_id or appointment.employee_id
    _resolve_candidates(db, business, service, target_employee, new_start, new_blocked)

    old = {
        "start_at": appointment.start_at.isoformat(),
        "employee_id": str(appointment.employee_id),
    }
    try:
        with db.begin_nested():
            appointment.start_at, appointment.end_at = new_start, new_end
            appointment.blocked_until = new_blocked
            appointment.employee_id = target_employee
            db.flush()
    except IntegrityError as error:
        db.rollback()
        if is_exclusion_violation(error):
            raise slot_unavailable() from None
        raise
    _event(
        db,
        appointment,
        EventType.RESCHEDULED,
        user,
        appointment.status.value,
        {
            "old": old,
            "new": {"start_at": new_start.isoformat(), "employee_id": str(target_employee)},
        },
    )
    notify(
        db,
        load_with_refs(db, appointment.id),
        NotificationType.RESCHEDULE,
        f"rescheduled:{appointment.id}:{uuid.uuid4().hex}",  # one per committed change,
    )
    cache.invalidate_availability(db, appointment.business_id)
    db.commit()
    return reload(db, appointment.id)


# --- Scheduled processing (Celery beat) -------------------------------------------------------


def expire_stale_pending(db: Session, batch: int = 200) -> int:
    """Cancel PENDING appointments whose start passed without confirmation (BUSINESS_LOGIC §13).

    Idempotent through its WHERE clause; SKIP LOCKED lets concurrent runs split the work and never
    blocks on a row a user is changing right now.
    """
    stale = list(
        db.scalars(
            select(Appointment)
            .where(Appointment.status == S.PENDING, Appointment.start_at <= clock.now())
            .order_by(Appointment.start_at)
            .limit(batch)
            .with_for_update(skip_locked=True)
        )
    )
    for appointment in stale:
        appointment.status = S.CANCELLED
        appointment.cancelled_at = clock.now()
        appointment.cancelled_by = CancelledBy.SYSTEM
        appointment.cancellation_reason = "not_confirmed"
        _event(
            db, appointment, EventType.CANCELLED, None, S.PENDING.value, {"reason": "not_confirmed"}
        )
        notify(
            db,
            load_with_refs(db, appointment.id),
            NotificationType.CANCELLATION,
            f"cancelled:{appointment.id}",
            reason="The business did not confirm the appointment in time.",
        )
        cache.invalidate_availability(db, appointment.business_id)
    db.commit()
    if stale:
        log.info("appointments.expired_pending", extra={"count": len(stale)})
    return len(stale)


REMINDER_WINDOW = timedelta(hours=24)


def queue_reminders(db: Session) -> int:
    """Insert REMINDER notifications for active appointments starting within 24 h.

    `dedupe_key = reminder:{id}:{start_at}` + ON CONFLICT DO NOTHING: running twice never creates
    two reminders, and a rescheduled appointment gets a fresh one for its new time.
    """
    now = clock.now()
    upcoming = db.scalars(
        _with_refs(select(Appointment)).where(
            Appointment.status.in_(ACTIVE_STATUSES),
            Appointment.start_at > now,
            Appointment.start_at <= now + REMINDER_WINDOW,
        )
    ).unique()
    created = 0
    for appointment in upcoming:
        key = f"reminder:{appointment.id}:{appointment.start_at.isoformat()}"
        if notify(db, appointment, NotificationType.REMINDER, key) is not None:
            created += 1
    db.commit()
    return created

"""Weekly working hours, weekly breaks, and date-based availability exceptions.

Schedule edits lock the employee row (`FOR UPDATE`). Booking (Phase 4) takes `FOR SHARE` on the
same row, so a booking can never be validated against a schedule that is being replaced.
"""

import logging
import uuid
from datetime import date

from sqlalchemy import Select, delete, or_, select
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext
from app.core import cache
from app.core.errors import ForbiddenError, NotFoundError
from app.core.pagination import PageParams, paginate
from app.modules.businesses.models import MemberRole
from app.modules.employees.models import Employee
from app.modules.employees.service import get_employee
from app.modules.schedules.models import (
    AvailabilityException,
    EmployeeBreak,
    EmployeeWorkingHours,
)
from app.modules.schedules.schemas import ExceptionCreate, WeeklyInterval

logger = logging.getLogger(__name__)

WeeklyModel = type[EmployeeWorkingHours] | type[EmployeeBreak]


def ensure_can_edit_schedule(ctx: BusinessContext, employee: Employee) -> None:
    """ADMIN+ edit anyone's schedule; STAFF only the employee profile linked to their account."""
    if ctx.role.at_least(MemberRole.ADMIN) or employee.user_id == ctx.user.id:
        return
    raise ForbiddenError("Staff members can only edit their own schedule.")


def get_weekly(db: Session, model: WeeklyModel, employee_id: uuid.UUID) -> list[WeeklyInterval]:
    rows = db.scalars(
        select(model)
        .where(model.employee_id == employee_id)
        .order_by(model.weekday, model.start_time)
    )
    return [WeeklyInterval.model_validate(row) for row in rows]


def replace_weekly(
    db: Session,
    ctx: BusinessContext,
    model: WeeklyModel,
    employee_id: uuid.UUID,
    intervals: list[WeeklyInterval],
) -> list[WeeklyInterval]:
    employee = get_employee(db, ctx.business.id, employee_id, for_update=True)
    ensure_can_edit_schedule(ctx, employee)
    db.execute(delete(model).where(model.employee_id == employee.id))
    db.add_all(model(employee_id=employee.id, **interval.model_dump()) for interval in intervals)
    cache.invalidate_availability(db, employee.business_id)
    db.commit()
    logger.info(
        "schedule.weekly_replaced",
        extra={
            "employee_id": str(employee.id),
            "table": model.__tablename__,
            "intervals": len(intervals),
        },
    )
    return get_weekly(db, model, employee.id)


def list_exceptions(
    db: Session,
    business_id: uuid.UUID,
    params: PageParams,
    employee_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[list[AvailabilityException], int]:
    stmt: Select[tuple[AvailabilityException]] = select(AvailabilityException).where(
        AvailabilityException.business_id == business_id
    )
    if employee_id is not None:
        # An employee's view includes business-wide closures, which also apply to them.
        stmt = stmt.where(
            or_(
                AvailabilityException.employee_id == employee_id,
                AvailabilityException.employee_id.is_(None),
            )
        )
    if date_from is not None:
        stmt = stmt.where(AvailabilityException.end_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(AvailabilityException.start_date <= date_to)
    stmt = stmt.order_by(AvailabilityException.start_date, AvailabilityException.id)
    return paginate(db, stmt, params)


def create_exception(
    db: Session, ctx: BusinessContext, data: ExceptionCreate
) -> AvailabilityException:
    if data.employee_id is None:
        if not ctx.role.at_least(MemberRole.ADMIN):
            raise ForbiddenError("Only owners and admins can create business-wide closures.")
    else:
        employee = get_employee(db, ctx.business.id, data.employee_id, for_update=True)
        ensure_can_edit_schedule(ctx, employee)
    exception = AvailabilityException(business_id=ctx.business.id, **data.model_dump())
    db.add(exception)
    cache.invalidate_availability(db, ctx.business.id)
    db.commit()
    logger.info(
        "schedule.exception_created",
        extra={"business_id": str(ctx.business.id), "exception_id": str(exception.id)},
    )
    return exception


def delete_exception(db: Session, ctx: BusinessContext, exception_id: uuid.UUID) -> None:
    exception = db.scalar(
        select(AvailabilityException).where(
            AvailabilityException.id == exception_id,
            AvailabilityException.business_id == ctx.business.id,
        )
    )
    if exception is None:
        raise NotFoundError("Availability exception not found.")
    if exception.employee_id is None:
        if not ctx.role.at_least(MemberRole.ADMIN):
            raise ForbiddenError("Only owners and admins can remove business-wide closures.")
    else:
        employee = get_employee(db, ctx.business.id, exception.employee_id, for_update=True)
        ensure_can_edit_schedule(ctx, employee)
    db.delete(exception)
    cache.invalidate_availability(db, ctx.business.id)
    db.commit()

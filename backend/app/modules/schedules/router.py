import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.api.deps import DbSession, StaffContext
from app.core.pagination import Page, PageParams, page_params
from app.modules.availability.schemas import ScheduleDay
from app.modules.availability.service import effective_schedule
from app.modules.employees.service import get_employee
from app.modules.schedules import service
from app.modules.schedules.models import EmployeeBreak, EmployeeWorkingHours
from app.modules.schedules.schemas import (
    ExceptionCreate,
    ExceptionRead,
    WeeklyInterval,
    WeeklySchedule,
)

router = APIRouter(prefix="/businesses/{business_id}", tags=["schedules"])

_EMPLOYEE = "/employees/{employee_id}"


@router.get(f"{_EMPLOYEE}/working-hours", response_model=list[WeeklyInterval])
def get_working_hours(employee_id: uuid.UUID, ctx: StaffContext, db: DbSession):
    get_employee(db, ctx.business.id, employee_id)
    return service.get_weekly(db, EmployeeWorkingHours, employee_id)


@router.put(f"{_EMPLOYEE}/working-hours", response_model=list[WeeklyInterval])
def replace_working_hours(
    employee_id: uuid.UUID, data: WeeklySchedule, ctx: StaffContext, db: DbSession
):
    """Replace the weekly hours (business-local times). ADMIN+, or STAFF for themselves."""
    return service.replace_weekly(db, ctx, EmployeeWorkingHours, employee_id, data.intervals)


@router.get(f"{_EMPLOYEE}/breaks", response_model=list[WeeklyInterval])
def get_breaks(employee_id: uuid.UUID, ctx: StaffContext, db: DbSession):
    get_employee(db, ctx.business.id, employee_id)
    return service.get_weekly(db, EmployeeBreak, employee_id)


@router.put(f"{_EMPLOYEE}/breaks", response_model=list[WeeklyInterval])
def replace_breaks(employee_id: uuid.UUID, data: WeeklySchedule, ctx: StaffContext, db: DbSession):
    return service.replace_weekly(db, ctx, EmployeeBreak, employee_id, data.intervals)


@router.get("/availability-exceptions", response_model=Page[ExceptionRead])
def list_exceptions(
    ctx: StaffContext,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    employee_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
):
    """Days off, holidays and custom hours overlapping the date range. Filtering by
    `employee_id` also returns business-wide closures."""
    items, total = service.list_exceptions(
        db, ctx.business.id, params, employee_id, date_from, date_to
    )
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@router.post(
    "/availability-exceptions", response_model=ExceptionRead, status_code=status.HTTP_201_CREATED
)
def create_exception(data: ExceptionCreate, ctx: StaffContext, db: DbSession):
    return service.create_exception(db, ctx, data)


@router.delete("/availability-exceptions/{exception_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exception(exception_id: uuid.UUID, ctx: StaffContext, db: DbSession) -> None:
    service.delete_exception(db, ctx, exception_id)


@router.get("/employees/{employee_id}/schedule", response_model=list[ScheduleDay])
def get_effective_schedule(
    employee_id: uuid.UUID, date_from: date, date_to: date, ctx: StaffContext, db: DbSession
):
    """Computed per day in the business timezone: working, busy and free intervals (UTC)."""
    get_employee(db, ctx.business.id, employee_id)  # tenant-scoped 404
    return effective_schedule(db, ctx.business, employee_id, date_from, date_to)

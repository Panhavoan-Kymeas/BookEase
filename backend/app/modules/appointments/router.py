import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUser, DbSession, StaffContext
from app.core import rate_limit
from app.core.pagination import Page, PageParams, page_params
from app.modules.appointments import service
from app.modules.appointments.models import AppointmentStatus
from app.modules.appointments.schemas import (
    AppointmentCreate,
    AppointmentRead,
    CancelRequest,
    EventRead,
    RescheduleRequest,
    StaffAppointmentCreate,
    StatusUpdate,
)
from app.modules.idempotency.service import Replay

router = APIRouter(prefix="/appointments", tags=["appointments"])
business_router = APIRouter(prefix="/businesses/{business_id}/appointments", tags=["appointments"])


@router.post("", response_model=AppointmentRead, status_code=status.HTTP_201_CREATED)
def book(
    data: AppointmentCreate,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=255,
        description="Unique per booking attempt (e.g. a UUID); retries reuse it.",
    ),
):
    rate_limit.hit("booking", str(user.id), limit=10, window_seconds=60)
    result = service.book(db, user, data, idempotency_key)
    if isinstance(result, Replay):
        return JSONResponse(
            result.body, status_code=result.status_code, headers={"Idempotent-Replayed": "true"}
        )
    return result


@router.get("", response_model=Page[AppointmentRead])
def list_mine(
    user: CurrentUser,
    db: DbSession,
    scope: Literal["upcoming", "past"] = "upcoming",
    status_: AppointmentStatus | None = Query(None, alias="status"),
    params: PageParams = Depends(page_params),
):
    items, total = service.list_my_appointments(db, user, scope, status_, params)
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@router.get("/{appointment_id}", response_model=AppointmentRead)
def get_appointment(appointment_id: uuid.UUID, user: CurrentUser, db: DbSession):
    service.get_access(db, user, appointment_id)
    return service.reload(db, appointment_id)


@router.get("/{appointment_id}/events", response_model=list[EventRead])
def get_events(appointment_id: uuid.UUID, user: CurrentUser, db: DbSession):
    service.get_access(db, user, appointment_id)
    return service.list_events(db, appointment_id)


@router.patch("/{appointment_id}/cancel", response_model=AppointmentRead)
def cancel(appointment_id: uuid.UUID, data: CancelRequest, user: CurrentUser, db: DbSession):
    return service.cancel(db, user, appointment_id, data.reason)


@router.patch("/{appointment_id}/reschedule", response_model=AppointmentRead)
def reschedule(
    appointment_id: uuid.UUID, data: RescheduleRequest, user: CurrentUser, db: DbSession
):
    return service.reschedule(db, user, appointment_id, data.start_at, data.employee_id)


@router.patch("/{appointment_id}/status", response_model=AppointmentRead)
def update_status(appointment_id: uuid.UUID, data: StatusUpdate, user: CurrentUser, db: DbSession):
    return service.update_status(db, user, appointment_id, AppointmentStatus(data.status))


@business_router.get("", response_model=Page[AppointmentRead])
def list_business_appointments(
    ctx: StaffContext,
    db: DbSession,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    employee_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status_: AppointmentStatus | None = Query(None, alias="status"),
    sort: Literal["start_at", "-start_at"] = "start_at",
    params: PageParams = Depends(page_params),
):
    filters = service.BusinessFilters(
        date_from, date_to, employee_id, customer_id, status_, descending=sort == "-start_at"
    )
    items, total = service.list_business_appointments(db, ctx.business.id, filters, params)
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@business_router.post("", response_model=AppointmentRead, status_code=status.HTTP_201_CREATED)
def book_on_behalf(
    data: StaffAppointmentCreate,
    ctx: StaffContext,
    db: DbSession,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", max_length=255),
):
    """Book for a customer record of this business (walk-in / phone). Always CONFIRMED; no
    minimum notice. STAFF only into their own calendar; ADMIN+ any employee or automatic."""
    result = service.book_on_behalf(
        db, ctx.user, ctx.business, ctx.membership.role, data, idempotency_key
    )
    if isinstance(result, Replay):
        return JSONResponse(
            result.body, status_code=result.status_code, headers={"Idempotent-Replayed": "true"}
        )
    return result

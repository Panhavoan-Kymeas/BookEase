import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession, StaffContext
from app.core import rate_limit
from app.modules.availability import service
from app.modules.availability.schemas import AvailabilityRead

public_router = APIRouter(prefix="/public/businesses/{business_id}", tags=["public"])


@public_router.get(
    "/availability",
    response_model=AvailabilityRead,
    dependencies=[Depends(rate_limit.limit_by_ip("availability", 60, 60))],
)
def get_availability(
    business_id: uuid.UUID,
    db: DbSession,
    service_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    date_from: date | None = None,
    days: int = Query(7, ge=1, le=service.MAX_DAYS),
):
    return service.get_availability_cached(
        db, business_id, service_id, employee_id, date_from, days
    )


router = APIRouter(prefix="/businesses/{business_id}", tags=["availability"])


@router.get("/availability", response_model=AvailabilityRead)
def get_staff_availability(
    ctx: StaffContext,
    db: DbSession,
    service_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    date_from: date | None = None,
    days: int = Query(7, ge=1, le=service.MAX_DAYS),
):
    """Slots for booking on behalf of a customer: no minimum notice (walk-ins), never cached."""
    return service.staff_availability(db, ctx.business, service_id, employee_id, date_from, days)

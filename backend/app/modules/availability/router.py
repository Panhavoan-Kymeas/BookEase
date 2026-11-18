import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import DbSession
from app.core import rate_limit
from app.modules.availability import service
from app.modules.availability.schemas import AvailabilityRead, SlotRead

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
    business, slots, first_day = service.get_availability(
        db, business_id, service_id, employee_id, date_from, days
    )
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

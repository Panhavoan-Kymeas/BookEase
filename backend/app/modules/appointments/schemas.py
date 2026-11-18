import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PlainSerializer

from app.modules.appointments.models import AppointmentStatus, CancelledBy, EventType


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("must include a timezone offset (e.g. 2026-12-07T09:00:00Z)")
    return value


AwareDatetime = Annotated[datetime, AfterValidator(_aware)]
MoneyStr = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]


class AppointmentCreate(BaseModel):
    business_id: uuid.UUID
    service_id: uuid.UUID
    start_at: AwareDatetime
    employee_id: uuid.UUID | None = None  # None = assign automatically
    customer_note: str | None = Field(None, max_length=2000)


class StaffAppointmentCreate(BaseModel):
    """Booking made by a business member for one of the business's customer records."""

    customer_id: uuid.UUID
    service_id: uuid.UUID
    start_at: AwareDatetime
    employee_id: uuid.UUID | None = None  # STAFF: defaults to (and must be) their own record
    customer_note: str | None = Field(None, max_length=2000)


class CancelRequest(BaseModel):
    reason: str | None = Field(None, max_length=500)


class RescheduleRequest(BaseModel):
    start_at: AwareDatetime
    employee_id: uuid.UUID | None = None  # None = keep the current employee


class StatusUpdate(BaseModel):
    status: Literal["CONFIRMED", "COMPLETED", "NO_SHOW"]


class NamedRef(BaseModel):
    id: uuid.UUID
    name: str


class AppointmentRead(BaseModel):
    id: uuid.UUID
    business: NamedRef
    business_timezone: str
    service: NamedRef
    employee: NamedRef
    customer: NamedRef
    start_at: datetime
    end_at: datetime
    status: AppointmentStatus
    price: MoneyStr
    currency: str
    customer_note: str | None
    cancellation_reason: str | None
    cancelled_by: CancelledBy | None
    cancelled_at: datetime | None
    created_at: datetime
    paid: bool = False  # a SUCCEEDED (simulated) payment exists


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: EventType
    from_status: str | None
    to_status: str | None
    actor_user_id: uuid.UUID | None
    data: dict
    created_at: datetime

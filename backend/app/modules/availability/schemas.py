import uuid
from datetime import date, datetime

from pydantic import BaseModel


class SlotRead(BaseModel):
    start_at: datetime
    end_at: datetime
    employee_ids: list[uuid.UUID]


class AvailabilityRead(BaseModel):
    service_id: uuid.UUID
    timezone: str
    date_from: date
    days: int
    slots: list[SlotRead]

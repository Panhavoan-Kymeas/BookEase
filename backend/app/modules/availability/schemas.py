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


class IntervalRead(BaseModel):
    start_at: datetime
    end_at: datetime


class ScheduleDay(BaseModel):
    date: date
    working: list[IntervalRead]  # weekly hours or custom hours, minus breaks and closures
    busy: list[IntervalRead]  # active appointments incl. buffer, clipped to that day's window
    free: list[IntervalRead]  # working - busy

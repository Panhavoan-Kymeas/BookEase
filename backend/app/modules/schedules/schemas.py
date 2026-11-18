import itertools
import uuid
from datetime import date, datetime, time
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.modules.schedules.models import ExceptionKind

MAX_EXCEPTION_DAYS = 366


def _whole_minutes(value: time) -> time:
    if value.second or value.microsecond or value.tzinfo is not None:
        raise ValueError("must be a local time in whole minutes, e.g. '09:30'")
    return value


LocalTime = Annotated[time, AfterValidator(_whole_minutes)]


class WeeklyInterval(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weekday: Annotated[int, Field(ge=1, le=7, description="ISO weekday, 1 = Monday")]
    start_time: LocalTime
    end_time: LocalTime

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time (overnight shifts unsupported)")
        return self


class WeeklySchedule(BaseModel):
    """Whole-week replacement: the submitted list becomes the complete set."""

    intervals: Annotated[list[WeeklyInterval], Field(max_length=100)]

    @model_validator(mode="after")
    def _no_overlaps(self) -> Self:
        ordered = sorted(self.intervals, key=lambda i: (i.weekday, i.start_time))
        for previous, current in itertools.pairwise(ordered):
            if previous.weekday == current.weekday and current.start_time < previous.end_time:
                raise ValueError(f"intervals overlap on weekday {current.weekday}")
        return self


class ExceptionCreate(BaseModel):
    employee_id: uuid.UUID | None = Field(
        default=None, description="Omit for a business-wide closure (holiday)"
    )
    kind: ExceptionKind
    start_date: date
    end_date: date
    start_time: LocalTime | None = None
    end_time: LocalTime | None = None
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.start_date > self.end_date:
            raise ValueError("start_date must not be after end_date")
        if (self.end_date - self.start_date).days >= MAX_EXCEPTION_DAYS:
            raise ValueError(f"an exception may span at most {MAX_EXCEPTION_DAYS} days")
        if (self.start_time is None) != (self.end_time is None):
            raise ValueError("provide both start_time and end_time, or neither")
        if self.start_time and self.end_time and self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time")
        if self.kind is ExceptionKind.CUSTOM_HOURS:
            if self.start_time is None:
                raise ValueError("CUSTOM_HOURS requires start_time and end_time")
            if self.employee_id is None:
                raise ValueError("CUSTOM_HOURS applies to one employee; set employee_id")
        return self


class ExceptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    employee_id: uuid.UUID | None
    kind: ExceptionKind
    start_date: date
    end_date: date
    start_time: time | None
    end_time: time | None
    reason: str | None
    created_at: datetime

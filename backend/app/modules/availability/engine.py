"""Pure availability computation (no I/O) — see docs/BUSINESS_LOGIC.md §5-6.

All instants are timezone-aware UTC datetimes; intervals are half-open [start, end).
Schedule rules are business-local wall-clock times converted per date with `zoneinfo`, so DST is
handled by the timezone database.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

Interval = tuple[datetime, datetime]


@dataclass(frozen=True)
class WeeklyRule:
    weekday: int  # ISO, 1 = Monday
    start_time: time
    end_time: time


@dataclass(frozen=True)
class ExceptionRule:
    employee_id: uuid.UUID | None  # None = whole business
    kind: str  # "UNAVAILABLE" | "CUSTOM_HOURS"
    start_date: date
    end_date: date
    start_time: time | None
    end_time: time | None

    def covers(self, day: date) -> bool:
        return self.start_date <= day <= self.end_date


@dataclass
class ScheduleData:
    """Everything needed to compute availability, loaded in a fixed number of queries."""

    timezone: ZoneInfo
    hours: dict[uuid.UUID, list[WeeklyRule]] = field(default_factory=lambda: defaultdict(list))
    breaks: dict[uuid.UUID, list[WeeklyRule]] = field(default_factory=lambda: defaultdict(list))
    exceptions: list[ExceptionRule] = field(default_factory=list)
    busy: dict[uuid.UUID, list[Interval]] = field(default_factory=lambda: defaultdict(list))


def to_utc(day: date, wall: time, tz: ZoneInfo) -> datetime:
    """Local wall-clock time -> UTC. Non-existent local times (DST gap) resolve with the pre-gap
    offset, i.e. shift forward; ambiguous times (DST overlap) use the first occurrence (fold=0)."""
    return datetime.combine(day, wall, tzinfo=tz).astimezone(UTC)


def subtract(intervals: list[Interval], cuts: list[Interval]) -> list[Interval]:
    result = sorted(intervals)
    for cut_start, cut_end in sorted(cuts):
        next_result: list[Interval] = []
        for start, end in result:
            if cut_end <= start or cut_start >= end:
                next_result.append((start, end))
                continue
            if start < cut_start:
                next_result.append((start, cut_start))
            if cut_end < end:
                next_result.append((cut_end, end))
        result = next_result
    return result


def working_intervals(data: ScheduleData, employee_id: uuid.UUID, day: date) -> list[Interval]:
    """Working time on a local date: (custom hours or weekly hours) - breaks - partial closures."""
    tz = data.timezone
    relevant = [
        e for e in data.exceptions if e.covers(day) and e.employee_id in (None, employee_id)
    ]
    if any(e.kind == "UNAVAILABLE" and e.start_time is None for e in relevant):
        return []

    custom = [
        (e.start_time, e.end_time)
        for e in relevant
        if e.kind == "CUSTOM_HOURS" and e.employee_id == employee_id
    ]
    weekday = day.isoweekday()
    local = custom or [
        (r.start_time, r.end_time) for r in data.hours.get(employee_id, []) if r.weekday == weekday
    ]
    cuts_local = [
        (r.start_time, r.end_time) for r in data.breaks.get(employee_id, []) if r.weekday == weekday
    ]
    cuts_local += [
        (e.start_time, e.end_time)
        for e in relevant
        if e.kind == "UNAVAILABLE" and e.start_time is not None
    ]

    def convert(pairs: list) -> list[Interval]:  # type: ignore[type-arg]
        return [(to_utc(day, s, tz), to_utc(day, e, tz)) for s, e in pairs if s and e]

    return subtract(convert(local), convert(cuts_local))


def free_intervals(data: ScheduleData, employee_id: uuid.UUID, day: date) -> list[Interval]:
    return subtract(working_intervals(data, employee_id, day), data.busy.get(employee_id, []))


def fits(intervals: list[Interval], start: datetime, end: datetime) -> bool:
    return any(s <= start and end <= e for s, e in intervals)


def is_aligned(start: datetime, tz: ZoneInfo, slot_minutes: int) -> bool:
    local = start.astimezone(tz)
    return (
        local.second == 0
        and local.microsecond == 0
        and (local.hour * 60 + local.minute) % slot_minutes == 0
    )


def candidate_starts(day: date, tz: ZoneInfo, slot_minutes: int) -> list[datetime]:
    """Slot-aligned local wall-clock starts for one date; DST-gap times are skipped."""
    starts = []
    for minute in range(0, 24 * 60, slot_minutes):
        wall = time(minute // 60, minute % 60)
        instant = to_utc(day, wall, tz)
        if instant.astimezone(tz).time() == wall:  # round-trips => the local time exists
            starts.append(instant)
    return starts


@dataclass(frozen=True)
class Slot:
    start_at: datetime
    end_at: datetime
    employee_ids: tuple[uuid.UUID, ...]


def compute_slots(
    data: ScheduleData,
    employee_ids: list[uuid.UUID],
    first_day: date,
    days: int,
    duration: timedelta,
    buffer: timedelta,
    slot_minutes: int,
    earliest: datetime,
    latest: datetime,
) -> list[Slot]:
    """Bookable starts per local day; each slot lists every employee who can take it."""
    slots: list[Slot] = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        free = {emp: free_intervals(data, emp, day) for emp in employee_ids}
        for start in candidate_starts(day, data.timezone, slot_minutes):
            if start < earliest or start > latest:
                continue
            blocked_until = start + duration + buffer
            able = tuple(emp for emp in employee_ids if fits(free[emp], start, blocked_until))
            if able:
                slots.append(Slot(start, start + duration, able))
    return slots

import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.modules.availability.engine import (
    ExceptionRule,
    ScheduleData,
    WeeklyRule,
    candidate_starts,
    compute_slots,
    subtract,
    working_intervals,
)

EMP = uuid.uuid4()
OTHER = uuid.uuid4()
MONDAY = date(2026, 12, 7)
UTC_TZ = ZoneInfo("UTC")


def utc(h: int, m: int = 0, day: date = MONDAY) -> datetime:
    return datetime(day.year, day.month, day.day, h, m, tzinfo=UTC)


def data(tz: ZoneInfo = UTC_TZ) -> ScheduleData:
    d = ScheduleData(timezone=tz)
    d.hours[EMP] = [WeeklyRule(1, time(9), time(17))]
    d.breaks[EMP] = [WeeklyRule(1, time(12), time(13))]
    return d


def slots(d: ScheduleData, duration=30, buffer=0, interval=30, employees=(EMP,), day=MONDAY):
    return compute_slots(
        d,
        list(employees),
        day,
        1,
        timedelta(minutes=duration),
        timedelta(minutes=buffer),
        interval,
        utc(0, day=day) - timedelta(days=1),
        utc(0, day=day) + timedelta(days=2),
    )


def test_subtract_splits_and_trims():
    assert subtract([(utc(9), utc(17))], [(utc(12), utc(13))]) == [
        (utc(9), utc(12)),
        (utc(13), utc(17)),
    ]
    assert subtract([(utc(9), utc(10))], [(utc(8), utc(11))]) == []
    assert subtract([(utc(9), utc(10))], [(utc(10), utc(11))]) == [(utc(9), utc(10))]


def test_working_hours_minus_break():
    assert working_intervals(data(), EMP, MONDAY) == [(utc(9), utc(12)), (utc(13), utc(17))]
    assert working_intervals(data(), EMP, MONDAY + timedelta(days=1)) == []  # Tuesday: no hours


def test_slots_respect_break_and_end_of_day():
    starts = [s.start_at for s in slots(data(), duration=60)]
    assert utc(11) in starts and utc(11, 30) not in starts  # would run into the break
    assert utc(16) in starts and utc(16, 30) not in starts  # would end after 17:00
    assert utc(12) not in starts


def test_buffer_is_blocked_after_service():
    starts = [s.start_at for s in slots(data(), duration=30, buffer=30)]
    assert utc(16) in starts and utc(16, 30) not in starts  # 16:30 + 30 + 30 > 17:00


def test_busy_appointments_remove_slots():
    d = data()
    d.busy[EMP] = [(utc(10), utc(10, 45))]  # appointment incl. its buffer
    starts = [s.start_at for s in slots(d, duration=30, interval=15)]
    assert utc(9, 30) in starts and utc(9, 45) not in starts
    assert utc(10, 30) not in starts and utc(10, 45) in starts


def test_full_day_off_and_business_holiday():
    d = data()
    d.exceptions = [ExceptionRule(EMP, "UNAVAILABLE", MONDAY, MONDAY, None, None)]
    assert slots(d) == []
    d.exceptions = [ExceptionRule(None, "UNAVAILABLE", MONDAY, MONDAY, None, None)]
    assert slots(d) == []


def test_partial_unavailability_and_custom_hours():
    d = data()
    d.exceptions = [ExceptionRule(EMP, "UNAVAILABLE", MONDAY, MONDAY, time(9), time(11))]
    assert min(s.start_at for s in slots(d)) == utc(11)
    d.exceptions = [ExceptionRule(EMP, "CUSTOM_HOURS", MONDAY, MONDAY, time(14), time(15))]
    assert [s.start_at for s in slots(d)] == [utc(14), utc(14, 30)]


def test_other_employees_exceptions_do_not_apply():
    d = data()
    d.exceptions = [ExceptionRule(OTHER, "UNAVAILABLE", MONDAY, MONDAY, None, None)]
    assert slots(d)


def test_slot_lists_all_able_employees():
    d = data()
    d.hours[OTHER] = [WeeklyRule(1, time(9), time(10))]
    first = slots(d, employees=(EMP, OTHER))[0]
    assert first.start_at == utc(9) and set(first.employee_ids) == {EMP, OTHER}


def test_business_timezone_is_applied():
    tz = ZoneInfo("Asia/Phnom_Penh")  # UTC+7
    d = data(tz)
    assert working_intervals(d, EMP, MONDAY)[0][0] == utc(2)  # 09:00 local = 02:00 UTC


def test_dst_spring_forward_skips_missing_local_times():
    tz = ZoneInfo("America/New_York")
    spring = date(2026, 3, 8)  # 02:00 -> 03:00 local
    walls = [s.astimezone(tz).time() for s in candidate_starts(spring, tz, 30)]
    assert time(2, 0) not in walls and time(2, 30) not in walls and time(3, 0) in walls
    assert len(walls) == 46


def test_dst_working_hours_keep_local_wall_clock():
    tz = ZoneInfo("Europe/Berlin")
    d = ScheduleData(timezone=tz)
    d.hours[EMP] = [WeeklyRule(7, time(9), time(10))]  # Sundays
    winter, summer = date(2026, 3, 22), date(2026, 3, 29)  # DST starts 2026-03-29
    assert working_intervals(d, EMP, winter)[0][0].hour == 8  # UTC+1
    assert working_intervals(d, EMP, summer)[0][0].hour == 7  # UTC+2


def test_booking_window_filters():
    d = data()
    result = compute_slots(
        d,
        [EMP],
        MONDAY,
        1,
        timedelta(minutes=30),
        timedelta(0),
        30,
        earliest=utc(15),
        latest=utc(16),
    )
    assert [s.start_at for s in result] == [utc(15), utc(15, 30), utc(16)]

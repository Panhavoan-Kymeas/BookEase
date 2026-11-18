"""Business reports. All periods are local dates in the business timezone (inclusive range),
converted to UTC instants for querying; aggregation happens in PostgreSQL."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import case, func, literal_column, select
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.modules.appointments.models import ACTIVE_STATUSES, Appointment, AppointmentStatus
from app.modules.availability.engine import to_utc, working_intervals
from app.modules.availability.service import load_schedule_data
from app.modules.businesses.models import Business
from app.modules.employees.models import Employee
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.reports.schemas import (
    EmployeeStats,
    RevenuePeriod,
    RevenueReport,
    SummaryReport,
)

MAX_DAYS = 366
GroupBy = Literal["day", "week", "month"]
S = AppointmentStatus


def _window(business: Business, date_from: date, date_to: date) -> tuple[datetime, datetime]:
    if date_to < date_from or (date_to - date_from).days >= MAX_DAYS:
        raise BusinessRuleError(
            f"date_to must be on or after date_from, at most {MAX_DAYS} days.", code="INVALID_RANGE"
        )
    tz = ZoneInfo(business.timezone)
    midnight = datetime.min.time()
    return to_utc(date_from, midnight, tz), to_utc(date_to + timedelta(days=1), midnight, tz)


def summary(db: Session, business: Business, date_from: date, date_to: date) -> SummaryReport:
    start, end = _window(business, date_from, date_to)
    in_window = (
        Appointment.business_id == business.id,
        Appointment.start_at >= start,
        Appointment.start_at < end,
    )
    by_status = dict(
        db.execute(
            select(Appointment.status, func.count()).where(*in_window).group_by(Appointment.status)
        ).all()
    )
    minutes = func.extract("epoch", Appointment.end_at - Appointment.start_at) / 60

    def count_if(status: AppointmentStatus):  # type: ignore[no-untyped-def]
        return func.count().filter(Appointment.status == status)

    rows = {
        r.employee_id: r
        for r in db.execute(
            select(
                Appointment.employee_id,
                func.count().label("appointments"),
                count_if(S.COMPLETED).label("completed"),
                count_if(S.CANCELLED).label("cancelled"),
                count_if(S.NO_SHOW).label("no_show"),
                func.coalesce(
                    func.sum(
                        case(
                            (Appointment.status.in_([*ACTIVE_STATUSES, S.COMPLETED]), minutes),
                            else_=0,
                        )
                    ),
                    0,
                ).label("booked_minutes"),
            )
            .where(*in_window)
            .group_by(Appointment.employee_id)
        )
    }
    employees = list(
        db.scalars(
            select(Employee)
            .where(Employee.business_id == business.id)
            .order_by(Employee.display_name, Employee.id)
        )
    )
    # Working time from the same engine as availability: one batch of queries for all employees.
    data = load_schedule_data(db, business, [e.id for e in employees], date_from, date_to)
    stats = []
    for employee in employees:
        row = rows.get(employee.id)
        if row is None and not employee.is_active:
            continue
        working = 0
        for offset in range((date_to - date_from).days + 1):
            day = date_from + timedelta(days=offset)
            working += sum(
                int((e - s).total_seconds() // 60)
                for s, e in working_intervals(data, employee.id, day)
            )
        booked = int(row.booked_minutes) if row else 0
        stats.append(
            EmployeeStats(
                employee_id=employee.id,
                name=employee.display_name,
                appointments=row.appointments if row else 0,
                completed=row.completed if row else 0,
                cancelled=row.cancelled if row else 0,
                no_show=row.no_show if row else 0,
                booked_minutes=booked,
                working_minutes=working,
                utilization=round(booked / working, 4) if working else None,
            )
        )
    return SummaryReport(
        date_from=date_from,
        date_to=date_to,
        timezone=business.timezone,
        total=sum(by_status.values()),
        by_status={s.value: by_status.get(s, 0) for s in AppointmentStatus},
        by_employee=stats,
    )


def revenue(
    db: Session, business: Business, date_from: date, date_to: date, group_by: GroupBy
) -> RevenueReport:
    """Gross = simulated payments taken in the period (also those refunded later), bucketed by
    payment time; refunds bucketed by refund time; net = gross - refunds."""
    start, end = _window(business, date_from, date_to)
    unit = literal_column(f"'{group_by}'")  # whitelisted by the Literal type, never user text

    def bucket(column):  # type: ignore[no-untyped-def]
        return func.date_trunc(unit, func.timezone(business.timezone, column)).label("period")

    gross_rows = db.execute(
        select(bucket(Payment.created_at), func.sum(Payment.amount))
        .where(
            Payment.business_id == business.id,
            Payment.status.in_([PaymentStatus.SUCCEEDED, PaymentStatus.REFUNDED]),
            Payment.created_at >= start,
            Payment.created_at < end,
        )
        .group_by(literal_column("1"))
    ).all()
    refund_rows = db.execute(
        select(bucket(Payment.refunded_at), func.sum(Payment.amount))
        .where(
            Payment.business_id == business.id,
            Payment.status == PaymentStatus.REFUNDED,
            Payment.refunded_at >= start,
            Payment.refunded_at < end,
        )
        .group_by(literal_column("1"))
    ).all()
    gross = {p.date(): amount for p, amount in gross_rows}
    refunds = {p.date(): amount for p, amount in refund_rows}
    zero = Decimal("0")
    periods = [
        RevenuePeriod(
            period_start=p,
            gross=gross.get(p, zero),
            refunds=refunds.get(p, zero),
            net=gross.get(p, zero) - refunds.get(p, zero),
        )
        for p in sorted(gross.keys() | refunds.keys())
    ]
    return RevenueReport(
        date_from=date_from,
        date_to=date_to,
        timezone=business.timezone,
        currency=business.currency,
        group_by=group_by,
        periods=periods,
        total_net=sum((p.net for p in periods), zero),
    )

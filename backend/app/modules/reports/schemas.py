import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer

MoneyStr = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]


class EmployeeStats(BaseModel):
    employee_id: uuid.UUID
    name: str
    appointments: int  # all statuses
    completed: int
    cancelled: int
    no_show: int
    booked_minutes: int  # PENDING/CONFIRMED/COMPLETED service time
    working_minutes: int  # effective schedule (hours - breaks - closures)
    utilization: float | None  # booked / working; None when not scheduled at all


class SummaryReport(BaseModel):
    date_from: date
    date_to: date
    timezone: str
    total: int
    by_status: dict[str, int]
    by_employee: list[EmployeeStats]


class RevenuePeriod(BaseModel):
    period_start: date
    gross: MoneyStr  # simulated payments taken in the period (incl. later refunded)
    refunds: MoneyStr  # refunds issued in the period
    net: MoneyStr


class RevenueReport(BaseModel):
    date_from: date
    date_to: date
    timezone: str
    currency: str
    group_by: str
    periods: list[RevenuePeriod]
    total_net: MoneyStr

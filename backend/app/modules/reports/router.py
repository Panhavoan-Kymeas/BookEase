from datetime import date

from fastapi import APIRouter

from app.api.deps import AdminContext, DbSession
from app.modules.reports import service
from app.modules.reports.schemas import RevenueReport, SummaryReport

router = APIRouter(prefix="/businesses/{business_id}/reports", tags=["reports"])


@router.get("/summary", response_model=SummaryReport)
def summary(ctx: AdminContext, db: DbSession, date_from: date, date_to: date):
    """Appointment counts by status and per employee with utilization (local dates, inclusive)."""
    return service.summary(db, ctx.business, date_from, date_to)


@router.get("/revenue", response_model=RevenueReport)
def revenue(
    ctx: AdminContext,
    db: DbSession,
    date_from: date,
    date_to: date,
    group_by: service.GroupBy = "day",
):
    """Simulated-payment revenue per period in the business timezone: gross, refunds, net."""
    return service.revenue(db, ctx.business, date_from, date_to, group_by)

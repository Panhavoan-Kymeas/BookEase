import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.responses import JSONResponse

from app.api.deps import AdminContext, CurrentUser, DbSession
from app.core.pagination import Page, PageParams, page_params
from app.modules.idempotency.service import Replay
from app.modules.payments import service
from app.modules.payments.models import PaymentStatus
from app.modules.payments.schemas import PaymentCreate, PaymentRead

router = APIRouter(prefix="/payments", tags=["payments"])
business_router = APIRouter(prefix="/businesses/{business_id}/payments", tags=["payments"])


@router.post(
    "",
    response_model=PaymentRead,
    status_code=status.HTTP_201_CREATED,
    responses={402: {"description": "Card declined (the failed attempt is recorded)"}},
)
def pay(
    data: PaymentCreate,
    user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key", max_length=255),
):
    """**Simulated** payment of an appointment's price: `tok_success` or `tok_decline`."""
    result = service.pay(db, user, data, idempotency_key)
    if isinstance(result, Replay):
        return JSONResponse(
            result.body, status_code=result.status_code, headers={"Idempotent-Replayed": "true"}
        )
    return result


@router.get("", response_model=Page[PaymentRead])
def my_payments(user: CurrentUser, db: DbSession, params: PageParams = Depends(page_params)):
    items, total = service.list_my_payments(db, user, params)
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@business_router.get("", response_model=Page[PaymentRead])
def business_payments(
    ctx: AdminContext,
    db: DbSession,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    status_: PaymentStatus | None = Query(None, alias="status"),
    params: PageParams = Depends(page_params),
):
    items, total = service.list_business_payments(
        db, ctx.business.id, date_from, date_to, status_, params
    )
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@business_router.post("/{payment_id}/refund", response_model=PaymentRead)
def refund(payment_id: uuid.UUID, ctx: AdminContext, db: DbSession):
    """**Simulated** refund (ADMIN+)."""
    return service.refund(db, ctx.business.id, payment_id, ctx.user)

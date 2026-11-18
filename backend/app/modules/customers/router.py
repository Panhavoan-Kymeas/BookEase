import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import DbSession, StaffContext
from app.core.pagination import Page, PageParams, page_params
from app.modules.appointments import service as appointments
from app.modules.appointments.schemas import AppointmentRead
from app.modules.customers import service
from app.modules.customers.schemas import CustomerCreate, CustomerRead, CustomerUpdate

router = APIRouter(prefix="/businesses/{business_id}/customers", tags=["customers"])


@router.get("", response_model=Page[CustomerRead])
def search(
    ctx: StaffContext,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100)] = None,
    params: PageParams = Depends(page_params),
):
    items, total = service.search_customers(db, ctx.business.id, q, params)
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@router.post("", response_model=CustomerRead, status_code=status.HTTP_201_CREATED)
def create_customer(data: CustomerCreate, ctx: StaffContext, db: DbSession):
    """Create a walk-in customer (no account)."""
    return service.create_customer(db, ctx.business.id, data)


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(customer_id: uuid.UUID, ctx: StaffContext, db: DbSession):
    return service.get_customer(db, ctx.business.id, customer_id)


@router.patch("/{customer_id}", response_model=CustomerRead)
def update_customer(customer_id: uuid.UUID, data: CustomerUpdate, ctx: StaffContext, db: DbSession):
    return service.update_customer(db, ctx.business.id, customer_id, data)


@router.get("/{customer_id}/appointments", response_model=Page[AppointmentRead])
def customer_history(
    customer_id: uuid.UUID,
    ctx: StaffContext,
    db: DbSession,
    params: PageParams = Depends(page_params),
):
    service.get_customer(db, ctx.business.id, customer_id)  # tenant-scoped 404
    filters = appointments.BusinessFilters(customer_id=customer_id, descending=True)
    items, total = appointments.list_business_appointments(db, ctx.business.id, filters, params)
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)

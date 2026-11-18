import uuid

from fastapi import APIRouter, status

from app.api.deps import AdminContext, DbSession, StaffContext
from app.modules.businesses.service import get_public_business
from app.modules.service_catalog import service
from app.modules.service_catalog.schemas import (
    ServiceCreate,
    ServicePublic,
    ServiceRead,
    ServiceUpdate,
)

router = APIRouter(prefix="/businesses/{business_id}/services", tags=["services"])
public_router = APIRouter(prefix="/public/businesses/{business_id}/services", tags=["public"])


@router.get("", response_model=list[ServiceRead])
def list_services(ctx: StaffContext, db: DbSession):
    return service.list_services(db, ctx.business.id)


@router.post("", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(data: ServiceCreate, ctx: AdminContext, db: DbSession):
    return service.create_service(db, ctx.business.id, data)


@router.get("/{service_id}", response_model=ServiceRead)
def get_service(service_id: uuid.UUID, ctx: StaffContext, db: DbSession):
    return service.get_service(db, ctx.business.id, service_id)


@router.patch("/{service_id}", response_model=ServiceRead)
def update_service(service_id: uuid.UUID, data: ServiceUpdate, ctx: AdminContext, db: DbSession):
    """Set `is_active=false` to stop new bookings; existing appointments are unaffected."""
    return service.update_service(db, ctx.business.id, service_id, data)


@public_router.get("", response_model=list[ServicePublic])
def list_public_services(business_id: uuid.UUID, db: DbSession):
    get_public_business(db, business_id)  # 404 unless ACTIVE (not cached: status must be live)
    return service.list_public_services_cached(db, business_id)

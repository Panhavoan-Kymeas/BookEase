import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AdminContext, CurrentUser, DbSession, OwnerContext, StaffContext
from app.core.pagination import Page, PageParams, page_params
from app.modules.businesses import service
from app.modules.businesses.schemas import (
    BusinessCreate,
    BusinessPublic,
    BusinessRead,
    BusinessUpdate,
    MemberRead,
    MemberRoleUpdate,
)

router = APIRouter(prefix="/businesses", tags=["businesses"])
public_router = APIRouter(prefix="/public/businesses", tags=["public"])


@router.post("", response_model=BusinessRead, status_code=status.HTTP_201_CREATED)
def create_business(data: BusinessCreate, user: CurrentUser, db: DbSession):
    """Create a business. The caller becomes its OWNER."""
    return service.create_business(db, user, data)


@router.get("/{business_id}", response_model=BusinessRead)
def get_business(ctx: StaffContext):
    return ctx.business


@router.patch("/{business_id}", response_model=BusinessRead)
def update_business(data: BusinessUpdate, ctx: AdminContext, db: DbSession):
    return service.update_business(db, ctx.business, data)


@router.get("/{business_id}/members", response_model=list[MemberRead])
def list_members(ctx: AdminContext, db: DbSession):
    return service.list_members(db, ctx.business.id)


@router.patch("/{business_id}/members/{member_id}", response_model=MemberRead)
def change_member_role(
    member_id: uuid.UUID, data: MemberRoleUpdate, ctx: OwnerContext, db: DbSession
):
    return service.change_member_role(db, ctx.business.id, member_id, data.role)


@router.delete("/{business_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(member_id: uuid.UUID, ctx: OwnerContext, db: DbSession) -> None:
    service.remove_member(db, ctx.business.id, member_id)


@public_router.get("", response_model=Page[BusinessPublic])
def discover_businesses(
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    q: Annotated[str | None, Query(max_length=100, description="Search by name")] = None,
    city: Annotated[str | None, Query(max_length=100)] = None,
):
    items, total = service.list_public_businesses(db, params, q=q, city=city)
    return Page(items=items, total=total, limit=params.limit, offset=params.offset)


@public_router.get("/{business_id}", response_model=BusinessPublic)
def get_public_business(business_id: uuid.UUID, db: DbSession):
    return service.get_public_business(db, business_id)

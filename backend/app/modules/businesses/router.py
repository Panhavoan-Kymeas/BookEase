import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import AdminContext, CurrentUser, DbSession, OwnerContext, StaffContext
from app.core.pagination import Page, PageParams, page_params
from app.modules.businesses import invitations, service
from app.modules.businesses.models import BusinessInvitation
from app.modules.businesses.schemas import (
    BusinessCreate,
    BusinessPublic,
    BusinessRead,
    BusinessUpdate,
    InvitationAccept,
    InvitationCreate,
    InvitationCreated,
    InvitationRead,
    MemberRead,
    MemberRoleUpdate,
)

router = APIRouter(prefix="/businesses", tags=["businesses"])
public_router = APIRouter(prefix="/public/businesses", tags=["public"])
invitations_router = APIRouter(prefix="/invitations", tags=["invitations"])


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
    return service.get_public_business_cached(db, business_id)


def _invitation_read(invitation: BusinessInvitation) -> InvitationRead:
    return InvitationRead(
        id=invitation.id,
        email=invitation.email,
        role=invitation.role,
        employee_id=invitation.employee_id,
        status=invitations.status_of(invitation),
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
    )


@router.post(
    "/{business_id}/invitations",
    response_model=InvitationCreated,
    status_code=status.HTTP_201_CREATED,
)
def create_invitation(data: InvitationCreate, ctx: AdminContext, db: DbSession):
    """Invite by email (ADMIN invites STAFF; OWNER may also invite ADMIN). The response contains
    the one-time token; emailing it is added with notifications in Phase 5."""
    invitation, token = invitations.create_invitation(
        db, ctx, data.email, data.role, data.employee_id
    )
    return InvitationCreated(**_invitation_read(invitation).model_dump(), token=token)


@router.get("/{business_id}/invitations", response_model=list[InvitationRead])
def list_invitations(ctx: AdminContext, db: DbSession):
    return [_invitation_read(i) for i in invitations.list_invitations(db, ctx.business.id)]


@router.delete("/{business_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(invitation_id: uuid.UUID, ctx: AdminContext, db: DbSession) -> None:
    invitations.revoke_invitation(db, ctx.business.id, invitation_id)


@invitations_router.post("/accept", response_model=MemberRead)
def accept_invitation(data: InvitationAccept, user: CurrentUser, db: DbSession):
    """Accept as the logged-in user; the account email must match the invited email."""
    member = invitations.accept_invitation(db, user, data.token)
    return MemberRead(
        id=member.id,
        role=member.role,
        created_at=member.created_at,
        user={"id": user.id, "full_name": user.full_name, "email": user.email},
    )

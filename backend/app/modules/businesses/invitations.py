"""Invitations: owners/admins invite people by email; the invitee accepts with a one-time token."""

import logging
import uuid
from datetime import timedelta
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import BusinessContext
from app.core import clock
from app.core.config import get_settings
from app.core.errors import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from app.core.security import generate_opaque_token, hash_token
from app.modules.businesses.models import BusinessInvitation, BusinessMember, MemberRole
from app.modules.employees.models import Employee
from app.modules.employees.service import get_employee
from app.modules.notifications import service as notifications
from app.modules.notifications.models import NotificationType
from app.modules.users.models import User

logger = logging.getLogger(__name__)

INVITATION_TTL = timedelta(days=7)


class InvitationStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


def status_of(invitation: BusinessInvitation) -> InvitationStatus:
    if invitation.accepted_at is not None:
        return InvitationStatus.ACCEPTED
    if invitation.revoked_at is not None:
        return InvitationStatus.REVOKED
    if invitation.expires_at <= clock.now():
        return InvitationStatus.EXPIRED
    return InvitationStatus.PENDING


def create_invitation(
    db: Session, ctx: BusinessContext, email: str, role: MemberRole, employee_id: uuid.UUID | None
) -> tuple[BusinessInvitation, str]:
    if role is MemberRole.OWNER:
        raise BusinessRuleError(
            "Owners cannot be invited; promote an existing member instead.",
            code="INVALID_INVITATION_ROLE",
        )
    if role is MemberRole.ADMIN and ctx.role is not MemberRole.OWNER:
        raise ForbiddenError("Only owners can invite admins.")
    if employee_id is not None:
        employee = get_employee(db, ctx.business.id, employee_id)
        if employee.user_id is not None:
            raise ConflictError(
                "This employee is already linked to an account.", code="EMPLOYEE_ALREADY_LINKED"
            )

    already_member = db.scalar(
        select(BusinessMember.id)
        .join(User, User.id == BusinessMember.user_id)
        .where(BusinessMember.business_id == ctx.business.id, User.email == email)
    )
    if already_member:
        raise ConflictError("This person is already a member.", code="ALREADY_MEMBER")

    # An expired-but-open invitation would block the partial unique index: close it first.
    for stale in db.scalars(
        select(BusinessInvitation).where(
            BusinessInvitation.business_id == ctx.business.id,
            BusinessInvitation.email == email,
            BusinessInvitation.accepted_at.is_(None),
            BusinessInvitation.revoked_at.is_(None),
        )
    ):
        if status_of(stale) is InvitationStatus.EXPIRED:
            stale.revoked_at = clock.now()

    token = generate_opaque_token()
    invitation = BusinessInvitation(
        business_id=ctx.business.id,
        email=email,
        role=role,
        employee_id=employee_id,
        token_hash=hash_token(token),
        invited_by_user_id=ctx.user.id,
        expires_at=clock.now() + INVITATION_TTL,
    )
    db.add(invitation)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "An open invitation already exists for this email.", code="INVITATION_EXISTS"
        ) from exc
    notifications.queue(
        db,
        business_id=ctx.business.id,
        type_=NotificationType.INVITATION,
        recipient=email,
        payload={
            "business": ctx.business.name,
            "inviter": ctx.user.full_name,
            "role": role.value.lower(),
            "expires": f"{invitation.expires_at:%d %b %Y %H:%M} UTC",
            # Contains the one-time token; replaced once the email is sent.
            "url": f"{get_settings().frontend_url}/invitations/accept?token={token}",
        },
        dedupe_key=f"invitation:{invitation.id}",
    )
    db.commit()
    logger.info(
        "invitation.created",
        extra={"business_id": str(ctx.business.id), "invitation_id": str(invitation.id)},
    )
    return invitation, token


def list_invitations(db: Session, business_id: uuid.UUID) -> list[BusinessInvitation]:
    return list(
        db.scalars(
            select(BusinessInvitation)
            .where(BusinessInvitation.business_id == business_id)
            .order_by(BusinessInvitation.created_at.desc())
        )
    )


def revoke_invitation(db: Session, business_id: uuid.UUID, invitation_id: uuid.UUID) -> None:
    invitation = db.scalar(
        select(BusinessInvitation)
        .where(
            BusinessInvitation.id == invitation_id, BusinessInvitation.business_id == business_id
        )
        .with_for_update()
    )
    if invitation is None:
        raise NotFoundError("Invitation not found.")
    if status_of(invitation) is not InvitationStatus.PENDING:
        raise ConflictError("Only pending invitations can be revoked.", code="INVITATION_CLOSED")
    invitation.revoked_at = clock.now()
    db.commit()


def accept_invitation(db: Session, user: User, token: str) -> BusinessMember:
    """One transaction: mark accepted, create membership, link or create the employee profile."""
    invitation = db.scalar(
        select(BusinessInvitation)
        .where(BusinessInvitation.token_hash == hash_token(token))
        .with_for_update()
    )
    if invitation is None or status_of(invitation) is not InvitationStatus.PENDING:
        raise NotFoundError("This invitation is invalid or has expired.", code="INVITATION_INVALID")
    if invitation.email != user.email:
        raise ForbiddenError(
            "This invitation was sent to a different email address.",
            code="INVITATION_EMAIL_MISMATCH",
        )
    if db.scalar(
        select(BusinessMember.id).where(
            BusinessMember.business_id == invitation.business_id, BusinessMember.user_id == user.id
        )
    ):
        raise ConflictError("You are already a member of this business.", code="ALREADY_MEMBER")

    member = BusinessMember(
        business_id=invitation.business_id, user_id=user.id, role=invitation.role
    )
    db.add(member)
    if invitation.employee_id is not None:
        employee = get_employee(db, invitation.business_id, invitation.employee_id, for_update=True)
        if employee.user_id is None:
            employee.user_id = user.id
    elif invitation.role is MemberRole.STAFF:
        # Staff are bookable by default; admins only get a profile if they add one.
        db.add(
            Employee(
                business_id=invitation.business_id,
                user_id=user.id,
                display_name=user.full_name,
                email=user.email,
            )
        )
    invitation.accepted_at = clock.now()
    db.commit()
    logger.info(
        "invitation.accepted",
        extra={"business_id": str(invitation.business_id), "user_id": str(user.id)},
    )
    return member

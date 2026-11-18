"""Authentication and tenant-authorization dependencies.

Every business-scoped route depends on `require_role(...)`, which resolves the caller's membership
in the `business_id` path parameter. Roles are read from the database on each request (never from
the JWT), so role changes and removals take effect immediately.
"""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.errors import ForbiddenError, NotFoundError, UnauthenticatedError
from app.core.security import decode_access_token
from app.modules.businesses.models import Business, BusinessMember, MemberRole
from app.modules.users.models import User

_bearer = HTTPBearer(auto_error=False, description="JWT access token from /auth/login")

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    request: Request,
    db: DbSession,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthenticatedError()
    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthenticatedError("The access token is invalid.", code="INVALID_TOKEN")
    request.state.user_id = str(user.id)  # picked up by the request log
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@dataclass(frozen=True)
class BusinessContext:
    business: Business
    membership: BusinessMember
    user: User

    @property
    def role(self) -> MemberRole:
        return self.membership.role


def require_role(minimum: MemberRole):  # type: ignore[no-untyped-def]
    """Dependency factory: caller must be a member of `business_id` with at least `minimum`."""

    def dependency(business_id: uuid.UUID, user: CurrentUser, db: DbSession) -> BusinessContext:
        membership = db.scalar(
            select(BusinessMember)
            .options(joinedload(BusinessMember.business))
            .where(BusinessMember.business_id == business_id, BusinessMember.user_id == user.id)
        )
        if membership is None:
            # Businesses are publicly listed, so revealing existence via 403 vs 404 leaks nothing.
            if db.get(Business, business_id) is None:
                raise NotFoundError("Business not found.")
            raise ForbiddenError("You are not a member of this business.")
        if not membership.role.at_least(minimum):
            raise ForbiddenError(f"This action requires the {minimum.value} role or higher.")
        return BusinessContext(business=membership.business, membership=membership, user=user)

    return dependency


StaffContext = Annotated[BusinessContext, Depends(require_role(MemberRole.STAFF))]
AdminContext = Annotated[BusinessContext, Depends(require_role(MemberRole.ADMIN))]
OwnerContext = Annotated[BusinessContext, Depends(require_role(MemberRole.OWNER))]

"""Plain factory functions that insert rows directly (faster than going through the API)."""

import itertools
import uuid

from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.modules.businesses.models import Business, BusinessMember, MemberRole
from app.modules.users.models import User

DEFAULT_PASSWORD = "correct-horse-battery"
_counter = itertools.count(1)


def make_user(
    db: Session,
    *,
    email: str | None = None,
    password: str = DEFAULT_PASSWORD,
    full_name: str = "Test User",
    is_active: bool = True,
) -> User:
    n = next(_counter)
    user = User(
        email=(email or f"user{n}@example.com").lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        is_active=is_active,
    )
    db.add(user)
    db.flush()
    return user


def make_business(
    db: Session,
    *,
    owner: User | None = None,
    name: str | None = None,
    timezone: str = "UTC",
    **fields: object,
) -> Business:
    n = next(_counter)
    business = Business(
        id=uuid.uuid4(),
        name=name or f"Business {n}",
        slug=f"business-{n}-{uuid.uuid4().hex[:6]}",
        timezone=timezone,
        **fields,
    )
    db.add(business)
    db.flush()
    if owner is not None:
        add_member(db, business, owner, MemberRole.OWNER)
    return business


def add_member(db: Session, business: Business, user: User, role: MemberRole) -> BusinessMember:
    member = BusinessMember(business_id=business.id, user_id=user.id, role=role)
    db.add(member)
    db.flush()
    return member


def auth_headers(user: User) -> dict[str, str]:
    token, _ = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}

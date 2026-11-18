"""Business registration, settings, memberships, and public discovery."""

import logging
import re
import secrets
import unicodedata
import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core import cache
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.core.pagination import PageParams, paginate
from app.modules.businesses.models import Business, BusinessMember, BusinessStatus, MemberRole
from app.modules.businesses.schemas import BusinessCreate, BusinessPublic, BusinessUpdate
from app.modules.users.models import User

logger = logging.getLogger(__name__)

_SLUG_ATTEMPTS = 3


def _slugify(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_name).strip("-").lower()[:80]
    return slug or "business"


def create_business(db: Session, owner: User, data: BusinessCreate) -> Business:
    """One transaction: the business and its OWNER membership."""
    base_slug = _slugify(data.name)
    slug = base_slug
    if db.scalar(select(Business.id).where(Business.slug == slug)) is not None:
        slug = f"{base_slug}-{secrets.token_hex(3)}"

    for attempt in range(_SLUG_ATTEMPTS):
        business = Business(id=uuid.uuid4(), slug=slug, **data.model_dump())
        db.add(business)
        db.add(BusinessMember(business_id=business.id, user_id=owner.id, role=MemberRole.OWNER))
        try:
            db.commit()
            break
        except IntegrityError:
            # Only the slug can collide (concurrent creation with the same name): retry.
            db.rollback()
            if attempt == _SLUG_ATTEMPTS - 1:
                raise
            slug = f"{base_slug}-{secrets.token_hex(3)}"

    logger.info(
        "business.created", extra={"business_id": str(business.id), "user_id": str(owner.id)}
    )
    return business


def update_business(db: Session, business: Business, data: BusinessUpdate) -> Business:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(business, field, value)
    cache.invalidate_availability(db, business.id)
    db.commit()
    logger.info("business.updated", extra={"business_id": str(business.id)})
    return business


# --- Public discovery ---------------------------------------------------------------------


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_public_businesses(
    db: Session, params: PageParams, q: str | None = None, city: str | None = None
) -> tuple[list[Business], int]:
    stmt: Select[tuple[Business]] = select(Business).where(Business.status == BusinessStatus.ACTIVE)
    if q:
        stmt = stmt.where(Business.name.ilike(f"%{_escape_like(q)}%", escape="\\"))
    if city:
        stmt = stmt.where(func.lower(Business.city) == city.lower())
    return paginate(db, stmt.order_by(Business.name, Business.id), params)


def get_public_business(db: Session, business_id: uuid.UUID) -> Business:
    business = db.get(Business, business_id)
    if business is None or business.status != BusinessStatus.ACTIVE:
        raise NotFoundError("Business not found.")
    return business


def get_public_business_cached(db: Session, business_id: uuid.UUID) -> dict:  # type: ignore[type-arg]
    """Public profile as JSON, cached 10 min; invalidated after commit of a business update."""
    return cache.cached_public(  # type: ignore[no-any-return]
        business_id,
        "profile",
        cache.PUBLIC_TTL_SECONDS,
        lambda: BusinessPublic.model_validate(get_public_business(db, business_id)).model_dump(
            mode="json"
        ),
    )


# --- Memberships --------------------------------------------------------------------------


def list_my_businesses(db: Session, user: User) -> list[BusinessMember]:
    return list(
        db.scalars(
            select(BusinessMember)
            .options(joinedload(BusinessMember.business))
            .join(BusinessMember.business)
            .where(BusinessMember.user_id == user.id)
            .order_by(Business.name)
        )
    )


def list_members(db: Session, business_id: uuid.UUID) -> list[BusinessMember]:
    return list(
        db.scalars(
            select(BusinessMember)
            .options(joinedload(BusinessMember.user))
            .where(BusinessMember.business_id == business_id)
            .order_by(BusinessMember.created_at)
        )
    )


def _lock_business(db: Session, business_id: uuid.UUID) -> None:
    """Serializes membership changes per business so the last-owner rule cannot be raced."""
    db.execute(select(Business.id).where(Business.id == business_id).with_for_update())


def _get_member_for_update(
    db: Session, business_id: uuid.UUID, member_id: uuid.UUID
) -> BusinessMember:
    _lock_business(db, business_id)
    member = db.scalar(
        select(BusinessMember)
        .options(joinedload(BusinessMember.user))
        .where(BusinessMember.id == member_id, BusinessMember.business_id == business_id)
    )
    if member is None:
        raise NotFoundError("Member not found.")
    return member


def _ensure_another_owner(db: Session, business_id: uuid.UUID) -> None:
    owners = db.scalar(
        select(func.count())
        .select_from(BusinessMember)
        .where(BusinessMember.business_id == business_id, BusinessMember.role == MemberRole.OWNER)
    )
    if (owners or 0) <= 1:
        raise ConflictError("A business must keep at least one owner.", code="LAST_OWNER")


def change_member_role(
    db: Session, business_id: uuid.UUID, member_id: uuid.UUID, role: MemberRole
) -> BusinessMember:
    member = _get_member_for_update(db, business_id, member_id)
    if member.role == MemberRole.OWNER and role != MemberRole.OWNER:
        _ensure_another_owner(db, business_id)
    member.role = role
    db.commit()
    logger.info(
        "business.member_role_changed",
        extra={"business_id": str(business_id), "member_id": str(member_id), "role": role.value},
    )
    return member


def remove_member(db: Session, business_id: uuid.UUID, member_id: uuid.UUID) -> None:
    member = _get_member_for_update(db, business_id, member_id)
    if member.role == MemberRole.OWNER:
        _ensure_another_owner(db, business_id)
    db.delete(member)
    db.commit()
    logger.info(
        "business.member_removed",
        extra={"business_id": str(business_id), "member_id": str(member_id)},
    )


def ensure_business_active(business: Business) -> None:
    if business.status != BusinessStatus.ACTIVE:
        raise BusinessRuleError(
            "This business is not accepting bookings.", code="BUSINESS_INACTIVE"
        )

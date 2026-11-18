"""Registration, login and refresh-token lifecycle."""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.core.errors import ConflictError, UnauthenticatedError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.modules.auth.models import RefreshToken
from app.modules.auth.schemas import RegisterRequest
from app.modules.users.models import User

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    expires_in: int
    refresh_token: str


def _invalid_refresh() -> UnauthenticatedError:
    return UnauthenticatedError(
        "The session has expired. Please log in again.", code="INVALID_REFRESH_TOKEN"
    )


def register(db: Session, data: RegisterRequest) -> User:
    if db.scalar(select(User.id).where(User.email == data.email)) is not None:
        raise ConflictError("An account with this email already exists.", code="EMAIL_TAKEN")
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        phone=data.phone,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent registration with the same email
        db.rollback()
        raise ConflictError(
            "An account with this email already exists.", code="EMAIL_TAKEN"
        ) from exc
    logger.info("user.registered", extra={"user_id": str(user.id)})
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    # verify_password runs even when the user does not exist (constant-time-ish behaviour).
    if not verify_password(password, user.password_hash if user else None) or user is None:
        raise UnauthenticatedError("Invalid email or password.", code="INVALID_CREDENTIALS")
    if not user.is_active:
        raise UnauthenticatedError("Invalid email or password.", code="INVALID_CREDENTIALS")
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


def _new_refresh_token(
    db: Session, user_id: uuid.UUID, family_id: uuid.UUID
) -> tuple[RefreshToken, str]:
    plain = generate_opaque_token()
    token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=hash_token(plain),
        family_id=family_id,
        expires_at=clock.now() + timedelta(days=get_settings().refresh_token_ttl_days),
    )
    db.add(token)
    return token, plain


def login(db: Session, email: str, password: str) -> TokenPair:
    user = authenticate(db, email, password)
    _, refresh_plain = _new_refresh_token(db, user.id, family_id=uuid.uuid4())
    db.commit()
    access, expires_in = create_access_token(user.id)
    logger.info("auth.login", extra={"user_id": str(user.id)})
    return TokenPair(access, expires_in, refresh_plain)


def refresh(db: Session, refresh_token: str) -> TokenPair:
    """Rotate a refresh token. Row lock serializes concurrent use of the same token."""
    now = clock.now()
    current = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(refresh_token))
        .with_for_update()
    )
    if current is None:
        raise _invalid_refresh()

    if current.revoked_at is not None:
        # A rotated/revoked token was presented again: assume it was stolen, kill the family.
        _revoke_family(db, current.family_id, now)
        db.commit()
        logger.warning("auth.refresh_token_reuse_detected", extra={"user_id": str(current.user_id)})
        raise _invalid_refresh()

    user = db.get(User, current.user_id)
    if current.expires_at <= now or user is None or not user.is_active:
        raise _invalid_refresh()

    new_token, new_plain = _new_refresh_token(db, current.user_id, current.family_id)
    # Insert the new row before the old one references it (no ORM relationship orders this).
    db.flush()
    current.revoked_at = now
    current.replaced_by_id = new_token.id
    db.commit()
    access, expires_in = create_access_token(current.user_id)
    return TokenPair(access, expires_in, new_plain)


def logout(db: Session, refresh_token: str | None) -> None:
    """Idempotent: unknown or missing tokens are ignored."""
    if not refresh_token:
        return
    token = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
    )
    if token is not None:
        _revoke_family(db, token.family_id, clock.now())
        db.commit()
        logger.info("auth.logout", extra={"user_id": str(token.user_id)})


def revoke_all_refresh_tokens(db: Session, user_id: uuid.UUID) -> None:
    """Caller commits (used inside larger transactions, e.g. password change)."""
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )


def _revoke_family(db: Session, family_id: uuid.UUID, now: datetime) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


def delete_expired_refresh_tokens(db: Session) -> int:
    """Daily cleanup. Only already-expired tokens are removed: they are rejected anyway, while
    revoked-but-unexpired rows must stay so a replayed token is still detected as reuse."""
    result = db.execute(delete(RefreshToken).where(RefreshToken.expires_at < clock.now()))
    db.commit()
    return result.rowcount  # type: ignore[attr-defined, no-any-return]

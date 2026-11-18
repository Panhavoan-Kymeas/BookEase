"""Password hashing (Argon2id), JWT access tokens and opaque-token hashing."""

import hashlib
import secrets
import uuid
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core import clock
from app.core.config import get_settings
from app.core.errors import UnauthenticatedError

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"  # noqa: S105 - token type label, not a secret

_hasher = PasswordHasher()  # argon2id with library defaults (RFC 9106 low-memory profile)
# Verifying against a dummy hash when the user does not exist keeps login timing uniform,
# so response time does not reveal whether an email is registered.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def create_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    """Returns (token, lifetime in seconds). Roles are deliberately NOT embedded (see docs)."""
    settings = get_settings()
    issued_at = clock.now()
    lifetime = timedelta(minutes=settings.access_token_ttl_minutes)
    payload = {
        "sub": str(user_id),
        "type": ACCESS_TOKEN_TYPE,
        "iat": issued_at,
        "exp": issued_at + lifetime,
        "jti": uuid.uuid4().hex,
    }
    token = jwt.encode(payload, settings.secret_key.get_secret_value(), algorithm=JWT_ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> uuid.UUID:
    try:
        payload = jwt.decode(
            token,
            get_settings().secret_key.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise UnauthenticatedError("The access token has expired.", code="TOKEN_EXPIRED") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthenticatedError("The access token is invalid.", code="INVALID_TOKEN") from exc

    if payload.get("type") != ACCESS_TOKEN_TYPE:
        raise UnauthenticatedError("The access token is invalid.", code="INVALID_TOKEN")
    try:
        return uuid.UUID(payload["sub"])
    except (ValueError, TypeError) as exc:
        raise UnauthenticatedError("The access token is invalid.", code="INVALID_TOKEN") from exc


def generate_opaque_token() -> str:
    """256 bits of randomness, URL-safe. Used for refresh and invitation tokens."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """SHA-256 is appropriate here (unlike for passwords): tokens are high-entropy random values."""
    return hashlib.sha256(token.encode()).hexdigest()

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status

from app.api.deps import DbSession
from app.core import rate_limit
from app.core.config import get_settings
from app.core.errors import UnauthenticatedError
from app.modules.auth import service
from app.modules.auth.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.modules.users.schemas import UserRead

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "bookease_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_ttl_days * 24 * 3600,
        httponly=True,  # unreadable by JavaScript (XSS cannot steal it)
        secure=settings.refresh_cookie_secure,
        samesite="strict",  # never sent on cross-site requests (CSRF)
        path=REFRESH_COOKIE_PATH,  # only sent to the auth endpoints
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        REFRESH_COOKIE,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=get_settings().refresh_cookie_secure,
        samesite="strict",
    )


RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit.limit_by_ip("register", 10, 3600))],
)
def register(data: RegisterRequest, db: DbSession):
    return service.register(db, data)


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, response: Response, db: DbSession):
    """Returns an access token and sets the refresh token as an HttpOnly cookie."""
    ip = rate_limit.client_ip(request)
    rate_limit.hit("login:ip", ip, limit=20, window_seconds=60)
    rate_limit.hit("login:ip_email", f"{ip}:{data.email}", limit=5, window_seconds=60)
    pair = service.login(db, data.email, data.password)
    _set_refresh_cookie(response, pair.refresh_token)
    return TokenResponse(access_token=pair.access_token, expires_in=pair.expires_in)


@router.post("/refresh", response_model=TokenResponse)
def refresh(response: Response, db: DbSession, refresh_token: RefreshCookie = None):
    """Rotates the refresh-token cookie and returns a new access token."""
    if not refresh_token:
        raise UnauthenticatedError("No active session.", code="INVALID_REFRESH_TOKEN")
    try:
        pair = service.refresh(db, refresh_token)
    except UnauthenticatedError:
        _clear_refresh_cookie(response)
        raise
    _set_refresh_cookie(response, pair.refresh_token)
    return TokenResponse(access_token=pair.access_token, expires_in=pair.expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, db: DbSession, refresh_token: RefreshCookie = None) -> None:
    service.logout(db, refresh_token)
    _clear_refresh_cookie(response)

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.modules.users.schemas import (
    PASSWORD_MAX_LENGTH,
    NormalizedEmail,
    Password,
    PersonName,
    Phone,
)


class RegisterRequest(BaseModel):
    email: NormalizedEmail
    password: Password
    full_name: PersonName
    phone: Phone | None = None


class LoginRequest(BaseModel):
    email: NormalizedEmail
    password: Annotated[str, Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - OAuth2 token type, not a secret
    expires_in: int = Field(description="Access token lifetime in seconds")

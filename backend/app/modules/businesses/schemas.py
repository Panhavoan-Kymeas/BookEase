import uuid
from datetime import datetime
from functools import lru_cache
from typing import Annotated, Self
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    StringConstraints,
    model_validator,
)

from app.modules.businesses.models import SLOT_INTERVALS, BusinessStatus, MemberRole
from app.modules.users.schemas import NormalizedEmail, Phone


@lru_cache
def _timezones() -> frozenset[str]:
    return frozenset(available_timezones())


def _validate_timezone(value: str) -> str:
    if value not in _timezones():
        raise ValueError("must be a valid IANA timezone, e.g. 'Europe/Berlin'")
    return value


def _validate_slot_interval(value: int) -> int:
    if value not in SLOT_INTERVALS:
        raise ValueError(f"must be one of {', '.join(map(str, SLOT_INTERVALS))}")
    return value


Text200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Timezone = Annotated[str, StringConstraints(max_length=64), AfterValidator(_validate_timezone)]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Country = Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z]{2}$")]
PostalCode = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)]
Website = Annotated[HttpUrl, AfterValidator(str)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class _BusinessProfileFields(BaseModel):
    description: Description | None = None
    address_line1: Text200 | None = None
    address_line2: Text200 | None = None
    city: Text100 | None = None
    region: Text100 | None = None
    postal_code: PostalCode | None = None
    country: Country | None = None
    phone: Phone | None = None
    email: EmailStr | None = None
    website: Website | None = None


class BusinessCreate(_BusinessProfileFields):
    name: Text200
    timezone: Timezone
    currency: Currency = "USD"


class BusinessUpdate(_BusinessProfileFields):
    """PATCH semantics: only provided fields change. Required columns cannot be set to null."""

    name: Text200 | None = None
    timezone: Timezone | None = None
    currency: Currency | None = None
    status: BusinessStatus | None = None
    booking_min_notice_minutes: Annotated[int, Field(ge=0, le=60 * 24 * 30)] | None = None
    booking_max_advance_days: Annotated[int, Field(ge=1, le=365)] | None = None
    slot_interval_minutes: Annotated[int, AfterValidator(_validate_slot_interval)] | None = None
    cancellation_notice_minutes: Annotated[int, Field(ge=0, le=60 * 24 * 30)] | None = None
    auto_confirm_bookings: bool | None = None

    _NOT_NULLABLE = (
        "name",
        "timezone",
        "currency",
        "status",
        "booking_min_notice_minutes",
        "booking_max_advance_days",
        "slot_interval_minutes",
        "cancellation_notice_minutes",
        "auto_confirm_bookings",
    )

    @model_validator(mode="after")
    def _reject_null_for_required(self) -> Self:
        for field in self._NOT_NULLABLE:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"'{field}' cannot be null")
        return self


class BusinessPublic(BaseModel):
    """What anonymous visitors may see."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    address_line1: str | None
    address_line2: str | None
    city: str | None
    region: str | None
    postal_code: str | None
    country: str | None
    phone: str | None
    email: str | None
    website: str | None
    timezone: str
    currency: str


class BusinessRead(BusinessPublic):
    """Full representation for members, including settings."""

    status: BusinessStatus
    booking_min_notice_minutes: int
    booking_max_advance_days: int
    slot_interval_minutes: int
    cancellation_notice_minutes: int
    auto_confirm_bookings: bool
    created_at: datetime
    updated_at: datetime


class BusinessSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    city: str | None
    country: str | None
    timezone: str
    status: BusinessStatus


class MyBusiness(BaseModel):
    business: BusinessSummary
    role: MemberRole


class MemberUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    email: str


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: MemberRole
    created_at: datetime
    user: MemberUser


class MemberRoleUpdate(BaseModel):
    role: MemberRole


class InvitationCreate(BaseModel):
    email: NormalizedEmail
    role: MemberRole = MemberRole.STAFF
    employee_id: uuid.UUID | None = Field(
        default=None, description="Link the invitee to this existing employee profile"
    )


class InvitationRead(BaseModel):
    id: uuid.UUID
    email: str
    role: MemberRole
    employee_id: uuid.UUID | None
    status: str
    expires_at: datetime
    created_at: datetime


class InvitationCreated(InvitationRead):
    token: str = Field(
        description="Shown once. Share the accept link; it is not stored in "
        "plain text and cannot be retrieved again."
    )


class InvitationAccept(BaseModel):
    token: Annotated[str, StringConstraints(min_length=10, max_length=200)]

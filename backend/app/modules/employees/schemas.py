import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from app.modules.users.schemas import Phone

DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Bio = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class EmployeeCreate(BaseModel):
    display_name: DisplayName
    email: EmailStr | None = None
    phone: Phone | None = None
    bio: Bio | None = None
    user_id: uuid.UUID | None = None  # link to an existing member of this business


class EmployeeUpdate(BaseModel):
    display_name: DisplayName | None = None
    email: EmailStr | None = None
    phone: Phone | None = None
    bio: Bio | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _required_not_null(self) -> Self:
        for field in ("display_name", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"'{field}' cannot be null")
        return self


class EmployeeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    user_id: uuid.UUID | None
    display_name: str
    email: str | None
    phone: str | None
    bio: str | None
    is_active: bool
    service_ids: list[uuid.UUID]
    created_at: datetime
    # Only set in the response to a deactivation: active (PENDING/CONFIRMED) appointments that still
    # start in the future and need to be reassigned or cancelled by the business.
    active_future_appointments: int | None = None


class EmployeePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    bio: str | None


class EmployeeServicesUpdate(BaseModel):
    service_ids: Annotated[list[uuid.UUID], Field(max_length=500)]

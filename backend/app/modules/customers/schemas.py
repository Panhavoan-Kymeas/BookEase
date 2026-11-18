import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    full_name: str
    email: str | None
    phone: str | None
    notes: str | None
    created_at: datetime


class CustomerUpdate(BaseModel):
    """Staff may edit internal notes and contact details of the business's own record."""

    full_name: str | None = Field(None, min_length=1, max_length=200)
    phone: str | None = Field(None, max_length=32)
    notes: str | None = Field(None, max_length=5000)


class CustomerCreate(BaseModel):
    """Walk-in / phone customer without an account. If they later register with the same email
    and book online, their account is linked to this record."""

    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=32)
    notes: str | None = Field(None, max_length=5000)

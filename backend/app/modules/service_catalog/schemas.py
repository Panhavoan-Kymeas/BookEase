import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]
Duration = Annotated[int, Field(ge=5, le=1440, description="Minutes")]
Buffer = Annotated[int, Field(ge=0, le=240, description="Minutes blocked after the service")]
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=10, decimal_places=2),
    AfterValidator(lambda value: value.quantize(Decimal("0.01"))),
]


class ServiceCreate(BaseModel):
    name: Name
    description: Description | None = None
    duration_minutes: Duration
    buffer_minutes: Buffer = 0
    price: Price
    is_active: bool = True


class ServiceUpdate(BaseModel):
    name: Name | None = None
    description: Description | None = None
    duration_minutes: Duration | None = None
    buffer_minutes: Buffer | None = None
    price: Price | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _required_not_null(self) -> Self:
        for field in ("name", "duration_minutes", "buffer_minutes", "price", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"'{field}' cannot be null")
        return self


class ServicePublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    duration_minutes: int
    price: Decimal  # serialized as a decimal string, e.g. "15.00"


class ServiceRead(ServicePublic):
    business_id: uuid.UUID
    buffer_minutes: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

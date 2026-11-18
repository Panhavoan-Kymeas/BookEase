import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from app.modules.payments.models import PaymentStatus

MoneyStr = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]


class PaymentCreate(BaseModel):
    appointment_id: uuid.UUID
    card_token: str = Field(
        min_length=1, max_length=64, description="Simulated: `tok_success` or `tok_decline`."
    )


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    appointment_id: uuid.UUID
    amount: MoneyStr
    currency: str
    status: PaymentStatus
    method: str
    failure_reason: str | None
    provider_reference: str
    refunded_at: datetime | None
    created_at: datetime

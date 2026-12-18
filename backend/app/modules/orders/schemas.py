from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, field_validator
from uuid import UUID

from app.modules.tickets.schemas import TicketDetailResponse

class OrderCreate(BaseModel):
    event_id: int = Field(gt=0)
    seat_ids: list[int] = Field(min_length=1)
    buyer_name: str = Field(min_length=2, max_length=150)
    buyer_email: EmailStr

    @field_validator("seat_ids")
    @classmethod
    def validate_seat_ids(cls, seat_ids: list[int]) -> list[int]:
        if any(seat_id <= 0 for seat_id in seat_ids):
            raise ValueError("Seat IDs must be positive")

        if len(seat_ids) != len(set(seat_ids)):
            raise ValueError("Duplicate seat IDs are not allowed")

        return seat_ids

    @field_validator("buyer_name")
    @classmethod
    def normalize_buyer_name(cls, value: str) -> str:
        value = value.strip()

        if len(value) < 2:
            raise ValueError("Buyer name must contain at least 2 characters")

        return value

class OrderResponse(BaseModel):
    id: UUID
    code: str
    event_id: int
    buyer_name: str
    buyer_email: EmailStr
    total_cents: int
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}

class OrderConfirmationResponse(BaseModel):
    order: OrderResponse
    tickets: list[TicketDetailResponse]

class OrderLookupResponse(BaseModel):
    order: OrderResponse
    tickets: list[TicketDetailResponse]
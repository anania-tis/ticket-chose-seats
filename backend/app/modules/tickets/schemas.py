
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class TicketResponse(BaseModel):
    id: UUID
    code: str
    order_id: UUID
    seat_id: int
    price_cents: int
    created_at: datetime

    model_config = {"from_attributes": True}


class TicketDetailResponse(BaseModel):
    id: UUID
    code: str
    qr_code: str

    event_name: str
    event_date: datetime
    venue: str

    sector: str
    row: str
    seat_number: int

    price_cents: int
    buyer_name: str
    created_at: datetime

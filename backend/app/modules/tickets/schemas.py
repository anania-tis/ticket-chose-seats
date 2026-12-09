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
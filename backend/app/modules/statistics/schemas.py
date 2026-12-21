
from pydantic import BaseModel


class EventStatisticsResponse(BaseModel):
    event_id: int
    total_seats: int
    sold_seats: int
    available_seats: int
    blocked_seats: int
    revenue_cents: int

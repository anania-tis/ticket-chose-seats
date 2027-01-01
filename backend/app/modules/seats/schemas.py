
from typing import Any

from pydantic import BaseModel


class SeatResponse(BaseModel):
    id: int
    number: int
    status: str


class SeatRowResponse(BaseModel):
    row: str
    seats: list[SeatResponse]


class SectorSeatsResponse(BaseModel):
    sector_id: int
    rows: list[SeatRowResponse]


class SeatMapSeatResponse(BaseModel):
    id: int
    number: int
    status: str
    price_cents: int
    geometry: dict[str, Any] | None = None


class SeatMapRowResponse(BaseModel):
    row: str
    sort_order: int | None = None
    geometry: dict[str, Any] | None = None
    seats: list[SeatMapSeatResponse]


class SeatMapSectorResponse(BaseModel):
    id: int
    event_id: int
    name: str
    code: str | None = None
    tier: str | None = None
    sort_order: int
    surface_id: int | None = None
    geometry: dict[str, Any] | None = None
    price_cents: int | None = None
    price_min_cents: int | None = None
    price_max_cents: int | None = None
    rows: list[SeatMapRowResponse]


class SeatMapSurfaceResponse(BaseModel):
    id: int
    name: str
    sort_order: int
    geometry: dict[str, Any]


class SeatMapVenueResponse(BaseModel):
    id: int
    name: str
    map_type: str | None = None
    canvas_width: int
    canvas_height: int
    coordinate_system: str
    court_geometry: dict[str, Any]
    surfaces: list[SeatMapSurfaceResponse]


class EventSeatMapResponse(BaseModel):
    event_id: int
    venue: SeatMapVenueResponse | None = None
    sectors: list[SeatMapSectorResponse]

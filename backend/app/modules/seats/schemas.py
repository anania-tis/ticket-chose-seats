from pydantic import BaseModel


class SeatResponse(BaseModel):
    number: int
    status: str


class SeatRowResponse(BaseModel):
    row: str
    seats: list[SeatResponse]


class SectorSeatsResponse(BaseModel):
    sector_id: int
    rows: list[SeatRowResponse]
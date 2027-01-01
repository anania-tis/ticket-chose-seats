
from pydantic import BaseModel, Field, field_validator


class SectorCreate(BaseModel):
    event_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=100)
    price_cents: int = Field(ge=0)
    rows: list[str] = Field(min_length=1)
    seats_per_row: int = Field(gt=0)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Sector name cannot be empty")

        return value

    @field_validator("rows")
    @classmethod
    def validate_rows(cls, rows: list[str]) -> list[str]:
        normalized_rows = [row.strip().upper() for row in rows]

        if any(not row or len(row) > 5 for row in normalized_rows):
            raise ValueError("Each row must contain between 1 and 5 characters")

        if len(normalized_rows) != len(set(normalized_rows)):
            raise ValueError("Rows must be unique")

        return normalized_rows


class SectorResponse(BaseModel):
    id: int
    event_id: int
    name: str
    price_cents: int
    price_min_cents: int | None = None
    price_max_cents: int | None = None
    code: str | None = None
    tier: str | None = None
    geometry: dict | None = None

    model_config = {"from_attributes": True}


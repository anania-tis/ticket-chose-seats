from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TemplateCategory = Literal[
    "football",
    "basketball",
    "concert",
    "theatre",
    "other",
]


class SeatTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: int = Field(gt=0)
    x: float | None = None
    y: float | None = None
    type: str = "standard"


class RowTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=5)
    seats: list[SeatTemplate] = Field(min_length=1)

    @field_validator("label")
    @classmethod
    def normalize_label(cls, value: str) -> str:
        value = value.strip().upper()
        if not value:
            raise ValueError("A fila não pode estar vazia.")
        return value


class SectorTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    price_cents: int = Field(default=0, ge=0)
    # Coordenadas visuais do centro do sector no mapa (viewBox 0..1000 x 0..700).
    x: float | None = None
    y: float | None = None
    rotation: float = 0
    rows: list[RowTemplate] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O nome do sector não pode estar vazio.")
        return value


class LayoutTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    venue_id: str
    version: int = Field(ge=1)
    # Obrigatório apenas em layouts novos; layouts antigos podem omitir.
    category: TemplateCategory | None = None
    sectors: list[SectorTemplate] = Field(min_length=1)


class VenueSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    category: str
    sport: str | None = None


class LayoutSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    name: str
    venue_id: str
    version: int
    category: str | None = None
    sector_count: int = 0
    seat_count: int = 0


class CustomTemplateSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    category: str
    venue_id: str | None = None
    sector_count: int = 0
    seat_count: int = 0
    updated_at: str | None = None


class ApplyTemplateRequest(BaseModel):
    event_id: int = Field(gt=0)


class CustomTemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=150)
    category: TemplateCategory
    venue_id: str | None = None
    sectors: list[SectorTemplate] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("O nome do template não pode estar vazio.")
        return value

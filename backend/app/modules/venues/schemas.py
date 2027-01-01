from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class VenueTemplateIdentityCreate(BaseModel):
    key: str = Field(
        min_length=3,
        max_length=80,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    )


class VenueTemplateVersionWrite(BaseModel):
    schema_version: str = Field(min_length=1, max_length=20)
    document: dict[str, Any]


class VenueTemplateVersionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    template_id: int
    template_key: str
    version_number: int
    schema_version: str
    status: str
    name: str | None
    description: str | None
    created_at: datetime
    validated_at: datetime | None
    published_at: datetime | None
    created_by_admin_id: int | None


class VenueTemplateVersionResponse(VenueTemplateVersionSummary):
    document: dict[str, Any]


class VenueTemplateVersionedIdentityResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    created_at: datetime
    latest_version: VenueTemplateVersionSummary | None


class VenueSectorGroupCreate(BaseModel):
    code_prefix: str = Field(min_length=1, max_length=8)
    name_prefix: str = Field(min_length=1, max_length=80)
    tier: Literal["lower", "middle", "upper", "vip"]
    count: int = Field(ge=1, le=32)
    row_count: int = Field(ge=1, le=26)
    seats_per_row: int = Field(ge=1, le=64)
    price_cents: int = Field(ge=0)

    @field_validator("code_prefix")
    @classmethod
    def normalize_code_prefix(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("O prefixo do código é obrigatório.")
        return normalized

    @field_validator("name_prefix")
    @classmethod
    def normalize_name_prefix(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("O nome do sector é obrigatório.")
        return normalized


class VenueTemplateCreate(BaseModel):
    key: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=40)
    description: str | None = Field(default=None, max_length=255)
    map_type: str = Field(min_length=2, max_length=40)
    canvas_width: int = Field(default=1200, ge=600, le=3000)
    canvas_height: int = Field(default=900, ge=400, le=2000)
    sector_groups: list[VenueSectorGroupCreate] = Field(min_length=1, max_length=8)

    @field_validator("name", "category", "map_type")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Este campo é obrigatório.")
        return normalized

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_group_codes(self):
        prefixes = [group.code_prefix for group in self.sector_groups]
        if len(prefixes) != len(set(prefixes)):
            raise ValueError("Os prefixos dos grupos de sectores devem ser únicos.")
        capacity = sum(
            group.count * group.row_count * group.seats_per_row
            for group in self.sector_groups
        )
        if capacity > 100_000:
            raise ValueError("A capacidade máxima de um template é 100 000 lugares.")
        return self

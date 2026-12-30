from datetime import timezone

from pydantic import AwareDatetime, BaseModel, Field, field_validator

class EventBase(BaseModel):
    name: str
    venue: str
    description: str | None = None
    starts_at: AwareDatetime
    image_url: str | None = None
    template_key: str = "classic-seating"
    template_version_id: int | None = Field(default=None, gt=0)

    @field_validator("starts_at")
    @classmethod
    def normalize_starts_at(cls, value: AwareDatetime) -> AwareDatetime:
        return value.astimezone(timezone.utc)

class EventCreate(EventBase):
    pass

class EventResponse(EventBase):
    id: int
    venue_id: int | None = None
    template_category: str | None = None
    map_type: str | None = None

    model_config = {"from_attributes": True}

class EventUpdate(EventBase):
    pass

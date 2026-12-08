from pydantic import BaseModel

class EventCreate(BaseModel):

    name: str
    venue: str
    description: str | None = None

class EventResponse(BaseModel):
    id: int
    name: str
    venue: str
    description: str | None

    model_config = {"from_attributes": True}

class EventUpdate(BaseModel):
    name: str
    venue: str
    description: str | None = None
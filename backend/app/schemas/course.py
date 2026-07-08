from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CourseCreate(BaseModel):
    """Payload for creating a course workspace."""

    name: str = Field(..., min_length=1, max_length=120)
    semester: str | None = Field(default=None, max_length=80)
    description: str | None = None


class CourseRead(BaseModel):
    """Course response with a first-stage material counter."""

    id: int
    name: str
    semester: str | None
    description: str | None
    owner_id: int | None
    material_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

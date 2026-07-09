from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.course import CourseRead


class MaterialRead(BaseModel):
    """Uploaded material metadata returned by the API."""

    id: int
    course_id: int
    filename: str
    original_filename: str
    content_type: str | None
    file_size: int
    storage_path: str
    material_type: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AutoMaterialUploadRead(BaseModel):
    """Response for automatic course recognition and material upload."""

    material: MaterialRead
    course: CourseRead
    course_auto_created: bool
    detected_course_name: str
    match_confidence: str

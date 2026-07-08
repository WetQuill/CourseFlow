import re
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select

from app.api.deps import DatabaseSession
from app.core.config import settings
from app.models.course import Course
from app.models.material import Material
from app.schemas.course import CourseCreate, CourseRead
from app.schemas.material import MaterialRead


router = APIRouter(prefix="/courses", tags=["courses"])

SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9._-]+")
CHUNK_SIZE = 1024 * 1024


def build_course_response(course: Course, material_count: int = 0) -> CourseRead:
    """Convert an ORM course and aggregate count into the public response shape."""

    return CourseRead.model_validate(course).model_copy(update={"material_count": material_count})


def sanitize_filename(filename: str) -> str:
    """Return a filesystem-safe filename while preserving the original extension."""

    original = Path(filename or "upload").name
    safe = SAFE_FILENAME_PATTERN.sub("_", original).strip("._")
    return safe or "upload"


@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseCreate, db: DatabaseSession) -> CourseRead:
    """Create a course workspace. Authentication will attach owner_id later."""

    course_name = payload.name.strip()
    if not course_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course name is required")

    course = Course(
        name=course_name,
        semester=payload.semester.strip() if payload.semester else None,
        description=payload.description.strip() if payload.description else None,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return build_course_response(course)


@router.get("", response_model=list[CourseRead])
def list_courses(db: DatabaseSession) -> list[CourseRead]:
    """List courses with their uploaded material counts."""

    statement = (
        select(Course, func.count(Material.id).label("material_count"))
        .outerjoin(Material, Material.course_id == Course.id)
        .group_by(Course.id)
        .order_by(Course.created_at.desc())
    )
    rows = db.execute(statement).all()
    return [build_course_response(course, material_count) for course, material_count in rows]


@router.post("/{course_id}/materials", response_model=MaterialRead, status_code=status.HTTP_201_CREATED)
async def upload_material(
    course_id: int,
    db: DatabaseSession,
    file: UploadFile = File(...),
    material_type: str | None = Form(default=None),
) -> MaterialRead:
    """Store one course material locally and persist its metadata in PostgreSQL."""

    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    safe_original_name = sanitize_filename(file.filename or "upload")
    unique_name = f"{uuid4().hex}_{safe_original_name}"
    course_upload_dir = settings.resolved_upload_dir / f"course_{course_id}"
    course_upload_dir.mkdir(parents=True, exist_ok=True)
    destination = course_upload_dir / unique_name

    total_size = 0
    size_exceeded = False
    try:
        with destination.open("wb") as output:
            while chunk := await file.read(CHUNK_SIZE):
                total_size += len(chunk)
                if total_size > settings.max_upload_size_bytes:
                    size_exceeded = True
                    break
                output.write(chunk)
    finally:
        await file.close()

    if size_exceeded:
        destination.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_size_mb} MB upload limit",
        )

    if total_size == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")

    material = Material(
        course_id=course.id,
        filename=unique_name,
        original_filename=Path(file.filename or safe_original_name).name,
        content_type=file.content_type,
        file_size=total_size,
        storage_path=str(destination.relative_to(settings.resolved_upload_dir.parent)),
        material_type=material_type.strip() if material_type else None,
    )
    db.add(material)
    db.commit()
    db.refresh(material)
    return material

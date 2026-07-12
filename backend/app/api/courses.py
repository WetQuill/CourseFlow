import re
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.api.deps import DatabaseSession
from app.core.config import settings
from app.models.course import Course
from app.models.material import Material
from app.schemas.course import CourseCreate, CourseRead
from app.schemas.material import AutoMaterialUploadRead, MaterialRead
from app.services.course_catalog import BUILTIN_COURSE_NAMES, CourseMatch, match_course_name, normalize_course_text
from app.services.course_llm_matcher import match_file_llm
from app.services.document_preview import DocumentPreviewError, create_presentation_preview


router = APIRouter(prefix="/courses", tags=["courses"])

SAFE_FILENAME_PATTERN = re.compile(r"[^A-Za-z0-9\u4e00-\u9fff._-]+")
CHUNK_SIZE = 1024 * 1024


def build_course_response(course: Course, material_count: int = 0) -> CourseRead:
    """Convert an ORM course and aggregate count into the public response shape."""

    return CourseRead.model_validate(course).model_copy(update={"material_count": material_count})


def sanitize_filename(filename: str) -> str:
    """Return a filesystem-safe filename while preserving the original extension."""

    original = Path(filename or "upload").name
    safe = SAFE_FILENAME_PATTERN.sub("_", original).strip("._")
    return safe or "upload"


async def store_material_file(
    course: Course,
    db: DatabaseSession,
    file: UploadFile,
    material_type: str | None,
) -> Material:
    """Save an uploaded file under the course folder and persist metadata."""

    safe_original_name = sanitize_filename(file.filename or "upload")
    unique_name = f"{uuid4().hex}_{safe_original_name}"
    course_upload_dir = settings.resolved_upload_dir / f"course_{course.id}"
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
    except Exception:
        destination.unlink(missing_ok=True)
        raise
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
    try:
        db.add(material)
        db.commit()
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise
    db.refresh(material)
    return material


def find_course_by_name(courses: list[Course], course_name: str) -> Course | None:
    """Find a course by normalized name so spacing and punctuation do not duplicate it."""

    target = normalize_course_text(course_name)
    return next((course for course in courses if normalize_course_text(course.name) == target), None)


def get_course_material_count(course_id: int, db: DatabaseSession) -> int:
    """Read the latest material count for a course."""

    return db.scalar(select(func.count(Material.id)).where(Material.course_id == course_id)) or 0


def resolve_material_path(course_id: int, material: Material) -> Path:
    """Resolve one stored material without allowing metadata to escape its course directory."""

    upload_dir = settings.resolved_upload_dir.resolve()
    course_upload_dir = (upload_dir / f"course_{course_id}").resolve()
    try:
        course_upload_dir.relative_to(upload_dir)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material file not found") from error

    candidate = (course_upload_dir / material.filename).resolve()
    try:
        candidate.relative_to(course_upload_dir)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material file not found") from error

    if not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material file not found")
    return candidate


def detect_course_match(filename: str, existing_course_names: list[str]) -> CourseMatch | None:
    """Recognize a course with deterministic rules first, then LLM fallback."""

    return match_course_name(filename, existing_course_names) or match_file_llm(
        filename,
        existing_course_names,
        BUILTIN_COURSE_NAMES,
    )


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


@router.post("/auto-materials", response_model=AutoMaterialUploadRead, status_code=status.HTTP_201_CREATED)
async def upload_material_with_auto_course(
    db: DatabaseSession,
    file: UploadFile = File(...),
    material_type: str | None = Form(default=None),
) -> AutoMaterialUploadRead:
    """Recognize the course from the filename, create it if needed, and store the material."""

    existing_courses = list(db.execute(select(Course).order_by(Course.created_at.desc())).scalars())
    match = detect_course_match(file.filename or "", [course.name for course in existing_courses])
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="文件名和大模型均无法识别课程，请改用指定课程上传或在文件名中包含课程名。",
        )

    course = find_course_by_name(existing_courses, match.name)
    course_auto_created = False
    if course is None:
        course = Course(name=match.name, description="自动识别创建：来自内置课程词库。")
        db.add(course)
        db.commit()
        db.refresh(course)
        course_auto_created = True

    course_id = course.id
    material = await store_material_file(course, db, file, material_type)
    course_count = get_course_material_count(course_id, db)
    db.refresh(course)

    return AutoMaterialUploadRead(
        material=MaterialRead.model_validate(material),
        course=build_course_response(course, course_count),
        course_auto_created=course_auto_created,
        detected_course_name=match.name,
        match_confidence=match.confidence,
    )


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

    material = await store_material_file(course, db, file, material_type)
    db.refresh(course)
    return MaterialRead.model_validate(material)


@router.get("/{course_id}/materials", response_model=list[MaterialRead])
def list_course_materials(course_id: int, db: DatabaseSession) -> list[MaterialRead]:
    """List a course's registered materials, newest uploads first."""

    if db.get(Course, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    statement = (
        select(Material)
        .where(Material.course_id == course_id)
        .order_by(Material.created_at.desc(), Material.id.desc())
    )
    return [MaterialRead.model_validate(material) for material in db.execute(statement).scalars()]


@router.get("/{course_id}/materials/{material_id}/content", response_class=FileResponse)
def read_material_content(
    course_id: int,
    material_id: int,
    db: DatabaseSession,
    download: bool = False,
) -> FileResponse:
    """Open or download one material after enforcing its course boundary."""

    if db.get(Course, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    material = db.scalar(
        select(Material).where(Material.id == material_id, Material.course_id == course_id)
    )
    if material is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found")

    path = resolve_material_path(course_id, material)
    return FileResponse(
        path,
        media_type=material.content_type or "application/octet-stream",
        filename=material.original_filename,
        content_disposition_type="attachment" if download else "inline",
    )


@router.get("/{course_id}/materials/{material_id}/preview", response_class=FileResponse)
def read_material_preview(course_id: int, material_id: int, db: DatabaseSession) -> FileResponse:
    """Return a browser-readable PDF preview for PDFs and PowerPoint files."""

    if db.get(Course, course_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    material = db.scalar(
        select(Material).where(Material.id == material_id, Material.course_id == course_id)
    )
    if material is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Material not found")

    source = resolve_material_path(course_id, material)
    extension = source.suffix.lower()
    if extension == ".pdf":
        preview_path = source
    elif extension in {".ppt", ".pptx"}:
        try:
            preview_path = create_presentation_preview(source)
        except DocumentPreviewError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
    else:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="This material does not have a PDF preview",
        )

    preview_filename = f"{Path(material.original_filename).stem}.pdf"
    return FileResponse(
        preview_path,
        media_type="application/pdf",
        filename=preview_filename,
        content_disposition_type="inline",
    )

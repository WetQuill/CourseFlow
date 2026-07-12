from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from app.core.config import settings


PRESENTATION_EXTENSIONS = {".ppt", ".pptx"}


class DocumentPreviewError(RuntimeError):
    """Raised when a document preview cannot be generated safely."""


def _find_libreoffice_binary() -> str | None:
    configured = settings.libreoffice_binary.strip()
    if configured:
        configured_path = Path(configured).expanduser()
        if configured_path.is_file():
            return str(configured_path)
        discovered = shutil.which(configured)
        if discovered:
            return discovered

    for candidate in (
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        "/usr/bin/libreoffice",
        "/usr/bin/soffice",
    ):
        if Path(candidate).is_file():
            return candidate
    return None


def create_presentation_preview(source: Path) -> Path:
    """Convert a PPT/PPTX file to a cached PDF preview with LibreOffice."""

    source = source.resolve()
    if source.suffix.lower() not in PRESENTATION_EXTENSIONS:
        raise DocumentPreviewError("This file is not a supported presentation")

    preview_dir = source.parent / ".previews"
    preview_path = preview_dir / f"{source.name}.pdf"
    if preview_path.is_file() and preview_path.stat().st_mtime_ns >= source.stat().st_mtime_ns:
        return preview_path

    binary = _find_libreoffice_binary()
    if binary is None:
        raise DocumentPreviewError("LibreOffice is not installed or LIBREOFFICE_BINARY is invalid")

    preview_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="courseflow-preview-", dir=preview_dir) as temporary_dir_name:
        temporary_dir = Path(temporary_dir_name)
        output_dir = temporary_dir / "output"
        profile_dir = temporary_dir / "profile"
        output_dir.mkdir()
        profile_dir.mkdir()
        command = [
            binary,
            "--headless",
            "--nologo",
            "--nodefault",
            "--nofirststartwizard",
            f"-env:UserInstallation={profile_dir.as_uri()}",
            "--convert-to",
            "pdf:impress_pdf_Export",
            "--outdir",
            str(output_dir),
            str(source),
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                check=False,
                text=True,
                timeout=settings.document_preview_timeout_seconds,
            )
        except subprocess.TimeoutExpired as error:
            raise DocumentPreviewError("Presentation conversion timed out") from error
        except OSError as error:
            raise DocumentPreviewError("LibreOffice could not be started") from error

        converted_path = output_dir / f"{source.stem}.pdf"
        if result.returncode != 0 or not converted_path.is_file():
            raise DocumentPreviewError("LibreOffice could not convert this presentation")
        converted_path.replace(preview_path)

    return preview_path

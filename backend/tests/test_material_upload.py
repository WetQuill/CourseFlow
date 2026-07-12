from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from fastapi import HTTPException

from app.api import courses
from app.schemas.material import MaterialRead


class _UploadFile:
    def __init__(self, content: bytes) -> None:
        self.content = content
        self.content_type = "application/pdf"
        self.filename = "notes.pdf"

    async def read(self, _: int) -> bytes:
        content, self.content = self.content, b""
        return content

    async def close(self) -> None:
        pass


class MaterialUploadTests(unittest.TestCase):
    def test_removes_file_and_rolls_back_when_commit_fails(self):
        db = MagicMock()
        db.commit.side_effect = RuntimeError("database unavailable")

        with TemporaryDirectory() as temporary_dir:
            upload_dir = Path(temporary_dir) / "uploads"
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=upload_dir,
            ):
                with self.assertRaisesRegex(RuntimeError, "database unavailable"):
                    asyncio.run(
                        courses.store_material_file(
                            SimpleNamespace(id=1), db, _UploadFile(b"content"), material_type=None
                        )
                    )

            self.assertFalse(any(path.is_file() for path in upload_dir.rglob("*")))
        db.rollback.assert_called_once()

    def test_upload_material_returns_schema_and_refreshes_course(self):
        course = SimpleNamespace(id=1)
        material = SimpleNamespace(
            id=1,
            course_id=1,
            filename="stored_notes.pdf",
            original_filename="notes.pdf",
            content_type="application/pdf",
            file_size=7,
            storage_path="uploads/course_1/stored_notes.pdf",
            material_type=None,
            created_at=datetime.now(timezone.utc),
        )
        db = MagicMock()
        db.get.return_value = course

        with patch.object(courses, "store_material_file", new=AsyncMock(return_value=material)):
            response = asyncio.run(courses.upload_material(1, db, file=MagicMock(), material_type=None))

        self.assertIsInstance(response, MaterialRead)
        db.refresh.assert_called_once_with(course)

    def test_list_course_materials_returns_query_results(self):
        first = _material(id=2, filename="new.pdf")
        second = _material(id=1, filename="old.pdf")
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.execute.return_value.scalars.return_value = [first, second]

        response = courses.list_course_materials(1, db)

        self.assertEqual([material.id for material in response], [2, 1])
        statement = db.execute.call_args.args[0]
        self.assertIn("materials.course_id", str(statement))
        self.assertIn("materials.created_at DESC", str(statement))

    def test_list_course_materials_rejects_missing_course(self):
        db = MagicMock()
        db.get.return_value = None

        with self.assertRaises(HTTPException) as context:
            courses.list_course_materials(404, db)

        self.assertEqual(context.exception.status_code, 404)
        db.execute.assert_not_called()

    def test_content_rejects_material_from_another_course(self):
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.scalar.return_value = None

        with self.assertRaises(HTTPException) as context:
            courses.read_material_content(1, 9, db)

        self.assertEqual(context.exception.status_code, 404)

    def test_content_returns_inline_or_attachment_response(self):
        material = _material(original_filename="课堂笔记.pdf")
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.scalar.return_value = material

        with TemporaryDirectory() as temporary_dir:
            upload_dir = Path(temporary_dir) / "uploads"
            material_path = upload_dir / "course_1" / material.filename
            material_path.parent.mkdir(parents=True)
            material_path.write_bytes(b"pdf")
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=upload_dir,
            ):
                inline = courses.read_material_content(1, material.id, db)
                attachment = courses.read_material_content(1, material.id, db, download=True)

        self.assertTrue(inline.headers["content-disposition"].startswith("inline;"))
        self.assertIn("filename*=utf-8''", attachment.headers["content-disposition"])
        self.assertTrue(attachment.headers["content-disposition"].startswith("attachment;"))
        self.assertEqual(inline.media_type, "application/pdf")

    def test_content_rejects_missing_file(self):
        material = _material(filename="missing.pdf")
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.scalar.return_value = material

        with TemporaryDirectory() as temporary_dir:
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=Path(temporary_dir) / "uploads",
            ):
                with self.assertRaises(HTTPException) as context:
                    courses.read_material_content(1, material.id, db)

        self.assertEqual(context.exception.status_code, 404)

    def test_content_rejects_path_traversal(self):
        material = _material(filename="../../outside.pdf")

        with TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            (root / "outside.pdf").write_bytes(b"private")
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=root / "uploads",
            ):
                with self.assertRaises(HTTPException) as context:
                    courses.resolve_material_path(1, material)

        self.assertEqual(context.exception.status_code, 404)

    def test_content_rejects_course_directory_symlink_outside_upload_root(self):
        material = _material()

        with TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            upload_dir = root / "uploads"
            outside_dir = root / "outside"
            upload_dir.mkdir()
            outside_dir.mkdir()
            (outside_dir / material.filename).write_bytes(b"private")
            (upload_dir / "course_1").symlink_to(outside_dir, target_is_directory=True)
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=upload_dir,
            ):
                with self.assertRaises(HTTPException) as context:
                    courses.resolve_material_path(1, material)

        self.assertEqual(context.exception.status_code, 404)

    def test_pdf_preview_returns_original_pdf_inline(self):
        material = _material(original_filename="讲义.pdf")
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.scalar.return_value = material

        with TemporaryDirectory() as temporary_dir:
            upload_dir = Path(temporary_dir) / "uploads"
            material_path = upload_dir / "course_1" / material.filename
            material_path.parent.mkdir(parents=True)
            material_path.write_bytes(b"pdf")
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=upload_dir,
            ):
                response = courses.read_material_preview(1, material.id, db)

        self.assertEqual(response.media_type, "application/pdf")
        self.assertTrue(response.headers["content-disposition"].startswith("inline;"))

    def test_presentation_preview_uses_generated_pdf(self):
        material = _material(
            filename="stored_slides.pptx",
            original_filename="课堂课件.pptx",
            content_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.scalar.return_value = material

        with TemporaryDirectory() as temporary_dir:
            upload_dir = Path(temporary_dir) / "uploads"
            material_path = upload_dir / "course_1" / material.filename
            preview_path = upload_dir / "course_1" / ".previews" / "stored_slides.pptx.pdf"
            material_path.parent.mkdir(parents=True)
            preview_path.parent.mkdir()
            material_path.write_bytes(b"pptx")
            preview_path.write_bytes(b"pdf")
            with (
                patch.object(
                    type(courses.settings),
                    "resolved_upload_dir",
                    new_callable=PropertyMock,
                    return_value=upload_dir,
                ),
                patch.object(courses, "create_presentation_preview", return_value=preview_path) as converter,
            ):
                response = courses.read_material_preview(1, material.id, db)

        converter.assert_called_once_with(material_path.resolve())
        self.assertEqual(response.media_type, "application/pdf")

    def test_preview_rejects_unsupported_material(self):
        material = _material(filename="notes.md", original_filename="notes.md", content_type="text/markdown")
        db = MagicMock()
        db.get.return_value = SimpleNamespace(id=1)
        db.scalar.return_value = material

        with TemporaryDirectory() as temporary_dir:
            upload_dir = Path(temporary_dir) / "uploads"
            material_path = upload_dir / "course_1" / material.filename
            material_path.parent.mkdir(parents=True)
            material_path.write_text("# Notes")
            with patch.object(
                type(courses.settings),
                "resolved_upload_dir",
                new_callable=PropertyMock,
                return_value=upload_dir,
            ):
                with self.assertRaises(HTTPException) as context:
                    courses.read_material_preview(1, material.id, db)

        self.assertEqual(context.exception.status_code, 415)


def _material(**overrides):
    values = {
        "id": 1,
        "course_id": 1,
        "filename": "stored_notes.pdf",
        "original_filename": "notes.pdf",
        "content_type": "application/pdf",
        "file_size": 7,
        "storage_path": "uploads/course_1/stored_notes.pdf",
        "material_type": "课件",
        "created_at": datetime.now(timezone.utc),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


if __name__ == "__main__":
    unittest.main()

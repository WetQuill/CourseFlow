from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import document_preview


class DocumentPreviewTests(unittest.TestCase):
    def test_reuses_newer_cached_preview(self):
        with TemporaryDirectory() as temporary_dir:
            source = Path(temporary_dir) / "slides.pptx"
            source.write_bytes(b"pptx")
            preview = source.parent / ".previews" / "slides.pptx.pdf"
            preview.parent.mkdir()
            preview.write_bytes(b"pdf")
            preview.touch()

            with patch.object(document_preview, "_find_libreoffice_binary") as finder:
                result = document_preview.create_presentation_preview(source)

        self.assertEqual(result, preview.resolve())
        finder.assert_not_called()

    def test_converts_presentation_with_isolated_profile(self):
        with TemporaryDirectory() as temporary_dir:
            source = Path(temporary_dir) / "slides.pptx"
            source.write_bytes(b"pptx")

            def fake_run(command, **_kwargs):
                output_dir = Path(command[command.index("--outdir") + 1])
                (output_dir / "slides.pdf").write_bytes(b"pdf")
                self.assertTrue(any(argument.startswith("-env:UserInstallation=file:") for argument in command))
                return SimpleNamespace(returncode=0)

            with (
                patch.object(document_preview, "_find_libreoffice_binary", return_value="/usr/bin/soffice"),
                patch.object(document_preview.subprocess, "run", side_effect=fake_run),
            ):
                result = document_preview.create_presentation_preview(source)

            self.assertEqual(result.read_bytes(), b"pdf")
            self.assertEqual(result.name, "slides.pptx.pdf")

    def test_reports_conversion_timeout(self):
        with TemporaryDirectory() as temporary_dir:
            source = Path(temporary_dir) / "slides.pptx"
            source.write_bytes(b"pptx")
            with (
                patch.object(document_preview, "_find_libreoffice_binary", return_value="soffice"),
                patch.object(
                    document_preview.subprocess,
                    "run",
                    side_effect=subprocess.TimeoutExpired("soffice", 60),
                ),
            ):
                with self.assertRaisesRegex(document_preview.DocumentPreviewError, "timed out"):
                    document_preview.create_presentation_preview(source)


if __name__ == "__main__":
    unittest.main()

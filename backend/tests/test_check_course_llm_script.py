from __future__ import annotations

import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from app.services.course_catalog import CourseMatch
from scripts import check_course_llm


class CheckCourseLlmScriptTests(unittest.TestCase):
    def run_script(self, filename: str = "07_参数估计") -> tuple[int, str]:
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = check_course_llm.main([filename])
        return exit_code, output.getvalue()

    def test_successful_match_exits_zero_and_prints_result(self):
        match = CourseMatch(
            name="概率论与数理统计",
            confidence="llm_high",
            matched_text="参数估计属于数理统计",
        )

        with (
            patch.object(check_course_llm, "llm_matching_enabled", return_value=True),
            patch.object(check_course_llm, "match_file_llm", return_value=match) as matcher,
        ):
            exit_code, output = self.run_script()

        self.assertEqual(exit_code, 0)
        self.assertIn("status: success", output)
        self.assertIn("course_name: 概率论与数理统计", output)
        self.assertIn("confidence: llm_high", output)
        matcher.assert_called_once()

    def test_disabled_llm_exits_one_without_calling_matcher(self):
        with (
            patch.object(check_course_llm, "llm_matching_enabled", return_value=False),
            patch.object(check_course_llm, "match_file_llm") as matcher,
        ):
            exit_code, output = self.run_script()

        self.assertEqual(exit_code, 1)
        self.assertIn("status: unavailable", output)
        matcher.assert_not_called()

    def test_no_match_exits_one(self):
        with (
            patch.object(check_course_llm, "llm_matching_enabled", return_value=True),
            patch.object(check_course_llm, "match_file_llm", return_value=None),
        ):
            exit_code, output = self.run_script("资料")

        self.assertEqual(exit_code, 1)
        self.assertIn("status: no_match", output)


if __name__ == "__main__":
    unittest.main()

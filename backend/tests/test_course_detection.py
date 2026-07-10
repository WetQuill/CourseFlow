from __future__ import annotations

import unittest
from unittest.mock import patch

from app.api import courses
from app.services.course_catalog import CourseMatch


class CourseDetectionTests(unittest.TestCase):
    def test_catalog_match_wins_without_llm_call(self):
        with patch.object(courses, "match_file_llm") as match_file_llm:
            match = courses.detect_course_match("自动控制原理_第1章.pdf", ["数据结构"])

        self.assertIsNotNone(match)
        self.assertEqual(match.name, "自动控制原理")
        match_file_llm.assert_not_called()

    def test_llm_fallback_runs_after_catalog_miss(self):
        llm_match = CourseMatch(name="数据结构", confidence="llm_medium", matched_text="filename hint")

        with patch.object(courses, "match_file_llm", return_value=llm_match) as match_file_llm:
            match = courses.detect_course_match("DSA_review.pdf", ["数据结构"])

        self.assertEqual(match, llm_match)
        match_file_llm.assert_called_once()


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import course_llm_matcher


class FakeResponses:
    def __init__(self, output_text: str):
        self.output_text = output_text
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(output_text=self.output_text)


class FakeClient:
    def __init__(self, output_text: str):
        self.responses = FakeResponses(output_text)


class FakeChatCompletions:
    def __init__(self, output_text: str):
        self.output_text = output_text
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.output_text)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeDeepSeekClient:
    def __init__(self, output_text: str):
        self.chat_completions = FakeChatCompletions(output_text)
        self.chat = SimpleNamespace(completions=self.chat_completions)


class FailingResponses:
    def create(self, **kwargs):
        raise RuntimeError("provider unavailable")


class FailingClient:
    responses = FailingResponses()


class CourseLlmMatcherTests(unittest.TestCase):
    def _settings(self):
        return SimpleNamespace(
            llm_provider="openai",
            llm_api_key="test-key",
            llm_base_url="",
            llm_model="gpt-4o-mini",
        )

    def test_returns_candidate_course(self):
        client = FakeClient(
            json.dumps(
                {
                    "course_name": "自动控制原理",
                    "confidence": "high",
                    "reason": "filename mentions control principles",
                },
                ensure_ascii=False,
            )
        )

        with (
            patch.object(course_llm_matcher, "settings", self._settings()),
            patch.object(course_llm_matcher, "OpenAI", return_value=client),
        ):
            match = course_llm_matcher.match_file_llm(
                "控制原理复习资料.pdf",
                existing_course_names=[],
                builtin_course_names=["自动控制原理"],
            )

        self.assertIsNotNone(match)
        self.assertEqual(match.name, "自动控制原理")
        self.assertEqual(match.confidence, "llm_high")
        self.assertEqual(client.responses.calls[0]["model"], "gpt-4o-mini")

    def test_deepseek_uses_chat_completions_json_output(self):
        client = FakeDeepSeekClient(
            json.dumps(
                {
                    "course_name": "概率论与数理统计",
                    "confidence": "high",
                    "reason": "参数估计属于数理统计",
                },
                ensure_ascii=False,
            )
        )
        settings = self._settings()
        settings.llm_base_url = "https://api.deepseek.com"
        settings.llm_model = "deepseek-v4-flash"

        with (
            patch.object(course_llm_matcher, "settings", settings),
            patch.object(course_llm_matcher, "OpenAI", return_value=client),
        ):
            match = course_llm_matcher.match_file_llm(
                "07_参数估计",
                existing_course_names=[],
                builtin_course_names=["概率论与数理统计"],
            )

        self.assertIsNotNone(match)
        self.assertEqual(match.name, "概率论与数理统计")
        request = client.chat_completions.calls[0]
        self.assertEqual(request["model"], "deepseek-v4-flash")
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertIn("JSON", request["messages"][1]["content"])

    def test_rejects_course_outside_candidates(self):
        client = FakeClient(
            json.dumps(
                {"course_name": "不存在的课程", "confidence": "high", "reason": "guessed"},
                ensure_ascii=False,
            )
        )

        with (
            patch.object(course_llm_matcher, "settings", self._settings()),
            patch.object(course_llm_matcher, "OpenAI", return_value=client),
        ):
            match = course_llm_matcher.match_file_llm(
                "unknown.pdf",
                existing_course_names=[],
                builtin_course_names=["自动控制原理"],
            )

        self.assertIsNone(match)

    def test_cannot_judge_returns_none(self):
        client = FakeClient(
            json.dumps(
                {"course_name": "cannot judge", "confidence": "low", "reason": "too vague"},
                ensure_ascii=False,
            )
        )

        with (
            patch.object(course_llm_matcher, "settings", self._settings()),
            patch.object(course_llm_matcher, "OpenAI", return_value=client),
        ):
            match = course_llm_matcher.match_file_llm(
                "资料.pdf",
                existing_course_names=["数据结构"],
                builtin_course_names=["自动控制原理"],
            )

        self.assertIsNone(match)

    def test_placeholder_key_disables_llm(self):
        settings = self._settings()
        settings.llm_api_key = "your_api_key_here"

        with patch.object(course_llm_matcher, "settings", settings):
            match = course_llm_matcher.match_file_llm(
                "控制原理复习资料.pdf",
                existing_course_names=[],
                builtin_course_names=["自动控制原理"],
            )

        self.assertIsNone(match)

    def test_provider_exception_returns_none(self):
        with (
            patch.object(course_llm_matcher, "settings", self._settings()),
            patch.object(course_llm_matcher, "OpenAI", return_value=FailingClient()),
        ):
            match = course_llm_matcher.match_file_llm(
                "控制原理复习资料.pdf",
                existing_course_names=[],
                builtin_course_names=["自动控制原理"],
            )

        self.assertIsNone(match)


if __name__ == "__main__":
    unittest.main()

"""LLM-backed fallback course recognition for automatic material filing."""

from __future__ import annotations

import json
import logging
from typing import Iterable
from urllib.parse import urlparse

from app.core.config import settings
from app.services.course_catalog import CourseMatch

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - exercised only before dependencies are installed.
    OpenAI = None  # type: ignore[assignment]


LOGGER = logging.getLogger(__name__)
CANNOT_JUDGE = "cannot judge"
PLACEHOLDER_KEYS = {"", "your_api_key_here"}

COURSE_MATCH_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "course_name": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "reason": {"type": "string"},
    },
    "required": ["course_name", "confidence", "reason"],
}


def llm_matching_enabled() -> bool:
    """Return whether an OpenAI-SDK-backed matcher is configured."""

    return (
        settings.llm_provider.lower() in {"openai", "deepseek"}
        and settings.llm_api_key.strip() not in PLACEHOLDER_KEYS
        and OpenAI is not None
    )


def _unique_course_names(*groups: Iterable[str]) -> list[str]:
    """Deduplicate course names without changing caller-visible spelling."""

    names: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for raw_name in group:
            name = raw_name.strip()
            if not name or name in seen:
                continue
            seen.add(name)
            names.append(name)
    return names


def _build_client() -> OpenAI:
    client_kwargs = {"api_key": settings.llm_api_key.strip()}
    if settings.llm_base_url.strip():
        client_kwargs["base_url"] = settings.llm_base_url.strip()
    return OpenAI(**client_kwargs)


def _uses_chat_completions() -> bool:
    """Return whether the configured provider uses Chat Completions."""

    provider = settings.llm_provider.strip().lower()
    model = settings.llm_model.strip().lower()
    hostname = (urlparse(settings.llm_base_url.strip()).hostname or "").lower()
    return provider == "deepseek" or model.startswith("deepseek-") or hostname == "api.deepseek.com"


def _extract_response_text(response: object) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str):
        return output_text
    return ""


def _extract_chat_completion_text(response: object) -> str:
    choices = getattr(response, "choices", None)
    if not choices:
        return ""
    message = getattr(choices[0], "message", None)
    content = getattr(message, "content", None)
    return content if isinstance(content, str) else ""


def _build_messages(system_prompt: str, user_payload: dict[str, object]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "请根据上传文件名判断课程，只返回 JSON 对象。"
                "JSON 示例："
                '{"course_name":"概率论与数理统计","confidence":"high",'
                '"reason":"文件名包含数理统计知识点"}。\n'
                + json.dumps(user_payload, ensure_ascii=False)
            ),
        },
    ]


def match_file_llm(
    filename: str,
    existing_course_names: Iterable[str] = (),
    builtin_course_names: Iterable[str] = (),
) -> CourseMatch | None:
    """Return an LLM-selected course match, or None when no safe match exists.

    The model may only choose from the supplied candidate names. This function
    validates the returned name again before producing a CourseMatch.
    """

    if not filename.strip() or not llm_matching_enabled():
        return None

    existing_names = _unique_course_names(existing_course_names)
    builtin_names = _unique_course_names(builtin_course_names)
    candidate_names = _unique_course_names(existing_names, builtin_names)
    if not candidate_names:
        return None

    system_prompt = (
        "你是 CourseFlow 的课程资料归档分类器。"
        "你只能从用户给定的课程名称列表中选择一个课程名，"
        f"或者在无法确定时返回 {CANNOT_JUDGE}。"
        "不要猜测列表外课程，不要改写、翻译或补全课程名。"
    )
    user_payload = {
        "uploaded_filename": filename,
        "existing_course_names": existing_names,
        "builtin_course_names": builtin_names,
        "allowed_outputs": candidate_names + [CANNOT_JUDGE],
    }
    messages = _build_messages(system_prompt, user_payload)

    try:
        client = _build_client()
        if _uses_chat_completions():
            response = client.chat.completions.create(
                model=settings.llm_model,
                messages=messages,
                response_format={"type": "json_object"},
                max_tokens=512,
            )
            response_text = _extract_chat_completion_text(response)
        else:
            response = client.responses.create(
                model=settings.llm_model,
                input=messages,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "course_file_match",
                        "schema": COURSE_MATCH_SCHEMA,
                        "strict": True,
                    }
                },
            )
            response_text = _extract_response_text(response)
    except Exception as error:
        LOGGER.info("LLM course matching failed: %s", error)
        return None

    try:
        payload = json.loads(response_text)
    except json.JSONDecodeError:
        LOGGER.info("LLM course matching returned invalid JSON")
        return None

    course_name = str(payload.get("course_name", "")).strip()
    if course_name == CANNOT_JUDGE or course_name not in set(candidate_names):
        return None

    confidence = str(payload.get("confidence", "low")).strip()
    if confidence not in {"low", "medium", "high"}:
        confidence = "low"
    reason = str(payload.get("reason", "")).strip()

    return CourseMatch(name=course_name, confidence=f"llm_{confidence}", matched_text=reason)

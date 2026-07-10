#!/usr/bin/env python3
"""Run one real course-classification request with the current LLM settings."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Sequence


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.services.course_catalog import BUILTIN_COURSE_NAMES  # noqa: E402
from app.services.course_llm_matcher import llm_matching_enabled, match_file_llm  # noqa: E402


DEFAULT_FILENAME = "07_参数估计"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="检查课程归档 LLM 是否能正常返回合法课程名。")
    parser.add_argument(
        "filename",
        nargs="?",
        default=DEFAULT_FILENAME,
        help=f"用于识别的文件名（默认：{DEFAULT_FILENAME}）",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    args = build_parser().parse_args(argv)
    enabled = llm_matching_enabled()

    print(f"provider: {settings.llm_provider}")
    print(f"model: {settings.llm_model}")
    print(f"custom_base_url: {bool(settings.llm_base_url.strip())}")
    print(f"llm_enabled: {enabled}")
    print(f"filename: {args.filename}")
    print(f"candidate_count: {len(BUILTIN_COURSE_NAMES)}")

    if not enabled:
        print("status: unavailable")
        print("result: LLM 未启用，请检查 LLM_PROVIDER、LLM_API_KEY 和 OpenAI SDK。")
        return 1

    match = match_file_llm(
        args.filename,
        existing_course_names=(),
        builtin_course_names=BUILTIN_COURSE_NAMES,
    )
    if match is None:
        print("status: no_match")
        print("result: 未返回合法候选课程；请检查上方日志确认请求或响应是否异常。")
        return 1

    print("status: success")
    print(f"course_name: {match.name}")
    print(f"confidence: {match.confidence}")
    print(f"reason: {match.matched_text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

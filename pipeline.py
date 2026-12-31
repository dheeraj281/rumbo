"""
Master pipeline runner.

Calls each configured platform's pipeline in sequence.
Contains no logic — orchestration only.

A failure in one platform does not abort others, except:
  - QuotaExceededError → halt all platforms
  - AuthError          → halt all platforms

Usage:
    uv run python pipeline.py                           # all platforms
    uv run python pipeline.py --platform substack       # single platform
    uv run python pipeline.py --rebuild-voice --username <handle>

Design: docs/features/06-pipeline/DESIGN.md
Standard: docs/guides/pipeline.md
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from src.core import storage
from src.substack.pipeline import PipelineResult, run_pipeline

_PLATFORMS = ["substack"]

# Auth placeholder — replaced by session user_id once auth (09) ships.
CURRENT_USER_ID: int = int(os.environ.get("RUMBO_USER_ID", "1"))

_log = logging.getLogger(__name__)


def _print_result(result: PipelineResult) -> None:
    print(f"[{result.platform}] status={result.status}  run_at={result.run_at}")
    print(f"  discovered : {result.posts_discovered} posts, {result.notes_discovered} notes")
    if result.sources_failed:
        print(f"  src failed : {', '.join(result.sources_failed)}")
    print(f"  analyzed   : {result.posts_analyzed} posts, {result.notes_analyzed} notes")
    print(f"  generated  : {result.drafts_generated} drafts")
    if result.skipped:
        print(f"  skipped    : {result.skipped} items")
    for err in result.errors:
        print(f"  error      : {err}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rumbo pipeline runner")
    parser.add_argument(
        "--platform",
        choices=_PLATFORMS,
        help="Run a single platform (default: all configured platforms)",
    )
    parser.add_argument(
        "--rebuild-voice",
        action="store_true",
        help="Rebuild voice profile before running (requires --username)",
    )
    parser.add_argument(
        "--username",
        help="Substack username — required with --rebuild-voice",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    storage.init_db()

    if args.rebuild_voice:
        if not args.username:
            print("error: --rebuild-voice requires --username", file=sys.stderr)
            sys.exit(1)
        from src.core.voice_profile import build_voice_profile

        asyncio.run(build_voice_profile(args.username))
        print(f"Voice profile rebuilt for {args.username}")

    platforms = [args.platform] if args.platform else _PLATFORMS

    exit_code = 0
    for platform in platforms:
        result = asyncio.run(run_pipeline(platform, user_id=CURRENT_USER_ID))
        _print_result(result)
        if result.status != "ok":
            exit_code = 1

    sys.exit(exit_code)


if __name__ == "__main__":
    main()

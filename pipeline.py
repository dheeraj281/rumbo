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
    uv run python pipeline.py --rebuild-voice           # rebuild voice profile first

Design: docs/features/06-pipeline/DESIGN.md
Standard: docs/guides/pipeline.md
"""

from __future__ import annotations

# TODO: implement in feature 06-pipeline

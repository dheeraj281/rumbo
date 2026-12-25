"""
Voice profile extraction and caching.

Fetches the user's recent posts via the platform API, calls LLMClient
to extract writing style, and stores the result in SQLite.

Cache-first: load from DB on every run. Rebuild only on --rebuild-voice flag.
Never rebuild silently during a normal pipeline run.

Design: docs/guides/voice-profile.md
"""

from __future__ import annotations

# TODO: implement in feature 03-voice-profile

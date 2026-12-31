"""
Substack pipeline orchestrator.

Runs discovery → analyzer → generator in sequence, assembles a PipelineResult,
and persists each run to pipeline_runs via save_pipeline_run().
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from src.core import storage
from src.core.http_client import AuthError, QuotaExceededError, UpstreamError
from src.substack.analyzer import run_analyzer
from src.substack.discovery import run_discovery
from src.substack.generator import run_generator

_log = logging.getLogger(__name__)


@dataclass
class PipelineResult:
    platform: str
    posts_discovered: int
    notes_discovered: int
    sources_failed: list[str]
    posts_analyzed: int
    notes_analyzed: int
    drafts_generated: int
    skipped: int
    status: str  # "ok" | "quota_exceeded" | "discovery_failed"
    errors: list[str]
    run_at: str


async def run_pipeline(
    platform: str = "substack",
    user_id: int = 1,
    watchlist_id: int | None = None,
    keyword_list_id: int | None = None,
) -> PipelineResult:
    """
    Run discovery → analyzer → generator for the given platform.

    Hard-stops (saves result, returns early) on:
      - QuotaExceededError from any step     → status="quota_exceeded"
      - UpstreamError / AuthError in discovery → status="discovery_failed"

    Per-item errors in analyzer/generator are propagated via their result objects
    and accumulated into PipelineResult.skipped / PipelineResult.errors.
    One pipeline_runs row is always saved before returning.
    """
    run_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    posts_discovered: int = 0
    notes_discovered: int = 0
    sources_failed: list[str] = []
    posts_analyzed: int = 0
    notes_analyzed: int = 0
    drafts_generated: int = 0
    skipped: int = 0
    errors: list[str] = []
    status: str = "ok"

    def _save() -> PipelineResult:
        result = PipelineResult(
            platform=platform,
            posts_discovered=posts_discovered,
            notes_discovered=notes_discovered,
            sources_failed=list(sources_failed),
            posts_analyzed=posts_analyzed,
            notes_analyzed=notes_analyzed,
            drafts_generated=drafts_generated,
            skipped=skipped,
            status=status,
            errors=list(errors),
            run_at=run_at,
        )
        storage.save_pipeline_run(
            platform=result.platform,
            posts_discovered=result.posts_discovered,
            notes_discovered=result.notes_discovered,
            sources_failed=result.sources_failed,
            posts_analyzed=result.posts_analyzed,
            notes_analyzed=result.notes_analyzed,
            drafts_generated=result.drafts_generated,
            skipped=result.skipped,
            status=result.status,
            errors=result.errors,
            user_id=user_id,
        )
        return result

    # ── Step 1: Discovery ──────────────────────────────────────────────────────
    try:
        disc = await run_discovery(
            user_id,
            watchlist_id=watchlist_id,
            keyword_list_id=keyword_list_id,
        )
        posts_discovered = disc.posts_saved
        notes_discovered = disc.notes_saved
        sources_failed = list(disc.sources_failed)
    except (QuotaExceededError, UpstreamError, AuthError) as exc:
        _log.error("run_pipeline: discovery hard-stop — %s", exc)
        status = "discovery_failed"
        errors.append(f"discovery: {exc}")
        return _save()

    # ── Step 2: Analyzer ──────────────────────────────────────────────────────
    try:
        ar = await run_analyzer(user_id=user_id)
        posts_analyzed = ar.posts_analyzed
        notes_analyzed = ar.notes_analyzed
        skipped += ar.skipped
        errors.extend(ar.errors)
    except QuotaExceededError as exc:
        _log.error("run_pipeline: quota exceeded in analyzer — %s", exc)
        status = "quota_exceeded"
        errors.append(f"analyzer: {exc}")
        return _save()

    # ── Step 3: Generator ─────────────────────────────────────────────────────
    try:
        gr = await run_generator(platform=platform, user_id=user_id)
        drafts_generated = gr.drafts_saved
        skipped += gr.skipped
        errors.extend(gr.errors)
    except QuotaExceededError as exc:
        _log.error("run_pipeline: quota exceeded in generator — %s", exc)
        status = "quota_exceeded"
        errors.append(f"generator: {exc}")
        return _save()

    return _save()

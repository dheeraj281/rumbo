"""
Substack post analyzer.

For each discovered post/note: fetches existing comments or replies, identifies
uncovered angles against the user's voice profile, and stores a PostAnalysis.

Design: docs/features/04-analyzer/DESIGN.md
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from src.core.llm import default_llm_client
from src.core.schemas import PostAnalysis, VoiceProfile

if TYPE_CHECKING:
    from src.core.llm import LLMClient
    from src.substack._models import NoteReply, PostComment

_log = logging.getLogger(__name__)

_RELEVANCE_THRESHOLD = float(os.environ.get("RUMBO_RELEVANCE_THRESHOLD", "0.4"))


@dataclass
class AnalyzerResult:
    posts_analyzed: int = 0
    notes_analyzed: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)

# ── System prompt ──────────────────────────────────────────────────────────────

_SYSTEM_PROMPT = (
    "You are an expert writing coach analyzing Substack content to find commenting "
    "opportunities. Given a post or note, the stances already expressed in its "
    "comments/replies, and a user's voice profile, identify the gap — the specific "
    "angle not yet raised that would add genuine value.\n\n"
    "Respond ONLY with valid JSON. No prose before or after.\n"
    "Required keys:\n"
    "  body_summary     – 2-3 sentence summary of what the post/note argues\n"
    "  key_argument     – the central claim in one sentence\n"
    "  uncovered_angles – list of 2-4 specific stances absent from existing comments\n"
    "  best_angle       – the single best angle for THIS user given their voice profile\n"
    "  relevance_score  – float 0.0–1.0 (gap size × voice fit; 0=nothing to add, "
    "1=perfect fit)\n\n"
    "Rules:\n"
    "- best_angle must name a specific claim or question not yet raised. "
    "Never write 'interesting perspective' or other generic labels.\n"
    "- relevance_score must be a float, not a string.\n"
    "- uncovered_angles must be a non-empty list."
)

# ── Pure helpers ───────────────────────────────────────────────────────────────

def _compress_comments(comments: list[PostComment]) -> str:
    """Flatten top-level comment bodies into a bullet list of stances."""
    if not comments:
        return "No comments yet."
    stances: list[str] = []
    for c in comments:
        body: str = (c.body or "").strip()
        if not body:
            continue
        excerpt: str = body[:200] + "…" if len(body) > 200 else body
        suffix: str = f" [{c.likes} likes]" if c.likes else ""
        stances.append(f"- {excerpt}{suffix}")
    return "\n".join(stances) if stances else "No substantive comments yet."


def _compress_replies(replies: list[NoteReply]) -> str:
    """Flatten top-level note replies into a bullet list of stances."""
    if not replies:
        return "No replies yet."
    stances: list[str] = []
    for r in replies:
        body: str = (r.body or "").strip()
        if not body:
            continue
        excerpt: str = body[:200] + "…" if len(body) > 200 else body
        suffix: str = f" [{r.likes} likes]" if r.likes else ""
        stances.append(f"- {excerpt}{suffix}")
    return "\n".join(stances) if stances else "No substantive replies yet."


def _voice_summary(vp: VoiceProfile) -> str:
    topics: str = ", ".join(vp.topics_owned) if vp.topics_owned else "none specified"
    moves: str = ", ".join(vp.rhetorical_moves) if vp.rhetorical_moves else "none"
    return (
        f"Personality: {vp.personality_summary}\n"
        f"Topics owned: {topics}\n"
        f"Rhetorical moves: {moves}\n"
        f"Disagrees as: {vp.disagrees_as}"
    )


def _build_post_prompt(
    title: str,
    body_text: str,
    compressed_comments: str,
    voice_profile: VoiceProfile,
) -> str:
    excerpt: str = body_text[:3000] + "…" if len(body_text) > 3000 else body_text
    return (
        f"## Post\nTitle: {title}\n\n{excerpt}\n\n"
        f"## Existing comment stances\n{compressed_comments}\n\n"
        f"## User voice profile\n{_voice_summary(voice_profile)}"
    )


def _build_note_prompt(
    body: str,
    compressed_replies: str,
    voice_profile: VoiceProfile,
) -> str:
    excerpt: str = body[:3000] + "…" if len(body) > 3000 else body
    return (
        f"## Note\n{excerpt}\n\n"
        f"## Existing reply stances\n{compressed_replies}\n\n"
        f"## User voice profile\n{_voice_summary(voice_profile)}"
    )


def _parse_analysis(
    response_json: str,
    post_url: str,
    post_title: str,
    body_text: str,
) -> PostAnalysis:
    """Parse the LLM JSON response into a PostAnalysis. Raises ValueError if malformed."""
    try:
        data: dict[str, Any] = json.loads(response_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM returned non-JSON: {exc}") from exc

    required: set[str] = {"body_summary", "key_argument", "uncovered_angles", "best_angle", "relevance_score"}
    missing: set[str] = required - data.keys()
    if missing:
        raise ValueError(f"LLM response missing fields: {missing}")

    score: Any = data["relevance_score"]
    if not isinstance(score, (int, float)):
        raise ValueError(f"relevance_score must be a number, got {type(score).__name__}")

    angles: Any = data["uncovered_angles"]
    if not isinstance(angles, list) or not angles:
        raise ValueError("uncovered_angles must be a non-empty list")

    return PostAnalysis(
        post_url=post_url,
        post_title=post_title,
        body_text=body_text,
        body_summary=str(data["body_summary"]),
        key_argument=str(data["key_argument"]),
        uncovered_angles=[str(a) for a in angles],
        best_angle=str(data["best_angle"]),
        relevance_score=float(score),
    )


# ── analyze_post ──────────────────────────────────────────────────────────────

async def analyze_post(
    post_row: dict[str, Any],
    voice_profile: VoiceProfile,
    *,
    llm_client: LLMClient,
) -> PostAnalysis | None:
    """
    Fetch post body + comments, call LLM for gap detection, return PostAnalysis.
    Returns None when the post is skipped (paywalled or API error).
    Raises on LLM errors or quota exhaustion — the caller must not store a blank analysis.
    """
    from src.core.http_client import QuotaExceededError, RumboAPIError
    from src.core.llm import ModelTier
    from src.substack import api

    post_id: str = post_row["post_id"]
    post_url: str = post_row.get("url") or ""
    post_title: str = post_row.get("title") or ""

    if post_row.get("is_paid"):
        _log.info("analyze_post: skipping paywalled post post_id=%s", post_id)
        return None

    try:
        details_result = await api.post_details(post_id=post_id)
        comments_result = await api.post_comments(post_id=post_id, sort_by="relevance")
    except QuotaExceededError:
        raise
    except RumboAPIError as exc:
        _log.warning("analyze_post: API error for post_id=%s — %s", post_id, exc)
        return None

    post = details_result.post
    body_text: str = (post.body_text if post and post.body_text else "") or ""

    compressed: str = _compress_comments(comments_result.comments)
    prompt: str = _build_post_prompt(post_title, body_text, compressed, voice_profile)

    response_json: str = await llm_client.complete_json(
        _SYSTEM_PROMPT, prompt, tier=ModelTier.CLASSIFY
    )
    return _parse_analysis(response_json, post_url, post_title, body_text)


# ── analyze_note ──────────────────────────────────────────────────────────────

async def analyze_note(
    note_row: dict[str, Any],
    voice_profile: VoiceProfile,
    *,
    llm_client: LLMClient,
) -> PostAnalysis | None:
    """
    Fetch note replies, call LLM for gap detection, return PostAnalysis.
    Note body is already stored in note_row — only note_details() is fetched for replies.
    Returns None on API error. Raises on LLM errors or quota exhaustion.
    """
    from src.core.http_client import QuotaExceededError, RumboAPIError
    from src.core.llm import ModelTier
    from src.substack import api

    note_id: str = note_row["note_id"]
    body: str = note_row.get("body") or ""
    note_url: str = note_row.get("url") or ""
    post_title: str = body[:80]

    try:
        details_result = await api.note_details(note_id=note_id)
    except QuotaExceededError:
        raise
    except RumboAPIError as exc:
        _log.warning("analyze_note: API error for note_id=%s — %s", note_id, exc)
        return None

    compressed: str = _compress_replies(details_result.replies)
    prompt: str = _build_note_prompt(body, compressed, voice_profile)

    response_json: str = await llm_client.complete_json(
        _SYSTEM_PROMPT, prompt, tier=ModelTier.CLASSIFY
    )
    return _parse_analysis(response_json, note_url, post_title, body)


# ── run_analyzer ──────────────────────────────────────────────────────────────

async def run_analyzer(
    voice_profile: VoiceProfile | None = None,
    *,
    llm_client: LLMClient | None = None,
) -> AnalyzerResult:
    """
    Process all unprocessed discovered posts and notes.

    For each item: fetch conversation, run LLM gap detection, store PostAnalysis,
    mark processed. A single item failure never aborts the run. QuotaExceededError
    stops immediately — no further items are processed.

    `get_unprocessed_posts()` returns discovered_posts WHERE processed=0.
    Discovery already deduplicates via seen_posts — no extra filter needed here.
    """
    from src.core import storage
    from src.core.http_client import QuotaExceededError
    from src.core.voice_profile import load_voice_profile

    vp: VoiceProfile = voice_profile or load_voice_profile()
    client: LLMClient = llm_client or default_llm_client()
    result = AnalyzerResult()

    post_rows: list[dict[str, Any]] = storage.get_unprocessed_posts()
    for row in post_rows:
        post_id: str = row["post_id"]
        try:
            analysis: PostAnalysis | None = await analyze_post(row, vp, llm_client=client)
            storage.upsert_seen_post_analysis(post_id, analysis.model_dump_json() if analysis else None)
            storage.mark_post_processed(post_id)
            result.posts_analyzed += 1
        except QuotaExceededError:
            _log.error("run_analyzer: quota exceeded at post_id=%s — stopping", post_id)
            raise
        except Exception as exc:
            _log.error("run_analyzer: failed post_id=%s — %s", post_id, exc)
            storage.mark_post_processed(post_id)
            result.skipped += 1
            result.errors.append(f"post {post_id}: {exc}")

    note_rows: list[dict[str, Any]] = storage.get_unprocessed_notes()
    for row in note_rows:
        note_id: str = row["note_id"]
        try:
            note_analysis: PostAnalysis | None = await analyze_note(row, vp, llm_client=client)
            storage.upsert_seen_note_analysis(note_id, note_analysis.model_dump_json() if note_analysis else None)
            storage.mark_note_processed(note_id)
            result.notes_analyzed += 1
        except QuotaExceededError:
            _log.error("run_analyzer: quota exceeded at note_id=%s — stopping", note_id)
            raise
        except Exception as exc:
            _log.error("run_analyzer: failed note_id=%s — %s", note_id, exc)
            storage.mark_note_processed(note_id)
            result.skipped += 1
            result.errors.append(f"note {note_id}: {exc}")

    return result

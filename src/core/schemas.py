"""
Shared Pydantic models used across all platform modules.

Source of truth for cross-platform types. Platform-specific schemas
(e.g. SubstackCommentDraft) live in src/<platform>/_models.py and
extend the base classes here.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _Base(BaseModel):
    """
    Base for all Rumbo models.
    extra="ignore" — unknown fields from APIs or future changes never break parsing.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


# ── Voice Profile ─────────────────────────────────────────────────────────────

class ToneAxes(_Base):
    formality:            Literal["low", "medium", "high"]
    humor:                Literal["low", "medium", "high"]
    sarcasm:              Literal["low", "medium", "high"]
    confidence:           Literal["low", "medium", "high"]
    emotional_expression: Literal["low", "medium", "high"]


class VoiceProfile(_Base):
    """
    Writing style artifact. Cached in SQLite; never rebuilt inline.
    Loaded once at pipeline start and injected into analyzer and generator.
    """
    username:            str
    platform:            str
    personality_summary: str
    tone_axes:           ToneAxes
    sentence_style:      Literal["short_punchy", "medium_varied", "long_complex"]
    uses_lists:          Literal["rarely", "sometimes", "heavily"]
    hedging_level:       Literal["low", "medium", "high"]
    self_reference:      Literal["heavy_first_person", "moderate", "impersonal"]
    opening_pattern:     str
    closing_pattern:     str
    humor_style:         list[str]
    rhetorical_moves:    list[str]
    disagrees_as:        Literal["direct_and_blunt", "steelmans_first", "diplomatic"]
    reply_patterns:      list[str]
    natural_expressions: list[str]
    signature_phrases:   list[str]
    avoid_phrases:       list[str]
    topics_owned:        list[str]
    sample_quotes:       list[str]
    final_voice_test:    str
    extracted_at:        str
    source:              Literal["default_seed", "llm_extracted"]


# ── Analysis ──────────────────────────────────────────────────────────────────

class PostAnalysis(_Base):
    """Output of analyzer.py — one per post/note passed to the generator."""
    post_url:           str
    post_title:         str
    body_text:          str         # raw body from post_details / note body
    body_summary:       str         # LLM-generated summary of the content
    key_argument:       str         # central claim the post/note is making
    uncovered_angles:   list[str]   # gaps not covered by existing comments/replies
    best_angle:         str         # chosen angle for comment generation
    relevance_score:    float       # 0.0–1.0; posts below threshold are skipped


# ── Drafts ────────────────────────────────────────────────────────────────────

class BaseDraft(_Base):
    """
    Base for all generated content drafts across all platforms.
    Stored in SQLite drafts table with status=needs_review.
    """
    platform:           str
    type:               str               # comment | note
    content:            str
    source:             str               = "pipeline"   # pipeline | user_draft
    angle_used:         str | None        = None
    source_post_url:    str | None        = None
    relevance_score:    float | None      = None
    status:             str               = "needs_review"   # needs_review | approved | posted | rejected
    created_at:         datetime          = datetime.now(UTC)

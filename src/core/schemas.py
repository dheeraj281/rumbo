"""
Shared Pydantic models used across all platform modules.

Source of truth for cross-platform types. Platform-specific schemas
(e.g. SubstackCommentDraft) live in src/<platform>/_models.py and
extend the base classes here.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class _Base(BaseModel):
    """
    Base for all Rumbo models.
    extra="ignore" — unknown fields from APIs or future changes never break parsing.
    """
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


# ── Voice Profile ─────────────────────────────────────────────────────────────

class VoiceProfile(_Base):
    """
    Extracted writing style artifact. Cached in SQLite; never rebuilt inline.
    Loaded once at pipeline start and injected into analyzer and generator.
    """
    username:           str
    platform:           str
    recurring_themes:   list[str]
    tone:               str
    sentence_style:     str
    avoid_phrases:      list[str]   # AI clichés to strip before storing drafts
    sample_quotes:      list[str]   # 3-5 representative lines from best posts
    generated_at:       datetime
    source_post_count:  int


# ── Analysis ──────────────────────────────────────────────────────────────────

class PostAnalysis(_Base):
    """Output of analyzer.py — one per post passed to the generator."""
    post_url:           str
    post_title:         str
    key_argument:       str
    uncovered_angles:   list[str]   # gaps in existing comments
    best_angle:         str         # chosen angle for comment generation
    relevance_score:    float       # 0.0–1.0; posts below threshold are skipped


# ── Drafts ────────────────────────────────────────────────────────────────────

class BaseDraft(_Base):
    """
    Base for all generated content drafts across all platforms.
    Stored in SQLite drafts table with status=pending.
    """
    platform:           str
    type:               str         # comment | note | post
    content:            str
    source_post_url:    str | None  = None
    relevance_score:    float | None = None
    status:             str         = "pending"   # pending | approved | posted
    created_at:         datetime    = datetime.utcnow()

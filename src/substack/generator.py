"""
Substack content generator.

Extends BaseGenerator to produce Substack-specific comment and note drafts.
LLM calls via self.llm (LLMClient — ModelTier.GENERATE, gpt-4o).

Generation paths:
  generate_comment()     — 1–3 drafts per PostAnalysis (comment or note)
  generate_content()     — one trend note per run (highest relevance_score)
  generate_from_draft()  — polish user-supplied rough draft into a note
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pydantic import BaseModel

from src.core import storage
from src.core.generator import BaseGenerator
from src.core.llm import ModelTier, default_llm_client
from src.core.schemas import BaseDraft, PostAnalysis  # noqa: TC001
from src.core.voice_profile import load_voice_profile

if TYPE_CHECKING:
    from src.core.schemas import VoiceProfile

_log = logging.getLogger(__name__)

# ── Word-count constraints ────────────────────────────────────────────────────

_COMMENT_WORDS = (40, 80)
_NOTE_WORDS    = (50, 100)

# ── AI slop detection ─────────────────────────────────────────────────────────

_SLOP_OPENERS: tuple[str, ...] = (
    "great post",
    "loved this",
    "fascinating read",
    "insightful piece",
    "thank you for sharing",
    "this really resonated",
    "i completely agree",
    "as an ai",
    "what a great",
)

_SLOP_PHRASES: tuple[str, ...] = (
    "it's worth noting",
    "it is worth noting",
    "it's important to",
    "it is important to",
    "at the end of the day",
    "in conclusion",
    "in summary",
    "to summarize",
    "needless to say",
    "game-changer",
    "game changer",
    "ecosystem",
    "paradigm shift",
    "unpack",
    "delve into",
    "dive deep",
    "nuanced",
    "robust",
    "innovative",
    "what do you think",
    "would love to hear your thoughts",
    "let me know in the comments",
)


def _slop_check(content: str, avoid_phrases: list[str]) -> bool:
    """Return True if content contains any AI slop phrase or opener."""
    lower = content.lower().strip()
    for opener in _SLOP_OPENERS:
        if lower.startswith(opener):
            return True
    all_phrases = list(_SLOP_PHRASES) + [p.lower() for p in avoid_phrases]
    return any(phrase in lower for phrase in all_phrases)


def _word_count(text: str) -> int:
    return len(text.split())


# ── Internal LLM output models ────────────────────────────────────────────────

class _CommentOutput(BaseModel):
    content: str
    angle_used: str


class _NoteOutput(BaseModel):
    content: str


# ── System prompts ────────────────────────────────────────────────────────────

_COMMENT_SYSTEM = (
    "You are a writing assistant generating a Substack comment in the user's voice.\n\n"
    "Rules:\n"
    "- Address the missing angle directly. Do not summarise the post.\n"
    "- Do not compliment the author or open with a greeting.\n"
    "- Start mid-thought. Write as if continuing a conversation.\n"
    "- Match the user's voice: tone, sentence length, rhetorical style.\n"
    "- Word count: {min_words}–{max_words} words.\n\n"
    "User voice:\n{voice_summary}\n\n"
    "Avoid these phrases: {avoid_phrases}\n\n"
    "Respond ONLY with valid JSON:\n"
    '{{"content": "<draft text>", "angle_used": "<which angle was addressed>"}}'
)

_NOTE_SYSTEM = (
    "You are a writing assistant generating a Substack Note in the user's voice.\n\n"
    "Rules:\n"
    "- Stake out the user's position on the topic. Do not summarise any source post.\n"
    "- One clear idea. {min_words}–{max_words} words.\n"
    "- Match the user's voice: tone, sentence length, rhetorical style.\n\n"
    "User voice:\n{voice_summary}\n\n"
    "Avoid these phrases: {avoid_phrases}\n\n"
    "Respond ONLY with valid JSON:\n"
    '{{"content": "<note text>"}}'
)

_POLISH_SYSTEM = (
    "You are a writing assistant polishing a rough draft into a Substack Note "
    "in the user's voice.\n\n"
    "Rules:\n"
    "- Do NOT change the user's argument — only improve language and structure.\n"
    "- Use the provided keywords as the core ideas.\n"
    "- {min_words}–{max_words} words.\n"
    "- Match the user's voice: tone, sentence length, rhetorical style.\n\n"
    "User voice:\n{voice_summary}\n\n"
    "Avoid these phrases: {avoid_phrases}\n\n"
    "Respond ONLY with valid JSON:\n"
    '{{"content": "<polished note text>"}}'
)


# ── Voice summary helper ───────────────────────────────────────────────────────

def _voice_summary(voice: VoiceProfile) -> str:
    topics   = ", ".join(voice.topics_owned)        if voice.topics_owned        else "none specified"
    moves    = ", ".join(voice.rhetorical_moves)    if voice.rhetorical_moves    else "none"
    quotes   = "\n".join(f'  - "{q}"' for q in voice.sample_quotes[:3]) if voice.sample_quotes else "  none"
    tone     = voice.tone_axes
    avoid    = ", ".join(voice.avoid_phrases)        if voice.avoid_phrases        else "none"
    return (
        f"Personality: {voice.personality_summary}\n"
        f"Topics owned: {topics}\n"
        f"Rhetorical moves: {moves}\n"
        f"Disagrees as: {voice.disagrees_as}\n"
        f"Sentence style: {voice.sentence_style}\n"
        f"Uses lists: {voice.uses_lists}\n"
        f"Hedging: {voice.hedging_level}\n"
        f"Self-reference: {voice.self_reference}\n"
        f"Tone — formality: {tone.formality}, confidence: {tone.confidence}, "
        f"humor: {tone.humor}, sarcasm: {tone.sarcasm}\n"
        f"Opens with: {voice.opening_pattern}\n"
        f"Closes with: {voice.closing_pattern}\n"
        f"Avoid phrases: {avoid}\n"
        f"Sample quotes (match this style):\n{quotes}"
    )


# ── Generator ─────────────────────────────────────────────────────────────────

class SubstackGenerator(BaseGenerator):

    async def generate_comment(
        self, analysis: PostAnalysis, draft_type: str = "comment"
    ) -> list[BaseDraft]:
        min_w, max_w = _COMMENT_WORDS if draft_type == "comment" else _NOTE_WORDS
        avoid        = list(self.voice.avoid_phrases or [])
        voice_sum    = _voice_summary(self.voice)
        system       = _COMMENT_SYSTEM.format(
            min_words=min_w,
            max_words=max_w,
            voice_summary=voice_sum,
            avoid_phrases=", ".join(avoid) or "none",
        )

        drafts: list[BaseDraft] = []
        for angle in analysis.uncovered_angles[:1]:
            body_excerpt = analysis.body_text[:3000] + "…" if len(analysis.body_text) > 3000 else analysis.body_text
            user_msg = (
                f"Post: {analysis.post_title}\n\n"
                f"{body_excerpt}\n\n"
                f"Angle to address (not yet in comments): {angle}"
            )
            raw  = await self.llm.complete_json(system=system, user=user_msg, tier=ModelTier.GENERATE)
            out  = _CommentOutput.model_validate(json.loads(raw))

            if _slop_check(out.content, avoid):
                _log.warning("Slop detected in %s draft, re-prompting", draft_type)
                raw = await self.llm.complete_json(system=system, user=user_msg, tier=ModelTier.GENERATE)
                out = _CommentOutput.model_validate(json.loads(raw))

            drafts.append(BaseDraft(
                platform=      "substack",
                type=          draft_type,
                content=       out.content,
                source=        "pipeline",
                angle_used=    out.angle_used,
                source_post_url=analysis.post_url,
                relevance_score=analysis.relevance_score,
                status=        "needs_review",
            ))

        return drafts

    async def generate_content(self, analyses: list[PostAnalysis]) -> BaseDraft:
        seed     = max(analyses, key=lambda a: a.relevance_score)
        avoid    = list(self.voice.avoid_phrases or [])
        system   = _NOTE_SYSTEM.format(
            min_words=_NOTE_WORDS[0],
            max_words=_NOTE_WORDS[1],
            voice_summary=_voice_summary(self.voice),
            avoid_phrases=", ".join(avoid) or "none",
        )
        body_excerpt = seed.body_text[:3000] + "…" if len(seed.body_text) > 3000 else seed.body_text
        user_msg = (
            f"Post: {seed.post_title}\n\n"
            f"{body_excerpt}\n\n"
            f"Write a note staking out your position on the central idea above."
        )

        raw = await self.llm.complete_json(system=system, user=user_msg, tier=ModelTier.GENERATE)
        out = _NoteOutput.model_validate(json.loads(raw))

        if _slop_check(out.content, avoid):
            _log.warning("Slop detected in trend note, re-prompting")
            raw = await self.llm.complete_json(system=system, user=user_msg, tier=ModelTier.GENERATE)
            out = _NoteOutput.model_validate(json.loads(raw))

        return BaseDraft(
            platform=       "substack",
            type=           "note",
            content=        out.content,
            source=         "pipeline",
            source_post_url=seed.post_url,
            relevance_score=seed.relevance_score,
            status=         "needs_review",
        )

    async def generate_from_draft(
        self, rough_draft: str, keywords: list[str]
    ) -> BaseDraft:
        avoid    = list(self.voice.avoid_phrases or [])
        system   = _POLISH_SYSTEM.format(
            min_words=_NOTE_WORDS[0],
            max_words=_NOTE_WORDS[1],
            voice_summary=_voice_summary(self.voice),
            avoid_phrases=", ".join(avoid) or "none",
        )
        user_msg = (
            f"Keywords: {', '.join(keywords)}\n\n"
            f"Rough draft:\n{rough_draft}"
        )

        raw = await self.llm.complete_json(system=system, user=user_msg, tier=ModelTier.GENERATE)
        out = _NoteOutput.model_validate(json.loads(raw))

        if _slop_check(out.content, avoid):
            _log.warning("Slop detected in user draft polish, re-prompting")
            raw = await self.llm.complete_json(system=system, user=user_msg, tier=ModelTier.GENERATE)
            out = _NoteOutput.model_validate(json.loads(raw))

        return BaseDraft(
            platform="substack",
            type=    "note",
            content= out.content,
            source=  "user_draft",
            status=  "needs_review",
        )


# ── Orchestrator ──────────────────────────────────────────────────────────────

@dataclass
class GeneratorResult:
    platform:     str
    drafts_saved: int
    skipped:      int = 0
    errors:       list[str] = field(default_factory=list)


async def run_generator(platform: str = "substack", user_id: int | None = None) -> GeneratorResult:
    """
    Full generation run for a platform:
      1. generate_comment() per post analysis
      2. generate_comment() per note analysis (draft_type="note")
      3. generate_content() once using all post analyses
    Saves all drafts to storage. QuotaExceededError stops immediately; other
    per-item errors are skipped and recorded in GeneratorResult.errors.
    """
    from src.core.http_client import QuotaExceededError

    voice = load_voice_profile()
    llm   = default_llm_client()
    gen   = SubstackGenerator(voice, llm)

    post_analyses, note_analyses = storage.get_analyses_for_generation(platform, user_id=user_id)

    drafts: list[BaseDraft] = []
    skipped: int = 0
    errors: list[str] = []

    for analysis in post_analyses:
        try:
            drafts.extend(await gen.generate_comment(analysis, draft_type="comment"))
        except QuotaExceededError:
            raise
        except Exception as exc:
            skipped += 1
            errors.append(f"post {analysis.post_url}: {exc}")
            _log.error("generator: post_url=%s — %s", analysis.post_url, exc)

    for analysis in note_analyses:
        try:
            drafts.extend(await gen.generate_comment(analysis, draft_type="comment"))
        except QuotaExceededError:
            raise
        except Exception as exc:
            skipped += 1
            errors.append(f"note {analysis.post_url}: {exc}")
            _log.error("generator: note_url=%s — %s", analysis.post_url, exc)

    if post_analyses:
        try:
            drafts.append(await gen.generate_content(post_analyses))
        except QuotaExceededError:
            raise
        except Exception as exc:
            skipped += 1
            errors.append(f"content: {exc}")
            _log.error("generator: generate_content failed — %s", exc)

    for draft in drafts:
        storage.save_draft(draft, user_id=user_id)

    _log.info("generator: saved %d drafts for platform=%s", len(drafts), platform)
    return GeneratorResult(platform=platform, drafts_saved=len(drafts), skipped=skipped, errors=errors)

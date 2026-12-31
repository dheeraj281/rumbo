"""Tests for src/substack/generator.py — no live LLM or API calls."""
from __future__ import annotations

import json
import os
import sqlite3

import pytest

from src.core.llm import LLMClient, ModelTier
from src.core.schemas import PostAnalysis, ToneAxes, VoiceProfile
from src.core.storage import init_db, upsert_seen_post_analysis, upsert_seen_note_analysis
from src.substack.generator import (
    GeneratorResult,
    SubstackGenerator,
    _slop_check,
    _word_count,
    run_generator,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def fresh_db(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_VOICE_PROFILE_PATH", str(tmp_path / "voice_profile.json"))
    init_db()
    with sqlite3.connect(str(tmp_path / "test.db")) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (email, first_name, last_name) VALUES ('default@test.com', 'D', 'U')"
        )


def _make_voice(avoid_phrases: list[str] | None = None) -> VoiceProfile:
    return VoiceProfile(
        username="test_user",
        platform="substack",
        personality_summary="Direct and analytical tech writer.",
        tone_axes=ToneAxes(
            formality="medium",
            humor="low",
            sarcasm="low",
            confidence="high",
            emotional_expression="low",
        ),
        sentence_style="short_punchy",
        uses_lists="sometimes",
        hedging_level="low",
        self_reference="moderate",
        opening_pattern="Start with a claim.",
        closing_pattern="End with a question.",
        humor_style=[],
        rhetorical_moves=["cite evidence", "steelman then rebut"],
        disagrees_as="direct_and_blunt",
        reply_patterns=[],
        natural_expressions=[],
        signature_phrases=[],
        avoid_phrases=avoid_phrases or [],
        topics_owned=["AI policy", "automation"],
        sample_quotes=[],
        final_voice_test="Sounds like a confident, evidence-first engineer.",
        extracted_at="2026-12-28T00:00:00Z",
        source="default_seed",
    )


def _make_analysis(**kwargs: object) -> PostAnalysis:
    defaults: dict[str, object] = {
        "post_url":          "https://example.com/p/1",
        "post_title":        "AI Will Replace All Jobs",
        "body_text":         "Full body text here.",
        "body_summary":      "Post argues AI displaces all workers.",
        "key_argument":      "AI will replace all jobs within 10 years.",
        "uncovered_angles":  ["cost assumption", "policy gap"],
        "best_angle":        "cost assumption",
        "relevance_score":   0.85,
    }
    defaults.update(kwargs)
    return PostAnalysis(**defaults)  # type: ignore[arg-type]


class _MockLLMClient(LLMClient):
    """Test double. Returns fixed JSON; never makes network calls."""

    def __init__(self, response: dict[str, str] | None = None) -> None:
        self._response = response or {
            "content": "The cost assumption here is flawed. Training runs cost $100M+.",
            "angle_used": "cost assumption",
        }

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        return json.dumps(self._response)


class _BadJsonLLMClient(LLMClient):
    """Returns invalid JSON — simulates a truncated or malformed LLM response."""

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        return "not valid json {"


class _SlopMockLLMClient(LLMClient):
    """Returns slop on first call, clean on second."""

    def __init__(self) -> None:
        self._calls = 0

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        self._calls += 1
        if self._calls == 1:
            return json.dumps({
                "content": "Great post! The cost assumption here is flawed.",
                "angle_used": "cost assumption",
            })
        return json.dumps({
            "content": "The cost assumption is flawed. $100M training runs change the math.",
            "angle_used": "cost assumption",
        })


# ── _slop_check ───────────────────────────────────────────────────────────────

def test_slop_check_detects_opener() -> None:
    assert _slop_check("Great post! Really interesting.", []) is True


def test_slop_check_detects_phrase() -> None:
    assert _slop_check("It's worth noting that this matters.", []) is True


def test_slop_check_detects_avoid_phrase() -> None:
    assert _slop_check("This is a game-changer for the industry.", ["game-changer"]) is True


def test_slop_check_clean_content() -> None:
    assert _slop_check("The cost assumption breaks down at scale.", ["leverage"]) is False


def test_slop_check_case_insensitive() -> None:
    assert _slop_check("GREAT POST! Well done.", []) is True


# ── _word_count ───────────────────────────────────────────────────────────────

def test_word_count_basic() -> None:
    assert _word_count("one two three") == 3


def test_word_count_empty() -> None:
    assert _word_count("") == 0


# ── generate_comment ──────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_generate_comment_returns_one_draft_per_angle() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient())
    analysis = _make_analysis(uncovered_angles=["cost assumption", "policy gap"])
    drafts = await gen.generate_comment(analysis, draft_type="comment")
    assert len(drafts) == 2
    assert all(d.type == "comment" for d in drafts)
    assert all(d.status == "needs_review" for d in drafts)


@pytest.mark.anyio
async def test_generate_comment_single_angle_produces_one_draft() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient())
    analysis = _make_analysis(uncovered_angles=["cost assumption"])
    drafts = await gen.generate_comment(analysis)
    assert len(drafts) == 1


@pytest.mark.anyio
async def test_generate_comment_caps_at_three_drafts() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient())
    analysis = _make_analysis(uncovered_angles=["a1", "a2", "a3", "a4", "a5"])
    drafts = await gen.generate_comment(analysis)
    assert len(drafts) == 3


@pytest.mark.anyio
async def test_generate_comment_note_type() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient())
    analysis = _make_analysis(uncovered_angles=["policy gap"])
    drafts = await gen.generate_comment(analysis, draft_type="note")
    assert drafts[0].type == "note"


@pytest.mark.anyio
async def test_generate_comment_reprompts_on_slop() -> None:
    voice  = _make_voice()
    mock   = _SlopMockLLMClient()
    gen    = SubstackGenerator(voice, mock)
    analysis = _make_analysis(uncovered_angles=["cost assumption"])
    drafts = await gen.generate_comment(analysis)
    assert mock._calls == 2
    assert not drafts[0].content.lower().startswith("great post")


@pytest.mark.anyio
async def test_generate_comment_avoids_voice_phrases() -> None:
    voice = _make_voice(avoid_phrases=["leverage"])
    gen   = SubstackGenerator(voice, _MockLLMClient({"content": "This leverages the data.", "angle_used": "cost"}))  # type: ignore[arg-type]
    # slop check fires on "leverage" (custom avoid phrase), re-prompt returns same — stored anyway
    analysis = _make_analysis(uncovered_angles=["cost assumption"])
    drafts = await gen.generate_comment(analysis)
    assert len(drafts) == 1  # stored with needs_review regardless


@pytest.mark.anyio
async def test_generate_comment_sets_source_pipeline() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient())
    analysis = _make_analysis(uncovered_angles=["cost assumption"])
    drafts = await gen.generate_comment(analysis)
    assert drafts[0].source == "pipeline"


# ── generate_content ──────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_generate_content_picks_highest_relevance() -> None:
    voice = _make_voice()
    mock  = _MockLLMClient({"content": "AI policy is broken."})
    gen   = SubstackGenerator(voice, mock)
    analyses = [
        _make_analysis(relevance_score=0.5, post_url="https://example.com/low"),
        _make_analysis(relevance_score=0.9, post_url="https://example.com/high"),
    ]
    draft = await gen.generate_content(analyses)
    assert draft.source_post_url == "https://example.com/high"
    assert draft.type == "note"
    assert draft.status == "needs_review"


@pytest.mark.anyio
async def test_generate_content_source_is_pipeline() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient({"content": "One clear idea here."}))
    draft = await gen.generate_content([_make_analysis()])
    assert draft.source == "pipeline"


# ── generate_from_draft ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_generate_from_draft_returns_user_draft_source() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient({"content": "AI policy is broken."}))
    draft = await gen.generate_from_draft("ai rules are bad", ["AI", "policy"])
    assert draft.source == "user_draft"
    assert draft.type == "note"
    assert draft.status == "needs_review"


@pytest.mark.anyio
async def test_generate_from_draft_no_angle_used() -> None:
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _MockLLMClient({"content": "Clean draft here."}))
    draft = await gen.generate_from_draft("rough text", ["keyword"])
    assert draft.angle_used is None


# ── run_generator ─────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_run_generator_saves_drafts(monkeypatch: pytest.MonkeyPatch, tmp_path: pytest.TempPathFactory) -> None:
    analysis = _make_analysis(uncovered_angles=["cost assumption"])
    upsert_seen_post_analysis("p1", analysis.model_dump_json(), user_id=1)

    voice = _make_voice()

    import src.substack.generator as gen_mod
    monkeypatch.setattr(gen_mod, "load_voice_profile", lambda: voice)
    monkeypatch.setattr(gen_mod, "default_llm_client", lambda: _MockLLMClient())

    result = await run_generator("substack")

    # 1 comment draft + 1 trend note = 2
    assert result.drafts_saved == 2
    assert result.platform == "substack"

    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT type, status FROM drafts").fetchall()
    assert len(rows) == 2
    assert all(r[1] == "needs_review" for r in rows)


@pytest.mark.anyio
async def test_run_generator_no_analyses_saves_no_drafts(monkeypatch: pytest.MonkeyPatch) -> None:
    voice = _make_voice()

    import src.substack.generator as gen_mod
    monkeypatch.setattr(gen_mod, "load_voice_profile", lambda: voice)
    monkeypatch.setattr(gen_mod, "default_llm_client", lambda: _MockLLMClient())

    result = await run_generator("substack")
    assert result.drafts_saved == 0


@pytest.mark.anyio
async def test_generate_comment_raises_on_bad_llm_json() -> None:
    """Must never: a blank or partial draft is stored when the LLM fails."""
    voice = _make_voice()
    gen   = SubstackGenerator(voice, _BadJsonLLMClient())
    analysis = _make_analysis(uncovered_angles=["cost assumption"])
    with pytest.raises((ValueError, Exception)):
        await gen.generate_comment(analysis)


@pytest.mark.anyio
async def test_run_generator_processes_note_analyses(monkeypatch: pytest.MonkeyPatch) -> None:
    analysis = _make_analysis(uncovered_angles=["policy gap"])
    upsert_seen_note_analysis("n1", analysis.model_dump_json(), user_id=1)

    voice = _make_voice()

    import src.substack.generator as gen_mod
    monkeypatch.setattr(gen_mod, "load_voice_profile", lambda: voice)
    monkeypatch.setattr(gen_mod, "default_llm_client", lambda: _MockLLMClient())

    result = await run_generator("substack")
    # 1 note draft (no post analyses, so no trend note)
    assert result.drafts_saved == 1

    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT type FROM drafts").fetchone()
    assert row[0] == "note"

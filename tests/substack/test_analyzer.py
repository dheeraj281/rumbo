"""Tests for src/substack/analyzer.py — pure helpers and analyze_post."""
from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.llm import LLMClient, ModelTier
from src.core.schemas import PostAnalysis, ToneAxes, VoiceProfile
from src.substack._models import (
    NoteReply,
    PostComment,
    PostCommentsResult,
    PostDetailsResult,
    SubstackPostDetail,
)
from src.substack._models import NoteDetailsResult
from src.substack.analyzer import (
    AnalyzerResult,
    _build_note_prompt,
    _build_post_prompt,
    _compress_comments,
    _compress_replies,
    _parse_analysis,
    analyze_note,
    analyze_post,
    run_analyzer,
)


# ── Fixtures ───────────────────────────────────────────────────────────────────

def _make_voice_profile() -> VoiceProfile:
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
        avoid_phrases=[],
        topics_owned=["AI safety", "LLM evals"],
        sample_quotes=[],
        final_voice_test="Sounds like a confident, evidence-first engineer.",
        extracted_at="2026-12-27T00:00:00Z",
        source="default_seed",
    )


def _make_comment(body: str, likes: int = 0) -> PostComment:
    return PostComment(body=body, likes=likes)


def _make_reply(body: str, likes: int = 0) -> NoteReply:
    return NoteReply(body=body, likes=likes)


def _valid_llm_response(**overrides: object) -> str:
    data: dict[str, object] = {
        "body_summary": "The post argues X.",
        "key_argument": "X is true.",
        "uncovered_angles": ["angle A", "angle B"],
        "best_angle": "Specific counter to X using evidence Y.",
        "relevance_score": 0.75,
    }
    data.update(overrides)
    return json.dumps(data)


class _MockLLMClient(LLMClient):
    """Test double for LLMClient — returns a fixed JSON string."""

    def __init__(self, response_json: str) -> None:
        self._response = response_json

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        return self._response


# ── _compress_comments ─────────────────────────────────────────────────────────

class TestCompressComments:
    def test_empty_returns_placeholder(self) -> None:
        assert _compress_comments([]) == "No comments yet."

    def test_single_comment_included(self) -> None:
        result = _compress_comments([_make_comment("Great post!")])
        assert "Great post!" in result

    def test_likes_appended(self) -> None:
        result = _compress_comments([_make_comment("Good point.", likes=42)])
        assert "[42 likes]" in result

    def test_zero_likes_not_appended(self) -> None:
        result = _compress_comments([_make_comment("Good point.", likes=0)])
        assert "likes" not in result

    def test_long_body_truncated(self) -> None:
        long_body = "x" * 300
        result = _compress_comments([_make_comment(long_body)])
        assert len(result) < 300
        assert "…" in result

    def test_empty_body_comment_skipped(self) -> None:
        result = _compress_comments([_make_comment(""), _make_comment("Real stance.")])
        assert "Real stance." in result
        lines = [l for l in result.splitlines() if l.strip()]
        assert len(lines) == 1

    def test_multiple_comments_each_on_own_line(self) -> None:
        comments = [_make_comment("A"), _make_comment("B"), _make_comment("C")]
        result = _compress_comments(comments)
        assert result.count("\n") == 2


# ── _compress_replies ──────────────────────────────────────────────────────────

class TestCompressReplies:
    def test_empty_returns_placeholder(self) -> None:
        assert _compress_replies([]) == "No replies yet."

    def test_reply_body_included(self) -> None:
        result = _compress_replies([_make_reply("Interesting take.")])
        assert "Interesting take." in result

    def test_likes_appended(self) -> None:
        result = _compress_replies([_make_reply("Good.", likes=5)])
        assert "[5 likes]" in result


# ── _build_post_prompt ─────────────────────────────────────────────────────────

class TestBuildPostPrompt:
    def test_contains_title(self) -> None:
        vp = _make_voice_profile()
        result = _build_post_prompt("My Title", "Body text.", "- stance", vp)
        assert "My Title" in result

    def test_contains_body(self) -> None:
        vp = _make_voice_profile()
        result = _build_post_prompt("T", "The actual body.", "- stance", vp)
        assert "The actual body." in result

    def test_contains_comment_stances(self) -> None:
        vp = _make_voice_profile()
        result = _build_post_prompt("T", "B", "- stance from reader", vp)
        assert "stance from reader" in result

    def test_contains_voice_profile_topics(self) -> None:
        vp = _make_voice_profile()
        result = _build_post_prompt("T", "B", "- s", vp)
        assert "AI safety" in result

    def test_long_body_truncated_to_3000(self) -> None:
        vp = _make_voice_profile()
        long_body = "x" * 4000
        result = _build_post_prompt("T", long_body, "- s", vp)
        assert "…" in result
        assert "x" * 3001 not in result


# ── _build_note_prompt ─────────────────────────────────────────────────────────

class TestBuildNotePrompt:
    def test_contains_note_body(self) -> None:
        vp = _make_voice_profile()
        result = _build_note_prompt("Note body here.", "No replies yet.", vp)
        assert "Note body here." in result

    def test_contains_replies(self) -> None:
        vp = _make_voice_profile()
        result = _build_note_prompt("N", "- a reply stance", vp)
        assert "a reply stance" in result


# ── _parse_analysis ────────────────────────────────────────────────────────────

class TestParseAnalysis:
    def test_valid_response_returns_post_analysis(self) -> None:
        result = _parse_analysis(
            _valid_llm_response(), "https://sub.com/p/post", "Post Title", "Full body."
        )
        assert isinstance(result, PostAnalysis)
        assert result.post_url == "https://sub.com/p/post"
        assert result.post_title == "Post Title"
        assert result.body_text == "Full body."
        assert result.relevance_score == pytest.approx(0.75)
        assert len(result.uncovered_angles) == 2

    def test_non_json_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="non-JSON"):
            _parse_analysis("not json at all", "url", "title", "body")

    def test_missing_field_raises_value_error(self) -> None:
        data = json.dumps({"body_summary": "s", "key_argument": "k"})
        with pytest.raises(ValueError, match="missing fields"):
            _parse_analysis(data, "url", "title", "body")

    def test_non_numeric_score_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="relevance_score"):
            _parse_analysis(
                _valid_llm_response(relevance_score="high"), "url", "title", "body"
            )

    def test_empty_uncovered_angles_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="uncovered_angles"):
            _parse_analysis(
                _valid_llm_response(uncovered_angles=[]), "url", "title", "body"
            )

    def test_integer_score_accepted_as_float(self) -> None:
        result = _parse_analysis(
            _valid_llm_response(relevance_score=1), "url", "title", "body"
        )
        assert result.relevance_score == pytest.approx(1.0)

    def test_body_summary_stored(self) -> None:
        result = _parse_analysis(
            _valid_llm_response(body_summary="Summary here."), "url", "title", "body"
        )
        assert result.body_summary == "Summary here."


# ── analyze_post helpers ───────────────────────────────────────────────────────

def _make_post_row(
    post_id: str = "p1",
    is_paid: int = 0,
    url: str = "https://sub.com/p/post",
    title: str = "Test Post",
) -> dict[str, Any]:
    return {"post_id": post_id, "is_paid": is_paid, "url": url, "title": title}


# ── analyze_post ───────────────────────────────────────────────────────────────

class TestAnalyzePost:
    @pytest.mark.anyio
    async def test_returns_post_analysis_for_free_post(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "src.substack.api.post_details",
            AsyncMock(return_value=PostDetailsResult(
                post=SubstackPostDetail(body_text="Full body text.")
            )),
        )
        monkeypatch.setattr(
            "src.substack.api.post_comments",
            AsyncMock(return_value=PostCommentsResult(
                comments=[PostComment(body="A comment.")]
            )),
        )
        result = await analyze_post(
            _make_post_row(),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert isinstance(result, PostAnalysis)
        assert result.body_text == "Full body text."
        assert result.post_url == "https://sub.com/p/post"

    @pytest.mark.anyio
    async def test_returns_none_for_paywalled_post(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        api_called = []
        monkeypatch.setattr(
            "src.substack.api.post_details",
            AsyncMock(side_effect=lambda **_: api_called.append(1)),
        )
        result = await analyze_post(
            _make_post_row(is_paid=1),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert result is None
        assert api_called == []

    @pytest.mark.anyio
    async def test_returns_none_on_api_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.core.http_client import UpstreamError
        monkeypatch.setattr(
            "src.substack.api.post_details",
            AsyncMock(side_effect=UpstreamError("upstream fail")),
        )
        result = await analyze_post(
            _make_post_row(),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert result is None

    @pytest.mark.anyio
    async def test_reraises_quota_exceeded_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.core.http_client import QuotaExceededError
        monkeypatch.setattr(
            "src.substack.api.post_details",
            AsyncMock(side_effect=QuotaExceededError("quota hit")),
        )
        with pytest.raises(QuotaExceededError):
            await analyze_post(
                _make_post_row(),
                _make_voice_profile(),
                llm_client=_MockLLMClient(_valid_llm_response()),
            )

    @pytest.mark.anyio
    async def test_post_comments_called_with_relevance_sort(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "src.substack.api.post_details",
            AsyncMock(return_value=PostDetailsResult(
                post=SubstackPostDetail(body_text="Body.")
            )),
        )
        comments_mock = AsyncMock(return_value=PostCommentsResult(comments=[]))
        monkeypatch.setattr("src.substack.api.post_comments", comments_mock)
        await analyze_post(
            _make_post_row(),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        comments_mock.assert_called_once()
        _, kwargs = comments_mock.call_args
        assert kwargs.get("sort_by") == "relevance"

    @pytest.mark.anyio
    async def test_missing_body_text_uses_empty_string(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "src.substack.api.post_details",
            AsyncMock(return_value=PostDetailsResult(post=SubstackPostDetail(body_text=None))),
        )
        monkeypatch.setattr(
            "src.substack.api.post_comments",
            AsyncMock(return_value=PostCommentsResult(comments=[])),
        )
        result = await analyze_post(
            _make_post_row(),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert result is not None
        assert result.body_text == ""


# ── analyze_note helpers ───────────────────────────────────────────────────────

def _make_note_row(
    note_id: str = "n1",
    body: str = "An interesting note about AI safety.",
    url: str = "https://substack.com/note/n1",
) -> dict[str, Any]:
    return {"note_id": note_id, "body": body, "url": url}


# ── analyze_note ───────────────────────────────────────────────────────────────

class TestAnalyzeNote:
    @pytest.mark.anyio
    async def test_returns_post_analysis_for_note(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "src.substack.api.note_details",
            AsyncMock(return_value=NoteDetailsResult(
                replies=[NoteReply(body="A reply.")]
            )),
        )
        result = await analyze_note(
            _make_note_row(),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert isinstance(result, PostAnalysis)
        assert result.post_url == "https://substack.com/note/n1"
        assert result.body_text == "An interesting note about AI safety."

    @pytest.mark.anyio
    async def test_post_title_is_first_80_chars_of_body(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        long_body = "x" * 200
        monkeypatch.setattr(
            "src.substack.api.note_details",
            AsyncMock(return_value=NoteDetailsResult(replies=[])),
        )
        result = await analyze_note(
            _make_note_row(body=long_body),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert result is not None
        assert result.post_title == "x" * 80

    @pytest.mark.anyio
    async def test_returns_none_on_api_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.core.http_client import UpstreamError
        monkeypatch.setattr(
            "src.substack.api.note_details",
            AsyncMock(side_effect=UpstreamError("fail")),
        )
        result = await analyze_note(
            _make_note_row(),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert result is None

    @pytest.mark.anyio
    async def test_reraises_quota_exceeded_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.core.http_client import QuotaExceededError
        monkeypatch.setattr(
            "src.substack.api.note_details",
            AsyncMock(side_effect=QuotaExceededError("quota")),
        )
        with pytest.raises(QuotaExceededError):
            await analyze_note(
                _make_note_row(),
                _make_voice_profile(),
                llm_client=_MockLLMClient(_valid_llm_response()),
            )

    @pytest.mark.anyio
    async def test_empty_body_uses_empty_string(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "src.substack.api.note_details",
            AsyncMock(return_value=NoteDetailsResult(replies=[])),
        )
        result = await analyze_note(
            _make_note_row(body=""),
            _make_voice_profile(),
            llm_client=_MockLLMClient(_valid_llm_response()),
        )
        assert result is not None
        assert result.body_text == ""
        assert result.post_title == ""


# ── run_analyzer ───────────────────────────────────────────────────────────────

def _make_analysis() -> PostAnalysis:
    return PostAnalysis(
        post_url="https://sub.com/p/p1",
        post_title="T",
        body_text="body",
        body_summary="summary",
        key_argument="arg",
        uncovered_angles=["angle A"],
        best_angle="Specific angle.",
        relevance_score=0.8,
    )


def _patch_storage(
    monkeypatch: pytest.MonkeyPatch,
    post_rows: list[dict[str, Any]] | None = None,
    note_rows: list[dict[str, Any]] | None = None,
) -> dict[str, MagicMock]:
    """Patch the storage layer used by run_analyzer. Returns mocks for assertion."""
    mocks: dict[str, MagicMock] = {}

    monkeypatch.setattr("src.core.storage.get_unprocessed_posts", MagicMock(return_value=post_rows or []))
    monkeypatch.setattr("src.core.storage.get_unprocessed_notes", MagicMock(return_value=note_rows or []))

    for name in ("upsert_seen_post_analysis", "upsert_seen_note_analysis",
                 "mark_post_processed", "mark_note_processed"):
        m = MagicMock()
        monkeypatch.setattr(f"src.core.storage.{name}", m)
        mocks[name] = m

    return mocks


class TestRunAnalyzer:
    @pytest.mark.anyio
    async def test_processes_post_stores_analysis_and_marks_done(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _patch_storage(monkeypatch, post_rows=[_make_post_row("p1")])
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(return_value=_make_analysis()),
        )
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        mocks["upsert_seen_post_analysis"].assert_called_once()
        call_args = mocks["upsert_seen_post_analysis"].call_args
        assert call_args[0][0] == "p1"
        assert call_args[0][1] is not None   # analysis JSON stored
        mocks["mark_post_processed"].assert_called_once_with("p1", 1)

    @pytest.mark.anyio
    async def test_stores_null_for_skipped_post(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _patch_storage(monkeypatch, post_rows=[_make_post_row("p1")])
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(return_value=None),  # skipped (paywalled / API error)
        )
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        call_args = mocks["upsert_seen_post_analysis"].call_args
        assert call_args[0][1] is None

    @pytest.mark.anyio
    async def test_continues_after_single_post_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _patch_storage(
            monkeypatch,
            post_rows=[_make_post_row("p1"), _make_post_row("p2")],
        )
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(side_effect=[RuntimeError("oops"), _make_analysis()]),
        )
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        assert mocks["mark_post_processed"].call_count == 1  # only p2 succeeded
        mocks["mark_post_processed"].assert_called_once_with("p2", 1)
        assert mocks["upsert_seen_post_analysis"].call_count == 1  # only p2 got analysis

    @pytest.mark.anyio
    async def test_reraises_quota_exceeded_and_stops(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.core.http_client import QuotaExceededError
        _patch_storage(
            monkeypatch,
            post_rows=[_make_post_row("p1"), _make_post_row("p2")],
        )
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(side_effect=QuotaExceededError("quota")),
        )
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        with pytest.raises(QuotaExceededError):
            await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))

    @pytest.mark.anyio
    async def test_processes_note_and_marks_done(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mocks = _patch_storage(monkeypatch, note_rows=[_make_note_row("n1")])
        monkeypatch.setattr("src.substack.analyzer.analyze_post", AsyncMock(return_value=None))
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_note",
            AsyncMock(return_value=_make_analysis()),
        )
        await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        mocks["upsert_seen_note_analysis"].assert_called_once()
        mocks["mark_note_processed"].assert_called_once_with("n1", 1)


# ── AnalyzerResult ─────────────────────────────────────────────────────────────

class TestAnalyzerResult:
    @pytest.mark.anyio
    async def test_returns_analyzer_result_instance(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _patch_storage(monkeypatch, post_rows=[_make_post_row("p1")])
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(return_value=_make_analysis()),
        )
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        result = await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        assert isinstance(result, AnalyzerResult)

    @pytest.mark.anyio
    async def test_counts_analyzed_posts_and_notes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _patch_storage(
            monkeypatch,
            post_rows=[_make_post_row("p1"), _make_post_row("p2")],
            note_rows=[_make_note_row("n1")],
        )
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(return_value=_make_analysis()),
        )
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_note",
            AsyncMock(return_value=_make_analysis()),
        )
        result = await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        assert result.posts_analyzed == 2
        assert result.notes_analyzed == 1
        assert result.skipped == 0
        assert result.errors == []

    @pytest.mark.anyio
    async def test_counts_skipped_on_per_item_failure(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _patch_storage(
            monkeypatch,
            post_rows=[_make_post_row("p1"), _make_post_row("p2")],
        )
        monkeypatch.setattr(
            "src.substack.analyzer.analyze_post",
            AsyncMock(side_effect=[RuntimeError("oops"), _make_analysis()]),
        )
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        result = await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        assert result.posts_analyzed == 1
        assert result.skipped == 1
        assert len(result.errors) == 1
        assert "p1" in result.errors[0]

    @pytest.mark.anyio
    async def test_empty_run_returns_zero_counts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _patch_storage(monkeypatch)
        monkeypatch.setattr("src.substack.analyzer.analyze_post", AsyncMock(return_value=None))
        monkeypatch.setattr("src.substack.analyzer.analyze_note", AsyncMock(return_value=None))
        result = await run_analyzer(_make_voice_profile(), user_id=1, llm_client=_MockLLMClient(_valid_llm_response()))
        assert result.posts_analyzed == 0
        assert result.notes_analyzed == 0
        assert result.skipped == 0

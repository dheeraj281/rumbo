"""Tests for src/core/voice_profile.py — file-based voice profile."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.voice_profile import (
    DEFAULT_VOICE_PROFILE,
    VoiceProfileBuildError,
    build_voice_profile,
    load_voice_profile,
)


@pytest.fixture(autouse=True)
def isolated_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    profile_file = tmp_path / "voice_profile.json"
    monkeypatch.setenv("RUMBO_VOICE_PROFILE_PATH", str(profile_file))
    return profile_file


# ── DEFAULT_VOICE_PROFILE constant ─────────────────────────────────────────────

def test_default_voice_profile_source_is_seed() -> None:
    assert DEFAULT_VOICE_PROFILE.source == "default_seed"


def test_default_voice_profile_avoid_phrases_contains_expected() -> None:
    assert "That's a fascinating perspective" in DEFAULT_VOICE_PROFILE.avoid_phrases


def test_default_voice_profile_has_five_sample_quotes() -> None:
    assert len(DEFAULT_VOICE_PROFILE.sample_quotes) >= 5


def test_default_voice_profile_platform_is_substack() -> None:
    assert DEFAULT_VOICE_PROFILE.platform == "substack"


# ── load_voice_profile ─────────────────────────────────────────────────────────

def test_load_voice_profile_writes_default_when_file_missing(isolated_profile: Path) -> None:
    assert not isolated_profile.exists()
    result = load_voice_profile()
    assert isolated_profile.exists()
    assert result.source == "default_seed"


def test_load_voice_profile_writing_default_is_idempotent(isolated_profile: Path) -> None:
    load_voice_profile()
    load_voice_profile()
    assert isolated_profile.exists()
    result = load_voice_profile()
    assert result.source == "default_seed"


def test_load_voice_profile_reads_existing_file(isolated_profile: Path) -> None:
    custom = DEFAULT_VOICE_PROFILE.model_copy(update={"source": "llm_extracted"})
    isolated_profile.write_text(custom.model_dump_json(), encoding="utf-8")
    result = load_voice_profile()
    assert result.source == "llm_extracted"


def test_load_voice_profile_makes_no_llm_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []
    try:
        import openai
        monkeypatch.setattr(openai, "AsyncOpenAI", lambda *a, **kw: called.append("openai"))
    except ImportError:
        pass
    load_voice_profile()
    assert called == []


# ── build_voice_profile ────────────────────────────────────────────────────────

def _make_mock_openai_client(profile: Any) -> MagicMock:
    parsed_message = MagicMock()
    parsed_message.parsed = profile
    choice = MagicMock()
    choice.message = parsed_message
    completion = MagicMock()
    completion.choices = [choice]
    client = MagicMock()
    client.beta.chat.completions.parse = AsyncMock(return_value=completion)
    return client


def _make_mock_posts(n: int) -> list[MagicMock]:
    posts = []
    for i in range(n):
        p = MagicMock()
        p.title = f"Post {i}"
        p.subtitle = f"Subtitle {i}"
        p.snippet = f"Snippet for post {i}"
        posts.append(p)
    return posts


@pytest.mark.anyio
async def test_build_voice_profile_happy_path(
    isolated_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    llm_profile = DEFAULT_VOICE_PROFILE.model_copy(update={"source": "llm_extracted"})
    mock_client = _make_mock_openai_client(llm_profile)

    mock_result = MagicMock()
    mock_result.posts = _make_mock_posts(5)

    with __import__("unittest.mock").mock.patch(
        "src.substack.api.user_posts", new=AsyncMock(return_value=mock_result)
    ):
        result = await build_voice_profile("test_user", openai_client=mock_client)

    assert result.source == "llm_extracted"
    assert isolated_profile.exists()
    mock_client.beta.chat.completions.parse.assert_called_once()


@pytest.mark.anyio
async def test_build_voice_profile_openai_failure_raises_build_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = AsyncMock(side_effect=RuntimeError("quota"))

    mock_result = MagicMock()
    mock_result.posts = _make_mock_posts(3)

    with __import__("unittest.mock").mock.patch(
        "src.substack.api.user_posts", new=AsyncMock(return_value=mock_result)
    ):
        with pytest.raises(VoiceProfileBuildError):
            await build_voice_profile("test_user", openai_client=mock_client)


@pytest.mark.anyio
async def test_build_voice_profile_openai_failure_preserves_existing_file(
    isolated_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    existing = DEFAULT_VOICE_PROFILE.model_copy(update={"source": "default_seed"})
    isolated_profile.write_text(existing.model_dump_json(), encoding="utf-8")

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = AsyncMock(side_effect=RuntimeError("timeout"))

    mock_result = MagicMock()
    mock_result.posts = _make_mock_posts(3)

    with __import__("unittest.mock").mock.patch(
        "src.substack.api.user_posts", new=AsyncMock(return_value=mock_result)
    ):
        with pytest.raises(VoiceProfileBuildError):
            await build_voice_profile("test_user", openai_client=mock_client)

    preserved = load_voice_profile()
    assert preserved.source == "default_seed"


@pytest.mark.anyio
async def test_build_voice_profile_user_posts_failure_raises_build_error() -> None:
    mock_client = MagicMock()

    with __import__("unittest.mock").mock.patch(
        "src.substack.api.user_posts", new=AsyncMock(side_effect=RuntimeError("network"))
    ):
        with pytest.raises(VoiceProfileBuildError):
            await build_voice_profile("test_user", openai_client=mock_client)

    mock_client.beta.chat.completions.parse.assert_not_called()


@pytest.mark.anyio
async def test_build_voice_profile_caps_posts_at_sample_size(
    isolated_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VOICE_SAMPLE_SIZE", "3")
    import importlib
    import src.core.voice_profile as vp_module
    importlib.reload(vp_module)

    captured: list[str] = []

    async def fake_parse(**kwargs: Any) -> Any:
        captured.append(kwargs["messages"][-1]["content"])
        llm_profile = DEFAULT_VOICE_PROFILE.model_copy(update={"source": "llm_extracted"})
        parsed_message = MagicMock()
        parsed_message.parsed = llm_profile
        choice = MagicMock()
        choice.message = parsed_message
        completion = MagicMock()
        completion.choices = [choice]
        return completion

    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = fake_parse

    mock_result = MagicMock()
    mock_result.posts = _make_mock_posts(25)

    with __import__("unittest.mock").mock.patch(
        "src.substack.api.user_posts", new=AsyncMock(return_value=mock_result)
    ):
        await vp_module.build_voice_profile("test_user", openai_client=mock_client)

    assert len(captured) == 1
    assert "Post 3" not in captured[0]
    assert "Post 0" in captured[0]

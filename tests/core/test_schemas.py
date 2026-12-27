"""Tests for src/core/schemas.py — VoiceProfile and ToneAxes models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.core.schemas import ToneAxes, VoiceProfile

VALID_TONE_AXES = {
    "formality": "low",
    "humor": "medium",
    "sarcasm": "medium",
    "confidence": "medium",
    "emotional_expression": "medium",
}

VALID_VOICE_PROFILE = {
    "username": "u/test_user",
    "platform": "reddit",
    "personality_summary": "A curious engineer who enjoys exploring ideas.",
    "tone_axes": VALID_TONE_AXES,
    "sentence_style": "short_punchy",
    "uses_lists": "rarely",
    "hedging_level": "medium",
    "self_reference": "moderate",
    "opening_pattern": "Starts with a personal experience or observation.",
    "closing_pattern": "Invites others to share their experience.",
    "humor_style": ["spot_the_irony", "relatable_observation"],
    "rhetorical_moves": ["finds unexpected angle", "acknowledges contradiction"],
    "disagrees_as": "diplomatic",
    "reply_patterns": ["add unexpected angle", "agree via personal experience"],
    "natural_expressions": ["Oh man...", "Kinda...", "lol"],
    "signature_phrases": ["I don't even remember the last time..."],
    "avoid_phrases": ["That's a fascinating perspective", "You raise a valid point"],
    "topics_owned": ["AI and everyday life", "software engineering"],
    "sample_quotes": [
        "and the time you save using AI is probably going to be spent explaining why the next task still takes time.. lol.",
        "Oh man, I don't even remember the last time I used a debugger.",
    ],
    "final_voice_test": "Would this sound like something I'd casually type, or like something ChatGPT wrote?",
    "extracted_at": "2026-12-27T10:00:00Z",
    "source": "default_seed",
}


def test_voice_profile_parses_all_fields() -> None:
    profile = VoiceProfile.model_validate(VALID_VOICE_PROFILE)
    assert profile.username == "u/test_user"
    assert profile.platform == "reddit"
    assert profile.sentence_style == "short_punchy"
    assert profile.source == "default_seed"
    assert len(profile.avoid_phrases) == 2
    assert len(profile.sample_quotes) == 2


def test_tone_axes_accessible_via_nested_model() -> None:
    profile = VoiceProfile.model_validate(VALID_VOICE_PROFILE)
    assert profile.tone_axes.formality == "low"
    assert profile.tone_axes.humor == "medium"
    assert profile.tone_axes.sarcasm == "medium"
    assert profile.tone_axes.confidence == "medium"
    assert profile.tone_axes.emotional_expression == "medium"


def test_voice_profile_ignores_unknown_extra_keys() -> None:
    data = {**VALID_VOICE_PROFILE, "unknown_future_field": "some_value", "another_extra": 42}
    profile = VoiceProfile.model_validate(data)
    assert profile.username == "u/test_user"


def test_tone_axes_ignores_unknown_extra_keys() -> None:
    data = {**VALID_TONE_AXES, "new_axis": "high"}
    axes = ToneAxes.model_validate(data)
    assert axes.formality == "low"


def test_source_rejects_invalid_literal() -> None:
    data = {**VALID_VOICE_PROFILE, "source": "manually_entered"}
    with pytest.raises(ValidationError):
        VoiceProfile.model_validate(data)


def test_sentence_style_rejects_invalid_literal() -> None:
    data = {**VALID_VOICE_PROFILE, "sentence_style": "very_long"}
    with pytest.raises(ValidationError):
        VoiceProfile.model_validate(data)


def test_tone_axes_rejects_invalid_literal() -> None:
    data = {**VALID_VOICE_PROFILE, "tone_axes": {**VALID_TONE_AXES, "formality": "very_formal"}}
    with pytest.raises(ValidationError):
        VoiceProfile.model_validate(data)


def test_disagrees_as_rejects_invalid_literal() -> None:
    data = {**VALID_VOICE_PROFILE, "disagrees_as": "passive_aggressive"}
    with pytest.raises(ValidationError):
        VoiceProfile.model_validate(data)

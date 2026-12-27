"""
Voice profile — file-based storage.

Reads and writes a single voice_profile.json file. No database involved.
Path is configurable via RUMBO_VOICE_PROFILE_PATH (default: voice_profile.json).

load_voice_profile() — read the file; write default on first run if missing.
build_voice_profile(username) — LLM extraction (--rebuild-voice only); overwrites the file.

Design: docs/features/03-voice-profile/DESIGN.md
"""

from __future__ import annotations

import logging
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.core.schemas import ToneAxes, VoiceProfile

if TYPE_CHECKING:
    from collections.abc import Sequence

    from openai import AsyncOpenAI

_log = logging.getLogger(__name__)

_MAX_SAMPLE_SIZE = int(os.environ.get("VOICE_SAMPLE_SIZE", "20"))
_MAX_CHARS = 20_000


def _profile_path() -> Path:
    return Path(os.environ.get("RUMBO_VOICE_PROFILE_PATH", "src/substack/voice_profile.json"))


class VoiceProfileBuildError(Exception):
    """Raised when LLM extraction fails. The existing file is preserved."""


DEFAULT_VOICE_PROFILE = VoiceProfile(
    username="",
    platform="substack",
    personality_summary=(
        "An engineer who enjoys exploring ideas, questioning assumptions, making "
        "occasional jokes, and sharing personal experiences without sounding like "
        "an expert delivering a lecture."
    ),
    tone_axes=ToneAxes(
        formality="low",
        humor="medium",
        sarcasm="medium",
        confidence="medium",
        emotional_expression="medium",
    ),
    sentence_style="short_punchy",
    uses_lists="rarely",
    hedging_level="medium",
    self_reference="moderate",
    opening_pattern=(
        "Starts with personal experience, surprising observation, contradiction, "
        "or question. Never abstract claims."
    ),
    closing_pattern=(
        "Invites others to share real experiences. Sometimes ends with an open "
        "observation, not always a question."
    ),
    humor_style=["spot_the_irony", "relatable_observation", "light_teasing"],
    rhetorical_moves=[
        "finds unexpected angle",
        "adds implication original commenter missed",
        "uses analogy",
        "acknowledges contradiction",
    ],
    disagrees_as="diplomatic",
    reply_patterns=[
        "add unexpected angle",
        "agree via personal experience",
        "use humor instead of debate",
        "introduce an idea",
        "acknowledge a good point",
    ],
    natural_expressions=[
        "Oh man...", "Lol...", "Kinda...", "I wonder if...", "But yeah...",
        "Can't deny...", "Looks like...", "That's actually interesting...", "...lol.",
    ],
    signature_phrases=[
        "and the time you save using AI is probably going to be spent...",
        "Oh man, I don't even remember the last time...",
    ],
    avoid_phrases=[
        "That's a fascinating perspective",
        "You raise a valid point",
        "This highlights a broader issue",
        "There's a deeper implication here",
        "It's a double-edged sword",
        "This really resonates with me",
        "The key takeaway is...",
        "We need to strike a balance",
        "AI is fundamentally reshaping the landscape",
        "That's a genuine concern",
    ],
    topics_owned=[
        "AI and everyday life",
        "software engineering",
        "debugging",
        "AI coding tools",
        "trust and authenticity in AI content",
        "unexpected consequences of AI adoption",
    ],
    sample_quotes=[
        (
            "and the time you save using AI is probably going to be spent explaining "
            "why the next task still takes time.. lol."
        ),
        (
            "So AI kinda replaced a lawyer in your case. Looks like software engineers "
            "and artists aren't the only ones who should be worried...lol."
        ),
        (
            "Oh man, I don't even remember the last time I used a debugger. Kinda miss "
            "the days of digging through Stack Overflow and figuring out why things "
            "broke instead of just taking the fix."
        ),
        (
            "Lol, you sound pretty pissed off with AI. I was just talking about regular "
            "software development, but yeah, can't deny it's making life easier for "
            "scammers and hackers too."
        ),
        (
            "What if we had something that could verify whether a photo was genuinely "
            "captured by a camera or generated or manipulated by AI? No idea if something "
            "like this already exists, but feels like something we're going to need more "
            "and more."
        ),
    ],
    final_voice_test=(
        "Would this sound like something I'd casually type on Reddit, or like something "
        "ChatGPT wrote to sound thoughtful? If it sounds like the latter, rewrite it."
    ),
    extracted_at="2026-12-27T00:00:00+00:00",
    source="default_seed",
)


def load_voice_profile() -> VoiceProfile:
    """
    Read voice_profile.json. If the file doesn't exist, write the default and return it.
    """
    path = _profile_path()
    if not path.exists():
        _write_profile(DEFAULT_VOICE_PROFILE)
        return DEFAULT_VOICE_PROFILE
    return VoiceProfile.model_validate_json(path.read_text(encoding="utf-8"))


def _write_profile(profile: VoiceProfile) -> None:
    path = _profile_path()
    path.write_text(profile.model_dump_json(indent=2), encoding="utf-8")


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


def _compress_posts(posts: Sequence[Any]) -> str:
    parts = []
    for p in posts:
        pieces = [
            getattr(p, "title", None) or "",
            getattr(p, "subtitle", None) or "",
            getattr(p, "snippet", None) or "",
        ]
        text = _strip_html(" ".join(s for s in pieces if s).strip())
        if text:
            parts.append(text)
    return "\n\n".join(parts)[:_MAX_CHARS]


async def build_voice_profile(
    username: str,
    platform: str = "substack",
    *,
    openai_client: AsyncOpenAI | None = None,
) -> VoiceProfile:
    """
    Fetch recent posts, extract a VoiceProfile via GPT-4o, overwrite voice_profile.json.
    Raises VoiceProfileBuildError on any failure — existing file is preserved.
    Only called when --rebuild-voice is passed.
    """
    path = _profile_path()
    backup: str | None = path.read_text(encoding="utf-8") if path.exists() else None

    try:
        from openai import AsyncOpenAI as _AsyncOpenAI

        from src.substack import api

        result = await api.user_posts(username=username)
        posts = result.posts[:_MAX_SAMPLE_SIZE]
        compressed = _compress_posts(posts)

        client = openai_client or _AsyncOpenAI()
        now = datetime.now(UTC).isoformat()

        system_prompt = (
            f"You are a writing voice analyst. Extract the author's voice profile from "
            f"the Substack writing samples below. Username: '{username}'. "
            f"Platform: '{platform}'. Set source to 'llm_extracted'. "
            f"Set extracted_at to '{now}'."
        )
        completion = await client.beta.chat.completions.parse(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": compressed},
            ],
            response_format=VoiceProfile,
        )
        profile = completion.choices[0].message.parsed
        if profile is None:
            raise ValueError("OpenAI returned no parsed profile")

        profile = profile.model_copy(update={
            "source": "llm_extracted",
            "extracted_at": now,
            "platform": platform,
            "username": username,
        })
        _write_profile(profile)
        return profile

    except VoiceProfileBuildError:
        raise
    except Exception as exc:
        _log.error("build_voice_profile failed for username=%s: %s", username, exc)
        if backup is not None:
            path.write_text(backup, encoding="utf-8")
        raise VoiceProfileBuildError(str(exc)) from exc

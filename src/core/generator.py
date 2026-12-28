"""
BaseGenerator — abstract base class for all platform content generators.

Every platform generator (SubstackGenerator, TwitterGenerator, etc.)
must extend this class and implement both abstract methods.

Rules:
- Never call LLMClient directly here — delegate to concrete subclasses
- Voice profile is injected via constructor — never loaded inside a method
- LLMClient is injected via constructor — never instantiated inside a method
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.llm import LLMClient
    from src.core.schemas import BaseDraft, PostAnalysis, VoiceProfile


class BaseGenerator(ABC):
    """
    Abstract generator. Subclass once per platform.

    Constructor args are injected by the platform pipeline — never resolved here.
    """

    def __init__(self, voice: VoiceProfile, llm: LLMClient) -> None:
        self.voice = voice
        self.llm   = llm

    @abstractmethod
    async def generate_comment(
        self, analysis: PostAnalysis, draft_type: str = "comment"
    ) -> list[BaseDraft]:
        """
        Generate 1–3 drafts for a single post or note analysis.
        draft_type: "comment" (80–300 words) or "note" (50–150 words).
        """
        ...

    @abstractmethod
    async def generate_content(self, analyses: list[PostAnalysis]) -> BaseDraft:
        """
        Generate one trend note per run. Picks the highest relevance_score as seed.
        """
        ...

    @abstractmethod
    async def generate_from_draft(
        self, rough_draft: str, keywords: list[str]
    ) -> BaseDraft:
        """
        Polish a user-supplied rough draft into a note in their voice.
        Never changes the user's argument — only language and structure.
        """
        ...

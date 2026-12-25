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
    async def generate_comment(self, analysis: PostAnalysis) -> list[BaseDraft]:
        """
        Generate 2-3 comment draft options for a single post.
        Each draft must have type="comment" and content stripped of avoid_phrases.
        """
        ...

    @abstractmethod
    async def generate_content(self, trend_summary: str) -> BaseDraft:
        """
        Generate one platform-native content draft (note, thread, post, etc.)
        based on the week's trending themes.
        """
        ...

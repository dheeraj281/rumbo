"""
Substack content generator.

Extends BaseGenerator to produce Substack-specific comment and note drafts.
Formats comments for Substack conventions: 100-300 words, adds to the conversation.

LLM calls via self.llm (LLMClient — Model.GENERATE, gpt-4o), inherited from BaseGenerator.
Never instantiates LLMClient directly.

Design: docs/features/05-generator/DESIGN.md
"""

from __future__ import annotations

from src.core.generator import BaseGenerator
from src.core.schemas import BaseDraft, PostAnalysis  # noqa: TC001

# TODO: implement in feature 05-generator


class SubstackGenerator(BaseGenerator):

    async def generate_comment(self, analysis: PostAnalysis) -> list[BaseDraft]:
        # Substack: 100-300 words, adds uncovered angle, strips avoid_phrases
        raise NotImplementedError

    async def generate_content(self, trend_summary: str) -> BaseDraft:
        # Substack Note: 150-300 words, one clear idea, punchy
        raise NotImplementedError

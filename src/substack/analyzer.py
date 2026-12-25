"""
Substack post analyzer.

For each discovered post: fetches existing comments, identifies uncovered angles,
scores relevance against the user's voice profile, and returns a PostAnalysis.

LLM calls via src.core.llm.LLMClient (Model.CLASSIFY — gpt-4o-mini).
Never calls src.substack.api directly for LLM work.

Design: docs/features/04-analyzer/DESIGN.md
"""

from __future__ import annotations


# TODO: implement in feature 04-analyzer

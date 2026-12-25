"""
Shared LLM caller for all Rumbo modules.

Single entry point for all OpenAI calls: model selection, structured outputs,
token usage logging, and cost tracking. Import this in analyzer.py and
generator.py — never instantiate AsyncOpenAI directly in platform modules.

Usage:
    from src.core.llm import LLMClient, Model

    result: MySchema = await llm.call(
        messages=[{"role": "user", "content": "..."}],
        response_model=MySchema,
        model=Model.GENERATE,
    )
"""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from pydantic import BaseModel

T = TypeVar("T", bound="BaseModel")


class Model(StrEnum):
    GENERATE  = "gpt-4o"        # comments, notes, post drafts
    CLASSIFY  = "gpt-4o-mini"   # relevance scoring, theme extraction, cliché detection


class LLMClient:
    """
    Wraps AsyncOpenAI. One instance shared across all modules via dependency injection.

    Responsibilities:
    - Enforces structured outputs (response_format) on every call
    - Logs prompt_tokens, completion_tokens, model, and calling module
    - Writes token usage to llm_usage SQLite table
    - Single place to swap the provider (e.g. Anthropic) in future
    """

    # TODO: implement in feature 05-generator
    pass

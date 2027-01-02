"""
Shared LLM caller for all Rumbo modules.

Single entry point for all LLM calls. Provider and model tier are controlled
by environment variables — switching providers requires changing only one value:

    RUMBO_LLM_PROVIDER   openai (default) | anthropic
    RUMBO_MODEL_GENERATE override the generate-tier model string
    RUMBO_MODEL_CLASSIFY override the classify-tier model string

Usage:
    from src.core.llm import LLMClient, ModelTier, default_llm_client

    client: LLMClient = default_llm_client()
    result_json: str = await client.complete_json(
        system="...",
        user="...",
        tier=ModelTier.CLASSIFY,
    )

Import this in analyzer.py and generator.py.
Never instantiate AsyncOpenAI or AsyncAnthropic directly in platform modules.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from enum import Enum


class ModelTier(Enum):
    """Provider-agnostic model tier. Each LLMClient subclass maps this to its model string."""
    GENERATE = "generate"   # comments, notes, post drafts — the more capable model
    CLASSIFY = "classify"   # relevance scoring, theme extraction — the faster/cheaper model


class LLMClient(ABC):
    """
    Abstract base for all LLM callers. One instance per pipeline run.

    Responsibilities:
    - Maps ModelTier to provider-specific model names
    - Enforces JSON-only responses (via response_format or system prompt)
    - Single place to swap providers
    """

    @abstractmethod
    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        """Call the model and return a JSON string. Raises on API errors."""
        ...


class GPTClient(LLMClient):
    """OpenAI GPT client. Uses AsyncOpenAI with json_object response format."""

    _DEFAULT_MODELS: dict[ModelTier, str] = {
        ModelTier.GENERATE: "gpt-4o",
        ModelTier.CLASSIFY: "gpt-4o-mini",
    }

    def __init__(self, models: dict[ModelTier, str] | None = None) -> None:
        import httpx2
        from openai import AsyncOpenAI
        ssl_verify = os.environ.get("SSL_VERIFY", "true").lower() not in ("false", "0", "no")
        self._client = AsyncOpenAI(http_client=httpx2.AsyncClient(verify=ssl_verify))
        self._models: dict[ModelTier, str] = models or dict(self._DEFAULT_MODELS)
        if gen := os.environ.get("RUMBO_MODEL_GENERATE"):
            self._models[ModelTier.GENERATE] = gen
        if clf := os.environ.get("RUMBO_MODEL_CLASSIFY"):
            self._models[ModelTier.CLASSIFY] = clf

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        model: str = self._models[tier]
        completion = await self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
        )
        return completion.choices[0].message.content or ""


class ClaudeClient(LLMClient):
    """
    Anthropic Claude client. Requires `uv add anthropic`.

    Claude does not natively enforce JSON output via a response_format parameter,
    so the system prompt must already instruct JSON-only output (which _SYSTEM_PROMPT
    in analyzer.py already does).
    """

    _DEFAULT_MODELS: dict[ModelTier, str] = {
        ModelTier.GENERATE: "claude-opus-5-6",
        ModelTier.CLASSIFY: "claude-haiku-5-5",
    }

    def __init__(self, models: dict[ModelTier, str] | None = None) -> None:
        try:
            import httpx
            from anthropic import AsyncAnthropic
            ssl_verify = os.environ.get("SSL_VERIFY", "true").lower() not in ("false", "0", "no")
            self._client = AsyncAnthropic(http_client=httpx.AsyncClient(verify=ssl_verify))  # anthropic still uses httpx
        except ImportError as exc:
            raise ImportError(
                "anthropic package not installed. Run: uv add anthropic"
            ) from exc
        self._models: dict[ModelTier, str] = models or dict(self._DEFAULT_MODELS)
        if gen := os.environ.get("RUMBO_MODEL_GENERATE"):
            self._models[ModelTier.GENERATE] = gen
        if clf := os.environ.get("RUMBO_MODEL_CLASSIFY"):
            self._models[ModelTier.CLASSIFY] = clf

    async def complete_json(
        self,
        system: str,
        user: str,
        *,
        tier: ModelTier = ModelTier.GENERATE,
    ) -> str:
        model: str = self._models[tier]
        message = await self._client.messages.create(
            model=model,
            max_tokens=2048,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return message.content[0].text if message.content else ""


def default_llm_client() -> LLMClient:
    """Create the default LLMClient from RUMBO_LLM_PROVIDER env var (default: openai)."""
    provider: str = os.environ.get("RUMBO_LLM_PROVIDER", "openai").lower()
    if provider == "openai":
        return GPTClient()
    if provider == "anthropic":
        return ClaudeClient()
    raise ValueError(
        f"Unknown RUMBO_LLM_PROVIDER: {provider!r}. Expected 'openai' or 'anthropic'."
    )

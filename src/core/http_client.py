"""
BaseHTTPClient — generic async HTTP client used by every platform.

Provides: quota management, per-endpoint concurrency limiting, response caching,
retry with exponential backoff, structured logging, and a typed exception hierarchy.

Platform modules configure it via HTTPConfig and never re-implement this logic.
See: docs/guides/api.md, docs/features/01-api-client/DESIGN.md
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


# ── Exceptions ─────────────────────────────────────────────────────────────────

class RumboAPIError(Exception):
    def __init__(self, message: str, *, code: str = "", status: int = 0) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


class QuotaExceededError(RumboAPIError): ...
class AuthError(RumboAPIError): ...
class InvalidRequestError(RumboAPIError): ...
class BillingError(RumboAPIError): ...
class UpstreamError(RumboAPIError): ...
class ConcurrencyError(RumboAPIError): ...


_RETRYABLE = (UpstreamError, ConcurrencyError)


# ── Config ─────────────────────────────────────────────────────────────────────

@dataclass
class HTTPConfig:
    base_url: str
    api_key_env: str           # env var name, never the value
    quota_limit: int
    quota_warning: int
    max_concurrent: int
    error_map: dict[tuple[int, str], type[RumboAPIError]] = field(default_factory=dict)


# ── Helpers ────────────────────────────────────────────────────────────────────

def require_one_of(**kwargs: Any) -> None:
    """Raise InvalidRequestError unless exactly one kwarg is not None."""
    provided = [k for k, v in kwargs.items() if v is not None]
    if len(provided) != 1:
        names = list(kwargs.keys())
        got = provided if provided else ["none"]
        raise InvalidRequestError(
            f"Exactly one of {names} is required. Got: {got}"
        )


def _build_params(**kwargs: Any) -> dict[str, Any]:
    """Return a dict of kwargs, omitting None values."""
    return {k: v for k, v in kwargs.items() if v is not None}


def _cache_key(endpoint: str, params: dict[str, Any]) -> str:
    raw = f"{endpoint}:{json.dumps(params, sort_keys=True)}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


# ── Client ─────────────────────────────────────────────────────────────────────

class BaseHTTPClient:
    def __init__(self, config: HTTPConfig) -> None:
        self._config = config
        self._semaphores: dict[str, asyncio.Semaphore] = {}

    def _semaphore(self, endpoint: str) -> asyncio.Semaphore:
        if endpoint not in self._semaphores:
            self._semaphores[endpoint] = asyncio.Semaphore(self._config.max_concurrent)
        return self._semaphores[endpoint]

    def _handle_errors(self, response: httpx.Response) -> None:
        if response.is_success:
            return
        try:
            body: dict[str, Any] = response.json()
            code = str(body.get("code", ""))
        except Exception:
            code = ""

        exc_cls = self._config.error_map.get((response.status_code, code))
        if exc_cls is not None:
            raise exc_cls(
                f"API error {response.status_code}: {code}",
                code=code,
                status=response.status_code,
            )

        status = response.status_code
        msg = f"API error {status}: {code}"
        if status == 401:
            raise AuthError(msg, code=code, status=status)
        elif status in (402, 403):
            raise BillingError(msg, code=code, status=status)
        elif status == 400:
            raise InvalidRequestError(msg, code=code, status=status)
        elif status == 429:
            raise ConcurrencyError(msg, code=code, status=status)
        elif status in (502, 503, 504):
            raise UpstreamError(msg, code=code, status=status)
        else:
            raise RumboAPIError(msg, code=code, status=status)

    async def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        api_key = os.environ[self._config.api_key_env]
        ssl_verify = os.environ.get("SSL_VERIFY", "true").lower() not in ("false", "0", "no")
        async with httpx.AsyncClient(
            base_url=self._config.base_url,
            headers={"X-API-Key": api_key},
            timeout=httpx.Timeout(connect=5.0, read=30.0, write=5.0, pool=5.0),
            verify=ssl_verify,
        ) as client:
            response = await client.get(endpoint, params=params)
            self._handle_errors(response)
            result: dict[str, Any] = response.json()
            return result

    async def _request_with_retry(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=4),
            retry=retry_if_exception_type(_RETRYABLE),
            reraise=True,
            before_sleep=lambda rs: logger.warning(
                "retry endpoint=%s attempt=%d error=%s",
                endpoint,
                rs.attempt_number,
                str(rs.outcome.exception()) if rs.outcome else "unknown",
            ),
        ):
            with attempt:
                return await self._request(endpoint, params)
        raise AssertionError("unreachable: tenacity reraises on exhaustion")

    async def get(
        self,
        endpoint: str,
        params: dict[str, Any],
        cost_usd: float,
    ) -> dict[str, Any]:
        from src.core import storage  # local import breaks the import cycle at module load

        key = _cache_key(endpoint, params)

        cached = storage.get_cached_response(key)
        if cached is not None:
            logger.info("api_call endpoint=%s cost_usd=0.0000 cached=true", endpoint)
            return cached

        count = storage.check_quota(endpoint)
        if count >= self._config.quota_limit:
            raise QuotaExceededError(
                f"Monthly quota reached for {endpoint}: {count}/{self._config.quota_limit}",
                code="QUOTA_EXCEEDED",
                status=0,
            )
        if count >= self._config.quota_warning:
            logger.warning(
                "quota_warning endpoint=%s used=%d limit=%d",
                endpoint,
                count,
                self._config.quota_limit,
            )

        t0 = time.monotonic()
        async with self._semaphore(endpoint):
            raw = await self._request_with_retry(endpoint, params)
        duration_ms = (time.monotonic() - t0) * 1000

        storage.track_usage(endpoint, cost_usd)
        storage.cache_response(key, raw)

        safe_params = {k: v for k, v in params.items() if "key" not in k.lower()}
        logger.info(
            "api_call endpoint=%s cost_usd=%.4f duration_ms=%.0f cached=false month=%s params=%s",
            endpoint,
            cost_usd,
            duration_ms,
            datetime.now(UTC).strftime("%Y-%m"),
            json.dumps(safe_params),
        )

        return raw

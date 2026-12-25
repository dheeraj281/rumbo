"""Tests for src/core/http_client.py — BaseHTTPClient behaviour."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx

from src.core import storage
from src.core.http_client import (
    AuthError,
    BaseHTTPClient,
    HTTPConfig,
    InvalidRequestError,
    QuotaExceededError,
    UpstreamError,
    _build_params,
    _cache_key,
    require_one_of,
)


@pytest.fixture
def config() -> HTTPConfig:
    return HTTPConfig(
        base_url="https://api.example.com",
        api_key_env="TEST_API_KEY",
        quota_limit=5,
        quota_warning=4,
        max_concurrent=5,
        error_map={},
    )


@pytest.fixture(autouse=True)
def setup_env(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_API_KEY", "test-key-not-real")
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_CACHE_TTL_HOURS", "6")
    storage.init_db()


# ── Helpers ────────────────────────────────────────────────────────────────────

def test_require_one_of_accepts_single_value() -> None:
    require_one_of(username="alice", user_id=None, url=None)  # no exception


def test_require_one_of_raises_when_none_provided() -> None:
    with pytest.raises(InvalidRequestError):
        require_one_of(username=None, user_id=None, url=None)


def test_require_one_of_raises_when_two_provided() -> None:
    with pytest.raises(InvalidRequestError):
        require_one_of(username="alice", user_id=42, url=None)


def test_build_params_omits_none() -> None:
    result = _build_params(page=1, limit=None, query="ai")
    assert result == {"page": 1, "query": "ai"}


def test_cache_key_deterministic() -> None:
    k1 = _cache_key("/trending", {"page": 1, "limit": 10})
    k2 = _cache_key("/trending", {"limit": 10, "page": 1})
    assert k1 == k2


def test_cache_key_differs_on_different_params() -> None:
    k1 = _cache_key("/trending", {"page": 1})
    k2 = _cache_key("/trending", {"page": 2})
    assert k1 != k2


# ── HTTP requests ──────────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_successful_get_returns_json(config: HTTPConfig) -> None:
    with respx.mock:
        respx.get("https://api.example.com/items").respond(200, json={"items": []})
        client = BaseHTTPClient(config)
        result = await client.get("/items", {}, cost_usd=0.001)
    assert result == {"items": []}


@pytest.mark.anyio
async def test_cache_hit_skips_http(config: HTTPConfig) -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(200, json={"posts": [1, 2, 3]})

    with respx.mock:
        respx.get("https://api.example.com/posts").mock(side_effect=handler)
        client = BaseHTTPClient(config)
        r1 = await client.get("/posts", {}, cost_usd=0.001)
        r2 = await client.get("/posts", {}, cost_usd=0.001)

    assert r1 == r2 == {"posts": [1, 2, 3]}
    assert call_count == 1


@pytest.mark.anyio
async def test_cache_hit_does_not_consume_quota(config: HTTPConfig) -> None:
    with respx.mock:
        respx.get("https://api.example.com/items").respond(200, json={})
        client = BaseHTTPClient(config)
        await client.get("/items", {}, cost_usd=0.001)
        count_after_first = storage.check_quota("/items")
        await client.get("/items", {}, cost_usd=0.001)
        count_after_second = storage.check_quota("/items")

    assert count_after_first == 1
    assert count_after_second == 1  # cache hit didn't track


@pytest.mark.anyio
async def test_retry_succeeds_on_third_attempt(config: HTTPConfig) -> None:
    attempt_count = 0

    def side_effect(request: httpx.Request) -> httpx.Response:
        nonlocal attempt_count
        attempt_count += 1
        if attempt_count < 3:
            return httpx.Response(503, json={"code": "UPSTREAM_ERROR"})
        return httpx.Response(200, json={"result": "ok"})

    with patch("asyncio.sleep", new_callable=AsyncMock):
        with respx.mock:
            respx.get("https://api.example.com/trending").mock(side_effect=side_effect)
            client = BaseHTTPClient(config)
            result = await client.get("/trending", {}, cost_usd=0.001)

    assert result == {"result": "ok"}
    assert attempt_count == 3


@pytest.mark.anyio
async def test_retry_exhausted_raises_upstream_error(config: HTTPConfig) -> None:
    with patch("asyncio.sleep", new_callable=AsyncMock):
        with respx.mock:
            respx.get("https://api.example.com/trending").respond(503, json={"code": "DOWN"})
            client = BaseHTTPClient(config)
            with pytest.raises(UpstreamError):
                await client.get("/trending", {}, cost_usd=0.001)


@pytest.mark.anyio
async def test_non_retryable_error_not_retried(config: HTTPConfig) -> None:
    call_count = 0

    def side_effect(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        return httpx.Response(401, json={"code": "UNAUTHORIZED"})

    with respx.mock:
        respx.get("https://api.example.com/items").mock(side_effect=side_effect)
        client = BaseHTTPClient(config)
        with pytest.raises(AuthError):
            await client.get("/items", {}, cost_usd=0.001)

    assert call_count == 1  # no retry on auth failure


@pytest.mark.anyio
async def test_quota_exceeded_before_request(config: HTTPConfig) -> None:
    for _ in range(config.quota_limit):
        storage.track_usage("/items", 0.001)

    with respx.mock:
        respx.get("https://api.example.com/items").respond(200, json={})
        client = BaseHTTPClient(config)
        with pytest.raises(QuotaExceededError):
            await client.get("/items", {}, cost_usd=0.001)


@pytest.mark.anyio
async def test_track_usage_on_successful_request(config: HTTPConfig) -> None:
    with respx.mock:
        respx.get("https://api.example.com/items").respond(200, json={})
        client = BaseHTTPClient(config)
        await client.get("/items", {}, cost_usd=0.001)

    assert storage.check_quota("/items") == 1

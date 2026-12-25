"""Tests for src/core/storage.py — quota tracking and response caching."""
from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from src.core.storage import (
    cache_response,
    check_quota,
    get_cached_response,
    init_db,
    track_usage,
)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_CACHE_TTL_HOURS", "6")
    init_db()


# ── Quota tracking ─────────────────────────────────────────────────────────────

def test_check_quota_zero_initially() -> None:
    assert check_quota("/v1/substack/trending") == 0


def test_track_usage_increments_count() -> None:
    track_usage("/v1/substack/trending", cost_usd=0.001)
    track_usage("/v1/substack/trending", cost_usd=0.001)
    assert check_quota("/v1/substack/trending") == 2


def test_track_usage_separate_endpoints_independent() -> None:
    track_usage("/v1/substack/trending", cost_usd=0.001)
    track_usage("/v1/substack/search", cost_usd=0.001)
    assert check_quota("/v1/substack/trending") == 1
    assert check_quota("/v1/substack/search") == 1


def test_track_usage_accumulates_cost(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    track_usage("/v1/substack/trending", cost_usd=0.001)
    track_usage("/v1/substack/trending", cost_usd=0.002)
    db_path = str(tmp_path / "test.db")  # type: ignore[arg-type]
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT cost_usd FROM api_usage WHERE endpoint = ?",
            ("/v1/substack/trending",),
        ).fetchone()
    assert row is not None
    assert abs(row[0] - 0.003) < 1e-9


# ── Response cache ─────────────────────────────────────────────────────────────

def test_cache_miss_returns_none() -> None:
    assert get_cached_response("nonexistent") is None


def test_cache_hit_within_ttl() -> None:
    data = {"posts": [{"id": 1, "title": "Hello"}]}
    cache_response("key1", data)
    assert get_cached_response("key1") == data


def test_cache_expired_returns_none(
    tmp_path: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("RUMBO_CACHE_TTL_HOURS", "1")
    db_path = str(tmp_path / "test.db")  # type: ignore[arg-type]
    old_time = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO response_cache (cache_key, response_json, fetched_at) VALUES (?, ?, ?)",
            ("old_key", json.dumps({"stale": True}), old_time),
        )
    assert get_cached_response("old_key") is None


def test_cache_replace_updates_entry() -> None:
    cache_response("key2", {"v": 1})
    cache_response("key2", {"v": 2})
    assert get_cached_response("key2") == {"v": 2}

"""Tests for src/core/storage.py — quota tracking and response caching."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from src.core.storage import (
    cache_response,
    check_quota,
    get_active_keywords,
    get_active_watchlist_entries,
    get_cached_response,
    get_seen_note_ids,
    get_seen_post_ids,
    init_db,
    mark_seen_notes,
    mark_seen_posts,
    save_discovered_notes,
    save_discovered_posts,
    setup_discovery_db,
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


# ── Discovery DB schema ────────────────────────────────────────────────────────

DISCOVERY_TABLES = {
    "users",
    "watchlists",
    "watchlist_entries",
    "keyword_lists",
    "keyword_entries",
    "discovered_posts",
    "discovered_notes",
    "seen_notes",
}


def test_discovery_tables_all_exist() -> None:
    """After init_db(), all 8 discovery tables exist in sqlite_master."""
    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert DISCOVERY_TABLES.issubset(tables)


def test_init_db_idempotent() -> None:
    """Calling init_db() twice must not raise any error."""
    init_db()


def test_fk_watchlist_entry_requires_valid_watchlist_id() -> None:
    """Inserting a watchlist_entry with a non-existent watchlist_id must fail."""
    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO watchlist_entries "
                "(watchlist_id, type, identifier, display_name) "
                "VALUES (999, 'user', 'test_handle', 'Test User')"
            )


# ── Discovery CRUD helpers ─────────────────────────────────────────────────────

def _seed_watchlist(
    db_path: str,
    *,
    watchlist_active: int = 1,
    entry_active: int = 1,
) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO users (email, first_name, last_name) VALUES ('a@b.com', 'A', 'B')"
        )
        conn.execute(
            "INSERT INTO watchlists (user_id, name, active) VALUES (1, 'Main', ?)",
            (watchlist_active,),
        )
        conn.execute(
            "INSERT INTO watchlist_entries (watchlist_id, type, identifier, display_name, active) "
            "VALUES (1, 'user', 'alice', 'Alice', ?)",
            (entry_active,),
        )


def _seed_keywords(
    db_path: str,
    *,
    list_active: int = 1,
    entry_active: int = 1,
) -> None:
    with sqlite3.connect(db_path) as conn:
        user_exists = conn.execute("SELECT id FROM users WHERE email='a@b.com'").fetchone()
        if not user_exists:
            conn.execute(
                "INSERT INTO users (email, first_name, last_name) VALUES ('a@b.com', 'A', 'B')"
            )
        conn.execute(
            "INSERT INTO keyword_lists (user_id, name, active) VALUES (1, 'Tech', ?)",
            (list_active,),
        )
        conn.execute(
            "INSERT INTO keyword_entries (keyword_list_id, keyword, active) VALUES (1, 'AI', ?)",
            (entry_active,),
        )


def _make_post(post_id: str, source: str = "category_feed") -> dict[str, object]:
    return {
        "post_id": post_id, "title": "T", "subtitle": None, "snippet": None,
        "url": None, "author": None, "author_name": None, "author_id": None,
        "publication_id": None, "publication_url": None, "likes": 0, "comments": 0,
        "restacks": 0, "is_paid": 0, "wordcount": None, "lang": None,
        "date": None, "source": source,
    }


def _make_note(note_id: str, source: str = "category_feed") -> dict[str, object]:
    return {
        "note_id": note_id, "body": "B", "url": None, "author": None,
        "author_name": None, "author_id": None, "publication": None,
        "likes": 0, "replies": 0, "restacks": 0, "reactions": None,
        "lang": None, "date": None, "source": source,
    }


# ── get_active_watchlist_entries ───────────────────────────────────────────────

def test_get_active_watchlist_entries_returns_active_entries() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_watchlist(db_path)
    entries = get_active_watchlist_entries()
    assert len(entries) == 1
    assert entries[0]["identifier"] == "alice"


def test_get_active_watchlist_entries_inactive_watchlist_excluded() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_watchlist(db_path, watchlist_active=0)
    assert get_active_watchlist_entries() == []


def test_get_active_watchlist_entries_inactive_entry_excluded() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_watchlist(db_path, entry_active=0)
    assert get_active_watchlist_entries() == []


# ── get_active_keywords ────────────────────────────────────────────────────────

def test_get_active_keywords_returns_active_keywords() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_keywords(db_path)
    assert get_active_keywords() == ["AI"]


def test_get_active_keywords_inactive_list_excluded() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_keywords(db_path, list_active=0)
    assert get_active_keywords() == []


# ── save_discovered_posts / notes ──────────────────────────────────────────────

def test_save_discovered_posts_inserts_and_returns_count() -> None:
    posts = [_make_post("p1"), _make_post("p2")]
    assert save_discovered_posts(posts) == 2


def test_save_discovered_posts_duplicate_silently_skipped() -> None:
    post = _make_post("p_dup")
    assert save_discovered_posts([post]) == 1
    assert save_discovered_posts([post]) == 0


def test_save_discovered_notes_inserts_and_returns_count() -> None:
    notes = [_make_note("n1"), _make_note("n2")]
    assert save_discovered_notes(notes) == 2


def test_save_discovered_notes_duplicate_silently_skipped() -> None:
    note = _make_note("n_dup")
    assert save_discovered_notes([note]) == 1
    assert save_discovered_notes([note]) == 0


# ── seen_posts / seen_notes ────────────────────────────────────────────────────

def test_get_seen_post_ids_returns_only_existing() -> None:
    mark_seen_posts(["s1", "s2"])
    result = get_seen_post_ids(["s1", "s3"])
    assert result == {"s1"}


def test_mark_seen_posts_idempotent() -> None:
    mark_seen_posts(["x1"])
    mark_seen_posts(["x1"])  # must not raise


def test_mark_seen_notes_and_get_seen_note_ids() -> None:
    mark_seen_notes(["n_a", "n_b"])
    assert get_seen_note_ids(["n_a", "n_c"]) == {"n_a"}


def test_mark_seen_notes_idempotent() -> None:
    mark_seen_notes(["y1"])
    mark_seen_notes(["y1"])  # must not raise

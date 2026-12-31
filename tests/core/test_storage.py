"""Tests for src/core/storage.py — quota tracking and response caching."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from src.core.schemas import BaseDraft, PostAnalysis
from src.core.storage import (
    cache_response,
    check_quota,
    create_scheduler_job,
    delete_scheduler_job,
    disable_scheduler_job,
    enable_scheduler_job,
    get_active_keywords,
    get_active_watchlist_entries,
    get_all_enabled_scheduler_jobs,
    get_analyses_for_generation,
    get_approved_drafts,
    get_cached_response,
    get_draft_counts,
    get_pending_drafts,
    get_post_by_url,
    get_recent_pipeline_runs,
    get_scheduler_job,
    get_scheduler_jobs,
    get_seen_note_ids,
    get_seen_post_ids,
    get_unprocessed_notes,
    get_unprocessed_posts,
    get_user_keyword_lists,
    get_user_watchlists,
    init_db,
    mark_note_processed,
    mark_post_processed,
    mark_seen_notes,
    mark_seen_posts,
    save_discovered_notes,
    save_discovered_posts,
    save_draft,
    save_pipeline_run,
    setup_discovery_db,
    setup_pipeline_db,
    track_usage,
    update_draft_content,
    update_draft_status,
    update_scheduler_job_run,
    upsert_seen_note_analysis,
    upsert_seen_post_analysis,
)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_CACHE_TTL_HOURS", "6")
    init_db()
    # Seed a default user (id=1) so discovery tests have a valid FK target.
    with sqlite3.connect(str(tmp_path / "test.db")) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (email, first_name, last_name) VALUES ('default@test.com', 'D', 'U')"
        )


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
    "seen_posts",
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


def test_scheduler_table_exists() -> None:
    """After init_db(), scheduler_jobs table exists with correct columns."""
    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert "scheduler_jobs" in tables
        cols = {row[1] for row in conn.execute("PRAGMA table_info(scheduler_jobs)")}
        assert cols == {
            "id", "name", "cron_expr", "watchlist_id", "keyword_list_id",
            "created_by", "created_at", "enabled", "last_run_at", "last_run_status",
        }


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
    entries = get_active_watchlist_entries(1)
    assert len(entries) >= 1
    assert any(e["identifier"] == "alice" for e in entries)


def test_get_active_watchlist_entries_inactive_watchlist_excluded() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_watchlist(db_path, watchlist_active=0)
    assert get_active_watchlist_entries(1) == []


def test_get_active_watchlist_entries_inactive_entry_excluded() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_watchlist(db_path, entry_active=0)
    assert get_active_watchlist_entries(1) == []


# ── get_active_keywords ────────────────────────────────────────────────────────

def test_get_active_keywords_returns_active_keywords() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_keywords(db_path)
    assert get_active_keywords(1) == ["AI"]


def test_get_active_keywords_inactive_list_excluded() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_keywords(db_path, list_active=0)
    assert get_active_keywords(1) == []


# ── save_discovered_posts / notes ──────────────────────────────────────────────

def test_save_discovered_posts_inserts_and_returns_count() -> None:
    posts = [_make_post("p1"), _make_post("p2")]
    assert save_discovered_posts(posts, user_id=1) == 2


def test_save_discovered_posts_duplicate_silently_skipped() -> None:
    post = _make_post("p_dup")
    assert save_discovered_posts([post], user_id=1) == 1
    assert save_discovered_posts([post], user_id=1) == 0


def test_save_discovered_notes_inserts_and_returns_count() -> None:
    notes = [_make_note("n1"), _make_note("n2")]
    assert save_discovered_notes(notes, user_id=1) == 2


def test_save_discovered_notes_duplicate_silently_skipped() -> None:
    note = _make_note("n_dup")
    assert save_discovered_notes([note], user_id=1) == 1
    assert save_discovered_notes([note], user_id=1) == 0


# ── get_unprocessed_posts / notes ──────────────────────────────────────────────

def test_get_unprocessed_posts_returns_unprocessed() -> None:
    save_discovered_posts([_make_post("p1"), _make_post("p2")], user_id=1)
    rows = get_unprocessed_posts(user_id=1)
    assert {r["post_id"] for r in rows} == {"p1", "p2"}


def test_get_unprocessed_posts_excludes_processed() -> None:
    save_discovered_posts([_make_post("p1")], user_id=1)
    mark_post_processed("p1", user_id=1)
    assert get_unprocessed_posts(user_id=1) == []


def test_get_unprocessed_notes_returns_unprocessed() -> None:
    save_discovered_notes([_make_note("n1"), _make_note("n2")], user_id=1)
    rows = get_unprocessed_notes(user_id=1)
    assert {r["note_id"] for r in rows} == {"n1", "n2"}


def test_get_unprocessed_notes_excludes_processed() -> None:
    save_discovered_notes([_make_note("n1")], user_id=1)
    mark_note_processed("n1", user_id=1)
    assert get_unprocessed_notes(user_id=1) == []


# ── upsert_seen_post_analysis / note ──────────────────────────────────────────

def test_upsert_seen_post_analysis_inserts_new() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    upsert_seen_post_analysis("p1", '{"best_angle": "test"}', user_id=1)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT analysis_json FROM seen_posts WHERE post_id = 'p1' AND user_id = 1"
        ).fetchone()
    assert row is not None
    assert row[0] == '{"best_angle": "test"}'


def test_upsert_seen_post_analysis_updates_existing_preserves_seen_at() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    upsert_seen_post_analysis("p1", '{"best_angle": "v1"}', user_id=1)
    with sqlite3.connect(db_path) as conn:
        seen_at_first = conn.execute(
            "SELECT seen_at FROM seen_posts WHERE post_id = 'p1' AND user_id = 1"
        ).fetchone()[0]
    upsert_seen_post_analysis("p1", '{"best_angle": "v2"}', user_id=1)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT seen_at, analysis_json FROM seen_posts WHERE post_id = 'p1' AND user_id = 1"
        ).fetchone()
    assert row[0] == seen_at_first
    assert row[1] == '{"best_angle": "v2"}'


def test_upsert_seen_post_analysis_null_for_skipped() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    upsert_seen_post_analysis("p_skip", None, user_id=1)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT analysis_json FROM seen_posts WHERE post_id = 'p_skip' AND user_id = 1"
        ).fetchone()
    assert row is not None
    assert row[0] is None


def test_upsert_seen_note_analysis_inserts_new() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    upsert_seen_note_analysis("n1", '{"best_angle": "test"}', user_id=1)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT analysis_json FROM seen_notes WHERE note_id = 'n1' AND user_id = 1"
        ).fetchone()
    assert row is not None
    assert row[0] == '{"best_angle": "test"}'


# ── mark_post_processed / mark_note_processed ─────────────────────────────────

def test_mark_post_processed_sets_flag() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    save_discovered_posts([_make_post("p1")], user_id=1)
    mark_post_processed("p1", user_id=1)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT processed FROM discovered_posts WHERE post_id = 'p1' AND user_id = 1"
        ).fetchone()
    assert row[0] == 1


def test_mark_note_processed_sets_flag() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    save_discovered_notes([_make_note("n1")], user_id=1)
    mark_note_processed("n1", user_id=1)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT processed FROM discovered_notes WHERE note_id = 'n1' AND user_id = 1"
        ).fetchone()
    assert row[0] == 1


# ── seen_posts / seen_notes ────────────────────────────────────────────────────

def test_get_seen_post_ids_returns_only_existing() -> None:
    mark_seen_posts(["s1", "s2"], user_id=1)
    result = get_seen_post_ids(["s1", "s3"], user_id=1)
    assert result == {"s1"}


def test_mark_seen_posts_idempotent() -> None:
    mark_seen_posts(["x1"], user_id=1)
    mark_seen_posts(["x1"], user_id=1)  # must not raise


def test_mark_seen_notes_and_get_seen_note_ids() -> None:
    mark_seen_notes(["n_a", "n_b"], user_id=1)
    assert get_seen_note_ids(["n_a", "n_c"], user_id=1) == {"n_a"}


def test_mark_seen_notes_idempotent() -> None:
    mark_seen_notes(["y1"], user_id=1)


# ── Generator storage ─────────────────────────────────────────────────────────

def _make_draft(**kwargs: object) -> BaseDraft:
    defaults: dict[str, object] = {
        "platform": "substack",
        "type": "comment",
        "content": "This is a test draft.",
        "source": "pipeline",
        "angle_used": "cost assumption unchallenged",
        "source_post_url": "https://example.com/post/1",
        "relevance_score": 0.8,
        "status": "needs_review",
    }
    defaults.update(kwargs)
    return BaseDraft(**defaults)  # type: ignore[arg-type]


def _make_analysis(**kwargs: object) -> PostAnalysis:
    defaults: dict[str, object] = {
        "post_url": "https://example.com/post/1",
        "post_title": "Test Post",
        "body_text": "Some body text.",
        "body_summary": "A summary.",
        "key_argument": "AI will replace all jobs.",
        "uncovered_angles": ["cost angle", "policy angle"],
        "best_angle": "cost angle",
        "relevance_score": 0.85,
    }
    defaults.update(kwargs)
    return PostAnalysis(**defaults)  # type: ignore[arg-type]


def test_save_draft_returns_id() -> None:
    draft = _make_draft()
    row_id = save_draft(draft)
    assert isinstance(row_id, int)
    assert row_id >= 1


def test_save_draft_persists_fields(tmp_path: pytest.TempPathFactory) -> None:
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    draft = _make_draft(content="Unique content XYZ", angle_used="policy angle")
    save_draft(draft)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT content, angle_used, status, source FROM drafts WHERE content = ?",
            ("Unique content XYZ",),
        ).fetchone()
    assert row is not None
    assert row[0] == "Unique content XYZ"
    assert row[1] == "policy angle"
    assert row[2] == "needs_review"
    assert row[3] == "pipeline"


def test_save_draft_user_source() -> None:
    draft = _make_draft(source="user_draft", angle_used=None)
    row_id = save_draft(draft)
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT source, angle_used FROM drafts WHERE id = ?", (row_id,)
        ).fetchone()
    assert row[0] == "user_draft"
    assert row[1] is None


def test_get_analyses_for_generation_returns_post_and_note() -> None:
    analysis = _make_analysis()
    upsert_seen_post_analysis("p1", analysis.model_dump_json(), user_id=1)
    upsert_seen_note_analysis("n1", analysis.model_dump_json(), user_id=1)
    post_analyses, note_analyses = get_analyses_for_generation("substack", user_id=1)
    assert len(post_analyses) == 1
    assert post_analyses[0].key_argument == "AI will replace all jobs."
    assert len(note_analyses) == 1


def test_get_analyses_for_generation_skips_null_analysis() -> None:
    upsert_seen_post_analysis("p_null", None, user_id=1)
    post_analyses, _ = get_analyses_for_generation("substack", user_id=1)
    # p_null has no analysis_json so it should not be returned
    assert len(post_analyses) == 0


def test_get_analyses_for_generation_filters_by_platform() -> None:
    analysis = _make_analysis()
    upsert_seen_post_analysis("p_sub", analysis.model_dump_json(), user_id=1, platform="substack")
    upsert_seen_post_analysis("p_twit", analysis.model_dump_json(), user_id=1, platform="twitter")
    post_analyses, _ = get_analyses_for_generation("substack", user_id=1)
    assert len(post_analyses) == 1
    mark_seen_notes(["y1"], user_id=1)  # must not raise


# ── pipeline_runs ───────────────────────────────────────────────────────────────

def _save_run(**overrides: object) -> int:
    defaults: dict[str, object] = dict(
        platform="substack",
        posts_discovered=5,
        notes_discovered=3,
        sources_failed=[],
        posts_analyzed=5,
        notes_analyzed=3,
        drafts_generated=8,
        skipped=0,
        status="ok",
        errors=[],
    )
    defaults.update(overrides)
    return save_pipeline_run(**defaults)  # type: ignore[arg-type]


def test_setup_pipeline_db_is_idempotent() -> None:
    setup_pipeline_db()
    setup_pipeline_db()


def test_init_db_creates_pipeline_runs_table() -> None:
    import sqlite3
    db_path = os.environ["RUMBO_DB_PATH"]
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "pipeline_runs" in tables


def test_save_pipeline_run_inserts_and_returns_id() -> None:
    row_id = _save_run()
    assert isinstance(row_id, int)
    assert row_id >= 1


def test_save_pipeline_run_stores_all_fields() -> None:
    _save_run(
        platform="substack",
        posts_discovered=2,
        notes_discovered=1,
        sources_failed=["category_feed"],
        posts_analyzed=2,
        notes_analyzed=1,
        drafts_generated=3,
        skipped=1,
        status="ok",
        errors=["post p1: timeout"],
    )
    db_path = os.environ["RUMBO_DB_PATH"]
    conn = sqlite3.connect(db_path)
    row = conn.execute("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    assert row is not None
    # columns: id, platform, user_id, posts_discovered, notes_discovered, sources_failed,
    #          posts_analyzed, notes_analyzed, drafts_generated, skipped, status, errors, run_at
    assert row[1] == "substack"
    assert row[3] == 2       # posts_discovered
    assert row[5] == '["category_feed"]'  # sources_failed JSON
    assert row[9] == 1       # skipped
    assert row[10] == "ok"    # status
    assert row[11] == '["post p1: timeout"]'  # errors JSON


def test_save_pipeline_run_quota_exceeded_status() -> None:
    row_id = _save_run(status="quota_exceeded", drafts_generated=0)
    assert row_id >= 1


def test_save_pipeline_run_discovery_failed_status() -> None:
    row_id = _save_run(status="discovery_failed", posts_discovered=0, notes_discovered=0)
    assert row_id >= 1


# ── Dashboard reads/writes ─────────────────────────────────────────────────────

def test_get_pending_drafts_returns_needs_review() -> None:
    save_draft(_make_draft(content="pending one", status="needs_review"))
    save_draft(_make_draft(content="pending two", status="needs_review"))
    save_draft(_make_draft(content="approved", status="approved"))
    rows = get_pending_drafts()
    contents = {r["content"] for r in rows}
    assert "pending one" in contents
    assert "pending two" in contents
    assert "approved" not in contents


def test_get_pending_drafts_excludes_rejected() -> None:
    save_draft(_make_draft(content="rejected draft", status="rejected"))
    rows = get_pending_drafts()
    assert all(r["content"] != "rejected draft" for r in rows)


def test_get_pending_drafts_empty_when_none() -> None:
    assert get_pending_drafts() == []


def test_get_approved_drafts_returns_approved_only() -> None:
    save_draft(_make_draft(content="approved one", status="approved"))
    save_draft(_make_draft(content="pending", status="needs_review"))
    rows = get_approved_drafts()
    assert len(rows) == 1
    assert rows[0]["content"] == "approved one"


def test_get_approved_drafts_respects_limit() -> None:
    for i in range(5):
        save_draft(_make_draft(content=f"approved {i}", status="approved"))
    rows = get_approved_drafts(limit=3)
    assert len(rows) == 3


def test_get_draft_counts_correct() -> None:
    save_draft(_make_draft(status="needs_review"))
    save_draft(_make_draft(status="needs_review"))
    save_draft(_make_draft(status="approved"))
    save_draft(_make_draft(status="rejected"))
    counts = get_draft_counts()
    assert counts["needs_review"] == 2
    assert counts["approved"] == 1


def test_get_draft_counts_empty_db() -> None:
    counts = get_draft_counts()
    assert counts == {"needs_review": 0, "approved": 0}


def test_get_recent_pipeline_runs_ordered_desc() -> None:
    _save_run(status="ok")
    _save_run(status="quota_exceeded")
    rows = get_recent_pipeline_runs()
    assert len(rows) == 2
    assert rows[0]["status"] == "quota_exceeded"


def test_get_recent_pipeline_runs_respects_limit() -> None:
    for _ in range(5):
        _save_run()
    rows = get_recent_pipeline_runs(limit=2)
    assert len(rows) == 2


def test_get_recent_pipeline_runs_empty() -> None:
    assert get_recent_pipeline_runs() == []


def test_get_post_by_url_returns_match() -> None:
    post = {**_make_post("p_url"), "url": "https://example.com/post/abc"}
    save_discovered_posts([post], user_id=1)
    result = get_post_by_url("https://example.com/post/abc")
    assert result is not None
    assert result["post_id"] == "p_url"


def test_get_post_by_url_returns_none_on_miss() -> None:
    assert get_post_by_url("https://example.com/nonexistent") is None


def test_update_draft_status_changes_status() -> None:
    draft_id = save_draft(_make_draft(status="needs_review"))
    update_draft_status(draft_id, "approved")
    rows = get_approved_drafts()
    assert any(r["id"] == draft_id for r in rows)


def test_update_draft_status_to_rejected_removed_from_pending() -> None:
    draft_id = save_draft(_make_draft(status="needs_review"))
    update_draft_status(draft_id, "rejected")
    pending = get_pending_drafts()
    assert all(r["id"] != draft_id for r in pending)


def test_update_draft_content_overwrites() -> None:
    draft_id = save_draft(_make_draft(content="original content"))
    update_draft_content(draft_id, "edited content")
    db_path = os.environ["RUMBO_DB_PATH"]
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT content FROM drafts WHERE id = ?", (draft_id,)
        ).fetchone()
    assert row is not None
    assert row[0] == "edited content"


# ── Scheduler storage ──────────────────────────────────────────────────────────

def _seed_scheduler_job(db_path: str) -> int:
    """Insert watchlist, keyword_list, and one scheduler_job for user_id=1. Returns job id."""
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        # Use the default user seeded by fresh_db (id=1) to avoid user_id collision.
        user_id = conn.execute("SELECT id FROM users WHERE email='default@test.com'").fetchone()[0]
        conn.execute(
            "INSERT INTO watchlists (user_id, name, active) VALUES (?, 'WL', 1)", (user_id,)
        )
        wl_id = conn.execute("SELECT id FROM watchlists WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchone()[0]
        conn.execute(
            "INSERT INTO keyword_lists (user_id, name, active) VALUES (?, 'KL', 1)", (user_id,)
        )
        kl_id = conn.execute("SELECT id FROM keyword_lists WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchone()[0]
        cursor = conn.execute(
            "INSERT INTO scheduler_jobs (name, cron_expr, watchlist_id, keyword_list_id, created_by) "
            "VALUES ('daily', '0 9 * * *', ?, ?, ?)",
            (wl_id, kl_id, user_id),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def test_scheduler_create_and_get_jobs() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_scheduler_job(db_path)
    user_id = 1
    jobs = get_scheduler_jobs(user_id)
    assert len(jobs) == 1
    assert jobs[0]["name"] == "daily"
    assert jobs[0]["cron_expr"] == "0 9 * * *"
    assert jobs[0]["enabled"] == 1


def test_scheduler_create_job_function() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_scheduler_job(db_path)
    user_id = 1
    wl_id = 1
    kl_id = 1
    new_id = create_scheduler_job("weekly", "0 8 * * 1", wl_id, kl_id, user_id)
    jobs = get_scheduler_jobs(user_id)
    assert any(j["id"] == new_id and j["name"] == "weekly" for j in jobs)


def test_scheduler_get_job_ownership() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_scheduler_job(db_path)
    assert get_scheduler_job(job_id, 1) is not None
    assert get_scheduler_job(job_id, 999) is None


def test_scheduler_enable_disable() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_scheduler_job(db_path)
    disable_scheduler_job(job_id, 1)
    assert get_scheduler_job(job_id, 1)["enabled"] == 0  # type: ignore[index]
    enable_scheduler_job(job_id, 1)
    assert get_scheduler_job(job_id, 1)["enabled"] == 1  # type: ignore[index]


def test_scheduler_enable_disable_wrong_user_noop() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_scheduler_job(db_path)
    disable_scheduler_job(job_id, 999)
    assert get_scheduler_job(job_id, 1)["enabled"] == 1  # type: ignore[index]


def test_scheduler_delete() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_scheduler_job(db_path)
    delete_scheduler_job(job_id, 1)
    assert get_scheduler_job(job_id, 1) is None


def test_scheduler_delete_wrong_user_noop() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_scheduler_job(db_path)
    delete_scheduler_job(job_id, 999)
    assert get_scheduler_job(job_id, 1) is not None


def test_scheduler_update_run_status() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_scheduler_job(db_path)
    update_scheduler_job_run(job_id, "2026-01-01T09:00:00Z", "completed")
    job = get_scheduler_job(job_id, 1)
    assert job is not None
    assert job["last_run_at"] == "2026-01-01T09:00:00Z"
    assert job["last_run_status"] == "completed"


def test_scheduler_get_all_enabled() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_scheduler_job(db_path)
    all_jobs = get_all_enabled_scheduler_jobs()
    assert len(all_jobs) == 1
    disable_scheduler_job(all_jobs[0]["id"], 1)
    assert get_all_enabled_scheduler_jobs() == []


def test_scheduler_get_user_watchlists() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_scheduler_job(db_path)
    wls = get_user_watchlists(1)
    assert len(wls) == 1
    assert wls[0]["name"] == "WL"


def test_scheduler_get_user_keyword_lists() -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    _seed_scheduler_job(db_path)
    kls = get_user_keyword_lists(1)
    assert len(kls) == 1
    assert kls[0]["name"] == "KL"

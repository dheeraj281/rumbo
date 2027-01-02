"""
All SQLite operations for Rumbo.

Single module for every DB read/write. No other module touches the database directly.
Schema: docs/guides/architecture.md — Database Schema section.

Tables: api_usage, seen_posts, drafts, voice_profiles, llm_usage, response_cache,
        users, watchlists, watchlist_entries, keyword_lists, keyword_entries,
        discovered_posts, discovered_notes, seen_notes, scheduler_jobs, revoked_tokens
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

from src.core.schemas import BaseDraft, PostAnalysis


def _db_path() -> str:
    return os.environ.get("RUMBO_DB_PATH", "rumbo.db")


def _get_conn() -> sqlite3.Connection:
    """Open a connection with FK enforcement enabled."""
    conn = sqlite3.connect(_db_path())
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Create all tables if they don't exist. Call once at startup."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS api_usage (
                endpoint  TEXT NOT NULL,
                month     TEXT NOT NULL,
                count     INTEGER NOT NULL DEFAULT 0,
                cost_usd  REAL NOT NULL DEFAULT 0.0,
                PRIMARY KEY (endpoint, month)
            );
            CREATE TABLE IF NOT EXISTS response_cache (
                cache_key     TEXT PRIMARY KEY,
                response_json TEXT NOT NULL,
                fetched_at    TEXT NOT NULL
            );
        """)
    setup_discovery_db()
    setup_generator_db()
    setup_pipeline_db()
    setup_scheduler_db()
    setup_auth_db()


def setup_discovery_db() -> None:
    """Create discovery-related tables. Called from init_db()."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                email           TEXT    UNIQUE NOT NULL,
                first_name      TEXT    NOT NULL,
                last_name       TEXT    NOT NULL,
                name            TEXT,
                hashed_password TEXT,
                is_active       INTEGER NOT NULL DEFAULT 1,
                substack_handle TEXT,
                created_at      TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS watchlists (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL REFERENCES users(id),
                name       TEXT    NOT NULL,
                active     INTEGER NOT NULL DEFAULT 1,
                created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS watchlist_entries (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                watchlist_id INTEGER NOT NULL REFERENCES watchlists(id),
                type         TEXT    NOT NULL CHECK(type IN ('user', 'publication')),
                identifier   TEXT    NOT NULL,
                display_name TEXT    NOT NULL,
                active       INTEGER NOT NULL DEFAULT 1,
                added_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS keyword_lists (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id    INTEGER NOT NULL REFERENCES users(id),
                name       TEXT    NOT NULL,
                active     INTEGER NOT NULL DEFAULT 1,
                created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS keyword_entries (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword_list_id INTEGER NOT NULL REFERENCES keyword_lists(id),
                keyword         TEXT    NOT NULL,
                active          INTEGER NOT NULL DEFAULT 1,
                added_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );

            CREATE TABLE IF NOT EXISTS discovered_posts (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id         TEXT    NOT NULL,
                user_id         INTEGER NOT NULL REFERENCES users(id),
                title           TEXT,
                subtitle        TEXT,
                snippet         TEXT,
                url             TEXT,
                author          TEXT,
                author_name     TEXT,
                author_id       TEXT,
                publication_id  TEXT,
                publication_url TEXT,
                likes           INTEGER,
                comments        INTEGER,
                restacks        INTEGER,
                is_paid         INTEGER,
                wordcount       INTEGER,
                lang            TEXT,
                date            TEXT,
                source          TEXT    NOT NULL,
                discovered_at   TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                processed       INTEGER NOT NULL DEFAULT 0,
                UNIQUE(post_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS discovered_notes (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id       TEXT    NOT NULL,
                user_id       INTEGER NOT NULL REFERENCES users(id),
                body          TEXT,
                url           TEXT,
                author        TEXT,
                author_name   TEXT,
                author_id     TEXT,
                publication   TEXT,
                likes         INTEGER,
                replies       INTEGER,
                restacks      INTEGER,
                reactions     TEXT,
                lang          TEXT,
                date          TEXT,
                source        TEXT    NOT NULL,
                discovered_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                processed     INTEGER NOT NULL DEFAULT 0,
                UNIQUE(note_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS seen_posts (
                post_id       TEXT    NOT NULL,
                user_id       INTEGER NOT NULL REFERENCES users(id),
                platform      TEXT NOT NULL DEFAULT 'substack',
                seen_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                analysis_json TEXT,
                PRIMARY KEY (post_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS seen_notes (
                note_id       TEXT    NOT NULL,
                user_id       INTEGER NOT NULL REFERENCES users(id),
                platform      TEXT NOT NULL DEFAULT 'substack',
                seen_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                analysis_json TEXT,
                PRIMARY KEY (note_id, user_id)
            );
        """)


# ── API quota ──────────────────────────────────────────────────────────────────

def check_quota(endpoint: str) -> int:
    """Return the current month's call count for this endpoint."""
    month = datetime.now(UTC).strftime("%Y-%m")
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT count FROM api_usage WHERE endpoint = ? AND month = ?",
            (endpoint, month),
        ).fetchone()
        return int(row[0]) if row else 0


def track_usage(endpoint: str, cost_usd: float) -> None:
    """Increment call count and accumulate cost for the current month."""
    month = datetime.now(UTC).strftime("%Y-%m")
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO api_usage (endpoint, month, count, cost_usd)
            VALUES (?, ?, 1, ?)
            ON CONFLICT (endpoint, month) DO UPDATE SET
                count    = count + 1,
                cost_usd = cost_usd + excluded.cost_usd
            """,
            (endpoint, month, cost_usd),
        )


# ── Response cache ─────────────────────────────────────────────────────────────

def get_cached_response(cache_key: str) -> dict[str, Any] | None:
    """Return cached response if it exists and is within TTL, else None."""
    ttl_hours = int(os.environ.get("RUMBO_CACHE_TTL_HOURS", "6"))
    cutoff = (datetime.now(UTC) - timedelta(hours=ttl_hours)).isoformat()
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT response_json FROM response_cache WHERE cache_key = ? AND fetched_at > ?",
            (cache_key, cutoff),
        ).fetchone()
        if row is None:
            return None
        result: dict[str, Any] = json.loads(row[0])
        return result


def cache_response(cache_key: str, data: dict[str, Any]) -> None:
    """Store or replace a cached response with the current timestamp."""
    now = datetime.now(UTC).isoformat()
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO response_cache (cache_key, response_json, fetched_at)
            VALUES (?, ?, ?)
            """,
            (cache_key, json.dumps(data), now),
        )


# ── Discovery reads ────────────────────────────────────────────────────────────

def get_active_watchlist_entries(user_id: int) -> list[dict[str, Any]]:
    """Return watchlist entries where the parent watchlist and the entry are both active, for user_id."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT we.id, we.watchlist_id, we.type, we.identifier, we.display_name, we.active
            FROM watchlist_entries we
            JOIN watchlists w ON w.id = we.watchlist_id
            WHERE w.active = 1 AND we.active = 1 AND w.user_id = ?
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_active_keywords(user_id: int) -> list[str]:
    """Return keyword strings from active keyword lists where the entry is also active, for user_id."""
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ke.keyword
            FROM keyword_entries ke
            JOIN keyword_lists kl ON kl.id = ke.keyword_list_id
            WHERE kl.active = 1 AND ke.active = 1 AND kl.user_id = ?
            """,
            (user_id,),
        ).fetchall()
        return [r[0] for r in rows]


def get_seen_post_ids(post_ids: list[str], user_id: int) -> set[str]:
    """Return the subset of post_ids already in seen_posts for this user."""
    if not post_ids:
        return set()
    placeholders = ",".join("?" * len(post_ids))
    with _get_conn() as conn:
        rows = conn.execute(
            f"SELECT post_id FROM seen_posts WHERE user_id = ? AND post_id IN ({placeholders})",
            [user_id, *post_ids],
        ).fetchall()
        return {r[0] for r in rows}


def get_seen_note_ids(note_ids: list[str], user_id: int) -> set[str]:
    """Return the subset of note_ids already in seen_notes for this user."""
    if not note_ids:
        return set()
    placeholders = ",".join("?" * len(note_ids))
    with _get_conn() as conn:
        rows = conn.execute(
            f"SELECT note_id FROM seen_notes WHERE user_id = ? AND note_id IN ({placeholders})",
            [user_id, *note_ids],
        ).fetchall()
        return {r[0] for r in rows}


# ── Discovery writes ───────────────────────────────────────────────────────────

def save_discovered_posts(posts: list[dict[str, Any]], user_id: int) -> int:
    """INSERT OR IGNORE each post dict into discovered_posts for this user. Returns count inserted."""
    if not posts:
        return 0
    rows = [{**p, "user_id": user_id} for p in posts]
    with _get_conn() as conn:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT OR IGNORE INTO discovered_posts
                (post_id, user_id, title, subtitle, snippet, url, author, author_name, author_id,
                 publication_id, publication_url, likes, comments, restacks, is_paid,
                 wordcount, lang, date, source)
            VALUES
                (:post_id, :user_id, :title, :subtitle, :snippet, :url, :author, :author_name,
                 :author_id, :publication_id, :publication_url, :likes, :comments,
                 :restacks, :is_paid, :wordcount, :lang, :date, :source)
            """,
            rows,
        )
        return conn.total_changes - before


def save_discovered_notes(notes: list[dict[str, Any]], user_id: int) -> int:
    """INSERT OR IGNORE each note dict into discovered_notes for this user. Returns count inserted."""
    if not notes:
        return 0
    rows = [{**n, "user_id": user_id} for n in notes]
    with _get_conn() as conn:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT OR IGNORE INTO discovered_notes
                (note_id, user_id, body, url, author, author_name, author_id, publication,
                 likes, replies, restacks, reactions, lang, date, source)
            VALUES
                (:note_id, :user_id, :body, :url, :author, :author_name, :author_id, :publication,
                 :likes, :replies, :restacks, :reactions, :lang, :date, :source)
            """,
            rows,
        )
        return conn.total_changes - before


def mark_seen_posts(post_ids: list[str], user_id: int, platform: str = "substack") -> None:
    """Record post_ids as seen for this user. Duplicate (post_id, user_id) pairs are ignored."""
    if not post_ids:
        return
    with _get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO seen_posts (post_id, user_id, platform) VALUES (?, ?, ?)",
            [(pid, user_id, platform) for pid in post_ids],
        )


def mark_seen_notes(note_ids: list[str], user_id: int, platform: str = "substack") -> None:
    """Record note_ids as seen for this user. Duplicate (note_id, user_id) pairs are ignored."""
    if not note_ids:
        return
    with _get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO seen_notes (note_id, user_id, platform) VALUES (?, ?, ?)",
            [(nid, user_id, platform) for nid in note_ids],
        )


# ── Analyzer reads/writes ──────────────────────────────────────────────────────

def get_unprocessed_posts(user_id: int) -> list[dict[str, Any]]:
    """Return discovered_posts rows where processed = 0 for this user."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM discovered_posts WHERE processed = 0 AND user_id = ?",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_unprocessed_notes(user_id: int) -> list[dict[str, Any]]:
    """Return discovered_notes rows where processed = 0 for this user."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM discovered_notes WHERE processed = 0 AND user_id = ?",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_seen_post_analysis(
    post_id: str,
    analysis_json: str | None,
    user_id: int,
    platform: str = "substack",
) -> None:
    """Insert or update seen_posts with analysis_json for this user."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO seen_posts (post_id, user_id, platform, analysis_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(post_id, user_id) DO UPDATE SET analysis_json = excluded.analysis_json
            """,
            (post_id, user_id, platform, analysis_json),
        )


def upsert_seen_note_analysis(
    note_id: str,
    analysis_json: str | None,
    user_id: int,
    platform: str = "substack",
) -> None:
    """Insert or update seen_notes with analysis_json for this user."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO seen_notes (note_id, user_id, platform, analysis_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(note_id, user_id) DO UPDATE SET analysis_json = excluded.analysis_json
            """,
            (note_id, user_id, platform, analysis_json),
        )


def mark_post_processed(post_id: str, user_id: int) -> None:
    """Set discovered_posts.processed = 1 for the given post_id and user."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE discovered_posts SET processed = 1 WHERE post_id = ? AND user_id = ?",
            (post_id, user_id),
        )


def mark_note_processed(note_id: str, user_id: int) -> None:
    """Set discovered_notes.processed = 1 for the given note_id and user."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE discovered_notes SET processed = 1 WHERE note_id = ? AND user_id = ?",
            (note_id, user_id),
        )


# ── Generator tables ───────────────────────────────────────────────────────────

def setup_generator_db() -> None:
    """Create generator-related tables. Called from init_db()."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS drafts (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                platform        TEXT      NOT NULL,
                type            TEXT      NOT NULL,
                content         TEXT      NOT NULL,
                source          TEXT      NOT NULL DEFAULT 'pipeline',
                angle_used      TEXT,
                source_post_url TEXT,
                relevance_score REAL,
                status          TEXT      NOT NULL DEFAULT 'needs_review',
                user_id         INTEGER   REFERENCES users(id),
                created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                posted_at       TIMESTAMP
            );
        """)


def setup_pipeline_db() -> None:
    """Create pipeline-related tables. Called from init_db()."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                platform          TEXT    NOT NULL,
                user_id           INTEGER REFERENCES users(id),
                posts_discovered  INTEGER NOT NULL DEFAULT 0,
                notes_discovered  INTEGER NOT NULL DEFAULT 0,
                sources_failed    TEXT    NOT NULL DEFAULT '[]',
                posts_analyzed    INTEGER NOT NULL DEFAULT 0,
                notes_analyzed    INTEGER NOT NULL DEFAULT 0,
                drafts_generated  INTEGER NOT NULL DEFAULT 0,
                skipped           INTEGER NOT NULL DEFAULT 0,
                status            TEXT    NOT NULL,
                errors            TEXT    NOT NULL DEFAULT '[]',
                run_at            TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
            );
        """)


def setup_scheduler_db() -> None:
    """Create scheduler_jobs table. Called from init_db()."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS scheduler_jobs (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                name             TEXT    NOT NULL,
                cron_expr        TEXT    NOT NULL,
                watchlist_id     INTEGER NOT NULL REFERENCES watchlists(id),
                keyword_list_id  INTEGER NOT NULL REFERENCES keyword_lists(id),
                created_by       INTEGER NOT NULL REFERENCES users(id),
                created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                enabled          INTEGER NOT NULL DEFAULT 1,
                last_run_at      TEXT,
                last_run_status  TEXT    CHECK(last_run_status IN ('running', 'completed', 'failed'))
            );
        """)


# ── Pipeline reads/writes ──────────────────────────────────────────────────────

def save_pipeline_run(
    *,
    platform: str,
    posts_discovered: int,
    notes_discovered: int,
    sources_failed: list[str],
    posts_analyzed: int,
    notes_analyzed: int,
    drafts_generated: int,
    skipped: int,
    status: str,
    errors: list[str],
    user_id: int | None = None,
) -> int:
    """Insert a pipeline run record. Returns the new row id."""
    with _get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO pipeline_runs
                (platform, posts_discovered, notes_discovered, sources_failed,
                 posts_analyzed, notes_analyzed, drafts_generated, skipped,
                 status, errors, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                platform,
                posts_discovered,
                notes_discovered,
                json.dumps(sources_failed),
                posts_analyzed,
                notes_analyzed,
                drafts_generated,
                skipped,
                status,
                json.dumps(errors),
                user_id,
            ),
        )
        return cursor.lastrowid  # type: ignore[return-value]


# ── Generator reads/writes ─────────────────────────────────────────────────────

def save_draft(draft: BaseDraft, user_id: int | None = None) -> int:
    """Insert a draft into the drafts table. Returns the new row id."""
    with _get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO drafts
                (platform, type, content, source, angle_used,
                 source_post_url, relevance_score, status, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft.platform,
                draft.type,
                draft.content,
                draft.source,
                draft.angle_used,
                draft.source_post_url,
                draft.relevance_score,
                draft.status,
                user_id,
            ),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def get_analyses_for_generation(
    platform: str = "substack",
    user_id: int | None = None,
) -> tuple[list[PostAnalysis], list[PostAnalysis]]:
    """Return (post_analyses, note_analyses) for seen items with a stored analysis."""
    with _get_conn() as conn:
        if user_id is not None:
            post_rows = conn.execute(
                "SELECT analysis_json FROM seen_posts"
                " WHERE platform = ? AND user_id = ? AND analysis_json IS NOT NULL",
                (platform, user_id),
            ).fetchall()
            note_rows = conn.execute(
                "SELECT analysis_json FROM seen_notes"
                " WHERE platform = ? AND user_id = ? AND analysis_json IS NOT NULL",
                (platform, user_id),
            ).fetchall()
        else:
            post_rows = conn.execute(
                "SELECT analysis_json FROM seen_posts"
                " WHERE platform = ? AND analysis_json IS NOT NULL",
                (platform,),
            ).fetchall()
            note_rows = conn.execute(
                "SELECT analysis_json FROM seen_notes"
                " WHERE platform = ? AND analysis_json IS NOT NULL",
                (platform,),
            ).fetchall()
    post_analyses = [PostAnalysis.model_validate_json(row[0]) for row in post_rows]
    note_analyses = [PostAnalysis.model_validate_json(row[0]) for row in note_rows]
    return post_analyses, note_analyses


# ── Dashboard reads/writes ─────────────────────────────────────────────────────

def get_pending_drafts(user_id: int | None = None) -> list[dict[str, Any]]:
    """Return drafts with status='needs_review'. Pass user_id to restrict to that user."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        if user_id is not None:
            rows = conn.execute(
                "SELECT * FROM drafts WHERE status = 'needs_review' AND user_id = ?"
                " ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM drafts WHERE status = 'needs_review' ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]


def get_approved_drafts(user_id: int | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """Return approved drafts, most recent first. Pass user_id to restrict to that user."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        if user_id is not None:
            rows = conn.execute(
                "SELECT * FROM drafts WHERE status = 'approved' AND user_id = ?"
                " ORDER BY created_at DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM drafts WHERE status = 'approved'"
                " ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_draft_counts(user_id: int | None = None) -> dict[str, int]:
    """Return {'needs_review': N, 'approved': N}. Pass user_id to restrict to that user."""
    with _get_conn() as conn:
        if user_id is not None:
            rows = conn.execute(
                "SELECT status, COUNT(*) FROM drafts"
                " WHERE status IN ('needs_review', 'approved') AND user_id = ?"
                " GROUP BY status",
                (user_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT status, COUNT(*) FROM drafts"
                " WHERE status IN ('needs_review', 'approved') GROUP BY status"
            ).fetchall()
    counts: dict[str, int] = {"needs_review": 0, "approved": 0}
    for status, count in rows:
        counts[status] = count
    return counts


def get_recent_pipeline_runs(user_id: int | None = None, limit: int = 20) -> list[dict[str, Any]]:
    """Return most recent pipeline_runs rows. Pass user_id to restrict to that user."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        if user_id is not None:
            rows = conn.execute(
                "SELECT * FROM pipeline_runs WHERE user_id = ?"
                " ORDER BY run_at DESC, id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM pipeline_runs ORDER BY run_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def get_post_by_url(url: str, user_id: int | None = None) -> dict[str, Any] | None:
    """Return discovered_posts row where url matches for this user, or None."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        if user_id is not None:
            row = conn.execute(
                "SELECT * FROM discovered_posts WHERE url = ? AND user_id = ?",
                (url, user_id),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM discovered_posts WHERE url = ?",
                (url,),
            ).fetchone()
        return dict(row) if row else None


def update_draft_status(draft_id: int, status: str, user_id: int | None = None) -> int:
    """Set drafts.status for the given id. Pass user_id to enforce ownership. Returns rows affected."""
    with _get_conn() as conn:
        if user_id is not None:
            cursor = conn.execute(
                "UPDATE drafts SET status = ? WHERE id = ? AND user_id = ?",
                (status, draft_id, user_id),
            )
        else:
            cursor = conn.execute(
                "UPDATE drafts SET status = ? WHERE id = ?",
                (status, draft_id),
            )
        return cursor.rowcount


def update_draft_content(draft_id: int, content: str, user_id: int | None = None) -> int:
    """Overwrite drafts.content for the given id. Pass user_id to enforce ownership. Returns rows affected."""
    with _get_conn() as conn:
        if user_id is not None:
            cursor = conn.execute(
                "UPDATE drafts SET content = ? WHERE id = ? AND user_id = ?",
                (content, draft_id, user_id),
            )
        else:
            cursor = conn.execute(
                "UPDATE drafts SET content = ? WHERE id = ?",
                (content, draft_id),
            )
        return cursor.rowcount


# ── Scheduler reads/writes ─────────────────────────────────────────────────────

def create_scheduler_job(
    name: str,
    cron_expr: str,
    watchlist_id: int,
    keyword_list_id: int,
    created_by: int,
) -> int:
    """Insert a new scheduler_jobs row. Returns new id."""
    with _get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO scheduler_jobs (name, cron_expr, watchlist_id, keyword_list_id, created_by)
            VALUES (?, ?, ?, ?, ?)
            """,
            (name, cron_expr, watchlist_id, keyword_list_id, created_by),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def get_scheduler_jobs(user_id: int) -> list[dict[str, Any]]:
    """All scheduler_jobs rows for this user, joined with watchlist/keyword_list names."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT sj.*, w.name AS watchlist_name, kl.name AS keyword_list_name
            FROM scheduler_jobs sj
            JOIN watchlists w  ON w.id  = sj.watchlist_id
            JOIN keyword_lists kl ON kl.id = sj.keyword_list_id
            WHERE sj.created_by = ?
            ORDER BY sj.created_at DESC
            """,
            (user_id,),
        ).fetchall()
        result = [dict(r) for r in rows]
        for r in result:
            r["enabled"] = bool(r["enabled"])
        return result


def get_scheduler_job(job_id: int, user_id: int) -> dict[str, Any] | None:
    """Single row — None if not found or not owned by user_id."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM scheduler_jobs WHERE id = ? AND created_by = ?",
            (job_id, user_id),
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["enabled"] = bool(result["enabled"])
        return result


def get_scheduler_job_by_id(job_id: int) -> dict[str, Any] | None:
    """Single row by id only — used internally by _fire_job (no ownership check)."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM scheduler_jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        return dict(row) if row else None


def enable_scheduler_job(job_id: int, user_id: int) -> None:
    """SET enabled=1 WHERE id=job_id AND created_by=user_id."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE scheduler_jobs SET enabled = 1 WHERE id = ? AND created_by = ?",
            (job_id, user_id),
        )


def disable_scheduler_job(job_id: int, user_id: int) -> None:
    """SET enabled=0 WHERE id=job_id AND created_by=user_id."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE scheduler_jobs SET enabled = 0 WHERE id = ? AND created_by = ?",
            (job_id, user_id),
        )


def delete_scheduler_job(job_id: int, user_id: int) -> None:
    """DELETE WHERE id=job_id AND created_by=user_id."""
    with _get_conn() as conn:
        conn.execute(
            "DELETE FROM scheduler_jobs WHERE id = ? AND created_by = ?",
            (job_id, user_id),
        )


def update_scheduler_job_run(job_id: int, last_run_at: str, last_run_status: str) -> None:
    """Update last_run_at and last_run_status after a run completes or fails."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE scheduler_jobs SET last_run_at = ?, last_run_status = ? WHERE id = ?",
            (last_run_at, last_run_status, job_id),
        )


def reset_stuck_scheduler_jobs() -> int:
    """Set any job stuck at last_run_status='running' to 'failed'. Returns count reset."""
    with _get_conn() as conn:
        cursor = conn.execute(
            "UPDATE scheduler_jobs SET last_run_status = 'failed' WHERE last_run_status = 'running'"
        )
        return cursor.rowcount


def get_all_enabled_scheduler_jobs() -> list[dict[str, Any]]:
    """All enabled=1 rows across all users — used at startup to re-register jobs."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM scheduler_jobs WHERE enabled = 1"
        ).fetchall()
        return [dict(r) for r in rows]


def get_user_watchlists(user_id: int) -> list[dict[str, Any]]:
    """Active watchlists owned by user_id — for create-schedule form dropdown."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name FROM watchlists WHERE user_id = ? AND active = 1 ORDER BY name",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_user_keyword_lists(user_id: int) -> list[dict[str, Any]]:
    """Active keyword_lists owned by user_id — for create-schedule form dropdown."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, name FROM keyword_lists WHERE user_id = ? AND active = 1 ORDER BY name",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Auth DB setup & token denylist ────────────────────────────────────────────

def setup_auth_db() -> None:
    """Create auth-related tables. Called from init_db()."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS revoked_tokens (
                jti        TEXT PRIMARY KEY,
                expires_at TEXT NOT NULL
            );
        """)
    prune_revoked_tokens()


def revoke_token(jti: str, expires_at: str) -> None:
    """Add a JWT ID to the denylist."""
    with _get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO revoked_tokens (jti, expires_at) VALUES (?, ?)",
            (jti, expires_at),
        )


def is_token_revoked(jti: str) -> bool:
    """Return True if the JWT ID is in the denylist."""
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM revoked_tokens WHERE jti = ?",
            (jti,),
        ).fetchone()
        return row is not None


def prune_revoked_tokens() -> None:
    """Remove entries whose tokens have already expired — keeps the table small."""
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    with _get_conn() as conn:
        conn.execute(
            "DELETE FROM revoked_tokens WHERE expires_at < ?",
            (now,),
        )


# ── Auth reads/writes ──────────────────────────────────────────────────────────

def create_user(
    name: str,
    email: str,
    hashed_password: str,
    substack_handle: str | None = None,
) -> int | None:
    """Insert a new user row. Returns new id or None if email already exists."""
    with _get_conn() as conn:
        try:
            cursor = conn.execute(
                """
                INSERT INTO users (email, first_name, last_name, name, hashed_password, substack_handle)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (email, name, "", name, hashed_password, substack_handle),
            )
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            return None


def get_user_by_email(email: str) -> dict[str, Any] | None:
    """Return user row matching email, or None."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    """Return user row matching id, or None."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None


# ── Watchlist CRUD ─────────────────────────────────────────────────────────────

def create_watchlist(user_id: int, name: str) -> int:
    with _get_conn() as conn:
        cursor = conn.execute(
            "INSERT INTO watchlists (user_id, name) VALUES (?, ?)",
            (user_id, name.strip()),
        )
        return int(cursor.lastrowid)  # type: ignore[arg-type]


def get_watchlists_for_user(user_id: int) -> list[dict[str, Any]]:
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT w.id, w.name, w.active, w.created_at,
                   COUNT(we.id) AS entry_count
            FROM watchlists w
            LEFT JOIN watchlist_entries we ON we.watchlist_id = w.id AND we.active = 1
            WHERE w.user_id = ?
            GROUP BY w.id
            ORDER BY w.name
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_watchlist_detail(watchlist_id: int, user_id: int) -> dict[str, Any] | None:
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM watchlists WHERE id = ? AND user_id = ?",
            (watchlist_id, user_id),
        ).fetchone()
        if not row:
            return None
        wl = dict(row)
        entries = conn.execute(
            "SELECT * FROM watchlist_entries WHERE watchlist_id = ? ORDER BY added_at",
            (watchlist_id,),
        ).fetchall()
        wl["entries"] = [dict(e) for e in entries]
        return wl


def delete_watchlist(watchlist_id: int, user_id: int) -> None:
    """Raises ValueError if watchlist is referenced by any of this user's schedules."""
    with _get_conn() as conn:
        job = conn.execute(
            "SELECT name FROM scheduler_jobs WHERE watchlist_id = ? AND created_by = ? LIMIT 1",
            (watchlist_id, user_id),
        ).fetchone()
        if job:
            raise ValueError(
                f"This watchlist is used by schedule \"{job[0]}\". "
                "Change the schedule first."
            )
        conn.execute(
            "DELETE FROM watchlist_entries WHERE watchlist_id = ?",
            (watchlist_id,),
        )
        conn.execute(
            "DELETE FROM watchlists WHERE id = ? AND user_id = ?",
            (watchlist_id, user_id),
        )


def add_watchlist_entry(
    watchlist_id: int,
    entry_type: str,
    identifier: str,
    display_name: str,
) -> int:
    """Returns new entry id. Raises ValueError on case-insensitive duplicate."""
    with _get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM watchlist_entries WHERE watchlist_id = ? AND LOWER(identifier) = LOWER(?)",
            (watchlist_id, identifier),
        ).fetchone()
        if existing:
            raise ValueError(f"Handle '{identifier}' is already in this watchlist.")
        cursor = conn.execute(
            """
            INSERT INTO watchlist_entries (watchlist_id, type, identifier, display_name)
            VALUES (?, ?, ?, ?)
            """,
            (watchlist_id, entry_type, identifier.lower(), display_name.strip()),
        )
        return int(cursor.lastrowid)  # type: ignore[arg-type]


def remove_watchlist_entry(entry_id: int, watchlist_id: int, user_id: int) -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            DELETE FROM watchlist_entries
            WHERE id = ? AND watchlist_id = ?
              AND watchlist_id IN (SELECT id FROM watchlists WHERE user_id = ?)
            """,
            (entry_id, watchlist_id, user_id),
        )


def get_active_watchlist_entries_by_list(watchlist_id: int, user_id: int) -> list[dict[str, Any]]:
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT we.id, we.watchlist_id, we.type, we.identifier, we.display_name, we.active
            FROM watchlist_entries we
            JOIN watchlists w ON w.id = we.watchlist_id
            WHERE w.id = ? AND w.user_id = ? AND w.active = 1 AND we.active = 1
            """,
            (watchlist_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Keyword list CRUD ──────────────────────────────────────────────────────────

def create_keyword_list(user_id: int, name: str) -> int:
    with _get_conn() as conn:
        cursor = conn.execute(
            "INSERT INTO keyword_lists (user_id, name) VALUES (?, ?)",
            (user_id, name.strip()),
        )
        return int(cursor.lastrowid)  # type: ignore[arg-type]


def get_keyword_lists_for_user(user_id: int) -> list[dict[str, Any]]:
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT kl.id, kl.name, kl.active, kl.created_at,
                   COUNT(ke.id) AS keyword_count
            FROM keyword_lists kl
            LEFT JOIN keyword_entries ke ON ke.keyword_list_id = kl.id AND ke.active = 1
            WHERE kl.user_id = ?
            GROUP BY kl.id
            ORDER BY kl.name
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_keyword_list_detail(keyword_list_id: int, user_id: int) -> dict[str, Any] | None:
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM keyword_lists WHERE id = ? AND user_id = ?",
            (keyword_list_id, user_id),
        ).fetchone()
        if not row:
            return None
        kl = dict(row)
        entries = conn.execute(
            "SELECT * FROM keyword_entries WHERE keyword_list_id = ? ORDER BY added_at",
            (keyword_list_id,),
        ).fetchall()
        kl["keywords"] = [dict(e) for e in entries]
        return kl


def delete_keyword_list(keyword_list_id: int, user_id: int) -> None:
    """Raises ValueError if keyword list is referenced by any of this user's schedules."""
    with _get_conn() as conn:
        job = conn.execute(
            "SELECT name FROM scheduler_jobs WHERE keyword_list_id = ? AND created_by = ? LIMIT 1",
            (keyword_list_id, user_id),
        ).fetchone()
        if job:
            raise ValueError(
                f"This keyword list is used by schedule \"{job[0]}\". "
                "Change the schedule first."
            )
        conn.execute(
            "DELETE FROM keyword_entries WHERE keyword_list_id = ?",
            (keyword_list_id,),
        )
        conn.execute(
            "DELETE FROM keyword_lists WHERE id = ? AND user_id = ?",
            (keyword_list_id, user_id),
        )


def add_keyword_entries(keyword_list_id: int, keywords: list[str]) -> int:
    """Insert keywords, skipping blanks and case-insensitive duplicates. Returns added count."""
    if not keywords:
        return 0
    with _get_conn() as conn:
        existing_rows = conn.execute(
            "SELECT LOWER(keyword) FROM keyword_entries WHERE keyword_list_id = ?",
            (keyword_list_id,),
        ).fetchall()
        existing = {r[0] for r in existing_rows}
        added = 0
        for kw in keywords:
            kw = kw.strip()
            if not kw or kw.lower() in existing:
                continue
            conn.execute(
                "INSERT INTO keyword_entries (keyword_list_id, keyword) VALUES (?, ?)",
                (keyword_list_id, kw),
            )
            existing.add(kw.lower())
            added += 1
        return added


def remove_keyword_entry(entry_id: int, keyword_list_id: int, user_id: int) -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            DELETE FROM keyword_entries
            WHERE id = ? AND keyword_list_id = ?
              AND keyword_list_id IN (SELECT id FROM keyword_lists WHERE user_id = ?)
            """,
            (entry_id, keyword_list_id, user_id),
        )


def get_active_keywords_by_list(keyword_list_id: int, user_id: int) -> list[str]:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ke.keyword
            FROM keyword_entries ke
            JOIN keyword_lists kl ON kl.id = ke.keyword_list_id
            WHERE kl.id = ? AND kl.user_id = ? AND kl.active = 1 AND ke.active = 1
            """,
            (keyword_list_id, user_id),
        ).fetchall()
        return [r[0] for r in rows]


def update_scheduler_job(
    job_id: int,
    user_id: int,
    name: str,
    cron_expr: str,
    watchlist_id: int,
    keyword_list_id: int,
) -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            UPDATE scheduler_jobs
            SET name = ?, cron_expr = ?, watchlist_id = ?, keyword_list_id = ?
            WHERE id = ? AND created_by = ?
            """,
            (name, cron_expr, watchlist_id, keyword_list_id, job_id, user_id),
        )

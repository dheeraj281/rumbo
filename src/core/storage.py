"""
All SQLite operations for Rumbo.

Single module for every DB read/write. No other module touches the database directly.
Schema: docs/guides/architecture.md — Database Schema section.

Tables: api_usage, seen_posts, drafts, voice_profiles, llm_usage, response_cache,
        users, watchlists, watchlist_entries, keyword_lists, keyword_entries,
        discovered_posts, discovered_notes, seen_notes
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
            CREATE TABLE IF NOT EXISTS seen_posts (
                post_id       TEXT PRIMARY KEY,
                platform      TEXT NOT NULL DEFAULT 'substack',
                seen_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                analysis_json TEXT
            );
        """)
    setup_discovery_db()
    setup_generator_db()
    setup_pipeline_db()


def setup_discovery_db() -> None:
    """Create discovery-related tables. Called from init_db()."""
    with _get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                email      TEXT    UNIQUE NOT NULL,
                first_name TEXT    NOT NULL,
                last_name  TEXT    NOT NULL,
                created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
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
                post_id         TEXT    UNIQUE NOT NULL,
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
                processed       INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS discovered_notes (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                note_id       TEXT    UNIQUE NOT NULL,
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
                processed     INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS seen_notes (
                note_id       TEXT PRIMARY KEY,
                platform      TEXT NOT NULL DEFAULT 'substack',
                seen_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
                analysis_json TEXT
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

def get_active_watchlist_entries() -> list[dict[str, Any]]:
    """Return watchlist entries where the parent watchlist and the entry are both active."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT we.id, we.watchlist_id, we.type, we.identifier, we.display_name, we.active
            FROM watchlist_entries we
            JOIN watchlists w ON w.id = we.watchlist_id
            WHERE w.active = 1 AND we.active = 1
            """
        ).fetchall()
        return [dict(r) for r in rows]


def get_active_keywords() -> list[str]:
    """Return keyword strings from active keyword lists where the entry is also active."""
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ke.keyword
            FROM keyword_entries ke
            JOIN keyword_lists kl ON kl.id = ke.keyword_list_id
            WHERE kl.active = 1 AND ke.active = 1
            """
        ).fetchall()
        return [r[0] for r in rows]


def get_seen_post_ids(post_ids: list[str]) -> set[str]:
    """Return the subset of post_ids that already exist in seen_posts."""
    if not post_ids:
        return set()
    placeholders = ",".join("?" * len(post_ids))
    with _get_conn() as conn:
        rows = conn.execute(
            f"SELECT post_id FROM seen_posts WHERE post_id IN ({placeholders})",
            post_ids,
        ).fetchall()
        return {r[0] for r in rows}


def get_seen_note_ids(note_ids: list[str]) -> set[str]:
    """Return the subset of note_ids that already exist in seen_notes."""
    if not note_ids:
        return set()
    placeholders = ",".join("?" * len(note_ids))
    with _get_conn() as conn:
        rows = conn.execute(
            f"SELECT note_id FROM seen_notes WHERE note_id IN ({placeholders})",
            note_ids,
        ).fetchall()
        return {r[0] for r in rows}


# ── Discovery writes ───────────────────────────────────────────────────────────

def save_discovered_posts(posts: list[dict[str, Any]]) -> int:
    """INSERT OR IGNORE each post dict into discovered_posts. Returns count actually inserted."""
    if not posts:
        return 0
    with _get_conn() as conn:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT OR IGNORE INTO discovered_posts
                (post_id, title, subtitle, snippet, url, author, author_name, author_id,
                 publication_id, publication_url, likes, comments, restacks, is_paid,
                 wordcount, lang, date, source)
            VALUES
                (:post_id, :title, :subtitle, :snippet, :url, :author, :author_name,
                 :author_id, :publication_id, :publication_url, :likes, :comments,
                 :restacks, :is_paid, :wordcount, :lang, :date, :source)
            """,
            posts,
        )
        return conn.total_changes - before


def save_discovered_notes(notes: list[dict[str, Any]]) -> int:
    """INSERT OR IGNORE each note dict into discovered_notes. Returns count actually inserted."""
    if not notes:
        return 0
    with _get_conn() as conn:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT OR IGNORE INTO discovered_notes
                (note_id, body, url, author, author_name, author_id, publication,
                 likes, replies, restacks, reactions, lang, date, source)
            VALUES
                (:note_id, :body, :url, :author, :author_name, :author_id, :publication,
                 :likes, :replies, :restacks, :reactions, :lang, :date, :source)
            """,
            notes,
        )
        return conn.total_changes - before


def mark_seen_posts(post_ids: list[str], platform: str = "substack") -> None:
    """Record post_ids as seen. Duplicate ids are silently ignored."""
    if not post_ids:
        return
    with _get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO seen_posts (post_id, platform) VALUES (?, ?)",
            [(pid, platform) for pid in post_ids],
        )


def mark_seen_notes(note_ids: list[str], platform: str = "substack") -> None:
    """Record note_ids as seen. Duplicate ids are silently ignored."""
    if not note_ids:
        return
    with _get_conn() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO seen_notes (note_id, platform) VALUES (?, ?)",
            [(nid, platform) for nid in note_ids],
        )


# ── Analyzer reads/writes ──────────────────────────────────────────────────────

def get_unprocessed_posts() -> list[dict[str, Any]]:
    """Return all discovered_posts rows where processed = 0."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM discovered_posts WHERE processed = 0"
        ).fetchall()
        return [dict(r) for r in rows]


def get_unprocessed_notes() -> list[dict[str, Any]]:
    """Return all discovered_notes rows where processed = 0."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM discovered_notes WHERE processed = 0"
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_seen_post_analysis(
    post_id: str,
    analysis_json: str | None,
    platform: str = "substack",
) -> None:
    """Insert or update seen_posts with analysis_json. Preserves seen_at on conflict."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO seen_posts (post_id, platform, analysis_json)
            VALUES (?, ?, ?)
            ON CONFLICT(post_id) DO UPDATE SET analysis_json = excluded.analysis_json
            """,
            (post_id, platform, analysis_json),
        )


def upsert_seen_note_analysis(
    note_id: str,
    analysis_json: str | None,
    platform: str = "substack",
) -> None:
    """Insert or update seen_notes with analysis_json. Preserves seen_at on conflict."""
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT INTO seen_notes (note_id, platform, analysis_json)
            VALUES (?, ?, ?)
            ON CONFLICT(note_id) DO UPDATE SET analysis_json = excluded.analysis_json
            """,
            (note_id, platform, analysis_json),
        )


def mark_post_processed(post_id: str) -> None:
    """Set discovered_posts.processed = 1 for the given post_id."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE discovered_posts SET processed = 1 WHERE post_id = ?",
            (post_id,),
        )


def mark_note_processed(note_id: str) -> None:
    """Set discovered_notes.processed = 1 for the given note_id."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE discovered_notes SET processed = 1 WHERE note_id = ?",
            (note_id,),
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
) -> int:
    """Insert a pipeline run record. Returns the new row id."""
    with _get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO pipeline_runs
                (platform, posts_discovered, notes_discovered, sources_failed,
                 posts_analyzed, notes_analyzed, drafts_generated, skipped,
                 status, errors)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            ),
        )
        return cursor.lastrowid  # type: ignore[return-value]


# ── Generator reads/writes ─────────────────────────────────────────────────────

def save_draft(draft: BaseDraft) -> int:
    """Insert a draft into the drafts table. Returns the new row id."""
    with _get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO drafts
                (platform, type, content, source, angle_used,
                 source_post_url, relevance_score, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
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
            ),
        )
        return cursor.lastrowid  # type: ignore[return-value]


def get_analyses_for_generation(
    platform: str = "substack",
) -> tuple[list[PostAnalysis], list[PostAnalysis]]:
    """Return (post_analyses, note_analyses) for all seen items with a stored analysis."""
    with _get_conn() as conn:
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

def get_pending_drafts() -> list[dict[str, Any]]:
    """Return all drafts with status='needs_review', ordered by created_at DESC."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM drafts WHERE status = 'needs_review' ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_approved_drafts(limit: int = 50) -> list[dict[str, Any]]:
    """Return approved drafts, most recent first."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM drafts WHERE status = 'approved'"
            " ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_draft_counts() -> dict[str, int]:
    """Return {'needs_review': N, 'approved': N} for the dashboard stat bar."""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) FROM drafts"
            " WHERE status IN ('needs_review', 'approved') GROUP BY status"
        ).fetchall()
    counts: dict[str, int] = {"needs_review": 0, "approved": 0}
    for status, count in rows:
        counts[status] = count
    return counts


def get_recent_pipeline_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Return most recent pipeline_runs rows, ordered by run_at DESC."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM pipeline_runs ORDER BY run_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_post_by_url(url: str) -> dict[str, Any] | None:
    """Return discovered_posts row where url matches, or None."""
    with _get_conn() as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM discovered_posts WHERE url = ?",
            (url,),
        ).fetchone()
        return dict(row) if row else None


def update_draft_status(draft_id: int, status: str) -> None:
    """Set drafts.status for the given id."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE drafts SET status = ? WHERE id = ?",
            (status, draft_id),
        )


def update_draft_content(draft_id: int, content: str) -> None:
    """Overwrite drafts.content for the given id."""
    with _get_conn() as conn:
        conn.execute(
            "UPDATE drafts SET content = ? WHERE id = ?",
            (content, draft_id),
        )

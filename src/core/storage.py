"""
All SQLite operations for Rumbo.

Single module for every DB read/write. No other module touches the database directly.
Schema: docs/guides/architecture.md — Database Schema section.

Tables: api_usage, seen_posts, drafts, voice_profiles, llm_usage, response_cache
"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any


def _db_path() -> str:
    return os.environ.get("RUMBO_DB_PATH", "rumbo.db")


def init_db() -> None:
    """Create all tables if they don't exist. Call once at startup."""
    with sqlite3.connect(_db_path()) as conn:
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
            -- future tables: seen_posts, drafts, voice_profiles, llm_usage
        """)


# ── API quota ──────────────────────────────────────────────────────────────────

def check_quota(endpoint: str) -> int:
    """Return the current month's call count for this endpoint."""
    month = datetime.now(UTC).strftime("%Y-%m")
    with sqlite3.connect(_db_path()) as conn:
        row = conn.execute(
            "SELECT count FROM api_usage WHERE endpoint = ? AND month = ?",
            (endpoint, month),
        ).fetchone()
        return int(row[0]) if row else 0


def track_usage(endpoint: str, cost_usd: float) -> None:
    """Increment call count and accumulate cost for the current month."""
    month = datetime.now(UTC).strftime("%Y-%m")
    with sqlite3.connect(_db_path()) as conn:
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
    with sqlite3.connect(_db_path()) as conn:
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
    with sqlite3.connect(_db_path()) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO response_cache (cache_key, response_json, fetched_at)
            VALUES (?, ?, ?)
            """,
            (cache_key, json.dumps(data), now),
        )

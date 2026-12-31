"""Tests for src/core/scheduler.py — SchedulerService._fire_job behaviour."""
from __future__ import annotations

import os
import sqlite3
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.scheduler import SchedulerService
from src.core.storage import init_db, update_scheduler_job_run


@pytest.fixture(autouse=True)
def fresh_db(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    init_db()


def _seed_job(db_path: str, *, enabled: int = 1) -> int:
    """Seed user, watchlist, keyword_list, and one scheduler_job. Returns job id."""
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "INSERT OR IGNORE INTO users (email, first_name, last_name) "
            "VALUES ('sched@test.com', 'S', 'T')"
        )
        user_id = conn.execute(
            "SELECT id FROM users WHERE email='sched@test.com'"
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO watchlists (user_id, name, active) VALUES (?, 'WL', 1)",
            (user_id,),
        )
        wl_id = conn.execute(
            "SELECT id FROM watchlists WHERE user_id=? ORDER BY id DESC", (user_id,)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO keyword_lists (user_id, name, active) VALUES (?, 'KL', 1)",
            (user_id,),
        )
        kl_id = conn.execute(
            "SELECT id FROM keyword_lists WHERE user_id=? ORDER BY id DESC", (user_id,)
        ).fetchone()[0]
        cursor = conn.execute(
            "INSERT INTO scheduler_jobs "
            "(name, cron_expr, watchlist_id, keyword_list_id, created_by, enabled) "
            "VALUES ('daily', '0 9 * * *', ?, ?, ?, ?)",
            (wl_id, kl_id, user_id, enabled),
        )
        return cursor.lastrowid  # type: ignore[return-value]


@pytest.mark.anyio
async def test_fire_job_skips_when_user_already_running() -> None:
    """_fire_job is a no-op if another job for the same user is already running."""
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_job(db_path)
    update_scheduler_job_run(job_id, "2026-01-01T09:00:00Z", "running")

    svc = SchedulerService()
    with patch("src.core.scheduler.run_pipeline", new=AsyncMock()) as mock_run:
        await svc._fire_job(job_id)
        mock_run.assert_not_called()

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT last_run_status FROM scheduler_jobs WHERE id=?", (job_id,)
        ).fetchone()
    assert row[0] == "running"


@pytest.mark.anyio
async def test_fire_job_sets_running_then_completed() -> None:
    """_fire_job marks the job running, then completed on success."""
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_job(db_path)

    svc = SchedulerService()
    with patch("src.core.scheduler.run_pipeline", new=AsyncMock()) as mock_run:
        await svc._fire_job(job_id)
        mock_run.assert_called_once()

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT last_run_status FROM scheduler_jobs WHERE id=?", (job_id,)
        ).fetchone()
    assert row[0] == "completed"


@pytest.mark.anyio
async def test_fire_job_sets_failed_on_exception() -> None:
    """_fire_job marks the job failed when run_pipeline raises."""
    db_path = os.environ["RUMBO_DB_PATH"]
    job_id = _seed_job(db_path)

    svc = SchedulerService()
    with patch(
        "src.core.scheduler.run_pipeline", new=AsyncMock(side_effect=RuntimeError("boom"))
    ):
        await svc._fire_job(job_id)

    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT last_run_status FROM scheduler_jobs WHERE id=?", (job_id,)
        ).fetchone()
    assert row[0] == "failed"


@pytest.mark.anyio
async def test_fire_job_missing_db_row_is_noop() -> None:
    """_fire_job with a job_id that doesn't exist does nothing."""
    svc = SchedulerService()
    with patch("src.core.scheduler.run_pipeline", new=AsyncMock()) as mock_run:
        await svc._fire_job(999)
        mock_run.assert_not_called()

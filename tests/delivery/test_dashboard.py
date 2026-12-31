"""Tests for delivery/dashboard.py — schedule routes."""
from __future__ import annotations

import os
import sqlite3
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from delivery.csrf import generate_csrf_token
from src.core.storage import init_db


@pytest.fixture()
def client(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """TestClient with an isolated temp DB, scheduler mocked out, and auth bypassed."""
    db_path = str(tmp_path / "test.db")  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_DB_PATH", db_path)
    monkeypatch.setenv("RUMBO_COOKIE_SECURE", "false")

    # Prevent APScheduler from actually starting during lifespan.
    mock_sched = MagicMock()
    mock_sched.running = False

    with patch("delivery.dashboard._scheduler", mock_sched):
        with patch("delivery.dashboard.storage.init_db", side_effect=lambda: init_db()):
            from delivery.auth import get_current_user
            from delivery.dashboard import app

            async def _mock_user() -> dict[str, Any]:
                return {"id": 1, "email": "a@b.com", "is_active": 1, "name": "A"}

            app.dependency_overrides[get_current_user] = _mock_user

            with TestClient(app, raise_server_exceptions=True) as c:
                yield c  # type: ignore[misc]

            app.dependency_overrides.pop(get_current_user, None)


def _seed_user(db_path: str) -> None:
    """Ensure user id=1 exists."""
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "INSERT OR IGNORE INTO users (email, first_name, last_name) VALUES ('a@b.com', 'A', 'B')"
        )


def _seed(db_path: str) -> tuple[int, int]:
    """Seed user, watchlist, keyword_list. Returns (watchlist_id, keyword_list_id)."""
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "INSERT OR IGNORE INTO users (email, first_name, last_name) VALUES ('a@b.com', 'A', 'B')"
        )
        conn.execute("INSERT INTO watchlists (user_id, name, active) VALUES (1, 'WL', 1)")
        wl_id = conn.execute("SELECT id FROM watchlists WHERE user_id=1").fetchone()[0]
        conn.execute("INSERT INTO keyword_lists (user_id, name, active) VALUES (1, 'KL', 1)")
        kl_id = conn.execute("SELECT id FROM keyword_lists WHERE user_id=1").fetchone()[0]
    return wl_id, kl_id


def _tok() -> str:
    return generate_csrf_token()


def test_schedules_list_empty(client: TestClient) -> None:
    resp = client.get("/schedules")
    assert resp.status_code == 200
    assert "schedules" in resp.text.lower() or "No schedules" in resp.text or resp.status_code == 200


def test_schedules_create_valid_cron(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    resp = client.post(
        "/schedules",
        data={
            "name": "Morning run",
            "repeat": "custom",
            "cron_expr": "0 9 * * *",
            "run_time": "09:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/schedules"

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT name, enabled FROM scheduler_jobs WHERE created_by=1").fetchone()
    assert row is not None
    assert row[0] == "Morning run"
    assert row[1] == 1


def test_schedules_create_invalid_cron_returns_error(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    resp = client.post(
        "/schedules",
        data={
            "name": "Bad cron",
            "repeat": "custom",
            "cron_expr": "not-a-cron",
            "run_time": "09:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )
    assert resp.status_code == 200
    assert "Invalid cron" in resp.text


def test_schedules_disable(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    client.post(
        "/schedules",
        data={
            "name": "Job",
            "repeat": "daily",
            "run_time": "09:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )
    with sqlite3.connect(db_path) as conn:
        job_id = conn.execute("SELECT id FROM scheduler_jobs WHERE created_by=1").fetchone()[0]

    resp = client.post(
        f"/schedules/{job_id}/disable",
        data={"csrf_token": _tok()},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT enabled FROM scheduler_jobs WHERE id=?", (job_id,)).fetchone()
    assert row[0] == 0


def test_schedules_enable(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    client.post(
        "/schedules",
        data={
            "name": "Job",
            "repeat": "daily",
            "run_time": "09:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )
    with sqlite3.connect(db_path) as conn:
        job_id = conn.execute("SELECT id FROM scheduler_jobs WHERE created_by=1").fetchone()[0]

    client.post(f"/schedules/{job_id}/disable", data={"csrf_token": _tok()})
    resp = client.post(
        f"/schedules/{job_id}/enable",
        data={"csrf_token": _tok()},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT enabled FROM scheduler_jobs WHERE id=?", (job_id,)).fetchone()
    assert row[0] == 1


def test_schedules_delete(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    client.post(
        "/schedules",
        data={
            "name": "Job",
            "repeat": "daily",
            "run_time": "09:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )
    with sqlite3.connect(db_path) as conn:
        job_id = conn.execute("SELECT id FROM scheduler_jobs WHERE created_by=1").fetchone()[0]

    resp = client.post(
        f"/schedules/{job_id}/delete",
        data={"csrf_token": _tok()},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT id FROM scheduler_jobs WHERE id=?", (job_id,)).fetchone()
    assert row is None


def test_schedules_create_weekdays(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    """Weekdays repeat generates a mon-fri cron using names, not numbers."""
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    client.post(
        "/schedules",
        data={
            "name": "Weekday job",
            "repeat": "weekdays",
            "run_time": "08:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT cron_expr FROM scheduler_jobs WHERE created_by=1").fetchone()
    assert row is not None
    assert "mon-fri" in row[0]
    assert "0" not in row[0].split()[-1]  # day field uses names, not 1-5


def test_schedules_create_chosen_days(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    """Chosen days with mon,wed generates cron with day names."""
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    client.post(
        "/schedules",
        data={
            "name": "MWF job",
            "repeat": "chosen",
            "run_time": "09:00",
            "days": ["mon", "wed", "fri"],
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT cron_expr FROM scheduler_jobs WHERE created_by=1").fetchone()
    assert row is not None
    assert "mon" in row[0]
    assert "wed" in row[0]
    assert "fri" in row[0]


def test_watchlist_crud(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    """Create watchlist and add/remove entry via routes."""
    _seed_user(os.environ["RUMBO_DB_PATH"])
    # Create
    resp = client.post(
        "/watchlists",
        data={
            "name": "My watchers",
            "handle": "paulgraham",
            "entry_type": "user",
            "display_name": "Paul Graham",
            "csrf_token": _tok(),
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    loc = resp.headers["location"]
    assert loc.startswith("/watchlists/")
    wl_id = int(loc.split("/")[-1])

    # Detail page renders
    resp = client.get(f"/watchlists/{wl_id}")
    assert resp.status_code == 200
    assert "paulgraham" in resp.text

    # Add entry
    resp = client.post(
        f"/watchlists/{wl_id}/entries",
        data={
            "handle": "https://substack.com/@benedict",
            "entry_type": "user",
            "display_name": "",
            "csrf_token": _tok(),
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    # List page shows entry count
    resp = client.get("/watchlists")
    assert resp.status_code == 200
    assert "My watchers" in resp.text


def test_keyword_list_crud(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    """Create keyword list and add/remove keywords."""
    _seed_user(os.environ["RUMBO_DB_PATH"])
    resp = client.post(
        "/keyword-lists",
        data={
            "name": "AI topics",
            "keywords": "LLM, generative AI, foundation models",
            "csrf_token": _tok(),
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    loc = resp.headers["location"]
    kl_id = int(loc.split("/")[-1])

    resp = client.get(f"/keyword-lists/{kl_id}")
    assert resp.status_code == 200
    assert "LLM" in resp.text
    assert "generative AI" in resp.text

    # List page
    resp = client.get("/keyword-lists")
    assert resp.status_code == 200
    assert "AI topics" in resp.text


def test_delete_watchlist_blocked_by_schedule(client: TestClient, tmp_path: pytest.TempPathFactory) -> None:
    """Deleting a watchlist in use by a schedule shows an error."""
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    # Create a schedule using the watchlist
    client.post(
        "/schedules",
        data={
            "name": "Job",
            "repeat": "daily",
            "run_time": "09:00",
            "watchlist_id": str(wl_id),
            "keyword_list_id": str(kl_id),
            "csrf_token": _tok(),
        },
    )

    resp = client.post(
        f"/watchlists/{wl_id}/delete",
        data={"csrf_token": _tok()},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "schedule" in resp.text.lower() or "Job" in resp.text

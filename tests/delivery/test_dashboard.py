"""Tests for delivery/api.py — schedule, watchlist, keyword-list, and draft routes."""
from __future__ import annotations

import sqlite3
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from src.core.storage import init_db


@pytest.fixture()
def client(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """TestClient with an isolated temp DB, scheduler mocked out, and auth bypassed."""
    db_path = str(tmp_path / "test.db")  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_DB_PATH", db_path)
    monkeypatch.setenv("RUMBO_COOKIE_SECURE", "false")

    mock_sched = MagicMock()
    mock_sched.running = False

    with patch("delivery.api._scheduler", mock_sched):
        with patch("delivery.api.storage.init_db", side_effect=lambda: init_db()):
            from delivery.auth import get_current_user
            from delivery.api import app

            async def _mock_user() -> dict[str, Any]:
                return {"id": 1, "email": "a@b.com", "is_active": 1, "name": "A"}

            app.dependency_overrides[get_current_user] = _mock_user

            with TestClient(app, raise_server_exceptions=True) as c:
                app.state.limiter._storage.reset()
                yield c  # type: ignore[misc]

            app.dependency_overrides.pop(get_current_user, None)


def _seed_user(db_path: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(
            "INSERT OR IGNORE INTO users (email, first_name, last_name) VALUES ('a@b.com', 'A', 'B')"
        )


def _seed(db_path: str) -> tuple[int, int]:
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


# ── Schedules ─────────────────────────────────────────────────────────────────

def test_schedules_list_empty(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    _seed(os.environ["RUMBO_DB_PATH"])
    resp = client.get("/api/schedules")
    assert resp.status_code == 200
    assert resp.json()["jobs"] == []


def test_schedules_create_valid_cron(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    resp = client.post("/api/schedules", json={
        "name": "Morning run",
        "repeat": "custom",
        "cron_expr": "0 9 * * *",
        "run_time": "",
        "watchlist_id": wl_id,
        "keyword_list_id": kl_id,
    })
    assert resp.status_code == 201
    job = resp.json()["job"]
    assert job["name"] == "Morning run"
    assert job["enabled"] == 1


def test_schedules_create_invalid_cron_returns_422(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    wl_id, kl_id = _seed(os.environ["RUMBO_DB_PATH"])

    resp = client.post("/api/schedules", json={
        "name": "Bad cron",
        "repeat": "custom",
        "cron_expr": "not-a-cron",
        "run_time": "",
        "watchlist_id": wl_id,
        "keyword_list_id": kl_id,
    })
    assert resp.status_code == 422


def test_schedules_disable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    job_id = client.post("/api/schedules", json={
        "name": "Job", "repeat": "daily", "run_time": "09:00",
        "watchlist_id": wl_id, "keyword_list_id": kl_id,
    }).json()["job"]["id"]

    resp = client.post(f"/api/schedules/{job_id}/disable")
    assert resp.status_code == 200

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT enabled FROM scheduler_jobs WHERE id=?", (job_id,)).fetchone()
    assert row[0] == 0


def test_schedules_enable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    job_id = client.post("/api/schedules", json={
        "name": "Job", "repeat": "daily", "run_time": "09:00",
        "watchlist_id": wl_id, "keyword_list_id": kl_id,
    }).json()["job"]["id"]

    client.post(f"/api/schedules/{job_id}/disable")
    resp = client.post(f"/api/schedules/{job_id}/enable")
    assert resp.status_code == 200

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT enabled FROM scheduler_jobs WHERE id=?", (job_id,)).fetchone()
    assert row[0] == 1


def test_schedules_delete(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    job_id = client.post("/api/schedules", json={
        "name": "Job", "repeat": "daily", "run_time": "09:00",
        "watchlist_id": wl_id, "keyword_list_id": kl_id,
    }).json()["job"]["id"]

    resp = client.delete(f"/api/schedules/{job_id}")
    assert resp.status_code == 200

    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT id FROM scheduler_jobs WHERE id=?", (job_id,)).fetchone()
    assert row is None


def test_schedules_create_weekdays(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    wl_id, kl_id = _seed(os.environ["RUMBO_DB_PATH"])

    resp = client.post("/api/schedules", json={
        "name": "Weekday job", "repeat": "weekdays", "run_time": "08:00",
        "watchlist_id": wl_id, "keyword_list_id": kl_id,
    })
    assert resp.status_code == 201
    cron = resp.json()["job"]["cron_expr"]
    assert "mon-fri" in cron


def test_schedules_create_chosen_days(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    wl_id, kl_id = _seed(os.environ["RUMBO_DB_PATH"])

    resp = client.post("/api/schedules", json={
        "name": "MWF job", "repeat": "chosen", "run_time": "09:00",
        "days": ["mon", "wed", "fri"],
        "watchlist_id": wl_id, "keyword_list_id": kl_id,
    })
    assert resp.status_code == 201
    cron = resp.json()["job"]["cron_expr"]
    assert "mon" in cron and "wed" in cron and "fri" in cron


# ── Watchlists ─────────────────────────────────────────────────────────────────

def test_watchlist_crud(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    _seed_user(os.environ["RUMBO_DB_PATH"])

    resp = client.post("/api/watchlists", json={
        "name": "My watchers", "handle": "paulgraham",
        "entry_type": "user", "display_name": "Paul Graham",
    })
    assert resp.status_code == 201
    wl_id = resp.json()["watchlist"]["id"]

    resp = client.get(f"/api/watchlists/{wl_id}")
    assert resp.status_code == 200
    entries = resp.json()["watchlist"]["entries"]
    assert any(e["identifier"] == "paulgraham" for e in entries)

    resp = client.post(f"/api/watchlists/{wl_id}/entries", json={
        "handle": "https://substack.com/@benedict",
        "entry_type": "user", "display_name": "",
    })
    assert resp.status_code == 201

    resp = client.get("/api/watchlists")
    assert resp.status_code == 200
    names = [w["name"] for w in resp.json()["watchlists"]]
    assert "My watchers" in names


def test_watchlist_delete_blocked_by_schedule(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    db_path = os.environ["RUMBO_DB_PATH"]
    wl_id, kl_id = _seed(db_path)

    client.post("/api/schedules", json={
        "name": "Job", "repeat": "daily", "run_time": "09:00",
        "watchlist_id": wl_id, "keyword_list_id": kl_id,
    })

    resp = client.delete(f"/api/watchlists/{wl_id}")
    assert resp.status_code == 409


# ── Keyword lists ──────────────────────────────────────────────────────────────

def test_keyword_list_crud(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    _seed_user(os.environ["RUMBO_DB_PATH"])

    resp = client.post("/api/keyword-lists", json={
        "name": "AI topics", "keywords": ["LLM", "generative AI", "foundation models"],
    })
    assert resp.status_code == 201
    kl_id = resp.json()["keyword_list"]["id"]

    resp = client.get(f"/api/keyword-lists/{kl_id}")
    assert resp.status_code == 200
    keywords = [k["keyword"] for k in resp.json()["keyword_list"]["keywords"]]
    assert "LLM" in keywords
    assert "generative AI" in keywords

    resp = client.get("/api/keyword-lists")
    assert resp.status_code == 200
    names = [k["name"] for k in resp.json()["keyword_lists"]]
    assert "AI topics" in names


# ── Draft operations ───────────────────────────────────────────────────────────

def test_drafts_approve_nonexistent_returns_404(client: TestClient) -> None:
    resp = client.post("/api/drafts/99999/approve", json={"content": "test"})
    assert resp.status_code == 404


def test_drafts_reject_nonexistent_returns_404(client: TestClient) -> None:
    resp = client.post("/api/drafts/99999/reject")
    assert resp.status_code == 404


def test_drafts_edit_nonexistent_returns_404(client: TestClient) -> None:
    resp = client.patch("/api/drafts/99999", json={"content": "test"})
    assert resp.status_code == 404

"""Tests for delivery/auth.py — registration, login, logout, and route protection."""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from src.core.storage import init_db


@pytest.fixture()
def client(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    db_path = str(tmp_path / "test.db")  # type: ignore[arg-type]
    monkeypatch.setenv("RUMBO_DB_PATH", db_path)
    monkeypatch.setenv("RUMBO_COOKIE_SECURE", "false")

    mock_sched = MagicMock()
    mock_sched.running = False

    with patch("delivery.api._scheduler", mock_sched):
        with patch("delivery.api.storage.init_db", side_effect=lambda: init_db()):
            from delivery.api import app
            with TestClient(app, raise_server_exceptions=True) as c:
                # Reset in-memory rate-limit counters so tests don't bleed into each other
                app.state.limiter._storage.reset()
                yield c  # type: ignore[misc]


def _register(
    client: TestClient,
    name: str = "Test User",
    email: str = "test@example.com",
    password: str = "this-is-a-long-passphrase",
) -> Any:
    return client.post("/auth/register", json={"name": name, "email": email, "password": password})


def _login(
    client: TestClient,
    email: str = "test@example.com",
    password: str = "this-is-a-long-passphrase",
    remember_me: bool = False,
) -> Any:
    return client.post("/auth/login", json={"email": email, "password": password, "remember_me": remember_me})


# ── Registration ───────────────────────────────────────────────────────────────

def test_register_returns_201_with_user(client: TestClient) -> None:
    resp = _register(client)
    assert resp.status_code == 201
    data = resp.json()
    assert "user" in data
    assert data["user"]["email"] == "test@example.com"


def test_register_sets_httponly_cookie(client: TestClient) -> None:
    resp = _register(client, email="alice@test.com")
    set_cookie = resp.headers.get("set-cookie", "")
    assert "httponly" in set_cookie.lower()
    assert "access_token" in set_cookie.lower()


def test_register_password_too_short_returns_422(client: TestClient) -> None:
    resp = client.post("/auth/register", json={"name": "Bob", "email": "bob@test.com", "password": "short"})
    assert resp.status_code == 422


def test_register_invalid_substack_handle_returns_422(client: TestClient) -> None:
    resp = client.post("/auth/register", json={
        "name": "Carol", "email": "carol@test.com",
        "password": "this-is-a-long-passphrase",
        "substack_handle": "INVALID HANDLE!",
    })
    assert resp.status_code == 422


def test_register_duplicate_email_returns_409(client: TestClient) -> None:
    _register(client, email="dup@test.com")
    client.post("/auth/logout")
    resp = client.post("/auth/register", json={
        "name": "Dup2", "email": "dup@test.com", "password": "this-is-a-long-passphrase",
    })
    assert resp.status_code == 409


# ── Login ──────────────────────────────────────────────────────────────────────

def test_login_happy_path_returns_200_with_user(client: TestClient) -> None:
    _register(client)
    client.post("/auth/logout")
    resp = _login(client)
    assert resp.status_code == 200
    assert "user" in resp.json()


def test_login_sets_cookie(client: TestClient) -> None:
    _register(client)
    client.post("/auth/logout")
    resp = _login(client)
    assert "access_token" in resp.headers.get("set-cookie", "")


def test_login_wrong_password_returns_401(client: TestClient) -> None:
    _register(client, email="wp@test.com")
    client.post("/auth/logout")
    resp = _login(client, email="wp@test.com", password="totally-wrong-password!")
    assert resp.status_code == 401


def test_login_nonexistent_email_returns_401(client: TestClient) -> None:
    resp = _login(client, email="ghost@test.com")
    assert resp.status_code == 401


# ── Logout ─────────────────────────────────────────────────────────────────────

def test_logout_returns_ok(client: TestClient) -> None:
    _register(client)
    resp = client.post("/auth/logout")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


def test_logout_revokes_token_so_replayed_cookie_fails(client: TestClient) -> None:
    _register(client)
    token_before = client.cookies.get("access_token")
    assert token_before is not None

    client.post("/auth/logout")

    # Re-inject the original token to simulate a replay attack
    client.cookies.set("access_token", token_before)
    resp = client.get("/auth/me")
    assert resp.status_code == 401


# ── Route protection ───────────────────────────────────────────────────────────

def test_me_unauthenticated_returns_401(client: TestClient) -> None:
    resp = client.get("/auth/me")
    assert resp.status_code == 401


def test_me_authenticated_returns_user(client: TestClient) -> None:
    _register(client)
    resp = client.get("/auth/me")
    assert resp.status_code == 200
    assert "user" in resp.json()


def test_drafts_unauthenticated_returns_401(client: TestClient) -> None:
    resp = client.get("/api/drafts")
    assert resp.status_code == 401


def test_schedules_unauthenticated_returns_401(client: TestClient) -> None:
    resp = client.get("/api/schedules")
    assert resp.status_code == 401

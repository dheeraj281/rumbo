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

    with patch("delivery.dashboard._scheduler", mock_sched):
        with patch("delivery.dashboard.storage.init_db", side_effect=lambda: init_db()):
            from delivery.dashboard import app
            with TestClient(app, raise_server_exceptions=True) as c:
                yield c  # type: ignore[misc]


def _register(
    client: TestClient,
    name: str = "Test User",
    email: str = "test@example.com",
    password: str = "this-is-a-long-passphrase",
) -> Any:
    return client.post(
        "/auth/register",
        data={"name": name, "email": email, "password": password},
    )


def _login(
    client: TestClient,
    email: str = "test@example.com",
    password: str = "this-is-a-long-passphrase",
) -> Any:
    return client.post("/auth/login", data={"email": email, "password": password})


# ── Registration ───────────────────────────────────────────────────────────────

def test_register_happy_path_lands_on_dashboard(client: TestClient) -> None:
    resp = _register(client)
    assert resp.status_code == 200
    assert "queue" in resp.url.path or resp.url.path == "/"


def test_register_sets_httponly_cookie(client: TestClient) -> None:
    resp = client.post(
        "/auth/register",
        data={"name": "Alice", "email": "alice@test.com", "password": "this-is-a-long-passphrase"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    set_cookie = resp.headers.get("set-cookie", "")
    assert "httponly" in set_cookie.lower()
    assert "access_token" in set_cookie.lower()


def test_register_password_too_short_shows_error(client: TestClient) -> None:
    resp = client.post(
        "/auth/register",
        data={"name": "Bob", "email": "bob@test.com", "password": "short"},
    )
    assert resp.status_code == 422
    assert "15 characters" in resp.text


def test_register_invalid_substack_handle_shows_error(client: TestClient) -> None:
    resp = client.post(
        "/auth/register",
        data={
            "name": "Carol",
            "email": "carol@test.com",
            "password": "this-is-a-long-passphrase",
            "substack_handle": "INVALID HANDLE!",
        },
    )
    assert resp.status_code == 422
    assert "substack" in resp.text.lower() or "lowercase" in resp.text.lower()


def test_register_duplicate_email_no_enumeration(client: TestClient) -> None:
    _register(client, email="dup@test.com")
    client.post("/auth/logout")
    resp = client.post(
        "/auth/register",
        data={"name": "Dup2", "email": "dup@test.com", "password": "this-is-a-long-passphrase"},
    )
    assert resp.status_code == 422
    assert "Invalid email or password" in resp.text


# ── Login ──────────────────────────────────────────────────────────────────────

def test_login_happy_path_lands_on_dashboard(client: TestClient) -> None:
    _register(client)
    client.post("/auth/logout")
    resp = _login(client)
    assert resp.status_code == 200
    assert resp.url.path == "/"


def test_login_wrong_password_shows_error(client: TestClient) -> None:
    _register(client, email="wp@test.com")
    client.post("/auth/logout")
    resp = _login(client, email="wp@test.com", password="totallyWrongPassword!")
    assert "Invalid email or password" in resp.text
    assert resp.status_code == 401


def test_login_nonexistent_email_shows_error(client: TestClient) -> None:
    resp = _login(client, email="ghost@test.com")
    assert "Invalid email or password" in resp.text


# ── Logout ─────────────────────────────────────────────────────────────────────

def test_logout_redirects_to_login(client: TestClient) -> None:
    _register(client)
    resp = client.post("/auth/logout", follow_redirects=False)
    assert resp.status_code == 303
    assert "/auth/login" in resp.headers.get("location", "")


def test_logout_clears_cookie(client: TestClient) -> None:
    _register(client)
    client.post("/auth/logout")
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 302


# ── Route protection ───────────────────────────────────────────────────────────

def test_unauthenticated_root_redirects_to_login(client: TestClient) -> None:
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 302
    assert "/auth/login" in resp.headers.get("location", "")


def test_authenticated_root_returns_200(client: TestClient) -> None:
    _register(client)
    resp = client.get("/")
    assert resp.status_code == 200


def test_unauthenticated_runs_redirects_to_login(client: TestClient) -> None:
    resp = client.get("/runs", follow_redirects=False)
    assert resp.status_code == 302

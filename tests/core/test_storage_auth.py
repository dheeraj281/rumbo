"""Tests for auth-related storage functions: create_user, get_user_by_email, get_user_by_id."""
from __future__ import annotations

import pytest

from src.core.storage import (
    create_user,
    get_user_by_email,
    get_user_by_id,
    init_db,
)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RUMBO_DB_PATH", str(tmp_path / "test.db"))  # type: ignore[arg-type]
    init_db()


def test_create_user_returns_id() -> None:
    uid = create_user("Alice", "alice@test.com", "hashvalue")
    assert isinstance(uid, int)
    assert uid > 0


def test_get_user_by_email_found() -> None:
    create_user("Bob", "bob@test.com", "hashbob")
    user = get_user_by_email("bob@test.com")
    assert user is not None
    assert user["email"] == "bob@test.com"
    assert user["name"] == "Bob"


def test_get_user_by_email_not_found() -> None:
    assert get_user_by_email("nobody@test.com") is None


def test_get_user_by_id_found() -> None:
    uid = create_user("Carol", "carol@test.com", "hashcarol")
    assert uid is not None
    user = get_user_by_id(uid)
    assert user is not None
    assert user["id"] == uid
    assert user["email"] == "carol@test.com"


def test_get_user_by_id_not_found() -> None:
    assert get_user_by_id(99999) is None


def test_duplicate_email_returns_none() -> None:
    create_user("Dan", "dan@test.com", "hash1")
    result = create_user("Dan2", "dan@test.com", "hash2")
    assert result is None


def test_is_active_defaults_to_one() -> None:
    uid = create_user("Eve", "eve@test.com", "hasheve")
    assert uid is not None
    user = get_user_by_id(uid)
    assert user is not None
    assert user["is_active"] == 1


def test_substack_handle_stored() -> None:
    uid = create_user("Frank", "frank@test.com", "hashfrank", substack_handle="frankwrites")
    assert uid is not None
    user = get_user_by_id(uid)
    assert user is not None
    assert user["substack_handle"] == "frankwrites"


def test_substack_handle_null_by_default() -> None:
    uid = create_user("Grace", "grace@test.com", "hashgrace")
    assert uid is not None
    user = get_user_by_id(uid)
    assert user is not None
    assert user["substack_handle"] is None


def test_hashed_password_stored() -> None:
    uid = create_user("Hank", "hank@test.com", "my-bcrypt-hash")
    assert uid is not None
    user = get_user_by_id(uid)
    assert user is not None
    assert user["hashed_password"] == "my-bcrypt-hash"

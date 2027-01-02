"""Tests for src/substack/discovery.py."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from src.substack._models import (
    ActivityItem,
    CategoryFeedItem,
    CategoryFeedResult,
    PublicationPostsResult,
    SearchNotesResult,
    SearchPostsResult,
    SubstackNote,
    SubstackPost,
    UserActivityResult,
    UserPostsResult,
)
from src.substack.discovery import (
    DiscoveryResult,
    dedup_notes,
    dedup_posts,
    load_categories,
    run_discovery,
    source_category_feed,
    source_keyword_notes,
    source_keyword_posts,
    source_watchlist_publications,
    source_watchlist_user_notes,
    source_watchlist_user_posts,
)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _ago(hours: int) -> str:
    return (datetime.now(UTC) - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _recent() -> str:
    return _ago(1)


def _old() -> str:
    return _ago(121)  # > 5 days, filtered by all time windows


# ── load_categories ────────────────────────────────────────────────────────────

def test_load_categories_returns_at_least_two_entries() -> None:
    categories = load_categories()
    assert len(categories) >= 2


def test_load_categories_entries_have_required_keys() -> None:
    for entry in load_categories():
        assert "name" in entry
        assert "slug" in entry
        assert "id" in entry


def test_load_categories_raises_on_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "no_such_file.yaml"
    with pytest.raises(FileNotFoundError, match="Categories config not found"):
        load_categories(path=missing)


def test_load_categories_accepts_custom_path(tmp_path: Path) -> None:
    custom = tmp_path / "cats.yaml"
    custom.write_text(
        yaml.dump(
            {"categories": [{"name": "Test", "slug": "test-slug", "id": 99}]}
        )
    )
    result = load_categories(path=custom)
    assert len(result) == 1
    assert result[0]["slug"] == "test-slug"


# ── source_watchlist_publications ─────────────────────────────────────────────

@pytest.mark.anyio
async def test_source_watchlist_publications_filters_old_posts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_pub_posts(publication: str, **kwargs: object) -> PublicationPostsResult:
        return PublicationPostsResult(
            posts=[
                SubstackPost(post_id="new", date=_recent()),
                SubstackPost(post_id="old", date=_old()),
            ]
        )

    monkeypatch.setattr("src.substack.discovery.api.publication_posts", mock_pub_posts)
    entries = [{"type": "publication", "identifier": "techpub"}]
    result = await source_watchlist_publications(entries)
    assert [p.post_id for p in result] == ["new"]


@pytest.mark.anyio
async def test_source_watchlist_publications_cap_at_5_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def mock_pub_posts(publication: str, **kwargs: object) -> PublicationPostsResult:
        nonlocal call_count
        call_count += 1
        return PublicationPostsResult(posts=[])

    monkeypatch.setattr("src.substack.discovery.api.publication_posts", mock_pub_posts)
    entries = [{"type": "publication", "identifier": f"pub{i}"} for i in range(6)]
    await source_watchlist_publications(entries)
    assert call_count == 5


@pytest.mark.anyio
async def test_source_watchlist_publications_exception_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_failing(**kwargs: object) -> PublicationPostsResult:
        raise RuntimeError("API down")

    monkeypatch.setattr("src.substack.discovery.api.publication_posts", mock_failing)
    with pytest.raises(RuntimeError, match="API down"):
        await source_watchlist_publications([{"type": "publication", "identifier": "p"}])


# ── source_watchlist_user_posts ────────────────────────────────────────────────

@pytest.mark.anyio
async def test_source_watchlist_user_posts_filters_old_posts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_user_posts(**kwargs: object) -> UserPostsResult:
        return UserPostsResult(
            posts=[
                SubstackPost(post_id="new", date=_recent()),
                SubstackPost(post_id="old", date=_old()),
            ]
        )

    monkeypatch.setattr("src.substack.discovery.api.user_posts", mock_user_posts)
    entries = [{"type": "user", "identifier": "alice"}]
    result = await source_watchlist_user_posts(entries)
    assert [p.post_id for p in result] == ["new"]


@pytest.mark.anyio
async def test_source_watchlist_user_posts_cap_at_5_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def mock_user_posts(**kwargs: object) -> UserPostsResult:
        nonlocal call_count
        call_count += 1
        return UserPostsResult(posts=[])

    monkeypatch.setattr("src.substack.discovery.api.user_posts", mock_user_posts)
    entries = [{"type": "user", "identifier": f"user{i}"} for i in range(6)]
    await source_watchlist_user_posts(entries)
    assert call_count == 5


# ── source_watchlist_user_notes ────────────────────────────────────────────────

@pytest.mark.anyio
async def test_source_watchlist_user_notes_filters_old_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_user_activity(**kwargs: object) -> UserActivityResult:
        return UserActivityResult(
            items=[
                ActivityItem(note_id="new", date=_recent()),
                ActivityItem(note_id="old", date=_old()),
            ]
        )

    monkeypatch.setattr("src.substack.discovery.api.user_activity", mock_user_activity)
    entries = [{"type": "user", "identifier": "alice"}]
    result = await source_watchlist_user_notes(entries)
    assert [n.note_id for n in result] == ["new"]


@pytest.mark.anyio
async def test_source_watchlist_user_notes_cap_at_5_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def mock_user_activity(**kwargs: object) -> UserActivityResult:
        nonlocal call_count
        call_count += 1
        return UserActivityResult(items=[])

    monkeypatch.setattr("src.substack.discovery.api.user_activity", mock_user_activity)
    entries = [{"type": "user", "identifier": f"user{i}"} for i in range(6)]
    await source_watchlist_user_notes(entries)
    assert call_count == 5


# ── source_category_feed ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_source_category_feed_called_once_per_slug(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """category_feed() is called exactly once per slug (AC 3)."""
    calls: list[str] = []

    async def mock_category_feed(slug: str, **kwargs: object) -> CategoryFeedResult:
        calls.append(slug)
        return CategoryFeedResult(items=[])

    monkeypatch.setattr("src.substack.discovery.api.category_feed", mock_category_feed)
    await source_category_feed(["technology", "artificial-intelligence-robotics"])
    assert calls == ["technology", "artificial-intelligence-robotics"]


@pytest.mark.anyio
async def test_source_category_feed_splits_by_type(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_category_feed(slug: str, **kwargs: object) -> CategoryFeedResult:
        return CategoryFeedResult(
            items=[
                CategoryFeedItem(type="post", note_id="p1"),
                CategoryFeedItem(type="note", note_id="n1"),
                CategoryFeedItem(type="post", note_id="p2"),
            ]
        )

    monkeypatch.setattr("src.substack.discovery.api.category_feed", mock_category_feed)
    posts, notes = await source_category_feed(["technology"])
    assert [p.note_id for p in posts] == ["p1", "p2"]
    assert [n.note_id for n in notes] == ["n1"]


@pytest.mark.anyio
async def test_source_category_feed_exception_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_failing(*args: object, **kwargs: object) -> CategoryFeedResult:
        raise RuntimeError("API down")

    monkeypatch.setattr("src.substack.discovery.api.category_feed", mock_failing)
    with pytest.raises(RuntimeError, match="API down"):
        await source_category_feed(["technology"])


@pytest.mark.anyio
async def test_source_category_feed_cap_at_5_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def mock_category_feed(slug: str, **kwargs: object) -> CategoryFeedResult:
        nonlocal call_count
        call_count += 1
        return CategoryFeedResult(items=[])

    monkeypatch.setattr("src.substack.discovery.api.category_feed", mock_category_feed)
    slugs = [f"slug{i}" for i in range(6)]
    await source_category_feed(slugs)
    assert call_count == 5


# ── source_keyword_posts ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_source_keyword_posts_uses_posted_ago_7d(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    async def mock_search_posts(
        query: str, *, posted_ago: str | None = None, **kwargs: object
    ) -> SearchPostsResult:
        calls.append({"query": query, "posted_ago": posted_ago})
        return SearchPostsResult(posts=[SubstackPost(post_id=query, date=_ago(0))])

    monkeypatch.setattr("src.substack.discovery.api.search_posts", mock_search_posts)
    result = await source_keyword_posts(["AI", "tech"])
    assert len(calls) == 2
    assert all(c["posted_ago"] == "7d" for c in calls)
    assert len(result) == 2


@pytest.mark.anyio
async def test_source_keyword_posts_cap_at_5_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def mock_search_posts(query: str, **kwargs: object) -> SearchPostsResult:
        nonlocal call_count
        call_count += 1
        return SearchPostsResult(posts=[])

    monkeypatch.setattr("src.substack.discovery.api.search_posts", mock_search_posts)
    await source_keyword_posts([f"kw{i}" for i in range(6)])
    assert call_count == 5


# ── source_keyword_notes ───────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_source_keyword_notes_filters_old_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def mock_search_notes(query: str, **kwargs: object) -> SearchNotesResult:
        return SearchNotesResult(
            notes=[
                SubstackNote(note_id="new", date=_recent()),
                SubstackNote(note_id="old", date=_old()),
            ]
        )

    monkeypatch.setattr("src.substack.discovery.api.search_notes", mock_search_notes)
    result = await source_keyword_notes(["AI"])
    assert [n.note_id for n in result] == ["new"]


@pytest.mark.anyio
async def test_source_keyword_notes_called_once_per_keyword(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """search_notes() is called exactly once per keyword (AC 4)."""
    calls: list[str] = []

    async def mock_search_notes(query: str, **kwargs: object) -> SearchNotesResult:
        calls.append(query)
        return SearchNotesResult(notes=[SubstackNote(note_id=query, date=_recent())])

    monkeypatch.setattr("src.substack.discovery.api.search_notes", mock_search_notes)
    result = await source_keyword_notes(["AI", "LLM"])
    assert calls == ["AI", "LLM"]
    assert len(result) == 2


@pytest.mark.anyio
async def test_source_keyword_notes_cap_at_5_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    call_count = 0

    async def mock_search_notes(query: str, **kwargs: object) -> SearchNotesResult:
        nonlocal call_count
        call_count += 1
        return SearchNotesResult(notes=[])

    monkeypatch.setattr("src.substack.discovery.api.search_notes", mock_search_notes)
    await source_keyword_notes([f"kw{i}" for i in range(6)])
    assert call_count == 5


# ── dedup_posts / dedup_notes ──────────────────────────────────────────────────

def test_dedup_posts_excludes_seen_and_keeps_new() -> None:
    posts = [SubstackPost(post_id="seen"), SubstackPost(post_id="new")]
    result = dedup_posts(posts, seen_ids={"seen"})
    assert len(result) == 1
    assert result[0].post_id == "new"


def test_dedup_notes_excludes_seen_and_keeps_new() -> None:
    notes = [SubstackNote(note_id="seen"), SubstackNote(note_id="new")]
    result = dedup_notes(notes, seen_ids={"seen"})
    assert len(result) == 1
    assert result[0].note_id == "new"


# ── run_discovery fixtures ─────────────────────────────────────────────────────

@pytest.fixture
def mock_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Patch all storage calls used by run_discovery to avoid DB setup."""
    monkeypatch.setattr(
        "src.substack.discovery.storage.get_active_watchlist_entries", lambda user_id: []
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.get_active_keywords", lambda user_id: []
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.get_seen_post_ids", lambda ids, user_id: set()
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.get_seen_note_ids", lambda ids, user_id: set()
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.save_discovered_posts",
        lambda posts, user_id: len(posts),
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.save_discovered_notes",
        lambda notes, user_id: len(notes),
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.mark_seen_posts",
        lambda ids, user_id, **kw: None,
    )
    monkeypatch.setattr(
        "src.substack.discovery.storage.mark_seen_notes",
        lambda ids, user_id, **kw: None,
    )


@pytest.fixture
def mock_sources_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace all source functions with empty-result stubs."""

    async def _empty(*args: object, **kwargs: object) -> list[object]:
        return []

    async def _empty_feed(*args: object, **kwargs: object) -> tuple[list[object], list[object]]:
        return [], []

    monkeypatch.setattr("src.substack.discovery.source_watchlist_publications", _empty)
    monkeypatch.setattr("src.substack.discovery.source_watchlist_user_posts", _empty)
    monkeypatch.setattr("src.substack.discovery.source_watchlist_user_notes", _empty)
    monkeypatch.setattr("src.substack.discovery.source_category_feed", _empty_feed)
    monkeypatch.setattr("src.substack.discovery.source_keyword_posts", _empty)
    monkeypatch.setattr("src.substack.discovery.source_keyword_notes", _empty)


# ── run_discovery tests ────────────────────────────────────────────────────────

@pytest.mark.anyio
async def test_run_discovery_no_live_api_calls(
    mock_storage: None, mock_sources_empty: None
) -> None:
    """run_discovery completes with all sources mocked — no live API calls."""
    result = await run_discovery(1)
    assert isinstance(result, DiscoveryResult)
    assert result.posts_saved == 0
    assert result.notes_saved == 0


@pytest.mark.anyio
async def test_run_discovery_returns_correct_counts(
    mock_storage: None, mock_sources_empty: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Counts in DiscoveryResult match what was saved."""

    async def mock_pubs(entries: object) -> list[SubstackPost]:
        return [SubstackPost(post_id="p1"), SubstackPost(post_id="p2")]

    async def mock_kw_notes(keywords: object) -> list[SubstackNote]:
        return [SubstackNote(note_id="n1")]

    monkeypatch.setattr("src.substack.discovery.source_watchlist_publications", mock_pubs)
    monkeypatch.setattr("src.substack.discovery.source_keyword_notes", mock_kw_notes)

    result = await run_discovery(1)
    assert result.posts_saved == 2
    assert result.notes_saved == 1
    assert result.sources_failed == []


@pytest.mark.anyio
async def test_run_discovery_cross_source_dedup(
    mock_storage: None, mock_sources_empty: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same post_id from two sources is saved only once."""

    async def mock_pubs(entries: object) -> list[SubstackPost]:
        return [SubstackPost(post_id="same")]

    async def mock_user_posts(entries: object) -> list[SubstackPost]:
        return [SubstackPost(post_id="same")]

    monkeypatch.setattr("src.substack.discovery.source_watchlist_publications", mock_pubs)
    monkeypatch.setattr("src.substack.discovery.source_watchlist_user_posts", mock_user_posts)

    result = await run_discovery(1)
    assert result.posts_saved == 1


@pytest.mark.anyio
async def test_run_discovery_seen_post_not_saved(
    mock_storage: None, mock_sources_empty: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Post whose post_id is already in seen_posts is not saved again."""
    monkeypatch.setattr(
        "src.substack.discovery.storage.get_seen_post_ids",
        lambda ids, user_id: {"p_already_seen"},
    )

    async def mock_pubs(entries: object) -> list[SubstackPost]:
        return [SubstackPost(post_id="p_already_seen")]

    monkeypatch.setattr("src.substack.discovery.source_watchlist_publications", mock_pubs)

    result = await run_discovery(1)
    assert result.posts_saved == 0


@pytest.mark.anyio
async def test_run_discovery_seen_note_not_saved(
    mock_storage: None, mock_sources_empty: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Note whose note_id is already in seen_notes is not saved again."""
    monkeypatch.setattr(
        "src.substack.discovery.storage.get_seen_note_ids",
        lambda ids, user_id: {"n_already_seen"},
    )

    async def mock_kw_notes(keywords: object) -> list[SubstackNote]:
        return [SubstackNote(note_id="n_already_seen")]

    monkeypatch.setattr("src.substack.discovery.source_keyword_notes", mock_kw_notes)

    result = await run_discovery(1)
    assert result.notes_saved == 0


@pytest.mark.anyio
async def test_run_discovery_source_failure_isolated(
    mock_storage: None, mock_sources_empty: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One source raising adds it to sources_failed; other sources still save."""

    async def mock_failing_pubs(entries: object) -> list[SubstackPost]:
        raise RuntimeError("API quota exceeded")

    async def mock_user_posts(entries: object) -> list[SubstackPost]:
        return [SubstackPost(post_id="surviving_post")]

    monkeypatch.setattr("src.substack.discovery.source_watchlist_publications", mock_failing_pubs)
    monkeypatch.setattr("src.substack.discovery.source_watchlist_user_posts", mock_user_posts)

    result = await run_discovery(1)
    assert "watchlist_publications" in result.sources_failed
    assert result.posts_saved == 1

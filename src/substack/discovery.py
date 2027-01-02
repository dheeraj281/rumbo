"""
Discovery pipeline for Substack content.

Fetches posts and notes from watchlists, category feeds, and keyword searches.
All DB operations go through src/core/storage.py — this module never opens
a DB connection directly.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from src.core import storage
from src.substack import api

if TYPE_CHECKING:
    from src.substack._models import (
        ActivityItem,
        CategoryFeedItem,
        SubstackNote,
        SubstackPost,
    )

logger = logging.getLogger(__name__)

_MAX_CALLS_PER_SOURCE = 5
_CATEGORIES_PATH = Path(__file__).parent.parent.parent / "config" / "categories.yaml"


@dataclass
class DiscoveryResult:
    posts_saved: int
    notes_saved: int
    sources_failed: list[str]
    run_at: str


# ── Config ─────────────────────────────────────────────────────────────────────

def load_categories(path: Path | None = None) -> list[dict[str, Any]]:
    """Load category definitions from config/categories.yaml.

    Raises FileNotFoundError if the file is missing.
    Each entry has: name (str), slug (str), id (int).
    """
    target = path or _CATEGORIES_PATH
    if not target.exists():
        raise FileNotFoundError(f"Categories config not found: {target}")
    with target.open() as fh:
        data: dict[str, Any] = yaml.safe_load(fh)
    result: list[dict[str, Any]] = data["categories"]
    return result


# ── Helpers ────────────────────────────────────────────────────────────────────

def _within_days(date_str: str | None, days: int) -> bool:
    """Return True if date_str is within the last N days."""
    if not date_str:
        return False
    try:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt >= cutoff
    except ValueError:
        return False


# ── Source functions ───────────────────────────────────────────────────────────

async def source_watchlist_publications(
    entries: list[dict[str, Any]],
) -> list[SubstackPost]:
    """Fetch recent posts from watchlisted publications (last 24h, max 5 calls)."""
    posts: list[SubstackPost] = []
    targets = [e for e in entries if e.get("type") == "publication"][:_MAX_CALLS_PER_SOURCE]
    try:
        for entry in targets:
            result = await api.publication_posts(publication=entry["identifier"])
            posts.extend(p for p in result.posts if _within_days(p.date, 1))
    except Exception as exc:
        logger.warning("source_watchlist_publications failed: %s", exc)
        raise
    return posts


async def source_watchlist_user_posts(
    entries: list[dict[str, Any]],
) -> list[SubstackPost]:
    """Fetch recent posts from watchlisted users (last 24h, max 5 calls)."""
    posts: list[SubstackPost] = []
    targets = [e for e in entries if e.get("type") == "user"][:_MAX_CALLS_PER_SOURCE]
    try:
        for entry in targets:
            result = await api.user_posts(username=entry["identifier"])
            posts.extend(p for p in result.posts if _within_days(p.date, 1))
    except Exception as exc:
        logger.warning("source_watchlist_user_posts failed: %s", exc)
        raise
    return posts


async def source_watchlist_user_notes(
    entries: list[dict[str, Any]],
) -> list[ActivityItem]:
    """Fetch recent notes from watchlisted users via user_activity (last 24h, max 5 calls)."""
    notes: list[ActivityItem] = []
    targets = [e for e in entries if e.get("type") == "user"][:_MAX_CALLS_PER_SOURCE]
    try:
        for entry in targets:
            result = await api.user_activity(
                username=entry["identifier"], activity_type="note"
            )
            notes.extend(n for n in result.items if _within_days(n.date, 1))
    except Exception as exc:
        logger.warning("source_watchlist_user_notes failed: %s", exc)
        raise
    return notes


async def source_category_feed(
    slugs: list[str],
) -> tuple[list[CategoryFeedItem], list[CategoryFeedItem]]:
    """Fetch posts and notes from category feeds. Items split by type field."""
    posts: list[CategoryFeedItem] = []
    notes: list[CategoryFeedItem] = []
    targets = slugs[:_MAX_CALLS_PER_SOURCE]
    try:
        for slug in targets:
            result = await api.category_feed(slug)
            for item in result.items:
                if item.type == "post":
                    posts.append(item)
                elif item.type == "note":
                    notes.append(item)
    except Exception as exc:
        logger.warning("source_category_feed failed: %s", exc)
        raise
    return posts, notes


async def source_keyword_posts(keywords: list[str]) -> list[SubstackPost]:
    """Search posts by keyword with posted_ago='1d' (max 5 calls)."""
    posts: list[SubstackPost] = []
    targets = keywords[:_MAX_CALLS_PER_SOURCE]
    try:
        for kw in targets:
            result = await api.search_posts(kw, posted_ago="24h")
            posts.extend(result.posts)
    except Exception as exc:
        logger.warning("source_keyword_posts failed: %s", exc)
        raise
    return posts


async def source_keyword_notes(keywords: list[str]) -> list[SubstackNote]:
    """Search notes by keyword; filter to last 24h in Python (max 5 calls)."""
    notes: list[SubstackNote] = []
    targets = keywords[:_MAX_CALLS_PER_SOURCE]
    try:
        for kw in targets:
            result = await api.search_notes(kw)
            notes.extend(n for n in result.notes if _within_days(n.date, 1))
    except Exception as exc:
        logger.warning("source_keyword_notes failed: %s", exc)
        raise
    return notes


# ── Dedup utilities ────────────────────────────────────────────────────────────

def dedup_posts(posts: list[SubstackPost], seen_ids: set[str]) -> list[SubstackPost]:
    """Return posts whose post_id is not in seen_ids."""
    return [p for p in posts if p.post_id is not None and p.post_id not in seen_ids]


def dedup_notes(notes: list[SubstackNote], seen_ids: set[str]) -> list[SubstackNote]:
    """Return notes whose note_id is not in seen_ids."""
    return [n for n in notes if n.note_id is not None and n.note_id not in seen_ids]


# ── Dict converters ────────────────────────────────────────────────────────────

def _post_dict(post: SubstackPost, source_name: str) -> dict[str, Any]:
    d: dict[str, Any] = post.model_dump()
    d["source"] = source_name
    return d


def _feed_post_dict(item: CategoryFeedItem, source_name: str) -> dict[str, Any]:
    return {
        "post_id": item.note_id,
        "title": None,
        "subtitle": None,
        "snippet": item.body,
        "url": item.url,
        "author": item.author,
        "author_name": item.author_name,
        "author_id": item.author_id,
        "publication_id": None,
        "publication_url": None,
        "likes": item.likes,
        "comments": None,
        "restacks": item.restacks,
        "is_paid": None,
        "wordcount": None,
        "lang": item.lang,
        "date": item.date,
        "source": source_name,
    }


def _note_dict_from_note(note: SubstackNote, source_name: str) -> dict[str, Any]:
    d: dict[str, Any] = note.model_dump()
    d["source"] = source_name
    if isinstance(d.get("reactions"), dict):
        d["reactions"] = json.dumps(d["reactions"])
    return d


def _note_dict_from_activity(item: ActivityItem, source_name: str) -> dict[str, Any]:
    d: dict[str, Any] = item.model_dump()
    d["source"] = source_name
    if isinstance(d.get("reactions"), dict):
        d["reactions"] = json.dumps(d["reactions"])
    return d


def _feed_note_dict(item: CategoryFeedItem, source_name: str) -> dict[str, Any]:
    return {
        "note_id": item.note_id,
        "body": item.body,
        "url": item.url,
        "author": item.author,
        "author_name": item.author_name,
        "author_id": item.author_id,
        "publication": item.publication,
        "likes": item.likes,
        "replies": item.replies,
        "restacks": item.restacks,
        "reactions": json.dumps(item.reactions) if item.reactions else None,
        "lang": item.lang,
        "date": item.date,
        "source": source_name,
    }


# ── Orchestrator ───────────────────────────────────────────────────────────────

async def run_discovery(
    user_id: int,
    watchlist_id: int | None = None,
    keyword_list_id: int | None = None,
) -> DiscoveryResult:
    """Run the full discovery pipeline and return a summary.

    Each source is isolated — a failure in one does not abort the others.
    Cross-source deduplication is done in-memory before saving.
    When watchlist_id/keyword_list_id are given, only those lists are used.
    """
    sources_failed: list[str] = []
    all_post_dicts: dict[str, dict[str, Any]] = {}
    all_note_dicts: dict[str, dict[str, Any]] = {}

    if watchlist_id is not None:
        entries = storage.get_active_watchlist_entries_by_list(watchlist_id, user_id)
    else:
        entries = storage.get_active_watchlist_entries(user_id)

    if keyword_list_id is not None:
        keywords = storage.get_active_keywords_by_list(keyword_list_id, user_id)
    else:
        keywords = storage.get_active_keywords(user_id)
    slugs = [c["slug"] for c in load_categories()]

    # --- watchlist_publications ---
    try:
        for post in await source_watchlist_publications(entries):
            if post.post_id and post.post_id not in all_post_dicts:
                all_post_dicts[post.post_id] = _post_dict(post, "watchlist_publications")
    except Exception as exc:
        logger.warning("run_discovery: watchlist_publications: %s", exc)
        sources_failed.append("watchlist_publications")

    # --- watchlist_user_posts ---
    try:
        for post in await source_watchlist_user_posts(entries):
            if post.post_id and post.post_id not in all_post_dicts:
                all_post_dicts[post.post_id] = _post_dict(post, "watchlist_user_posts")
    except Exception as exc:
        logger.warning("run_discovery: watchlist_user_posts: %s", exc)
        sources_failed.append("watchlist_user_posts")

    # --- watchlist_user_notes ---
    try:
        for activity in await source_watchlist_user_notes(entries):
            if activity.note_id and activity.note_id not in all_note_dicts:
                all_note_dicts[activity.note_id] = _note_dict_from_activity(
                    activity, "watchlist_user_notes"
                )
    except Exception as exc:
        logger.warning("run_discovery: watchlist_user_notes: %s", exc)
        sources_failed.append("watchlist_user_notes")

    # --- category_feed ---
    try:
        feed_posts, feed_notes = await source_category_feed(slugs)
        for item in feed_posts:
            if item.note_id and item.note_id not in all_post_dicts:
                all_post_dicts[item.note_id] = _feed_post_dict(item, "category_feed")
        for item in feed_notes:
            if item.note_id and item.note_id not in all_note_dicts:
                all_note_dicts[item.note_id] = _feed_note_dict(item, "category_feed")
    except Exception as exc:
        logger.warning("run_discovery: category_feed: %s", exc)
        sources_failed.append("category_feed")

    # --- keyword_posts ---
    try:
        for post in await source_keyword_posts(keywords):
            if post.post_id and post.post_id not in all_post_dicts:
                all_post_dicts[post.post_id] = _post_dict(post, "keyword_posts")
    except Exception as exc:
        logger.warning("run_discovery: keyword_posts: %s", exc)
        sources_failed.append("keyword_posts")

    # --- keyword_notes ---
    try:
        for note in await source_keyword_notes(keywords):
            if note.note_id and note.note_id not in all_note_dicts:
                all_note_dicts[note.note_id] = _note_dict_from_note(note, "keyword_notes")
    except Exception as exc:
        logger.warning("run_discovery: keyword_notes: %s", exc)
        sources_failed.append("keyword_notes")

    # Dedup against seen tables
    seen_post_ids = storage.get_seen_post_ids(list(all_post_dicts.keys()), user_id)
    seen_note_ids = storage.get_seen_note_ids(list(all_note_dicts.keys()), user_id)

    new_posts = {pid: d for pid, d in all_post_dicts.items() if pid not in seen_post_ids}
    new_notes = {nid: d for nid, d in all_note_dicts.items() if nid not in seen_note_ids}

    posts_saved = storage.save_discovered_posts(list(new_posts.values()), user_id)
    notes_saved = storage.save_discovered_notes(list(new_notes.values()), user_id)

    storage.mark_seen_posts(list(new_posts.keys()), user_id)
    storage.mark_seen_notes(list(new_notes.keys()), user_id)

    return DiscoveryResult(
        posts_saved=posts_saved,
        notes_saved=notes_saved,
        sources_failed=sources_failed,
        run_at=datetime.now(UTC).isoformat(),
    )

# Design: Discovery
Date: 2026-12-25

## Components

| File | Responsibility |
|---|---|
| `src/substack/discovery.py` | Orchestrates all 6 sources; deduplicates; writes to `discovered_posts` / `discovered_notes` |
| `src/substack/_models.py` | Full model audit — every documented API field added; no silent drops |
| `src/core/storage.py` | Extended with: new table setup functions, seen_notes CRUD, watchlist/keyword reads, discovered_posts/notes writes |
| `config/categories.yaml` | Static list of Substack category slugs to monitor |
| `tests/substack/test_discovery.py` | Discovery unit tests — inline fixtures, no live API calls |

All DB operations go through `src/core/storage.py`. Discovery never opens a DB connection directly.

---

## Data Model

### SQLite tables (all managed by `src/core/storage.py`)

```sql
-- User identity (one record for solo dev; extensible for multi-user)
CREATE TABLE IF NOT EXISTS users (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    email      TEXT    UNIQUE NOT NULL,
    first_name TEXT    NOT NULL,
    last_name  TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Named watchlists owned by a user
CREATE TABLE IF NOT EXISTS watchlists (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    name       TEXT    NOT NULL,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Individual entries within a watchlist
CREATE TABLE IF NOT EXISTS watchlist_entries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    watchlist_id INTEGER NOT NULL REFERENCES watchlists(id),
    type         TEXT    NOT NULL CHECK(type IN ('user', 'publication')),
    identifier   TEXT    NOT NULL,
    display_name TEXT    NOT NULL,
    active       INTEGER NOT NULL DEFAULT 1,
    added_at     TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Named keyword lists owned by a user
CREATE TABLE IF NOT EXISTS keyword_lists (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    name       TEXT    NOT NULL,
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Individual keywords within a keyword list
CREATE TABLE IF NOT EXISTS keyword_entries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    keyword_list_id INTEGER NOT NULL REFERENCES keyword_lists(id),
    keyword         TEXT    NOT NULL,
    active          INTEGER NOT NULL DEFAULT 1,
    added_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- Discovered posts (output of discovery, input to analyzer)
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

-- Discovered notes (output of discovery, input to analyzer)
CREATE TABLE IF NOT EXISTS discovered_notes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id      TEXT    UNIQUE NOT NULL,
    body         TEXT,
    url          TEXT,
    author       TEXT,
    author_name  TEXT,
    author_id    TEXT,
    publication  TEXT,
    likes        INTEGER,
    replies      INTEGER,
    restacks     INTEGER,
    reactions    TEXT,
    lang         TEXT,
    date         TEXT,
    source       TEXT    NOT NULL,
    discovered_at TEXT   NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    processed    INTEGER NOT NULL DEFAULT 0
);

-- Seen notes — mirrors existing seen_posts table pattern
CREATE TABLE IF NOT EXISTS seen_notes (
    note_id  TEXT PRIMARY KEY,
    platform TEXT NOT NULL DEFAULT 'substack',
    seen_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
```

### Existing tables (no changes)
- `seen_posts (post_id TEXT PK, platform TEXT, seen_at TEXT)` — already in storage.py
- `api_usage`, `drafts`, `voice_profiles`, `llm_usage` — untouched

---

## Model Audit: `src/substack/_models.py`

Fields to add before discovery can run (discovered in pre-spec review against `api_direct_main_task.md`):

| Model | Missing fields |
|---|---|
| `SubstackNote` | `reactions`, `attachments`, `publication` |
| `SubstackPost` | `tags`, `type`, `authors`, `reactions`, `audio_url`, `podcast_url`, `podcast_duration`, `podcast_image_url`, `video_duration`, `publication` |
| `CategoryFeedResult` | `category` (object with `category_id`, `name`) |
| All models | Verify each against api_direct_main_task.md — fix any other gaps |

The audit is task 1; no other task can proceed until `_models.py` matches the spec.

---

## External Services and Cost

| Source | Endpoint | Cost/call | Max calls/run | Max cost/run |
|---|---|---|---|---|
| Watchlist publications | `publication_posts` | $0.003 | 5 | $0.015 |
| Watchlist users (posts) | `user_posts` | $0.003/page | 5 | $0.015 |
| Watchlist users (notes) | `user_activity` | $0.001/page | 5 | $0.005 |
| Category feed | `category_feed` | $0.001/page | 5 | $0.005 |
| Keyword post search | `search_posts` | $0.003 | 5 | $0.015 |
| Keyword note search | `search_notes` | $0.003/page | 5 | $0.015 |
| **Total max per run** | | | | **$0.070** |

At 2 runs/day: **~$4.20/month** worst case (all 5 watchlist entries + 5 keywords active).
Free tier guard: 50 calls/endpoint/month — enforced by existing `check_quota()` in storage.py.

---

## Data Flow

```
config/categories.yaml
        │ category slugs
        ▼
storage.get_active_watchlist_entries()   → list[WatchlistEntry]
storage.get_active_keywords()            → list[str]
        │
        ▼
discovery.py  (async, runs all sources concurrently where safe)
  │
  ├── source_watchlist_publications(entries)
  │     └── api.publication_posts(slug) × N  → list[SubstackPost]  (filter: last 24h)
  │
  ├── source_watchlist_users(entries)
  │     ├── api.user_posts(username) × N      → list[SubstackPost]  (filter: last 24h)
  │     └── api.user_activity(username, "note") × N → list[SubstackNote] (filter: last 24h)
  │
  ├── source_category_feed(slugs)
  │     └── api.category_feed(slug) × N       → list[SubstackPost | SubstackNote]
  │
  ├── source_keyword_posts(keywords)
  │     └── api.search_posts(kw, posted_ago="1d") × N → list[SubstackPost]
  │
  └── source_keyword_notes(keywords)
        └── api.search_notes(kw) × N           → list[SubstackNote]  (filter: last 24h in Python)
        │
        ▼
  dedup_posts(posts) → exclude post_ids in seen_posts
  dedup_notes(notes) → exclude note_ids in seen_notes
        │
        ▼
  storage.save_discovered_posts(posts)   → INSERT OR IGNORE into discovered_posts
  storage.save_discovered_notes(notes)   → INSERT OR IGNORE into discovered_notes
  storage.mark_seen_posts(post_ids)      → INSERT OR IGNORE into seen_posts
  storage.mark_seen_notes(note_ids)      → INSERT OR IGNORE into seen_notes
        │
        ▼
  DiscoveryResult(posts_saved: int, notes_saved: int, sources_failed: list[str])
```

Each source is wrapped in `try/except` — failures are collected into `sources_failed` and logged; they never abort the run.

---

## Config File

`config/categories.yaml`:
```yaml
categories:
  - name: Technology
    slug: technology
    id: 4
  - name: Artificial Intelligence
    slug: artificial-intelligence-robotics
    id: 76964
```

Loaded once at the start of each discovery run. Only `slug` is passed to `api.category_feed()`.

---

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-25 | SQLite for all tables, not Postgres | Architecture is fully SQLite via storage.py; Postgres would introduce a second DB for no current benefit |
| 2026-12-25 | `seen_posts` reuses existing table; `seen_notes` is new | seen_posts already exists with correct schema; adding seen_notes follows same pattern |
| 2026-12-25 | Source failures isolated with try/except | A single API quota hit or timeout must not abort the whole run; partial results are better than nothing |
| 2026-12-25 | `category_feed()` for niche, not `trending_posts()` | trending_posts has no category filter; category_feed is scoped by design |
| 2026-12-25 | `user_activity(type="note")` for watchlist notes | user_posts() returns only posts; notes from watched users require activity endpoint |
| 2026-12-25 | Model audit as task 1 (blocking) | All downstream tasks depend on correct field mapping; silent drops cause silent data loss |
| 2026-12-25 | No LLM in discovery | Algorithmic dedup and date-filtering is free; LLM scoring at 50 posts = ~$0.50/run = ~$30/month |
| 2026-12-25 | YAML for categories, DB for watchlist/keywords | Categories are static Substack data changed rarely; watchlist/keywords are user-managed and need UI CRUD |

# Spec: Discovery
Status: draft

## Goal
A daily discovery pipeline that fetches trending Tech/AI posts and notes from Substack
via watchlist tracking, category feeds, and keyword search — storing deduplicated results
in `discovered_posts` and `discovered_notes` for downstream analysis and draft generation.

## Out of scope
- Fetching full post body / HTML content (analyzer phase)
- Ranking or scoring posts for engagement quality (analyzer phase)
- Generating comment, restack, or reply drafts (generator phase)
- Twitter and Reddit discovery
- UI for managing watchlist or keywords (dashboard feature 07)
- Sentiment analysis on discovered content (optional enrichment, not in this feature)

## Data

### Inputs (read)
- `watchlist` DB table — user/publication entries to track daily
- `discovery_keywords` DB table — keyword entries for search-based discovery
- `config/categories.yaml` — which Substack category slugs/IDs to monitor

### Outputs (created / upserted)
- `discovered_posts` DB table — one row per unique post surfaced
- `discovered_notes` DB table — one row per unique note surfaced
- `seen_posts` DB table — post_id registry to prevent re-surfacing
- `seen_notes` DB table — note_id registry to prevent re-surfacing

### Schema: users
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| email | TEXT UNIQUE | |
| first_name | TEXT | |
| last_name | TEXT | |
| created_at | TEXT | ISO 8601 timestamp |

### Schema: watchlists
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| user_id | INTEGER | FK → users.id |
| name | TEXT | e.g. "AI Influencers", "VC Blogs" |
| active | INTEGER | 1=true, 0=false, default 1 |
| created_at | TEXT | ISO 8601 timestamp |

### Schema: watchlist_entries
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| watchlist_id | INTEGER | FK → watchlists.id |
| type | TEXT | `user` or `publication` |
| identifier | TEXT | username or publication subdomain |
| display_name | TEXT | human-readable label |
| active | INTEGER | 1=true, 0=false, default 1 |
| added_at | TEXT | ISO 8601 timestamp |

### Schema: keyword_lists
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| user_id | INTEGER | FK → users.id |
| name | TEXT | e.g. "LLM Topics", "AI Research" |
| active | INTEGER | 1=true, 0=false, default 1 |
| created_at | TEXT | ISO 8601 timestamp |

### Schema: keyword_entries
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| keyword_list_id | INTEGER | FK → keyword_lists.id |
| keyword | TEXT | search term, max 500 chars |
| active | INTEGER | 1=true, 0=false, default 1 |
| added_at | TEXT | ISO 8601 timestamp |

### Schema: discovered_posts
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| post_id | TEXT UNIQUE | Substack post ID |
| title | TEXT | |
| subtitle | TEXT | nullable |
| snippet | TEXT | partial content from API |
| url | TEXT | |
| author | TEXT | username |
| author_name | TEXT | |
| author_id | TEXT | |
| publication_id | TEXT | nullable |
| publication_url | TEXT | nullable |
| likes | INTEGER | nullable |
| comments | INTEGER | nullable |
| restacks | INTEGER | nullable |
| is_paid | INTEGER | nullable, 1=true 0=false |
| wordcount | INTEGER | nullable |
| lang | TEXT | nullable |
| date | TEXT | ISO 8601, published_at |
| source | TEXT | `watchlist_publication`, `watchlist_user`, `category_feed`, `search` |
| discovered_at | TEXT | ISO 8601 timestamp |
| processed | INTEGER | 0=false, default 0 — set to 1 by analyzer |

### Schema: discovered_notes
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| note_id | TEXT UNIQUE | Substack note ID |
| body | TEXT | full note text (available from API) |
| url | TEXT | |
| author | TEXT | username |
| author_name | TEXT | |
| author_id | TEXT | |
| publication | TEXT | nullable |
| likes | INTEGER | nullable |
| replies | INTEGER | nullable |
| restacks | INTEGER | nullable |
| reactions | TEXT | nullable, JSON string |
| lang | TEXT | nullable |
| date | TEXT | ISO 8601, published_at |
| source | TEXT | `watchlist_user`, `category_feed`, `keyword_search` |
| discovered_at | TEXT | ISO 8601 timestamp |
| processed | INTEGER | 0=false, default 0 — set to 1 by analyzer |

### Schema: seen_notes (extends existing seen_posts in storage.py)
| Column | Type | Notes |
|---|---|---|
| note_id | TEXT PRIMARY KEY | |
| platform | TEXT | always `substack` for now |
| seen_at | TEXT | ISO 8601 timestamp |

Note: `seen_posts` already exists in `src/core/storage.py` with `post_id`, `platform`, `seen_at`.

### Retention
- `discovered_posts` and `discovered_notes` are retained until processed by the analyzer.
- `seen_posts` and `seen_notes` are retained indefinitely (dedup registry).
- No raw API responses are stored — only the mapped fields above.

## Sources and API calls per run

| Source | API endpoint | Output type | Max calls/run |
|---|---|---|---|
| Watchlist publications | `publication_posts(slug)` | posts | ≤ 5 |
| Watchlist users (posts) | `user_posts(username)` | posts | ≤ 5 |
| Watchlist users (notes) | `user_activity(username, type="note")` | notes | ≤ 5 |
| Category feed | `category_feed(category_slug)` | posts + notes | ≤ 5 |
| Keyword post search | `search_posts(keyword, posted_ago="1d")` | posts | ≤ 5 |
| Keyword note search | `search_notes(keyword)` | notes | ≤ 5 |

## Config: config/categories.yaml
```yaml
categories:
  - name: Technology
    slug: technology
    id: 4
  - name: Artificial Intelligence
    slug: artificial-intelligence-robotics
    id: 76964
```
Additional categories can be added here. Only `slug` is passed to `category_feed()`.

## Acceptance criteria

- [ ] Given a watchlist entry of type `publication`, when discovery runs, then all posts
      published in the last 24h by that publication appear in `discovered_posts`.

- [ ] Given a watchlist entry of type `user`, when discovery runs, then posts from
      `user_posts()` published in the last 24h appear in `discovered_posts` and notes
      from `user_activity(type="note")` published in the last 24h appear in `discovered_notes`.

- [ ] Given `config/categories.yaml` with two category slugs, when discovery runs,
      then `category_feed()` is called once per slug and results split into
      `discovered_posts` (type=post) and `discovered_notes` (type=note).

- [ ] Given two active keywords in `discovery_keywords`, when discovery runs, then
      `search_posts()` and `search_notes()` are each called once per keyword.

- [ ] Given a `post_id` already in `seen_posts`, when discovery runs and that post
      is returned by any source, then it is not inserted into `discovered_posts`.

- [ ] Given a `note_id` already in `seen_notes`, when discovery runs and that note
      is returned by any source, then it is not inserted into `discovered_notes`.

- [ ] Given any single source raises an API error (timeout, quota, 5xx), when
      discovery runs, then that source is skipped, the error is logged, and all
      other sources continue.

- [ ] Given a watchlist entry with `active=false`, when discovery runs, then no API
      call is made for that entry.

- [ ] Given a keyword with `active=false`, when discovery runs, then no API call is
      made for that keyword.

- [ ] Given `src/substack/_models.py`, when compared against `api_direct_main_task.md`,
      then every documented field for every endpoint is present in the corresponding
      Pydantic model (no silently dropped known fields).

- [ ] Given all checks, when `bash scripts/check.sh` is run, then ruff, mypy, and
      pytest all pass with zero errors.

## Must never
- [ ] A secret or API key appears in code, logs, or test fixtures
- [ ] A live API call is made during test runs
- [ ] More than 5 API calls per endpoint per pipeline run
- [ ] A post or note already in `seen_posts`/`seen_notes` is re-inserted into
      `discovered_posts`/`discovered_notes`
- [ ] The discovery module calls the LLM — that belongs in the analyzer phase
- [ ] A source failure aborts the entire discovery run — errors must be isolated

## Open questions
- None — all resolved in pre-spec discussion on 2026-12-25.

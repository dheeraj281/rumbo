# Tasks: Discovery

Tasks are in strict dependency order. Do not start a task until all prior tasks pass `scripts/check.sh`.
Every task includes writing tests. A task is done only when its tests pass and `scripts/check.sh` is green.

---

- [ ] 1. Model audit: update `src/substack/_models.py` to match every field in `api_direct_main_task.md`
       Add to `SubstackNote`: `reactions`, `attachments`, `publication`
       Add to `SubstackPost`: `tags`, `authors`, `reactions`, `audio_url`, `podcast_url`,
         `podcast_duration`, `podcast_image_url`, `video_duration`, `publication`
       Add to `CategoryFeedResult`: `category` (nested object with `category_id`, `name`)
       Verify every other model — no known field may be absent.
       Tests to write (`tests/substack/test_models.py`):
         - Parse a fixture containing every documented field for SubstackNote → no field is None due to missing model attr
         - Parse a fixture containing every documented field for SubstackPost → same
         - Parse a CategoryFeedResult fixture with `category.category_id` and `category.name` → fields accessible
         - Parse a fixture with unknown extra keys → model still parses (extra="ignore" check)
       Covers acceptance criterion: "every documented field is present in the corresponding Pydantic model"
       | files: `src/substack/_models.py`, `tests/substack/test_models.py`
       | proof: `bash scripts/check.sh`

- [ ] 2. DB schema: add 8 new tables to `src/core/storage.py`
       Add `setup_discovery_db()` (called from existing `setup_db()`) that runs
       `CREATE TABLE IF NOT EXISTS` for: `users`, `watchlists`, `watchlist_entries`,
       `keyword_lists`, `keyword_entries`, `discovered_posts`, `discovered_notes`, `seen_notes`.
       Use exact DDL from `docs/features/02-discovery/DESIGN.md`.
       Tests to write (`tests/core/test_storage.py` — extend existing file):
         - After `setup_db()`, all 8 new tables exist (query sqlite_master)
         - `setup_db()` is idempotent — calling it twice raises no error
         - FK relationships are enforced: inserting a watchlist entry with a non-existent watchlist_id fails
       | files: `src/core/storage.py`, `tests/core/test_storage.py`
       | proof: `bash scripts/check.sh`

- [ ] 3. Storage CRUD: add read/write functions to `src/core/storage.py`
       Functions to add:
         `get_active_watchlist_entries() → list[dict]`
         `get_active_keywords() → list[str]`
         `save_discovered_posts(posts: list[dict]) → int`
         `save_discovered_notes(notes: list[dict]) → int`
         `get_seen_post_ids(post_ids: list[str]) → set[str]`
         `get_seen_note_ids(note_ids: list[str]) → set[str]`
         `mark_seen_posts(post_ids: list[str], platform: str) → None`
         `mark_seen_notes(note_ids: list[str], platform: str) → None`
       Tests to write (`tests/core/test_storage.py`):
         - `get_active_watchlist_entries()` returns only entries from active watchlists where entry.active=1
         - `get_active_watchlist_entries()` returns nothing for inactive watchlist (active=0)
         - `get_active_keywords()` returns only keywords from active lists where keyword.active=1
         - `save_discovered_posts()` inserts rows and returns count; duplicate post_id is silently skipped
         - `save_discovered_notes()` inserts rows and returns count; duplicate note_id is silently skipped
         - `get_seen_post_ids()` returns only the ids that exist in seen_posts
         - `mark_seen_posts()` inserts into seen_posts; calling twice does not raise
         - `mark_seen_notes()` mirrors mark_seen_posts behaviour
       Covers acceptance criteria: inactive watchlist/keyword entries skipped; dedup via seen tables
       | files: `src/core/storage.py`, `tests/core/test_storage.py`
       | proof: `bash scripts/check.sh`

- [ ] 4. Category config: create `config/categories.yaml` and loader
       Create `config/categories.yaml` with Technology and Artificial Intelligence entries.
       Add `load_categories() → list[dict]` to `src/substack/discovery.py`.
       Add `pyyaml` dependency if not present (`uv add pyyaml`).
       Tests to write (`tests/substack/test_discovery.py`):
         - `load_categories()` returns a list with at least 2 entries
         - Each entry has `name`, `slug`, `id` keys
         - `load_categories()` raises a clear error if the file is missing (not a silent empty list)
       | files: `config/categories.yaml`, `src/substack/discovery.py`, `tests/substack/test_discovery.py`
       | proof: `bash scripts/check.sh`

- [ ] 5. Source functions: implement all 6 source functions in `src/substack/discovery.py`
       Each function must:
         - Accept typed inputs; call the relevant `api.*` function(s) with inline fixtures in tests
         - Filter to last 24h in Python for endpoints without `posted_ago`
         - Be wrapped in `try/except` — log source name + error, return `[]` on any failure
         - Never exceed 5 calls to any single endpoint (assert in tests)
       Functions:
         `source_watchlist_publications(entries) → list[SubstackPost]`
         `source_watchlist_user_posts(entries) → list[SubstackPost]`
         `source_watchlist_user_notes(entries) → list[SubstackNote]`
         `source_category_feed(slugs) → tuple[list[SubstackPost], list[SubstackNote]]`
         `source_keyword_posts(keywords) → list[SubstackPost]`
         `source_keyword_notes(keywords) → list[SubstackNote]`
       Tests to write (`tests/substack/test_discovery.py`) — all use monkeypatch/inline fixtures, no live calls:
         - `source_watchlist_publications`: 2 active entries → 2 API calls; posts older than 24h filtered out
         - `source_watchlist_user_posts`: posts in last 24h returned; older posts excluded
         - `source_watchlist_user_notes`: notes in last 24h returned; older notes excluded
         - `source_category_feed`: items with type="post" go to posts list; type="note" go to notes list
         - `source_keyword_posts`: called once per keyword; `posted_ago="1d"` passed
         - `source_keyword_notes`: notes older than 24h filtered in Python after fetch
         - Any source: API raises exception → function returns `[]`, does not propagate
         - 6 entries passed to `source_watchlist_publications` → only 5 API calls made (cap enforced)
       Covers acceptance criteria: watchlist posts/notes in 24h; category split; keyword search; source isolation
       | files: `src/substack/discovery.py`, `tests/substack/test_discovery.py`
       | proof: `bash scripts/check.sh`

- [ ] 6. Dedup + orchestrator: `DiscoveryResult` and `run_discovery()`
       Add `DiscoveryResult` dataclass: `posts_saved: int`, `notes_saved: int`,
         `sources_failed: list[str]`, `run_at: str`.
       Implement:
         `dedup_posts(posts, seen_ids: set[str]) → list[SubstackPost]`
         `dedup_notes(notes, seen_ids: set[str]) → list[SubstackNote]`
         `async run_discovery() → DiscoveryResult`
       Tests to write (`tests/substack/test_discovery.py`):
         - `dedup_posts`: post already in seen_ids is excluded; new post is kept
         - `dedup_notes`: note already in seen_ids is excluded; new note is kept
         - `run_discovery()` end-to-end (all sources mocked):
             - returns DiscoveryResult with correct posts_saved and notes_saved counts
             - a post returned by two different sources is saved only once
             - a note_id already in seen_notes is not saved to discovered_notes
             - a post_id already in seen_posts is not saved to discovered_posts
             - one source raising an exception → sources_failed contains that source name;
               other sources still run and results are saved
         - `run_discovery()` makes no live API calls (assert monkeypatch is in place)
       Covers acceptance criteria: dedup post; dedup note; source failure isolation; end-to-end flow
       | files: `src/substack/discovery.py`, `tests/substack/test_discovery.py`
       | proof: `bash scripts/check.sh`

- [ ] 7. Full acceptance check: verify every SPEC criterion has a test
       Map each acceptance criterion in `docs/features/02-discovery/SPEC.md` to a specific
       test function. If any criterion lacks a test, write it now.
       Run the full suite and confirm zero failures, zero mypy errors, zero ruff warnings.
       | files: `tests/` (any gap coverage)
       | proof: `bash scripts/check.sh`

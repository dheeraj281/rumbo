# Tasks: API Client (Substack)

Each task is ≤ 2 hours. Complete in order — later tasks depend on earlier ones.
A task is done only when its proof command passes. Never mark done without running it.

---

- [x] 1. Create `src/core/http_client.py` — `HTTPConfig` dataclass, full exception
         hierarchy (`RumboAPIError` → `QuotaExceededError`, `AuthError`,
         `InvalidRequestError`, `BillingError`, `UpstreamError`, `ConcurrencyError`),
         `require_one_of()` helper, `_build_params()` helper.
         No actual HTTP logic yet — just the types and helpers.
       | files: `src/core/http_client.py`
       | proof: `uv run python -c "from src.core.http_client import BaseHTTPClient, HTTPConfig, QuotaExceededError; print('ok')"`

- [x] 2. Add `api_usage` and `response_cache` tables to `src/core/storage.py`.
         Implement `check_quota()`, `track_usage()`, `get_cached_response()`,
         `cache_response()`. DB file path from env var `RUMBO_DB_PATH` (default `rumbo.db`).
       | files: `src/core/storage.py`
       | proof: `uv run pytest tests/core/test_storage.py -v`

- [x] 3. Complete `BaseHTTPClient.get()` in `src/core/http_client.py` —
         wire cache check → quota check → semaphore → `_request_with_retry()` (tenacity,
         3 attempts, 1s/2s/4s backoff, retryable errors only) → track usage →
         cache store → structured log. `_handle_errors()` maps status + code to exceptions.
       | files: `src/core/http_client.py`
       | proof: `uv run pytest tests/core/test_http_client.py -v`

- [x] 4. Create `src/substack/_http.py` — instantiate `BaseHTTPClient` with Substack
         `HTTPConfig`: base URL, `APIDIRECT_API_KEY` env var, quota 50, warning 40,
         concurrency 10, full error code mapping (all 20 codes from DESIGN.md).
         Expose a module-level `_client` instance and a `get()` passthrough.
       | files: `src/substack/_http.py`
       | proof: `uv run python -c "from src.substack._http import get; print('ok')"`

- [x] 5. Create `src/substack/_models.py` — `_Base` class (`extra="ignore"`),
         common sub-models reused across endpoints: `Sentiment`, `SubstackAuthor`,
         `SubstackPublication` (stub fields ok — verify full fields from live docs
         before finalising).
       | files: `src/substack/_models.py`
       | proof: `uv run python -c "from src.substack._models import _Base, Sentiment; print('ok')"`

- [x] 6. Implement endpoints 17 + 1: `trending_posts()` and `search_posts()`.
         Add response models `TrendingPostsResult`, `SearchPostsResult`, `SubstackPost`.
         Write tests: happy path + quota error. (Fixtures are inline in tests.)
       | files: `src/substack/api.py`, `src/substack/_models.py`,
                `tests/substack/test_api.py`
       | proof: `uv run pytest tests/substack/test_api.py -k "trending or search_posts" -v`

- [x] 7. Implement user endpoints 5, 6, 7: `user_profile()`, `user_posts()`,
         `user_activity()`. All use `require_one_of(username, user_id, url)`.
         Add response models. Write tests including
         "two identifiers passed → `InvalidRequestError`".
       | files: `src/substack/api.py`, `src/substack/_models.py`,
                `tests/substack/test_api.py`
       | proof: `uv run pytest tests/substack/test_api.py -k "user" -v`

- [x] 8. Implement post endpoints 11, 12: `post_details()`, `post_comments()`.
         Both use "exactly one of" (url / post_id / publication+slug).
         `post_comments()` model: `children[]` recursive to any depth,
         do not assert `count <= total`.
         Add response models. Write tests.
       | files: `src/substack/api.py`, `src/substack/_models.py`,
                `tests/substack/test_api.py`
       | proof: `uv run pytest tests/substack/test_api.py -k "post_details or post_comments" -v`

- [x] 9. Implement discovery endpoints 15, 16: `category_publications()`,
         `category_feed()`. Add `bestsellers + tier=all` guard in
         `category_publications()`. Add response models.
         Write tests including the guard case.
       | files: `src/substack/api.py`, `src/substack/_models.py`,
                `tests/substack/test_api.py`
       | proof: `uv run pytest tests/substack/test_api.py -k "category" -v`

- [x] 10. Implement remaining search endpoints 2, 3, 4:
          `search_users()`, `search_publications()`, `search_notes()`.
          Endpoint 4 uses `pages` pagination (billed per page).
          Add response models. Write tests.
        | files: `src/substack/api.py`, `src/substack/_models.py`,
                 `tests/substack/test_api.py`
        | proof: `uv run pytest tests/substack/test_api.py -k "search_users or search_publications or search_notes" -v`

- [x] 11. Implement publication endpoints 8, 9, 10:
          `publication_details()`, `publication_posts()`,
          `publication_recommendations()`. Endpoints 8 and 10 use
          `require_one_of(publication, publication_id)`.
          Add response models. Write tests.
        | files: `src/substack/api.py`, `src/substack/_models.py`,
                 `tests/substack/test_api.py`
        | proof: `uv run pytest tests/substack/test_api.py -k "publication" -v`

- [x] 12. Implement remaining endpoints 13, 14:
          `post_likes()`, `note_details()`. Both are simple single-object lookups.
          Add response models. Write tests.
        | files: `src/substack/api.py`, `src/substack/_models.py`,
                 `tests/substack/test_api.py`
        | proof: `uv run pytest tests/substack/test_api.py -k "post_likes or note_details" -v`

- [x] 13. Write `tests/core/test_http_client.py` — focused tests for `BaseHTTPClient`
          internals (do not test Substack-specific behaviour here):
          retry succeeds on 3rd attempt, retry exhausted raises `UpstreamError`,
          non-retryable error not retried, cache hit skips HTTP + quota.
        | files: `tests/core/test_http_client.py`
        | proof: `uv run pytest tests/core/test_http_client.py -v`

- [x] 14. Final gate — all checks pass clean.
          Fix any ruff or mypy errors surfaced. Confirmed all 17 functions exported
          from `src/substack/api.py`. SPEC.md status already `approved`.
        | files: any
        | proof: `bash scripts/check.sh`

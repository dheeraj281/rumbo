# Design: API Client (Substack)

> Generic client pattern: `docs/guides/api.md`
> This file covers only what is specific to the API Direct Substack integration.

---

## Components

| File | Responsibility |
|---|---|
| `src/core/http_client.py` | `BaseHTTPClient` + `HTTPConfig` — generic machinery: quota, semaphore, cache, retry, logging. Used by every platform. |
| `src/core/storage.py` (partial) | `api_usage` and `response_cache` table operations — initialised by this feature |
| `src/substack/_http.py` | Substack config: instantiates `BaseHTTPClient` with Substack constants and error code mapping |
| `src/substack/_models.py` | Pydantic request + response models for all 17 endpoints |
| `src/substack/api.py` | 17 typed async functions — public interface, only file callers import |

---

## Data Model

### `api_usage` table
```sql
CREATE TABLE IF NOT EXISTS api_usage (
    endpoint  TEXT    NOT NULL,
    month     TEXT    NOT NULL,  -- YYYY-MM, resets on 1st UTC
    count     INTEGER NOT NULL DEFAULT 0,
    cost_usd  REAL    NOT NULL DEFAULT 0.0,
    PRIMARY KEY (endpoint, month)
);
```

### `response_cache` table
```sql
CREATE TABLE IF NOT EXISTS response_cache (
    cache_key    TEXT      PRIMARY KEY,
    response_json TEXT     NOT NULL,
    fetched_at   TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

Cache key: `sha256(f"{endpoint}:{json.dumps(params, sort_keys=True)}")[:32]`
TTL: `RUMBO_CACHE_TTL_HOURS` env var, default 6. Checked on read; no background eviction.

---

## Exception Hierarchy

Defined in `src/core/http_client.py`, re-exported from `src/substack/api.py`.

```
RumboAPIError
├── QuotaExceededError   (402, monthly_limit_exceeded, daily_limit_exceeded)
├── AuthError            (401, 403)
├── InvalidRequestError  (400 + our own pre-flight validation)
├── BillingError         (500 auth_error / billing_error)
├── UpstreamError        (502, 503, 504) ← retryable
└── ConcurrencyError     (429 concurrency_limit_exceeded, upstream_rate_limit) ← retryable
```

---

## `BaseHTTPClient` and `HTTPConfig`

```python
# src/core/http_client.py

@dataclass
class HTTPConfig:
    base_url:       str
    api_key_env:    str            # env var name, never the value
    quota_limit:    int
    quota_warning:  int            # typically 80% of quota_limit
    max_concurrent: int
    error_map:      dict[tuple[int, str], type[RumboAPIError]]

class BaseHTTPClient:
    def __init__(self, config: HTTPConfig): ...

    async def get(self, endpoint: str, params: dict[str, Any], cost_usd: float) -> dict:
        # 1. cache check  → return if hit
        # 2. quota check  → raise QuotaExceededError if at limit
        # 3. semaphore    → acquire per-endpoint slot
        # 4. request      → _request_with_retry()
        # 5. track usage  → increment api_usage
        # 6. cache store  → save response
        # 7. log          → structured record
        ...
```

### Substack config (`src/substack/_http.py`)
```python
_client = BaseHTTPClient(HTTPConfig(
    base_url       = "https://apidirect.io",
    api_key_env    = "APIDIRECT_API_KEY",
    quota_limit    = 50,
    quota_warning  = 40,
    max_concurrent = 10,
    error_map      = {
        (400, "missing_parameter"):         InvalidRequestError,
        (400, "invalid_parameter"):         InvalidRequestError,
        (401, "missing_api_key"):           AuthError,
        (401, "invalid_api_key"):           AuthError,
        (401, "user_not_found"):            AuthError,
        (402, "payment_required"):          QuotaExceededError,
        (403, "account_blocked"):           AuthError,
        (429, "monthly_limit_exceeded"):    QuotaExceededError,
        (429, "daily_limit_exceeded"):      QuotaExceededError,
        (429, "concurrency_limit_exceeded"):ConcurrencyError,
        (429, "upstream_rate_limit"):       ConcurrencyError,
        (500, "auth_error"):                BillingError,
        (500, "billing_error"):             BillingError,
        (502, "upstream_error"):            UpstreamError,
        (502, "upstream_connection_error"): UpstreamError,
        (503, "service_unavailable"):       UpstreamError,
        (503, "service_error"):             UpstreamError,
        (503, "upstream_auth_error"):       UpstreamError,
        (504, "upstream_timeout"):          UpstreamError,
    }
))
```

---

## Quota Constants (Substack)
```python
QUOTA_LIMIT    = 50
QUOTA_WARNING  = 40
MAX_CONCURRENT = 10
```

---

## Pagination Styles

| Style | Param | Used by | Billing |
|---|---|---|---|
| Which page | `page` | Endpoints 1, 2, 3, 9, 15 | per request |
| How many pages | `pages` | Endpoints 4, 6, 7, 16 | per page fetched |

Default `pages=1` always.

---

## "Exactly One Of" Endpoints

| Endpoints | Accepted identifiers |
|---|---|
| 5, 6, 7 (User) | `username` OR `user_id` OR `url` |
| 8, 10 (Publication) | `publication` OR `publication_id` |
| 11, 12, 13 (Post) | `url` OR `post_id` OR (`publication` + `slug`) |
| 14 (Note) | `url` OR `note_id` |

Validated with `require_one_of()` in `BaseHTTPClient` before any HTTP call.

---

## Endpoints and Costs

| # | Function | Endpoint | Cost | Pagination |
|---|---|---|---|---|
| 1 | `search_posts` | `GET /v1/substack/posts` | $0.003 (+$0.001) | `page` |
| 2 | `search_users` | `GET /v1/substack/users` | $0.003 | `page` |
| 3 | `search_publications` | `GET /v1/substack/publications` | $0.003 | `page` |
| 4 | `search_notes` | `GET /v1/substack/notes` | $0.003/page (+$0.001) | `pages` |
| 5 | `user_profile` | `GET /v1/substack/user` | $0.001 | — |
| 6 | `user_posts` | `GET /v1/substack/user/posts` | $0.003/page (+$0.001) | `pages` |
| 7 | `user_activity` | `GET /v1/substack/user/activity` | $0.001/page | `pages` |
| 8 | `publication_details` | `GET /v1/substack/publication` | $0.003 | — |
| 9 | `publication_posts` | `GET /v1/substack/publication/posts` | $0.003 (+$0.001) | `page` |
| 10 | `publication_recommendations` | `GET /v1/substack/publication/recommendations` | $0.001 | — |
| 11 | `post_details` | `GET /v1/substack/post` | $0.001 (+$0.001) | — |
| 12 | `post_comments` | `GET /v1/substack/post/comments` | $0.003 (+$0.001) | — |
| 13 | `post_likes` | `GET /v1/substack/post/likes` | $0.001 | — |
| 14 | `note_details` | `GET /v1/substack/note` | $0.001 (+$0.001) | — |
| 15 | `category_publications` | `GET /v1/substack/category/publications` | $0.003 | `page` |
| 16 | `category_feed` | `GET /v1/substack/category/feed` | $0.001/page | `pages` |
| 17 | `trending_posts` | `GET /v1/substack/trending` | $0.003 (+$0.001) | — |

Full field details: `api_direct_main_task.md` + live docs at `apidirect.io/docs`.

---

## Edge Cases
1. `bestsellers` category only allows `tier=rising` — guard in `category_publications()`
2. Post comments: `count` can exceed `total` — do not assert `count <= total`
3. `get_sentiment=False` must be omitted from params entirely, not sent as `false`
4. User IDs may come back as integers — always declare as `str` in models

---

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-24 | Three-file layout per platform | Callers isolated from machinery; refactoring `_http.py` never touches `api.py` |
| 2026-12-24 | `BaseHTTPClient` in `src/core/` | Quota, retry, semaphore, cache written once — Twitter/Reddit get it free |
| 2026-12-24 | Quota check before HTTP call | No quota consumed on a blocked request |
| 2026-12-24 | `extra="ignore"` on all models | API Direct adds fields without notice; lenient parsing prevents breakage |
| 2026-12-25 | `pages` default = 1 always | Free tier 50/month; `pages=5` = 10% quota in one call |
| 2026-12-25 | Sentiment wired but off by default | No caller needs it yet; zero extra cost until explicitly enabled |

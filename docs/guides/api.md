---
description: >
  Generic standard for building every API client in Rumbo — file layout, exceptions,
  retry, quota, concurrency, caching, typed functions, Pydantic conventions, and testing.
  Applies to Substack, Twitter, Reddit, and any future platform.
  Platform-specific details (endpoints, costs, edge cases) live in the feature's DESIGN.md.
---

# API Client Standard

This guide defines how every platform API client is built in Rumbo.
Following the same pattern across all platforms means adding Twitter or Reddit
is mechanical — not a redesign.

**When to read this:** before adding a new platform client, adding an endpoint to
an existing client, or changing shared HTTP behaviour.

---

## File Layout

Three files per platform. No more.

```
src/<platform>/
  api.py      ← Public interface. The ONLY file callers import.
                Typed async functions, one per endpoint.

  _http.py    ← Private machinery. Never imported from outside the package.
                Shared httpx client, retry, quota, semaphore, cache, logging.

  _models.py  ← Private Pydantic models. Never imported from outside the package.
                Request param types + response models.
```

The leading `_` signals internal — callers touch only `api.py`.
Refactoring the HTTP layer never touches callers.

---

## Exception Hierarchy

Defined in `_http.py`, re-exported from `api.py`.
Two categories: **non-retryable** (fix the cause) and **retryable** (transient).

```python
class RumboAPIError(Exception):
    def __init__(self, message: str, code: str | None = None, status: int | None = None):
        super().__init__(message)
        self.code   = code    # platform error code string
        self.status = status  # HTTP status

# Non-retryable
class QuotaExceededError(RumboAPIError): ...  # monthly/daily cap — halt pipeline
class AuthError(RumboAPIError):          ...  # bad key, account blocked
class InvalidRequestError(RumboAPIError):...  # bad params — fix before retrying
class BillingError(RumboAPIError):       ...  # payment issue

# Retryable
class UpstreamError(RumboAPIError):      ...  # 502/503/504 — transient
class ConcurrencyError(RumboAPIError):   ...  # too many in-flight — back off
```

Each platform's `_http.py` maps the platform's status codes and error codes to these.
The mapping table lives in the platform feature's `DESIGN.md`.

---

## Retry Policy

Apply only to `UpstreamError` and `ConcurrencyError`. All other errors fail fast.

```python
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),  # 1s → 2s → 4s
    retry=retry_if_exception_type((UpstreamError, ConcurrencyError)),
    reraise=True,
)
async def _request(endpoint: str, params: dict) -> dict: ...
```

- Max 3 attempts (1 original + 2 retries)
- Log each retry at `WARNING` with endpoint, attempt number, and error code
- Never retry `QuotaExceededError`, `AuthError`, `InvalidRequestError`, `BillingError`

---

## Quota Management

Track per-endpoint, per-month usage in SQLite before and after every call.

```
Check quota (before request)  → raise QuotaExceededError if at or above limit
Make request
Track usage (after success)   → increment count + cost in api_usage table
Warn at 80 % of limit
```

Quota limit and warning threshold are set per platform in its `_http.py` constants.
The `api_usage` table is shared across all platforms:
```sql
CREATE TABLE api_usage (
    endpoint TEXT NOT NULL,
    month    TEXT NOT NULL,   -- YYYY-MM, resets on the 1st (UTC)
    count    INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL    NOT NULL DEFAULT 0.0,
    PRIMARY KEY (endpoint, month)
);
```

The check happens **before** the HTTP call — no quota is consumed on a blocked request.
On `QuotaExceededError` the pipeline halts. Never silently continue.

---

## Concurrency Limiting

One `asyncio.Semaphore` per endpoint, lazily initialised.
The concurrency limit is platform-specific — defined in `_http.py` constants.

```python
_semaphores: dict[str, asyncio.Semaphore] = {}

def _semaphore(endpoint: str) -> asyncio.Semaphore:
    if endpoint not in _semaphores:
        _semaphores[endpoint] = asyncio.Semaphore(_MAX_CONCURRENT)
    return _semaphores[endpoint]
```

Call order inside `get()`: quota check → semaphore acquire → request → track usage.
Quota check is outside the semaphore (no need to hold it during a DB read).

---

## Response Caching

Cache-first to reduce quota consumption on repeated runs.

```
cache hit  → return cached response, no HTTP call, no quota consumed
cache miss → quota check → request → track → store in cache → return
```

- **TTL:** 6 hours (configurable via `RUMBO_CACHE_TTL_HOURS`, default 6)
- **Key:** `sha256(f"{endpoint}:{json.dumps(params, sort_keys=True)}")[:32]`
- **Storage:** `response_cache` SQLite table, shared across platforms

Never cache calls where the response is expected to change within the TTL window
(e.g. calls that include a timestamp or run-id in params). Document exceptions
per-endpoint in the platform's `DESIGN.md`.

---

## Typed Endpoint Function Pattern

Every endpoint function in `api.py` follows this exact structure:

```python
async def <function_name>(
    <required_param>: <type>,     # positional for required params
    *,                             # keyword-only after this
    <optional_param>: <type> | None = None,
    get_sentiment: bool = False,  # only on platforms/endpoints that support it
) -> <ResultModel>:
    """
    One-line: what this returns.
    Endpoint: GET /path/to/endpoint
    Cost: $X.XXX per request
    Docs: https://platform-docs-url
    """
    # 1. Validate "exactly one of" if the endpoint requires it
    # 2. Build params, omitting None values
    params = _build_params(param=param, optional=optional, ...)
    # 3. Calculate cost
    cost = BASE_COST + (SENTIMENT_EXTRA if get_sentiment else 0.0)
    # 4. Fetch — quota, semaphore, cache, retry all inside _http.get()
    raw = await _http.get("/path/to/endpoint", params, cost_usd=cost)
    # 5. Parse leniently
    return ResultModel.model_validate(raw)
```

**`_build_params()` strips `None` values** so they are never sent as query params:
```python
def _build_params(**kwargs: Any) -> dict[str, Any]:
    return {k: v for k, v in kwargs.items() if v is not None}
```

---

## Pydantic Conventions

All response models inherit from `_Base`. Never change these defaults.

```python
class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    # extra="ignore" — new API fields never break existing code
```

- **IDs are always `str`** — even if the API sometimes returns a numeric value
- **Nullable fields:** use `X | None = None` syntax, never `Optional[X]`
- **Verify field names against the live docs** before writing a model —
  do not guess from the summary spec

---

## Testing Standard

**Tests never make live API calls.** Record fixtures once, commit them, use them forever.

```
tests/<platform>/
  fixtures/
    <ep_id>_<endpoint_slug>_200.json          ← happy path
    <ep_id>_<endpoint_slug>_429_quota.json    ← quota error
    <ep_id>_<endpoint_slug>_401.json          ← auth error
  test_api.py    ← one test per endpoint + error paths
  test_http.py   ← retry, quota, semaphore, cache behaviour
```

Use `respx` to mock `httpx`. Never mock at a higher level.

**Minimum test coverage per endpoint:**
- Happy path → correct typed result, expected fields present
- `QuotaExceededError` → pipeline does not continue
- `AuthError` → raised immediately
- "Exactly one of" violations → `InvalidRequestError` before HTTP call

**For `_http.py` specifically:**
- Retry: retryable error × 2 then success → function returns
- Retry exhaust: retryable error × 3 → exception propagates
- Non-retryable error → no retry, raised immediately
- Cache hit → no HTTP request, no quota increment
- Semaphore: N concurrent calls succeed, N+1 queues

**Fixture hygiene:** anonymise real IDs before committing.
Replace real usernames, post IDs, publication IDs with `"test-id-001"` etc.

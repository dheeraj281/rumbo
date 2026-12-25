# Spec: API Client (Substack)
Status: approved

## Goal
All 17 API Direct Substack endpoints are callable as typed async Python functions
with quota tracking, caching, retry, and error handling — ready for discovery
and analyzer modules to consume.

## Out of scope
- Writing or posting content to Substack (all endpoints are read-only GET)
- LLM calls of any kind
- Discovery logic, ranking, or analysis — that is feature 02 and 04
- Twitter and Reddit clients — future platforms
- Sentiment is wired but off by default; no caller in this feature uses it

## Data
**Created:**
- `api_usage` row per successful call: endpoint, month, count, cost_usd
- `response_cache` row per successful call: cache_key, response_json, fetched_at

**Read:**
- API Direct responses (JSON)

**Never stored:**
- The API key value
- Raw user post body content beyond what the API returns in the standard response
- Any field not present in the Pydantic response model

**Retained:**
- `api_usage` rows are kept permanently — monthly quota history
- `response_cache` rows expire after 6 hours (RUMBO_CACHE_TTL_HOURS)

## Acceptance criteria

- [ ] Given a valid API key, when `trending_posts()` is called, then it returns a
      typed `TrendingPostsResult` with a non-empty `posts` list of `SubstackPost` objects.

- [ ] Given `username`, `user_id`, and `url` are all passed to `user_profile()`,
      then `InvalidRequestError` is raised before any HTTP call is made.

- [ ] Given `get_sentiment` is not passed, when any endpoint is called,
      then the `get_sentiment` key is absent from the outgoing HTTP request params.

- [ ] Given `get_sentiment=True` is passed to `search_posts()`,
      then `get_sentiment=true` is present in the request and cost is $0.004 not $0.003.

- [ ] Given two calls to `trending_posts()` within 6 hours with no intervening cache bust,
      when the second call is made, then no HTTP request is sent and the api_usage
      count is not incremented.

- [ ] Given a 504 upstream timeout response, when any endpoint is called,
      then the call is retried up to 3 times with exponential backoff (1s, 2s, 4s)
      before raising `UpstreamError`.

- [ ] Given a 429 `monthly_limit_exceeded` response, when any endpoint is called,
      then `QuotaExceededError` is raised immediately with no retry.

- [ ] Given the `api_usage` table shows 50 calls to an endpoint this month,
      when that endpoint is called again, then `QuotaExceededError` is raised
      before any HTTP request is made.

- [ ] Given `pages` is not passed to `search_notes()`,
      then exactly 1 page is fetched and cost is $0.003.

- [ ] Given `bestsellers` is passed as `category` with `tier=all` to
      `category_publications()`, then `InvalidRequestError` is raised before
      any HTTP call.

- [ ] Given any endpoint call, when it succeeds, then a structured log record is
      emitted containing: endpoint, cost_usd, duration_ms, cached=false.

- [ ] Given a cache hit, when any endpoint is called, then the log record
      contains cached=true and no cost_usd increment is recorded in api_usage.

## Must never
- [ ] The APIDIRECT_API_KEY value appears in source code, logs, or test fixtures
- [ ] A live HTTP call to apidirect.io is made during any test run
- [ ] An LLM call is made from api.py, _http.py, or _models.py
- [ ] `pages` parameter defaults to anything other than 1 on any `pages`-style endpoint
- [ ] `QuotaExceededError`, `AuthError`, `InvalidRequestError`, or `BillingError` is retried
- [ ] The same endpoint is called more than 10 times in a single test suite run
      (guards against accidentally burning quota if mocks are bypassed)

## Open questions
- None — design is locked in docs/features/01-api-client/DESIGN.md and docs/guides/api.md

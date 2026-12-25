---
description: >
  Deep reference for Rumbo architecture — module layers, critical patterns,
  HTTP client, API budget, BaseGenerator inheritance, LLM structured outputs,
  voice profile caching, pipeline orchestration, DB schema, and non-obvious decisions.
---

# Architecture Reference

Load this guide when a task touches module boundaries, adds a new API call,
changes data flow between modules, extends the generator, or modifies the pipeline.
Do not load it for isolated changes within a single module.

---

## Module Layers

### `src/core/` — Platform-agnostic foundation
Reused by every platform (Substack, Twitter, Reddit). Contains no platform-specific logic.

| File | Responsibility |
|---|---|
| `voice_profile.py` | Extract writing style from user's posts; cache as artifact in SQLite |
| `generator.py` | `BaseGenerator` abstract class — defines the interface all platform generators implement |
| `schemas.py` | Shared Pydantic models: `VoiceProfile`, `BaseDraft`, `PostAnalysis` |
| `storage.py` | All SQLite operations: drafts, seen_posts, voice cache, api_usage |

**Rule:** `src/core/` must never import from any platform module. The dependency arrow points one way: platform modules import from core, never the reverse.

---

### `src/substack/` — Substack pipeline (reference implementation)
All future platform modules (`twitter/`, `reddit/`) mirror this structure exactly.

| File | Responsibility |
|---|---|
| `api.py` | The only file that calls the API Direct HTTP client. 17 typed functions, one per endpoint. |
| `discovery.py` | Finds trending posts in Tech/AI niche. Algorithmic only — no LLM calls. |
| `analyzer.py` | Fetches a post's existing comments, identifies uncovered angles. First file allowed to call LLM. |
| `generator.py` | `SubstackGenerator(BaseGenerator)` — generates comment and note drafts. Second file allowed to call LLM. |
| `pipeline.py` | Wires discovery → analyze → generate → store. Contains no logic of its own. |

**Rule:** Only `analyzer.py` and `generator.py` may call OpenAI. Any LLM call found elsewhere is an architecture violation.

---

### `delivery/` — Output layer
Reads from `storage.py` only. Contains no business logic.

| File | Responsibility |
|---|---|
| `dashboard.py` | FastAPI + Jinja2: draft review table, copy button, mark-as-posted action |
| `whatsapp.py` | v2 — Twilio WhatsApp Business API delivery |

---

### Root level
| File | Responsibility |
|---|---|
| `pipeline.py` | Master runner — calls each platform's `pipeline.py` in sequence. No logic. |
| `scheduler.py` | APScheduler — triggers `pipeline.py` 1-2x/day. Prevents overlapping runs. |

---

## Critical Patterns

### 1. Shared HTTP Client

All 17 API Direct calls go through a single shared client in `src/substack/api.py`.
Never instantiate `httpx.AsyncClient` outside this file.

```python
# src/substack/api.py

import httpx
import os
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

RETRYABLE_STATUS = {429, 502, 503, 504}
RETRYABLE_CODES  = {"concurrency_limit_exceeded", "upstream_error",
                    "upstream_connection_error", "service_unavailable",
                    "service_error", "upstream_auth_error", "upstream_timeout"}

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=8),
    retry=retry_if_exception_type(RetryableError),
)
async def _get(endpoint: str, params: dict) -> dict:
    async with httpx.AsyncClient(
        base_url="https://apidirect.io",
        headers={"X-API-Key": os.environ["APIDIRECT_API_KEY"]},
        timeout=30.0,
    ) as client:
        response = await client.get(endpoint, params=params)
        _handle_errors(response)
        _track_usage(endpoint)   # increments api_usage table
        return response.json()
```

**Two pagination styles — keep them separate:**
- `page` (which page): endpoints 1, 2, 3, 9, 15 — use `page` param
- `pages` (how many pages, billed per page): endpoints 4, 6, 7, 16 — use `pages` param, default to `1`

```python
# ✅ Correct — paginated with pages param
async def search_notes(query: str, pages: int = 1) -> NotesResult: ...

# ❌ Wrong — pages param used on a page-based endpoint
async def search_posts(query: str, pages: int = 1) -> PostsResult: ...  # should be `page`
```

---

### 2. API Budget Enforcement

Free tier: 50 requests per endpoint per month. Quota does not reset mid-month.

Every `_get()` call must:
1. Check the `api_usage` table: if endpoint count ≥ 50, raise `QuotaExceededError` and halt.
2. On success: increment count, log endpoint + params + estimated cost.
3. On HTTP 402 or `monthly_limit_exceeded`: raise `QuotaExceededError` immediately — do not retry.

```python
# src/core/storage.py

def check_and_increment_usage(endpoint: str, cost_usd: float) -> None:
    """Raise QuotaExceededError if at or above 50 calls this month."""
    month = datetime.utcnow().strftime("%Y-%m")
    count = db.execute(
        "SELECT count FROM api_usage WHERE endpoint=? AND month=?",
        (endpoint, month)
    ).fetchone()
    if count and count[0] >= 50:
        raise QuotaExceededError(endpoint, count[0])
    if count and count[0] >= 40:
        logger.warning("API budget warning: %s at %d/50 calls this month", endpoint, count[0])
    db.execute(
        "INSERT INTO api_usage (endpoint, month, count, cost_usd) VALUES (?,?,1,?) "
        "ON CONFLICT(endpoint, month) DO UPDATE SET count=count+1, cost_usd=cost_usd+?",
        (endpoint, month, cost_usd, cost_usd)
    )
```

**Per-run cap:** A single pipeline run must never exceed 5 calls to the same endpoint.
Enforce this with a run-scoped counter at the top of `src/substack/pipeline.py`.

---

### 3. BaseGenerator Inheritance

All generators extend `BaseGenerator`. Never call OpenAI directly from a platform module.

```python
# src/core/generator.py

from abc import ABC, abstractmethod
from openai import AsyncOpenAI
from src.core.schemas import VoiceProfile, PostAnalysis, BaseDraft

class BaseGenerator(ABC):
    def __init__(self, voice: VoiceProfile, client: AsyncOpenAI):
        self.voice  = voice   # loaded from cache, never rebuilt inline
        self.client = client  # injected — never instantiated inside the generator

    @abstractmethod
    async def generate_comment(self, analysis: PostAnalysis) -> list[CommentDraft]: ...

    @abstractmethod
    async def generate_content(self, trend_summary: str) -> ContentDraft: ...

    async def _call_llm(self, messages: list[dict], response_model: type[BaseModel]) -> BaseModel:
        """Shared LLM call with structured output and token logging."""
        response = await self.client.beta.chat.completions.parse(
            model="gpt-4o",
            messages=messages,
            response_format=response_model,
        )
        logger.info("LLM call: model=%s prompt_tokens=%d completion_tokens=%d",
                    "gpt-4o",
                    response.usage.prompt_tokens,
                    response.usage.completion_tokens)
        return response.choices[0].message.parsed
```

```python
# src/substack/generator.py

from src.core.generator import BaseGenerator

class SubstackGenerator(BaseGenerator):
    async def generate_comment(self, analysis: PostAnalysis) -> list[CommentDraft]:
        # Substack context: 100-300 words, adds to the conversation, not generic
        ...

    async def generate_content(self, trend_summary: str) -> ContentDraft:
        # Substack Note: 150-300 words, one clear idea
        ...
```

---

### 4. Structured LLM Outputs

Every LLM call uses `response_format` with a Pydantic model. Manual JSON parsing is forbidden.

```python
# ✅ Correct
response = await client.beta.chat.completions.parse(
    model="gpt-4o",
    messages=messages,
    response_format=CommentDraft,  # Pydantic model
)
draft = response.choices[0].message.parsed   # already a CommentDraft instance

# ❌ Wrong — manual parsing
response = await client.chat.completions.create(...)
data = json.loads(response.choices[0].message.content)
```

**Model selection:**
- `gpt-4o` — generation: comments, notes, post drafts
- `gpt-4o-mini` — classification: relevance scoring, theme extraction, cliché detection

---

### 5. Voice Profile — Cache First

The voice profile is extracted once and cached in SQLite. It is never rebuilt inline during a pipeline run.

```
First run with --rebuild-voice flag
  → fetch user's last 60 posts from API Direct (user/posts endpoint)
  → call gpt-4o-mini to extract: themes, tone, sentence style, avoid_phrases, sample_quotes
  → store in voice_profiles table with generated_at timestamp
  → all subsequent runs: load from DB

Normal run (no flag)
  → load from voice_profiles table
  → if no record exists: raise VoiceProfileMissingError — do not rebuild silently
```

```python
# ✅ Correct
voice = await storage.load_voice_profile()
if voice is None:
    raise VoiceProfileMissingError("Run with --rebuild-voice to initialise.")

# ❌ Wrong — silent rebuild
voice = await storage.load_voice_profile() or await build_voice_profile()
```

---

### 6. Pipeline — Orchestration Only

`pipeline.py` files at both the platform and root level are pure orchestrators.
They call functions from other modules; they contain no logic.

```python
# src/substack/pipeline.py  ✅ Correct — orchestration only

async def run(config: PipelineConfig) -> PipelineResult:
    _check_per_run_quota(config)                           # guard
    posts     = await discovery.get_trending_posts(config) # step 1
    voice     = await storage.load_voice_profile()         # step 2
    analyses  = await analyzer.analyze_posts(posts, config)# step 3
    drafts    = await generator.generate_all(analyses, voice) # step 4
    await storage.save_drafts(drafts)                      # step 5
    return PipelineResult(drafts=drafts)

# ❌ Wrong — logic in pipeline
async def run(config):
    posts = await discovery.get_trending_posts(config)
    scored = [p for p in posts if p.likes > 100]  # ← this belongs in discovery.py
    ...
```

---

## Data Flow

```
API Direct (read-only)
        │
        ▼
src/substack/api.py          ← 17 typed functions, quota tracked
        │
        ▼
src/substack/discovery.py    ← ranks posts by engagement (algorithmic, no LLM)
        │  ← PostAnalysis[] (post_url, key_argument, uncovered_angles, relevance_score)
        ▼
src/substack/analyzer.py     ← fetches comments, finds gaps (LLM: gpt-4o-mini)
        │  ← list[CommentDraft | NoteDraft]
        ▼
src/substack/generator.py    ← generates drafts in your voice (LLM: gpt-4o)
        │
        ▼
src/core/storage.py          ← saves to SQLite, status=pending
        │
        ▼
delivery/dashboard.py        ← read-only view: copy, mark as posted
```

---

## Database Schema

```sql
-- API quota tracking
CREATE TABLE api_usage (
    endpoint   TEXT    NOT NULL,
    month      TEXT    NOT NULL,   -- YYYY-MM
    count      INTEGER NOT NULL DEFAULT 0,
    cost_usd   REAL    NOT NULL DEFAULT 0.0,
    PRIMARY KEY (endpoint, month)
);

-- Seen posts (deduplication across runs)
CREATE TABLE seen_posts (
    post_id    TEXT    PRIMARY KEY,
    platform   TEXT    NOT NULL,   -- substack | twitter | reddit
    seen_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Generated drafts (pending review)
CREATE TABLE drafts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    platform        TEXT    NOT NULL,
    type            TEXT    NOT NULL,   -- comment | note | post
    content         TEXT    NOT NULL,
    angle_used      TEXT,
    source_post_url TEXT,
    relevance_score REAL,
    status          TEXT    NOT NULL DEFAULT 'pending',  -- pending | approved | posted
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    posted_at       TIMESTAMP
);

-- Voice profile cache
CREATE TABLE voice_profiles (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT    NOT NULL,
    platform        TEXT    NOT NULL,
    profile_json    TEXT    NOT NULL,   -- serialised VoiceProfile
    generated_at    TIMESTAMP NOT NULL,
    source_post_count INTEGER NOT NULL
);

-- LLM token usage (cost tracking)
CREATE TABLE llm_usage (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    model            TEXT    NOT NULL,
    module           TEXT    NOT NULL,   -- analyzer | generator
    prompt_tokens    INTEGER NOT NULL,
    completion_tokens INTEGER NOT NULL,
    called_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

---

## Quick Reference Paths

| Area | Path |
|---|---|
| Shared HTTP client + all 17 API functions | `src/substack/api.py` |
| BaseGenerator interface | `src/core/generator.py` |
| All Pydantic schemas | `src/core/schemas.py` |
| All SQLite operations | `src/core/storage.py` |
| Voice profile extraction + cache | `src/core/voice_profile.py` |
| Substack pipeline runner | `src/substack/pipeline.py` |
| Master pipeline runner | `pipeline.py` |
| Dashboard FastAPI app | `delivery/dashboard.py` |
| Scheduler config | `scheduler.py` |
| Lint + type + test gate | `scripts/check.sh` |
| Session state | `docs/PROGRESS.md` |
| Feature build order | `docs/ROADMAP.md` |

---

## Non-Obvious Decisions

These decisions are not obvious from reading the code. Know them before making changes.

1. **No LangGraph, no agent framework** — The pipeline is fully deterministic (same steps, same order, every run). An agent is for dynamic decision-making. Using one here would add graph checkpoint boilerplate for zero benefit.

2. **Two pagination styles, never mixed** — API Direct has `page` (which page) and `pages` (how many pages, each billed). Mixing them causes wrong results and unexpected quota spend. The distinction is in `api_direct_main_task.md` and must be preserved exactly.

3. **`pages=1` default everywhere** — Free tier is 50 requests per endpoint per month. `pages=5` on a single call burns 10% of the monthly quota in one run. The default must stay at 1; overrides require explicit justification.

4. **Voice profile is a cached artifact, not a live computation** — Re-analysing 60 posts on every run costs ~$0.05 per run × 60 runs/month = $3/month just for voice. More importantly, it makes results non-deterministic across runs. The voice profile is a stable artifact rebuilt only on demand.

5. **`core/` has no platform imports** — This enables adding Twitter and Reddit later without touching the core. If `core/` imported from `substack/`, adding Twitter would require touching core. The one-way dependency rule makes the system horizontally scalable by design.

6. **LLM calls only in `analyzer.py` and `generator.py`** — Discovery is algorithmic by design. Scoring posts with an LLM would cost ~$0.01/post × 50 posts = $0.50/run. At 2 runs/day that is $30/month. The algorithmic ranker (likes + restacks + comments weighted) is free and accurate enough.

7. **`delivery/` has no business logic** — The dashboard is a read view. Putting logic there would make it impossible to add WhatsApp or email delivery later without duplicating it. All decisions happen in the pipeline; delivery just renders the result.

8. **Structured outputs for every LLM call** — Free-text parsing breaks silently when the model reformats its output. Pydantic `response_format` raises a validation error immediately. It also documents the expected shape of LLM responses explicitly in the codebase.

9. **`pipeline.py` is an orchestrator, not a module** — Logic in `pipeline.py` is impossible to test in isolation. Each module (`discovery`, `analyzer`, `generator`) is independently testable. The pipeline only wires them together.

10. **Fixtures, never live calls in tests** — The free tier is 50 calls per endpoint per month. A test suite that hits the live API would consume the entire monthly quota in a single CI run.

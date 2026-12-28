# Graph Report - rumbo  (2026-12-27)

## Corpus Check
- 75 files · ~32,648 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 754 nodes · 1562 edges · 64 communities (44 shown, 20 thin omitted)
- Extraction: 72% EXTRACTED · 28% INFERRED · 0% AMBIGUOUS · INFERRED: 444 edges (avg confidence: 0.5)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `37499381`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- [[_COMMUNITY_HTTP Client Core|HTTP Client Core]]
- [[_COMMUNITY_Substack API Tests|Substack API Tests]]
- [[_COMMUNITY_Base Generator  LLM Abstraction|Base Generator / LLM Abstraction]]
- [[_COMMUNITY_Substack Result Types|Substack Result Types]]
- [[_COMMUNITY_Storage and Quota|Storage and Quota]]
- [[_COMMUNITY_API Public Interface|API Public Interface]]
- [[_COMMUNITY_Substack Data Models|Substack Data Models]]
- [[_COMMUNITY_Test Fixtures and Config|Test Fixtures and Config]]
- [[_COMMUNITY_Voice Profile|Voice Profile]]
- [[_COMMUNITY_Delivery Dashboard|Delivery Dashboard]]
- [[_COMMUNITY_Delivery WhatsApp|Delivery WhatsApp]]
- [[_COMMUNITY_Pipeline Orchestrator|Pipeline Orchestrator]]
- [[_COMMUNITY_Scheduler|Scheduler]]
- [[_COMMUNITY_Substack Analyzer|Substack Analyzer]]
- [[_COMMUNITY_Substack Discovery|Substack Discovery]]
- [[_COMMUNITY_Substack Pipeline|Substack Pipeline]]
- [[_COMMUNITY_Community 26|Community 26]]
- [[_COMMUNITY_Community 27|Community 27]]
- [[_COMMUNITY_Community 28|Community 28]]
- [[_COMMUNITY_Community 29|Community 29]]
- [[_COMMUNITY_Community 30|Community 30]]
- [[_COMMUNITY_Community 31|Community 31]]
- [[_COMMUNITY_Community 32|Community 32]]
- [[_COMMUNITY_Community 33|Community 33]]
- [[_COMMUNITY_Community 34|Community 34]]
- [[_COMMUNITY_Community 35|Community 35]]
- [[_COMMUNITY_Community 36|Community 36]]
- [[_COMMUNITY_Community 37|Community 37]]
- [[_COMMUNITY_Community 38|Community 38]]
- [[_COMMUNITY_Community 39|Community 39]]
- [[_COMMUNITY_Community 40|Community 40]]
- [[_COMMUNITY_Community 41|Community 41]]
- [[_COMMUNITY_Community 42|Community 42]]
- [[_COMMUNITY_Community 43|Community 43]]
- [[_COMMUNITY_Community 44|Community 44]]
- [[_COMMUNITY_Community 45|Community 45]]
- [[_COMMUNITY_Community 46|Community 46]]
- [[_COMMUNITY_Community 47|Community 47]]
- [[_COMMUNITY_Community 48|Community 48]]
- [[_COMMUNITY_Community 49|Community 49]]
- [[_COMMUNITY_Community 50|Community 50]]
- [[_COMMUNITY_Community 51|Community 51]]
- [[_COMMUNITY_Community 52|Community 52]]
- [[_COMMUNITY_Community 53|Community 53]]
- [[_COMMUNITY_Community 54|Community 54]]
- [[_COMMUNITY_Community 55|Community 55]]
- [[_COMMUNITY_Community 56|Community 56]]
- [[_COMMUNITY_Community 57|Community 57]]
- [[_COMMUNITY_Community 58|Community 58]]
- [[_COMMUNITY_Community 59|Community 59]]
- [[_COMMUNITY_Community 60|Community 60]]
- [[_COMMUNITY_Community 61|Community 61]]
- [[_COMMUNITY_Community 62|Community 62]]

## God Nodes (most connected - your core abstractions)
1. `_Base` - 35 edges
2. `MonkeyPatch` - 34 edges
3. `CategoryFeedResult` - 27 edges
4. `SearchPostsResult` - 26 edges
5. `UserPostsResult` - 26 edges
6. `UserActivityResult` - 26 edges
7. `SearchNotesResult` - 26 edges
8. `PublicationPostsResult` - 26 edges
9. `_build_params()` - 23 edges
10. `TrendingPostsResult` - 23 edges

## Surprising Connections (you probably didn't know these)
- `Any` --uses--> `VoiceProfileBuildError`  [INFERRED]
  tests/core/test_voice_profile.py → src/core/voice_profile.py
- `MonkeyPatch` --uses--> `SearchPostsResult`  [INFERRED]
  tests/substack/test_discovery.py → src/substack/_models.py
- `Path` --uses--> `SearchPostsResult`  [INFERRED]
  tests/substack/test_discovery.py → src/substack/_models.py
- `MonkeyPatch` --uses--> `UserPostsResult`  [INFERRED]
  tests/substack/test_discovery.py → src/substack/_models.py
- `Path` --uses--> `UserPostsResult`  [INFERRED]
  tests/substack/test_discovery.py → src/substack/_models.py

## Import Cycles
- None detected.

## Communities (64 total, 20 thin omitted)

### Community 0 - "HTTP Client Core"
Cohesion: 0.14
Nodes (33): AuthError, BaseHTTPClient, BillingError, _cache_key(), ConcurrencyError, HTTPConfig, InvalidRequestError, QuotaExceededError (+25 more)

### Community 2 - "Base Generator / LLM Abstraction"
Cohesion: 0.10
Nodes (31): ABC, BaseModel, BaseGenerator, BaseGenerator — abstract base class for all platform content generators.  Every, Abstract generator. Subclass once per platform.      Constructor args are inject, Generate 2-3 comment draft options for a single post.         Each draft must ha, Generate one platform-native content draft (note, thread, post, etc.)         ba, LLMClient (+23 more)

### Community 3 - "Substack Result Types"
Cohesion: 0.14
Nodes (81): CategoryFeedResult, CategoryPublicationsResult, _build_params(), Raise InvalidRequestError unless exactly one kwarg is not None., Return a dict of kwargs, omitting None values., require_one_of(), test_build_params_omits_none(), test_require_one_of_accepts_single_value() (+73 more)

### Community 4 - "Storage and Quota"
Cohesion: 0.06
Nodes (69): Connection, cache_response(), check_quota(), _db_path(), get_active_keywords(), get_active_watchlist_entries(), get_cached_response(), _get_conn() (+61 more)

### Community 5 - "API Public Interface"
Cohesion: 0.10
Nodes (20): Acceptance criteria, Config: config/categories.yaml, Data, Goal, Inputs (read), Must never, Open questions, Out of scope (+12 more)

### Community 6 - "Substack Data Models"
Cohesion: 0.06
Nodes (87): ActivityItem, CategoryFeedItem, Any, Path, dedup_notes(), dedup_posts(), DiscoveryResult, _feed_note_dict() (+79 more)

### Community 7 - "Test Fixtures and Config"
Cohesion: 0.50
Nodes (3): anyio_backend(), Shared pytest fixtures and configuration., Run all async tests with asyncio (not trio).

### Community 8 - "Voice Profile"
Cohesion: 0.11
Nodes (33): AsyncOpenAI, ToneAxes, isolated_profile(), _make_mock_openai_client(), _make_mock_posts(), Tests for src/core/voice_profile.py — file-based voice profile., test_build_voice_profile_caps_posts_at_sample_size(), test_build_voice_profile_happy_path() (+25 more)

### Community 14 - "Substack Discovery"
Cohesion: 0.11
Nodes (17): 1. Shared HTTP Client, 2. API Budget Enforcement, 3. BaseGenerator Inheritance, 4. Structured LLM Outputs, 5. Voice Profile — Cache First, 6. Pipeline — Orchestration Only, Architecture Reference, Critical Patterns (+9 more)

### Community 26 - "Community 26"
Cohesion: 0.12
Nodes (15): Components, Custom exceptions (in voice_profile.py), Data flow, Data model, DB table: voice_profiles (add to storage.py), Decisions, Design: Voice Profile, External services and cost limits (+7 more)

### Community 27 - "Community 27"
Cohesion: 0.13
Nodes (14): `api_usage` table, `BaseHTTPClient` and `HTTPConfig`, Components, Data Model, Decisions, Design: API Client (Substack), Edge Cases, Endpoints and Costs (+6 more)

### Community 28 - "Community 28"
Cohesion: 0.13
Nodes (14): 10. SSRF (OWASP A10), 1. Secrets and credentials, 2. API Direct quota and cost, 3. LLM calls, 4. Architecture boundaries, 5. Input handling, 6. Test coverage of "must never" items, 7. Dependencies (+6 more)

### Community 29 - "Community 29"
Cohesion: 0.15
Nodes (12): Agent Identity, Always, Architecture, Automatic Workflow Selection, Development Commands, Documentation, Five Rules, Git Operations (+4 more)

### Community 30 - "Community 30"
Cohesion: 0.17
Nodes (11): Acceptance criteria, Data, Goal, Inputs (read), Must never, Open questions, Out of scope, Outputs (created / upserted) (+3 more)

### Community 31 - "Community 31"
Cohesion: 0.18
Nodes (10): Components, Config File, Data Flow, Data Model, Decisions, Design: Discovery, Existing tables (no changes), External Services and Cost (+2 more)

### Community 32 - "Community 32"
Cohesion: 0.18
Nodes (10): API Client Standard, Concurrency Limiting, Exception Hierarchy, File Layout, Pydantic Conventions, Quota Management, Response Caching, Retry Policy (+2 more)

### Community 33 - "Community 33"
Cohesion: 0.18
Nodes (10): 1. Identify the feature slot, 2. Ask clarifying questions — maximum 5, 3. Write SPEC.md, 4. Stop and wait for approval, 5. After approval — write DESIGN.md, 6. After approval — write TASKS.md, 7. Update ROADMAP.md, /plan-feature (+2 more)

### Community 35 - "Community 35"
Cohesion: 0.20
Nodes (9): Acceptance criteria, AI_SLOP list (maintain and expand in DESIGN.md), Data, Goal, Must never, Open questions (answer before approval), Out of scope, Spec: Generator (+1 more)

### Community 37 - "Community 37"
Cohesion: 0.20
Nodes (9): 1. Git state, 2. Security scan — flag every file that matches any of these, 3. Build verification, 4. API budget check, 5. Update session documents — in this order, 6. Suggest commit message, Output format, Steps (+1 more)

### Community 38 - "Community 38"
Cohesion: 0.22
Nodes (8): Acceptance criteria, Data, Goal, Must never, Open questions (answer before approval), Out of scope, Spec: Analyzer, Strategy notes (carry into DESIGN.md when planning)

### Community 39 - "Community 39"
Cohesion: 0.22
Nodes (8): 1. Read session state, 2. Git state check, 3. Load active feature context, 4. Drift check, 5. Output context summary, Output format, /resume, Steps

### Community 40 - "Community 40"
Cohesion: 0.25
Nodes (7): Acceptance criteria, Data, Goal, Must never, Open questions, Out of scope, Spec: API Client (Substack)

### Community 41 - "Community 41"
Cohesion: 0.25
Nodes (7): Acceptance criteria, Data, Goal, Must never, Open questions (answer before approval), Out of scope, Spec: Pipeline

### Community 42 - "Community 42"
Cohesion: 0.25
Nodes (7): Acceptance criteria, Data, Goal, Must never, Open questions (answer before approval), Out of scope, Spec: Dashboard

### Community 43 - "Community 43"
Cohesion: 0.25
Nodes (7): Acceptance criteria, Data, Goal, Must never, Open questions (answer before approval), Out of scope, Spec: Scheduler

### Community 44 - "Community 44"
Cohesion: 0.25
Nodes (7): 1. Git state, 2. Quick security scan, 3. Update active feature TASKS.md, 4. Rewrite PROGRESS.md, /checkpoint, Output format, Steps

### Community 45 - "Community 45"
Cohesion: 0.29
Nodes (6): BaseGenerator interface, Components, Data model, Decisions, Design: Generator, SubstackGenerator specifics

### Community 46 - "Community 46"
Cohesion: 0.29
Nodes (6): Adding a New Platform, Error Handling, Per-Run Quota Cap, Pipeline Standard, Running the Pipeline, Stage Contracts

### Community 47 - "Community 47"
Cohesion: 0.29
Nodes (6): Cache Strategy, Extraction Approach, Guide: Voice Profile, Purpose, Schema Reference, What Gets Extracted

### Community 48 - "Community 48"
Cohesion: 0.33
Nodes (5): Components, Data model, Decisions, Design: Analyzer, Gap detection approach

### Community 49 - "Community 49"
Cohesion: 0.33
Nodes (5): Components, Data flow, Decisions, Design: Pipeline, Error handling strategy

### Community 50 - "Community 50"
Cohesion: 0.33
Nodes (5): Components, Decisions, Design: Dashboard, Routes, UI layout

### Community 51 - "Community 51"
Cohesion: 0.33
Nodes (5): Components, Concurrency guard, Decisions, Design: Scheduler, Schedule configuration

## Knowledge Gaps
- **214 isolated node(s):** `check.sh script`, `Semaphore`, `Response`, `Connection`, `Agent Identity` (+209 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `VoiceProfile` connect `Base Generator / LLM Abstraction` to `Voice Profile`, `Community 36`?**
  _High betweenness centrality (0.050) - this node is a cross-community bridge._
- **Why does `_Base` connect `Substack Result Types` to `Base Generator / LLM Abstraction`, `Substack Data Models`?**
  _High betweenness centrality (0.020) - this node is a cross-community bridge._
- **Why does `CategoryFeedResult` connect `Substack Result Types` to `Substack API Tests`, `Community 34`, `Substack Data Models`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **Are the 11 inferred relationships involving `MonkeyPatch` (e.g. with `DiscoveryResult` and `ActivityItem`) actually correct?**
  _`MonkeyPatch` has 11 INFERRED edges - model-reasoned connections that need verification._
- **Are the 21 inferred relationships involving `CategoryFeedResult` (e.g. with `CategoryFeedResult` and `CategoryPublicationsResult`) actually correct?**
  _`CategoryFeedResult` has 21 INFERRED edges - model-reasoned connections that need verification._
- **Are the 21 inferred relationships involving `SearchPostsResult` (e.g. with `CategoryFeedResult` and `CategoryPublicationsResult`) actually correct?**
  _`SearchPostsResult` has 21 INFERRED edges - model-reasoned connections that need verification._
- **Are the 21 inferred relationships involving `UserPostsResult` (e.g. with `CategoryFeedResult` and `CategoryPublicationsResult`) actually correct?**
  _`UserPostsResult` has 21 INFERRED edges - model-reasoned connections that need verification._
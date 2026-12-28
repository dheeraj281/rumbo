# Graph Report - .  (2026-12-25)

## Corpus Check
- Corpus is ~20,198 words - fits in a single context window. You may not need a graph.

## Summary
- 282 nodes · 846 edges · 26 communities (17 shown, 9 thin omitted)
- Extraction: 55% EXTRACTED · 45% INFERRED · 0% AMBIGUOUS · INFERRED: 381 edges (avg confidence: 0.5)
- Token cost: 0 input · 0 output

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

## God Nodes (most connected - your core abstractions)
1. `_Base` - 34 edges
2. `_build_params()` - 23 edges
3. `TrendingPostsResult` - 23 edges
4. `SearchPostsResult` - 23 edges
5. `UserProfileResult` - 23 edges
6. `UserPostsResult` - 23 edges
7. `UserActivityResult` - 23 edges
8. `PostDetailsResult` - 23 edges
9. `PostCommentsResult` - 23 edges
10. `SearchUsersResult` - 23 edges

## Surprising Connections (you probably didn't know these)
- `test_require_one_of_accepts_single_value()` --calls--> `require_one_of()`  [EXTRACTED]
  tests/core/test_http_client.py → src/core/http_client.py
- `test_require_one_of_raises_when_none_provided()` --calls--> `require_one_of()`  [EXTRACTED]
  tests/core/test_http_client.py → src/core/http_client.py
- `test_require_one_of_raises_when_two_provided()` --calls--> `require_one_of()`  [EXTRACTED]
  tests/core/test_http_client.py → src/core/http_client.py
- `test_build_params_omits_none()` --calls--> `_build_params()`  [EXTRACTED]
  tests/core/test_http_client.py → src/core/http_client.py
- `HTTPConfig` --uses--> `QuotaExceededError`  [INFERRED]
  tests/core/test_http_client.py → src/core/http_client.py

## Import Cycles
- None detected.

## Communities (26 total, 9 thin omitted)

### Community 0 - "HTTP Client Core"
Cohesion: 0.12
Nodes (38): AuthError, BaseHTTPClient, BillingError, _cache_key(), ConcurrencyError, HTTPConfig, InvalidRequestError, QuotaExceededError (+30 more)

### Community 2 - "Base Generator / LLM Abstraction"
Cohesion: 0.10
Nodes (31): ABC, BaseModel, BaseGenerator, BaseGenerator — abstract base class for all platform content generators.  Every, Abstract generator. Subclass once per platform.      Constructor args are inject, Generate 2-3 comment draft options for a single post.         Each draft must ha, Generate one platform-native content draft (note, thread, post, etc.)         ba, LLMClient (+23 more)

### Community 3 - "Substack Result Types"
Cohesion: 0.49
Nodes (37): CategoryFeedResult, CategoryPublicationsResult, NoteDetailsResult, PostCommentsResult, PostDetailsResult, PostLikesResult, PublicationDetailsResult, PublicationPostsResult (+29 more)

### Community 4 - "Storage and Quota"
Cohesion: 0.15
Nodes (25): cache_response(), check_quota(), _db_path(), get_cached_response(), init_db(), All SQLite operations for Rumbo.  Single module for every DB read/write. No othe, Create all tables if they don't exist. Call once at startup., Return the current month's call count for this endpoint. (+17 more)

### Community 5 - "API Public Interface"
Cohesion: 0.18
Nodes (23): _build_params(), Raise InvalidRequestError unless exactly one kwarg is not None., Return a dict of kwargs, omitting None values., require_one_of(), category_feed(), category_publications(), note_details(), post_comments() (+15 more)

### Community 6 - "Substack Data Models"
Cohesion: 0.17
Nodes (22): ActivityItem, _Base, CategoryFeedCategory, CategoryFeedItem, CategoryPublication, NoteReply, PostComment, PostLiker (+14 more)

### Community 7 - "Test Fixtures and Config"
Cohesion: 0.50
Nodes (3): anyio_backend(), Shared pytest fixtures and configuration., Run all async tests with asyncio (not trio).

## Knowledge Gaps
- **2 isolated node(s):** `Semaphore`, `Response`
  These have ≤1 connection - possible missing edges or undocumented components.
- **9 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `_Base` connect `Substack Data Models` to `Base Generator / LLM Abstraction`, `Substack Result Types`?**
  _High betweenness centrality (0.241) - this node is a cross-community bridge._
- **Are the 19 inferred relationships involving `TrendingPostsResult` (e.g. with `CategoryFeedResult` and `CategoryPublicationsResult`) actually correct?**
  _`TrendingPostsResult` has 19 INFERRED edges - model-reasoned connections that need verification._
- **Are the 19 inferred relationships involving `SearchPostsResult` (e.g. with `CategoryFeedResult` and `CategoryPublicationsResult`) actually correct?**
  _`SearchPostsResult` has 19 INFERRED edges - model-reasoned connections that need verification._
- **Are the 19 inferred relationships involving `UserProfileResult` (e.g. with `CategoryFeedResult` and `CategoryPublicationsResult`) actually correct?**
  _`UserProfileResult` has 19 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Draft review dashboard — FastAPI + Jinja2.  Read-only view of pending drafts fro`, `# TODO: implement in feature 07-dashboard`, `WhatsApp delivery — v2.  Sends daily draft digest via Twilio WhatsApp Business A` to the rest of the system?**
  _49 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `HTTP Client Core` be split into smaller, more focused modules?**
  _Cohesion score 0.11613475177304965 - nodes in this community are weakly interconnected._
- **Should `Substack API Tests` be split into smaller, more focused modules?**
  _Cohesion score 0.045454545454545456 - nodes in this community are weakly interconnected._
# Spec: Dashboard
Status: approved ✅

## Goal

A localhost FastAPI + Jinja2 dashboard with three pages — Review queue, Polish a draft,
Run history — that lets the developer review/approve/reject generated drafts, manually
polish rough drafts into notes or posts, and inspect pipeline run history.

---

## Out of scope

- Posting to Substack (dashboard only sets status = "approved"; posting is feature 08/09)
- Authentication (localhost only — no login required)
- Creating or editing watchlists / keyword lists
- Re-running the full pipeline from the UI (use `python pipeline.py` from CLI)
- Multi-user support
- "Edited" badge or tracking whether a draft was modified after approval
- "Comment" and "Post" generation in Polish a draft (Note only in backend; Post tab is UI-only placeholder for v2)
- Any schema changes for post type (title field, _PostOutput, etc.) — deferred to v2

---

## Pages and routes

| Route | Page |
|---|---|
| `GET /` | Review queue |
| `GET /polish` | Polish a draft form |
| `POST /polish` | Submit rough draft → call generator → render result |
| `POST /polish/save` | Save polished result to drafts table, redirect to `/` |
| `POST /drafts/{id}/approve` | Set status = "approved" |
| `POST /drafts/{id}/reject` | Set status = "rejected" |
| `POST /drafts/{id}/edit` | Update draft content |
| `GET /runs` | Run history |

---

## Draft creation paths

### Path 1 — Pipeline (automated)
Drafts arrive in the review queue automatically after `python pipeline.py` runs.
`source = "pipeline"`. Dashboard displays and actions them; never creates them.

### Path 2 — Manual polish (user-triggered, `/polish` page)
User provides:
- Draft type toggle: **Note** (default) or **Post** — UI only. Both call the same
  `generate_from_draft(rough_draft, keywords)`. The Post option is a placeholder;
  no backend change. Generated draft is always `type="note"`.
- Topic or keyword (single text input)
- Rough draft (textarea)

Dashboard calls `SubstackGenerator.generate_from_draft(rough_draft, [keyword])`.
Result shown immediately on the right panel. User clicks "Add to queue" to save.
Saved with `source = "user_draft"` and `status = "needs_review"`.

No generator changes required for this feature.

---

## Review queue layout

### Stat bar (top)
- "Waiting for you: N drafts" — count of `status = "needs_review"`
- "Approved, ready to copy: N drafts" — count of `status = "approved"`
- "Last pipeline run: Finished [date]" — most recent `pipeline_runs.run_at` + status

### Tab bar
Tabs: **Notes** | **Posts** | **Comments** — filtered by `drafts.type`.
Each tab shows count badge. All tabs show both pipeline and user_draft sources.

### Filter bar (per tab)
- Search box (filters `content` client-side or via query param)
- Status dropdown: Any status | Needs review | Approved | Rejected
- Sort dropdown: Newest first | Oldest first | Highest relevance

### Draft card layout
Two-column: main content left (~70%), metadata right (~30%).

**Left column:**
- Status badge: `needs_review` → orange "Needs review"; `approved` → green "Approved"
- Source badge: `user_draft` → orange "Your draft" (shown alongside status badge)
- For **comments only**: quoted block showing "Replying to [title] by [author]" where
  title is a clickable link to `source_post_url`. Title and author looked up by joining
  `discovered_posts` on `discovered_posts.url = drafts.source_post_url`. Fall back to
  raw URL if no match.
- For **posts (user_draft) only**: title shown as `<h3>` (first sentence of content, or
  a separate title field — see open questions)
- Draft content text
- For long drafts (> 200 words): "Read full post" link expands full content
- Action buttons:
  - `needs_review`: **Approve** (primary, orange), Edit, Reject
  - `approved`: **Copy text**, Edit

**Right column (pipeline drafts):**
- Relevance: score + progress bar
- Angle used: text
- Inspired by: "Title by Author" as link (same join as above)
- Created: relative date

**Right column (user_draft):**
- Topic: keyword the user entered (stored in `angle_used` field)
- Length: word count of content
- Created: relative date

---

## Polish a draft page layout

Left panel (input):
- Type selector toggle: **Note** | **Post**
- Topic or keyword: single-line text input
- Rough draft: textarea
- "Polish draft" button (POST /polish)

Right panel (output — only shown after generation):
- Label: "Polished in your voice"
- Editable textarea with generated content
- "Add to queue" button (POST /polish/save → redirect to /)

---

## Run history page layout

Table: Started | Drafts | Result | Details

- **Result** column uses colored badges: green "Finished", yellow "Quota exceeded",
  red "Discovery failed"
- **Details**: plain-text explanation derived from `errors` JSON field:
  - `ok` → "No errors"
  - `quota_exceeded` → "OpenAI stopped accepting requests after N drafts. Check your
    billing limit, then run again."
  - `discovery_failed` → error string from `errors[0]`, plus "Nothing was saved,
    so it is safe to run again."
- Show last 20 runs, labeled "Last N runs" in top right

---

## Data

### Read
- `drafts` — review queue and history
- `pipeline_runs` — run history + stat bar
- `discovered_posts` — join on `url` to resolve `source_post_url` → title + author_name
- `voice_profiles` — load active voice profile before calling `generate_from_draft()`

### Written / changed
- `drafts.status` — set to "approved" or "rejected" via POST routes
- `drafts.content` — overwritten when user edits inline
- New `drafts` row — inserted when user saves a polished draft from `/polish`

### Retained
- All drafts retained permanently; rejected drafts hidden from default queue view but
  accessible via status filter

---

## Acceptance criteria

- [ ] Given `needs_review` drafts exist, when user opens `/`, then all are listed
      under their type tab with content, badges, metadata, and action buttons.

- [ ] Given a draft in the queue, when user edits text and clicks Approve, then
      `update_draft_content()` is called first, `update_draft_status("approved")`
      second, and the draft moves to the Approved section.

- [ ] Given a draft in the queue, when user clicks Reject, then
      `update_draft_status("rejected")` is called and the draft is removed from
      the default queue view.

- [ ] Given a comment draft with `source_post_url` matching a `discovered_posts.url`,
      when the card renders, then "Replying to [title] by [author]" appears as a
      clickable link to `source_post_url`.

- [ ] Given user submits a rough draft + keyword + type on `/polish`, then the
      polished result appears on the right panel in the same page load.

- [ ] Given user clicks "Add to queue" on `/polish`, then the draft is saved with
      `source = "user_draft"`, `status = "needs_review"`, and user is redirected to `/`.

- [ ] Given no voice profile is cached, when user submits on `/polish`, then the page
      returns a clear error message (no LLM call, no silent failure).

- [ ] Given pipeline runs exist, when user opens `/runs`, then the last 20 runs are
      shown with correct Result badge colors and human-readable Details text.

---

## Must never

- [ ] A secret or API key appears in code, logs, or test fixtures
- [ ] A live API or LLM call is made during test runs
- [ ] Business logic lives in `delivery/dashboard.py` — route handlers call storage
      functions and the generator only; no SQL in route handlers
- [ ] The dashboard writes directly to SQLite — all DB access via `src/core/storage.py`
- [ ] A draft's `posted_at` is set by the dashboard — only the scheduler (feature 08/09)
      sets that field
- [ ] Manual draft generation bypasses the voice profile — it must load from storage
      before calling the generator

---

## New storage functions required (src/core/storage.py)

```python
def update_draft_status(draft_id: int, status: str) -> None:
    """Set drafts.status. Valid: "approved" | "rejected" | "posted" | "needs_review"."""

def update_draft_content(draft_id: int, content: str) -> None:
    """Overwrite drafts.content for the given id."""

def get_pending_drafts() -> list[dict[str, Any]]:
    """Return all drafts with status = 'needs_review', ordered by created_at DESC."""

def get_draft_history(limit: int = 50) -> list[dict[str, Any]]:
    """Return approved/rejected drafts, most recent first."""

def get_recent_pipeline_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Return the most recent pipeline_runs rows, ordered by run_at DESC."""

def get_post_by_url(url: str) -> dict[str, Any] | None:
    """Return discovered_posts row matching url, or None."""
```

## Open questions

- [x] Edited badge: not needed, dropped.
- [x] Polish a draft types: Note/Post toggle shown; both call note generator. Post is
      UI-only placeholder for v2. No backend change.
- [x] Comment source display: join `discovered_posts` on url → title + author_name,
      render as clickable link.
- [x] Posts tab (user_draft) title: no title field added. Posts tab shows nothing in
      v1 (no post-type drafts generated yet). Deferred to v2.

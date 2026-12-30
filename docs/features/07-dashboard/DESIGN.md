# Design: Dashboard

## Components

| File | Responsibility |
|---|---|
| `delivery/dashboard.py` | FastAPI app, all route handlers — no SQL, no business logic |
| `delivery/templates/base.html` | Base layout: sidebar nav, page wrapper |
| `delivery/templates/queue.html` | Review queue page (extends base) |
| `delivery/templates/polish.html` | Polish a draft page (extends base) |
| `delivery/templates/runs.html` | Run history page (extends base) |
| `delivery/static/style.css` | Single CSS file — all visual style |
| `delivery/static/app.js` | Minimal JS: copy-to-clipboard, inline edit toggle |
| `src/core/storage.py` | 5 new read functions + 2 new write functions |

---

## Routes

| Method | Path | Handler |
|---|---|---|
| GET | `/` | Render review queue with pending + approved drafts, stat bar |
| GET | `/` + `?tab=` `&status=` `&sort=` `&q=` | Same, with server-side filter/sort |
| POST | `/drafts/{id}/approve` | `update_draft_content()` → `update_draft_status("approved")` → redirect `/` |
| POST | `/drafts/{id}/reject` | `update_draft_status("rejected")` → redirect `/` |
| POST | `/drafts/{id}/edit` | `update_draft_content()` → redirect `/` |
| GET | `/polish` | Render empty polish form |
| POST | `/polish` | Load voice profile → `generate_from_draft()` → render result in-page |
| POST | `/polish/save` | `save_draft()` → redirect `/` |
| GET | `/runs` | Render run history table |

---

## New storage functions (src/core/storage.py)

```python
def get_pending_drafts() -> list[dict[str, Any]]:
    """All drafts with status='needs_review', ordered by created_at DESC."""

def get_approved_drafts(limit: int = 50) -> list[dict[str, Any]]:
    """Approved drafts, most recent first."""

def get_recent_pipeline_runs(limit: int = 20) -> list[dict[str, Any]]:
    """Most recent pipeline_runs rows, ordered by run_at DESC."""

def get_post_by_url(url: str) -> dict[str, Any] | None:
    """Return discovered_posts row where url matches, or None."""

def get_draft_counts() -> dict[str, int]:
    """Return {'needs_review': N, 'approved': N} for the stat bar."""

def update_draft_status(draft_id: int, status: str) -> None:
    """Set drafts.status. Valid: 'approved'|'rejected'|'posted'|'needs_review'."""

def update_draft_content(draft_id: int, content: str) -> None:
    """Overwrite drafts.content for the given id."""
```

---

## Data flow

### GET / (review queue)
```
storage.get_pending_drafts()     → list[dict]  (needs_review)
storage.get_approved_drafts()    → list[dict]  (approved)
storage.get_draft_counts()       → dict        (stat bar)
storage.get_recent_pipeline_runs(1) → list[dict] (last run for stat bar)

For each draft where type="comment" and source_post_url is not None:
  storage.get_post_by_url(source_post_url) → enrich with title + author_name

Render queue.html with:
  - pending: list[dict]  (enriched)
  - approved: list[dict] (enriched)
  - counts: dict
  - last_run: dict | None
  - active_tab: str  (from ?tab= param, default "notes")
  - filters: dict    (status, sort, q)
```

### POST /drafts/{id}/approve
```
Form body: content (edited text, may equal original)
→ storage.update_draft_content(id, content)
→ storage.update_draft_status(id, "approved")
→ RedirectResponse("/")
```

### POST /polish
```
Form body: draft_type (note|post, UI only), keyword, rough_draft
→ storage.load_voice_profile()         (raises if missing)
→ SubstackGenerator.generate_from_draft(rough_draft, [keyword])
→ render polish.html with result + hidden form fields for /polish/save
```

### POST /polish/save
```
Form body: content (possibly user-edited), keyword
→ storage.save_draft(BaseDraft(
      platform="substack", type="note", content=content,
      source="user_draft", angle_used=keyword, status="needs_review"
  ))
→ RedirectResponse("/")
```

---

## Visual style

Fonts:
- UI: Instrument Sans, 14 px (loaded from Google Fonts)
- Rumbo wordmark + draft body text: Spectral (serif), 18 px

Colour palette:

| Token | Value | Used for |
|---|---|---|
| `--bg` | `#FFFFFF` | Page background |
| `--sidebar-bg` | `#FAFAFA` | Sidebar |
| `--text` | `#1F2020` | Main text |
| `--text-secondary` | `#5C5E5E` | Secondary / metadata text |
| `--divider` | `#E6E6E6` | Divider lines |
| `--accent` | `#FF6719` | Logo, active tab underline |
| `--btn-primary-bg` | `#B83A05` | Approve / Polish draft button |
| `--badge-review-text` | `#8F2D04` | "Needs review" badge text |
| `--badge-review-bg` | `#FFEADF` | "Needs review" badge bg |
| `--badge-approved-text` | `#1D5B35` | "Approved" badge text |
| `--badge-approved-bg` | `#E4F1E8` | "Approved" badge bg |
| `--badge-draft-text` | `#20486F` | "Your draft" badge text |
| `--badge-draft-bg` | `#E6EEF8` | "Your draft" badge bg |

Run history result badge colours derived from the same palette:
- Finished → `--badge-approved-*`
- Quota exceeded → amber (`#92610A` on `#FDF3DC`)
- Discovery failed → red (`#8F2D04` on `#FFEADF`, same as needs_review)

---

## External services and cost

| Call | Trigger | Model | Estimated cost |
|---|---|---|---|
| `generate_from_draft()` | POST /polish | GPT-4o (ModelTier.GENERATE) | ~$0.01–0.02 per polish |

Review queue actions (approve/reject/edit/copy) make no LLM or API calls.

---

## New dependencies

| Package | Why needed | Already present? |
|---|---|---|
| `jinja2` | Jinja2 template rendering | Check pyproject.toml |
| `python-multipart` | FastAPI form body parsing | Check pyproject.toml |

Both are standard FastAPI companion packages. If absent, add via `uv add`.

---

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-31 | Server-side filter/sort via GET params | No client JS needed; pure Jinja2 |
| 2026-12-31 | Copy text + edit toggle via minimal inline JS | Only two interactions need JS; no build step |
| 2026-12-31 | Polish flow is two POST requests (/polish then /polish/save) | Keeps generated content in form hidden field; no session state |
| 2026-12-31 | Post tab shown empty in v1; post generation deferred to v2 | No title field or _PostOutput needed now |
| 2026-12-31 | Note/Post toggle on polish page is UI-only; both call note generator | Avoids schema changes; Post generation is v2 work |

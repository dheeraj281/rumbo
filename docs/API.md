# Rumbo API Reference

Base URL: `http://localhost:8000`  
Auth: HttpOnly cookie `access_token` (JWT). Set by `/auth/login` or `/auth/register`.  
All request bodies: `Content-Type: application/json`  
All responses: JSON  
React fetch calls must include `credentials: 'include'`

---

## Auth

### POST /auth/register
Create a new account.

**Request**
```json
{
  "name": "Dheeraj Jaiswal",
  "email": "user@example.com",
  "password": "my passphrase here",
  "substack_handle": "dheeraj"
}
```
- `password`: min 15 characters
- `substack_handle`: optional, lowercase alphanumeric + hyphens only

**Response `201`**
```json
{
  "user": { "id": 1, "name": "Dheeraj Jaiswal", "email": "user@example.com" }
}
```
Sets `access_token` cookie (1h).

**Errors**
- `409` — email already registered
- `422` — validation failed: `{ "detail": "Password must be at least 15 characters." }`

---

### POST /auth/login
Log in.

**Request**
```json
{
  "email": "user@example.com",
  "password": "my passphrase here",
  "remember_me": false
}
```

**Response `200`**
```json
{
  "user": { "id": 1, "name": "Dheeraj Jaiswal", "email": "user@example.com" }
}
```
Sets `access_token` cookie. `remember_me: true` → 30 days, otherwise 1 hour.

**Errors**
- `401` — `{ "detail": "Invalid email or password." }`
- Rate limited: 5 requests/minute per IP

---

### POST /auth/logout
Clear session.

**Response `200`**
```json
{ "ok": true }
```
Clears `access_token` cookie.

---

### GET /auth/me
Get the current logged-in user.

**Response `200`**
```json
{
  "user": { "id": 1, "name": "Dheeraj Jaiswal", "email": "user@example.com" }
}
```

**Errors**
- `401` — not authenticated

---

## Drafts (Review Queue)

### GET /api/drafts
Get all pending and approved drafts.

**Response `200`**
```json
{
  "pending": [
    {
      "id": 1,
      "type": "note",
      "content": "Draft content...",
      "status": "needs_review",
      "source": "pipeline",
      "angle_used": "AI trends",
      "source_post_url": "https://...",
      "source_post_title": "Post title",
      "source_post_author": "Author name",
      "word_count": 42,
      "created_at": "2026-01-01T10:00:00"
    }
  ],
  "approved": [ /* same shape */ ],
  "counts": {
    "needs_review": 3,
    "approved": 1,
    "rejected": 0
  },
  "last_run": {
    "id": 1,
    "started_at": "2026-01-01T09:00:00",
    "finished_at": "2026-01-01T09:01:00",
    "status": "success",
    "posts_found": 10,
    "notes_found": 5,
    "drafts_generated": 3,
    "errors_list": [],
    "sources_failed_list": []
  }
}
```
`last_run` is `null` if no pipeline has ever run.

---

### POST /api/drafts/{id}/approve
Approve a draft (with optional content edits).

**Request**
```json
{ "content": "Edited content to approve" }
```

**Response `200`**
```json
{ "ok": true }
```

---

### POST /api/drafts/{id}/reject
Reject a draft.

**Response `200`**
```json
{ "ok": true }
```

---

### PATCH /api/drafts/{id}
Save content edits without changing status.

**Request**
```json
{ "content": "Updated draft content" }
```

**Response `200`**
```json
{ "ok": true }
```

---

## Polish a Draft

### POST /api/polish
Generate a polished draft using the user's voice profile.

**Request**
```json
{
  "draft_type": "note",
  "keyword": "AI agents",
  "rough_draft": "My rough thoughts about agents..."
}
```

**Response `200`**
```json
{
  "result": "Polished draft content...",
  "error": null
}
```
On LLM failure: `{ "result": null, "error": "Error message" }`

---

### POST /api/polish/save
Save a polished draft to the review queue.

**Request**
```json
{
  "content": "Final polished content",
  "keyword": "AI agents"
}
```

**Response `201`**
```json
{ "draft_id": 42 }
```

---

## Run History

### GET /api/runs
Get the last 20 pipeline runs.

**Response `200`**
```json
{
  "runs": [
    {
      "id": 1,
      "started_at": "2026-01-01T09:00:00",
      "finished_at": "2026-01-01T09:01:00",
      "status": "success",
      "posts_found": 10,
      "notes_found": 5,
      "drafts_generated": 3,
      "errors_list": [],
      "sources_failed_list": []
    }
  ]
}
```

---

## Schedules

### GET /api/schedules
List all schedules.

**Response `200`**
```json
{
  "jobs": [
    {
      "id": 1,
      "name": "Morning run",
      "cron_expr": "0 9 * * mon-fri",
      "enabled": true,
      "watchlist_id": 1,
      "keyword_list_id": 2,
      "last_run_at": "2026-01-01T09:00:00",
      "last_run_status": "success",
      "created_at": "2026-01-01T00:00:00"
    }
  ],
  "watchlists": [ { "id": 1, "name": "My writers" } ],
  "keyword_lists": [ { "id": 2, "name": "AI topics" } ],
  "first_visit": false
}
```
`first_visit: true` when user has no watchlists OR no keyword lists (show onboarding).

---

### POST /api/schedules
Create a schedule.

**Request**
```json
{
  "name": "Morning run",
  "repeat": "weekdays",
  "run_time": "09:00",
  "cron_expr": "",
  "watchlist_id": 1,
  "keyword_list_id": 2,
  "days": []
}
```
`repeat` options:
- `"daily"` — every day at `run_time`
- `"weekdays"` — Mon–Fri at `run_time`
- `"chosen"` — specific days in `days` array: `["mon","wed","fri"]`
- `"custom"` — raw `cron_expr` string (5-field cron)

**Response `201`**
```json
{
  "job": { /* same shape as jobs array item */ }
}
```

**Errors**
- `422` — `{ "detail": { "name": "Name is required.", "cron_expr": "Invalid..." } }`

---

### GET /api/schedules/{id}
Get a single schedule with next 3 run times.

**Response `200`**
```json
{
  "job": { /* same shape */ },
  "next_runs": ["2026-01-02T09:00:00", "2026-01-03T09:00:00", "2026-01-06T09:00:00"]
}
```

**Errors**
- `404` — schedule not found

---

### PUT /api/schedules/{id}
Update a schedule.

**Request** — same shape as POST /api/schedules

**Response `200`**
```json
{ "job": { /* updated schedule */ } }
```

---

### DELETE /api/schedules/{id}
Delete a schedule.

**Response `200`**
```json
{ "ok": true }
```

---

### POST /api/schedules/{id}/enable
Enable a schedule.

**Response `200`**
```json
{ "ok": true }
```

---

### POST /api/schedules/{id}/disable
Disable a schedule.

**Response `200`**
```json
{ "ok": true }
```

---

## Watchlists

### GET /api/watchlists
List all watchlists.

**Response `200`**
```json
{
  "watchlists": [
    {
      "id": 1,
      "name": "Top AI writers",
      "created_at": "2026-01-01T00:00:00",
      "entry_count": 3
    }
  ]
}
```

---

### POST /api/watchlists
Create a watchlist with an initial entry.

**Request**
```json
{
  "name": "Top AI writers",
  "handle": "lenny",
  "entry_type": "user",
  "display_name": "Lenny Rachitsky"
}
```
`handle` accepts: bare handle `lenny`, `@lenny`, or full Substack URL.  
`entry_type`: `"user"` or `"publication"` (inferred from URL when possible).

**Response `201`**
```json
{
  "watchlist": {
    "id": 1,
    "name": "Top AI writers",
    "created_at": "2026-01-01T00:00:00",
    "entries": [
      {
        "id": 1,
        "type": "user",
        "identifier": "lenny",
        "display_name": "Lenny Rachitsky",
        "active": true
      }
    ]
  }
}
```

**Errors**
- `422` — `{ "detail": { "name": "...", "handle": "..." } }`

---

### GET /api/watchlists/{id}
Get watchlist detail with all entries.

**Response `200`**
```json
{
  "watchlist": {
    "id": 1,
    "name": "Top AI writers",
    "created_at": "2026-01-01T00:00:00",
    "entries": [ /* same shape as above */ ]
  }
}
```

**Errors**
- `404` — not found

---

### DELETE /api/watchlists/{id}
Delete a watchlist.

**Response `200`**
```json
{ "ok": true }
```

**Errors**
- `409` — watchlist is used by an active schedule

---

### POST /api/watchlists/{id}/entries
Add an entry to a watchlist.

**Request**
```json
{
  "handle": "stratechery",
  "entry_type": "publication",
  "display_name": "Stratechery"
}
```

**Response `201`**
```json
{
  "watchlist": { /* full watchlist with updated entries */ }
}
```

---

### DELETE /api/watchlists/{id}/entries/{entry_id}
Remove an entry from a watchlist.

**Response `200`**
```json
{ "ok": true }
```

---

## Keyword Lists

### GET /api/keyword-lists
List all keyword lists.

**Response `200`**
```json
{
  "keyword_lists": [
    {
      "id": 1,
      "name": "AI topics",
      "created_at": "2026-01-01T00:00:00",
      "keyword_count": 5
    }
  ]
}
```

---

### POST /api/keyword-lists
Create a keyword list.

**Request**
```json
{
  "name": "AI topics",
  "keywords": ["LLM", "agents", "RAG", "fine-tuning"]
}
```

**Response `201`**
```json
{
  "keyword_list": {
    "id": 1,
    "name": "AI topics",
    "created_at": "2026-01-01T00:00:00",
    "keywords": [
      { "id": 1, "keyword": "LLM", "active": true },
      { "id": 2, "keyword": "agents", "active": true }
    ]
  }
}
```

**Errors**
- `422` — `{ "detail": { "name": "...", "keywords": "..." } }`

---

### GET /api/keyword-lists/{id}
Get keyword list detail.

**Response `200`**
```json
{
  "keyword_list": {
    "id": 1,
    "name": "AI topics",
    "created_at": "2026-01-01T00:00:00",
    "keywords": [ { "id": 1, "keyword": "LLM", "active": true } ]
  }
}
```

**Errors**
- `404` — not found

---

### DELETE /api/keyword-lists/{id}
Delete a keyword list.

**Response `200`**
```json
{ "ok": true }
```

**Errors**
- `409` — list is used by an active schedule

---

### POST /api/keyword-lists/{id}/keywords
Add keywords to a list.

**Request**
```json
{ "keywords": ["prompt engineering", "embeddings"] }
```

**Response `201`**
```json
{
  "keyword_list": { /* full list with updated keywords */ }
}
```

---

### DELETE /api/keyword-lists/{id}/keywords/{entry_id}
Remove a keyword from a list.

**Response `200`**
```json
{ "ok": true }
```

---

## Common Error Shapes

| Status | Meaning | Body |
|--------|---------|------|
| 401 | Not authenticated | `{ "detail": "Not authenticated" }` |
| 404 | Resource not found | `{ "detail": "Schedule not found" }` |
| 409 | Conflict (duplicate/in use) | `{ "detail": "Email already registered." }` |
| 422 | Validation error (field errors) | `{ "detail": { "name": "Name is required." } }` |
| 429 | Rate limit exceeded | `{ "detail": "..." }` |

---

## React Setup Notes

```js
// All fetch calls need credentials: 'include' for the cookie
const res = await fetch('http://localhost:8000/api/drafts', {
  credentials: 'include',
});

// POST/PUT/DELETE with JSON body
const res = await fetch('http://localhost:8000/auth/login', {
  method: 'POST',
  credentials: 'include',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email, password, remember_me: false }),
});
```

CORS is configured to allow `http://localhost:3000` and `http://localhost:5173` (Vite default).

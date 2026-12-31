# Design: 08-Scheduler

## Components

| File | Responsibility |
|---|---|
| `src/core/scheduler.py` | APScheduler lifecycle + per-job fire logic, owned by this feature |
| `src/core/storage.py` | New `setup_scheduler_db()` + 9 scheduler storage functions; existing `get_active_watchlist_entries()` and `get_active_keywords()` gain `user_id` param |
| `src/substack/pipeline.py` | `run_pipeline()` gains `user_id: int` param, threads it to storage calls |
| `pipeline.py` | Master runner updated to pass `user_id` to `run_pipeline()` |
| `delivery/dashboard.py` | Gains FastAPI `lifespan` for scheduler start/stop; 5 new routes |
| `delivery/templates/schedules.html` | Schedules table page (extends base.html) |

---

## New dependency

| Package | Why | Already present? |
|---|---|---|
| `apscheduler>=3.10` | AsyncIOScheduler, CronTrigger, in-memory jobstore | No — add via `uv add apscheduler` |

Standard library has no cron scheduler; existing packages do not cover it.

---

## Data model

### New table: `scheduler_jobs`

```sql
CREATE TABLE IF NOT EXISTS scheduler_jobs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    cron_expr        TEXT    NOT NULL,
    watchlist_id     INTEGER NOT NULL REFERENCES watchlists(id),
    keyword_list_id  INTEGER NOT NULL REFERENCES keyword_lists(id),
    created_by       INTEGER NOT NULL REFERENCES users(id),
    created_at       TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    enabled          INTEGER NOT NULL DEFAULT 1,
    last_run_at      TEXT,
    last_run_status  TEXT    CHECK(last_run_status IN ('running', 'completed', 'failed'))
);
```

### New storage functions (`src/core/storage.py`)

```python
def setup_scheduler_db() -> None:
    """Create scheduler_jobs table. Called from init_db()."""

def create_scheduler_job(
    name: str, cron_expr: str, watchlist_id: int,
    keyword_list_id: int, created_by: int
) -> int:
    """Insert a new scheduler_jobs row. Returns new id."""

def get_scheduler_jobs(user_id: int) -> list[dict[str, Any]]:
    """All scheduler_jobs rows for this user, joined with watchlist/keyword_list names."""

def get_scheduler_job(job_id: int, user_id: int) -> dict[str, Any] | None:
    """Single row — None if not found or not owned by user_id."""

def enable_scheduler_job(job_id: int, user_id: int) -> None:
    """SET enabled=1 WHERE id=job_id AND created_by=user_id."""

def disable_scheduler_job(job_id: int, user_id: int) -> None:
    """SET enabled=0 WHERE id=job_id AND created_by=user_id."""

def delete_scheduler_job(job_id: int, user_id: int) -> None:
    """DELETE WHERE id=job_id AND created_by=user_id."""

def update_scheduler_job_run(
    job_id: int, last_run_at: str, last_run_status: str
) -> None:
    """Update last_run_at and last_run_status after a run completes or fails."""

def get_all_enabled_scheduler_jobs() -> list[dict[str, Any]]:
    """All enabled=1 rows across all users — used at startup to re-register jobs."""

def get_user_watchlists(user_id: int) -> list[dict[str, Any]]:
    """Active watchlists owned by user_id — for create-schedule form dropdown."""

def get_user_keyword_lists(user_id: int) -> list[dict[str, Any]]:
    """Active keyword_lists owned by user_id — for create-schedule form dropdown."""
```

### Modified storage functions

```python
# Add user_id param; WHERE clause gains AND w.user_id = ?
def get_active_watchlist_entries(user_id: int) -> list[dict[str, Any]]: ...

# Add user_id param; WHERE clause gains AND kl.user_id = ?
def get_active_keywords(user_id: int) -> list[str]: ...
```

---

## SchedulerService (`src/core/scheduler.py`)

```python
class SchedulerService:
    def start(self) -> None:
        """Start AsyncIOScheduler; re-register all enabled jobs from DB."""

    def shutdown(self) -> None:
        """Gracefully stop the scheduler."""

    def add_job(self, job_id: int, cron_expr: str) -> None:
        """Register one job with APScheduler. max_instances=1, coalesce=True."""

    def remove_job(self, job_id: int) -> None:
        """Remove job from APScheduler. No-op if not registered."""

    def pause_job(self, job_id: int) -> None:
        """Pause job in APScheduler."""

    def resume_job(self, job_id: int) -> None:
        """Resume a paused job in APScheduler."""

    async def _fire_job(self, job_id: int) -> None:
        """
        Called by APScheduler on cron tick.
        1. Load job row from DB (get_scheduler_job — no ownership check needed here).
        2. Check if any job for this user has last_run_status='running' → skip if yes.
        3. update_scheduler_job_run(job_id, now, 'running')
        4. await run_pipeline('substack', user_id=job.created_by)
        5. update_scheduler_job_run(job_id, now, 'completed' | 'failed')
        Exception in step 4 is caught; status set to 'failed', scheduler continues.
        """
```

---

## Routes (`delivery/dashboard.py`)

| Method | Path | Action |
|---|---|---|
| GET | `/schedules` | Render schedules table for current user |
| POST | `/schedules` | Create a new schedule → DB insert → `scheduler.add_job()` → redirect `/schedules` |
| POST | `/schedules/{id}/enable` | `enable_scheduler_job()` → `scheduler.resume_job()` → redirect `/schedules` |
| POST | `/schedules/{id}/disable` | `disable_scheduler_job()` → `scheduler.pause_job()` → redirect `/schedules` |
| POST | `/schedules/{id}/delete` | `delete_scheduler_job()` → `scheduler.remove_job()` → redirect `/schedules` |

User identity: all routes use a `CURRENT_USER_ID` constant (integer) until auth ships. Auth wires in by replacing that constant with the session lookup — no route logic changes.

---

## Data flow

### App startup (lifespan)
```
init_db()                              # ensures scheduler_jobs table exists
scheduler = SchedulerService()
scheduler.start()                      # reads get_all_enabled_scheduler_jobs() → registers each
yield                                  # app serves requests
scheduler.shutdown()
```

### GET /schedules
```
get_scheduler_jobs(user_id)            → list[dict] (joined with watchlist + keyword_list name)
get_user_watchlists(user_id)           → for create form dropdown
get_user_keyword_lists(user_id)        → for create form dropdown
render schedules.html
```

### POST /schedules (create)
```
Form: name, cron_expr, watchlist_id, keyword_list_id
→ validate watchlist + keyword_list owned by user (get_scheduler_job guard)
→ create_scheduler_job(...)            → returns new job_id
→ scheduler.add_job(job_id, cron_expr)
→ RedirectResponse("/schedules")
```

### Cron fires (_fire_job)
```
get_scheduler_job(job_id)              → load cron row
check DB: any running job for user?    → skip if yes
update_scheduler_job_run(..., 'running')
await run_pipeline('substack', user_id)
update_scheduler_job_run(..., 'completed'|'failed')
```

---

## External services and cost

No new API calls introduced by this feature. Pipeline cost (OpenAI GPT-4o) is unchanged — the scheduler triggers the same pipeline that already runs manually. Cost per scheduled run = same as a manual `python pipeline.py` run.

---

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-31 | APScheduler in-memory, app DB as source of truth | Avoids a second SQLite file; startup sync is 5 lines |
| 2026-12-31 | `max_instances=1` per job + DB running-check per user | APScheduler guards against duplicate fires of the same job; DB check guards against two different jobs for the same user overlapping |
| 2026-12-31 | `CURRENT_USER_ID` constant for auth placeholder | Zero throwaway code — auth replaces one lookup, no route changes |
| 2026-12-31 | `user_id` added to `get_active_watchlist_entries` and `get_active_keywords` | Scheduler requires user-scoped pipeline runs; this is the natural trigger for the fix |
| 2026-12-31 | Cron expression is free-form text | Gives full flexibility; APScheduler's `CronTrigger.from_crontab()` validates it |
| 2026-12-31 | Ownership enforced at SQL level (AND created_by = ?) | Defence in depth — even if route logic has a bug, the DB query returns nothing for the wrong user |

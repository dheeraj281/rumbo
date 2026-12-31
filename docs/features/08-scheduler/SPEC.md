# Spec: 08-Scheduler
Status: draft

## Goal
A logged-in user can create named cron schedules that run the pipeline against a chosen watchlist and keyword list, and can enable, disable, or delete those schedules from a dedicated dashboard page — with no schedule visible to any other user.

## Out of scope
- Auth / login / session management (future feature — user identity assumed from context)
- Retry logic on failure (mark failed and move on)
- Inline run logs on the scheduler page (existing `/runs` page covers run history)
- Editing an existing schedule (delete and recreate)
- Email or webhook notifications on failure
- Schedule export or bulk operations

## Data

**Created:**
- `scheduler_jobs` row: name, cron_expr, watchlist_id, keyword_list_id, created_by, created_at, enabled, last_run_at, last_run_status

**Read:**
- `watchlists` — user's own active watchlists (for create-schedule dropdown)
- `keyword_lists` — user's own active keyword lists (for create-schedule dropdown)
- `scheduler_jobs` — filtered to `created_by = current_user.id`

**Updated:**
- `scheduler_jobs.enabled` on enable/disable
- `scheduler_jobs.last_run_at`, `scheduler_jobs.last_run_status` after each run

**Deleted:**
- `scheduler_jobs` row on explicit user delete action

**Must be retained:**
- All `scheduler_jobs` rows (even disabled) until the user explicitly deletes them
- `last_run_at` and `last_run_status` are never cleared by enable/disable

## Acceptance criteria

- [ ] Given a logged-in user, when they submit the create-schedule form with a valid name, cron expression, watchlist, and keyword list, then a row is inserted in `scheduler_jobs` and APScheduler registers the job in-memory.
- [ ] Given the app starts or restarts, when startup completes, then all `enabled = 1` schedules are re-registered with APScheduler from the DB — no manual action required.
- [ ] Given a schedule is enabled and its cron fires, when no other job for that same user is already running, then the pipeline runs using that schedule's watchlist and keyword list.
- [ ] Given a schedule is enabled and its cron fires, when a job for the same user is already in progress, then the new fire is skipped and not queued.
- [ ] Given a running pipeline triggered by a schedule completes successfully, then `last_run_at` is set to the completion time and `last_run_status` is `completed`.
- [ ] Given a running pipeline triggered by a schedule raises an exception, then `last_run_at` is set and `last_run_status` is `failed` — the scheduler continues to the next scheduled fire without retry.
- [ ] Given a user clicks Disable on a schedule, then `enabled` is set to `false` and APScheduler pauses the job immediately — it will not fire again until re-enabled.
- [ ] Given a user clicks Enable on a schedule, then `enabled` is set to `true` and APScheduler resumes the job.
- [ ] Given a user clicks Delete on a schedule, then the row is removed from `scheduler_jobs` and APScheduler removes the job.
- [ ] Given user A and user B both have schedules, when user B visits `/schedules`, then they see only their own schedules — user A's rows are never returned.
- [ ] Given a logged-in user visits `/schedules`, then the page shows a table with columns: name, cron expression, watchlist, keyword list, created on, last run, last run status, enabled/disabled status, and actions (enable/disable/delete).

## Must never
- [ ] A secret or API key appears in code, logs, or test fixtures
- [ ] A live API call is made during test runs
- [ ] A scheduler job for user A fires when user A already has a job in progress
- [ ] A user can view, enable, disable, or delete another user's schedule
- [ ] `scheduler.py` calls any LLM directly — all pipeline logic goes through `pipeline.py`
- [ ] APScheduler's own SQLite jobstore is used — APScheduler runs in-memory only; `scheduler_jobs` in the existing app DB is the single source of truth
- [ ] A schedule is created referencing a watchlist or keyword list that belongs to a different user

## Open questions
- None — ready for approval.

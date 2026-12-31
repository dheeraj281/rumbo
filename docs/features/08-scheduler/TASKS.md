# Tasks: 08-Scheduler

- [ ] 1. Add apscheduler dependency | files: `pyproject.toml` | proof: `uv run python -c "import apscheduler; print(apscheduler.__version__)"`

- [ ] 2. Add `setup_scheduler_db()` and call it from `init_db()` | files: `src/core/storage.py` | proof: `uv run pytest tests/core/test_storage.py -k "scheduler_table"`

- [ ] 3. Add scheduler storage functions: `create_scheduler_job`, `get_scheduler_jobs`, `get_scheduler_job`, `enable_scheduler_job`, `disable_scheduler_job`, `delete_scheduler_job`, `update_scheduler_job_run`, `get_all_enabled_scheduler_jobs`, `get_user_watchlists`, `get_user_keyword_lists` | files: `src/core/storage.py` | proof: `uv run pytest tests/core/test_storage.py -k "scheduler"`

- [ ] 4. Add `user_id: int` param to `get_active_watchlist_entries()` and `get_active_keywords()`; update all call sites in `src/substack/pipeline.py` and `pipeline.py` | files: `src/core/storage.py`, `src/substack/pipeline.py`, `pipeline.py` | proof: `uv run pytest tests/core/test_storage.py -k "watchlist or keyword"` and `bash scripts/check.sh`

- [ ] 5. Add `user_id: int` param to `run_pipeline()` in `src/substack/pipeline.py`; thread through to storage calls; update call site in `pipeline.py` | files: `src/substack/pipeline.py`, `pipeline.py` | proof: `uv run pytest tests/substack/test_pipeline.py` and `bash scripts/check.sh`

- [ ] 6. Write `src/core/scheduler.py`: `SchedulerService` with `start`, `shutdown`, `add_job`, `remove_job`, `pause_job`, `resume_job`, `_fire_job` | files: `src/core/scheduler.py` | proof: `uv run pytest tests/core/test_scheduler.py`

- [ ] 7. Write tests for `SchedulerService._fire_job`: skips when user job already running, sets status to running then completed, sets status to failed on exception | files: `tests/core/test_scheduler.py` | proof: `uv run pytest tests/core/test_scheduler.py -v`

- [ ] 8. Add `lifespan` to `delivery/dashboard.py` (scheduler start/stop) and 5 new routes: GET `/schedules`, POST `/schedules`, POST `/schedules/{id}/enable`, POST `/schedules/{id}/disable`, POST `/schedules/{id}/delete` | files: `delivery/dashboard.py` | proof: `uv run pytest tests/delivery/test_dashboard.py -k "schedule"`

- [ ] 9. Write `delivery/templates/schedules.html`: table of jobs (name, cron, watchlist, keyword list, created on, last run, status badge, enabled badge, enable/disable/delete actions) + create-schedule form with dropdowns | files: `delivery/templates/schedules.html` | proof: `uv run uvicorn delivery.dashboard:app --port 8001` — visit `/schedules` manually

- [ ] 10. Run full check suite and confirm all pass | files: none | proof: `bash scripts/check.sh` (output shown in full)

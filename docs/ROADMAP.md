# Rumbo — Build Roadmap

| # | Feature | Module | Status |
|---|---|---|---|
| 01 | API Client | `src/substack/api.py` + shared httpx client | ✅ done |
| 02 | Discovery | `src/substack/discovery.py` — trending + category feed | ✅ done |
| 03 | Voice Profile | `src/core/voice_profile.py` — extract + cache | ✅ done |
| 04 | Analyzer | `src/substack/analyzer.py` — gap detection | ✅ done |
| 05 | Generator | `src/substack/generator.py` + `src/core/generator.py` | ✅ done |
| 06 | Pipeline | `src/substack/pipeline.py` + `pipeline.py` master runner | ✅ done |
| 07 | Dashboard | `delivery/dashboard.py` — FastAPI draft review UI | ✅ done |
| 08 | Scheduler | `scheduler.py` — APScheduler 1-2x/day | 🔵 in progress |
| 09 | Auth | `delivery/auth.py` — registration, login, session management | 🔵 in progress |

---

## Status Legend
- ⚪ todo — not started
- 🔵 in progress — actively being built
- 🟡 blocked — waiting on a decision or dependency
- ✅ done — `scripts/check.sh` passes, acceptance criteria met

# Feature 09 — Auth: Tasks

## Status: todo

---

- [ ] 1. Add dependencies: `passlib[bcrypt]`, `python-jose[cryptography]`, `slowapi`, `email-validator`, `python-multipart` | files: `pyproject.toml`, `uv.lock` | proof: `uv run python -c "import passlib, jose, slowapi, email_validator, multipart; print('ok')"`

- [ ] 2. Add `setup_auth_db()` to `storage.py`: ALTER TABLE to add `name`, `hashed_password`, `is_active`, `substack_handle` columns to `users`; add `create_user()`, `get_user_by_email()`, `get_user_by_id()` functions; call `setup_auth_db()` from `init_db()` | files: `src/core/storage.py` | proof: `uv run pytest tests/core/test_storage_auth.py -v`

- [ ] 3. Write `tests/core/test_storage_auth.py`: tests for `create_user`, `get_user_by_email` (found + not found), `get_user_by_id`, duplicate email returns None, `is_active` default, `substack_handle` stored correctly | files: `tests/core/test_storage_auth.py` | proof: `uv run pytest tests/core/test_storage_auth.py -v`

- [ ] 4. Write `delivery/auth.py`: JWT helpers (`create_access_token`, `decode_access_token`), password helpers (`hash_password`, `verify_password`), `get_current_user` FastAPI dependency (reads cookie → decodes JWT → fetches user → redirects on failure), auth router with 5 routes: `GET /auth/login`, `POST /auth/login` (with slowapi rate limit 5/min), `GET /auth/register`, `POST /auth/register`, `POST /auth/logout` | files: `delivery/auth.py` | proof: `uv run pytest tests/delivery/test_auth.py -v`

- [ ] 5. Write `tests/delivery/test_auth.py`: 10+ tests covering register happy path, login happy path, wrong password → "Invalid email or password", duplicate email → same error, password < 15 chars → validation error, invalid substack handle → validation error, logout clears cookie, unauthenticated `GET /` redirects to `/auth/login`, authenticated `GET /` returns 200, cookie has HttpOnly flag | files: `tests/delivery/test_auth.py` | proof: `uv run pytest tests/delivery/test_auth.py -v`

- [ ] 6. Write `delivery/templates/auth/login.html`: single-column centered form, Rumbo logo + orange flame top-left, "New to Rumbo? Create account" top-right, Email field, Password field with Show/Hide JS toggle, "Keep me logged in on this device" checkbox, orange "Log in" button, error banner (shown when `error` context var set), greyed-out "Email me a sign-in link" and "Forgot password?" links (non-functional, out of scope) — matches PDF design exactly | files: `delivery/templates/auth/login.html` | proof: visual check at `GET /auth/login`

- [ ] 7. Write `delivery/templates/auth/register.html`: two-column layout (50/50 on desktop, stacked mobile), left column form with Name + Email + Password (Show/Hide, hint text "Use 15 characters or more. A short phrase works well.") + Substack address (optional, hint text) + orange "Create account" button, right column grey panel "What happens next" with 3 numbered steps in Rumbo orange + "Rumbo never posts for you." tagline, error banner — matches PDF design exactly | files: `delivery/templates/auth/register.html` | proof: visual check at `GET /auth/register`

- [ ] 8. Update `delivery/dashboard.py`: include auth router (`app.include_router(auth_router)`), add `SlowAPIMiddleware` + `RateLimitExceeded` handler, replace `CURRENT_USER_ID` constant with `current_user: dict = Depends(get_current_user)` on all 15+ route handlers, use `current_user["id"]` in place of `CURRENT_USER_ID` throughout | files: `delivery/dashboard.py` | proof: `uv run pytest tests/delivery/ -v`

- [ ] 9. Update `delivery/templates/base.html`: add logout form (POST to `/auth/logout`) in nav — small "Log out" button/link, visible on all authenticated pages | files: `delivery/templates/base.html` | proof: visual check that logout button appears on nav

- [ ] 10. Run full check suite and confirm all pass | files: none | proof: `bash scripts/check.sh` → "All checks passed!"

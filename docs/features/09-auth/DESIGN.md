# Feature 09 — Auth: Design

## Architecture Decision: No fastapi-users

The spec listed `fastapi-users[sqlalchemy]` but the user instruction "use the currently available user table, add columns if required" makes it incompatible: fastapi-users requires SQLAlchemy and owns the user model, which conflicts with the existing raw SQLite storage layer. The same security guarantees are achieved by using the same underlying libraries directly:

| Requirement | fastapi-users uses | We use directly |
|---|---|---|
| Password hashing | `passlib[bcrypt]` | `passlib[bcrypt]` ✅ |
| JWT tokens | `python-jose[cryptography]` | `python-jose[cryptography]` ✅ |
| HttpOnly cookie | FastAPI `Response.set_cookie` | FastAPI `Response.set_cookie` ✅ |
| Rate limiting | ❌ not included | `slowapi` ✅ |

No feature regression. ~200 lines vs. learning SQLAlchemy adapters.

---

## Components

| File | Responsibility |
|---|---|
| `src/core/storage.py` | `setup_auth_db()`, `create_user()`, `get_user_by_email()`, `get_user_by_id()` |
| `delivery/auth.py` | JWT helpers, password helpers, `get_current_user` dependency, auth router (5 routes) |
| `delivery/dashboard.py` | Add `slowapi` limiter, include auth router, replace `CURRENT_USER_ID` with `Depends(get_current_user)` |
| `delivery/templates/auth/login.html` | Login page — matches PDF design |
| `delivery/templates/auth/register.html` | Register page — matches PDF design |
| `delivery/templates/base.html` | Add logout button to nav |
| `tests/delivery/test_auth.py` | Auth route tests (register, login, bad creds, weak pw, rate limit, logout, protected redirect) |
| `tests/core/test_storage_auth.py` | Storage auth tests (create, get by email, duplicate email) |

---

## New Dependencies

| Package | Purpose | Why not existing packages |
|---|---|---|
| `passlib[bcrypt]` | Argon2/bcrypt password hashing | Standard library has no KDF; `hashlib` SHA-256 is insufficient |
| `python-jose[cryptography]` | JWT sign + verify | Standard library has no JWT; needed for stateless sessions |
| `slowapi` | Rate limiting middleware | No rate limiting in FastAPI or APScheduler |
| `email-validator` | Pydantic `EmailStr` support | Pydantic requires this extra for email validation |
| `python-multipart` | FastAPI form data parsing | Required by FastAPI Starlette to parse HTML form POSTs |

---

## Data Model

### DB Schema — `users` table additions

Existing columns (kept as-is):
```sql
id         INTEGER PRIMARY KEY AUTOINCREMENT
email      TEXT    UNIQUE NOT NULL
first_name TEXT    NOT NULL   -- schema debt: populated with full name on new registrations
last_name  TEXT    NOT NULL   -- schema debt: set to '' on new registrations
created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
```

New columns (added via `ALTER TABLE ... ADD COLUMN` migration):
```sql
name             TEXT                           -- display name from registration form
hashed_password  TEXT                           -- nullable; NULL = legacy/seeded row
is_active        INTEGER NOT NULL DEFAULT 1     -- 0 = disabled
substack_handle  TEXT                           -- optional; alphanumeric + hyphens only
```

**Schema debt note:** `first_name NOT NULL` / `last_name NOT NULL` predate single-field registration. New registrations store the full Name in `name` and populate `first_name = name`, `last_name = ''`. A future migration should consolidate to `name` only.

**Migration approach:** `ALTER TABLE users ADD COLUMN ...` runs at `init_db()` time wrapped in `try/except OperationalError` (SQLite raises if column already exists; this is idiomatic for additive migrations in this codebase).

### JWT Payload
```json
{
  "sub": "1",
  "email": "user@example.com",
  "exp": 1735700000
}
```

### Cookie
```
Set-Cookie: access_token=<jwt>; HttpOnly; Secure; SameSite=Strict; Max-Age=<seconds>; Path=/
```

`Secure` flag is controlled by `RUMBO_COOKIE_SECURE` env var (default: `true`). Set to `false` for local HTTP dev.

---

## Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `RUMBO_SECRET_KEY` | random 32-byte hex (not prod-safe) | JWT signing secret — set explicitly in production |
| `RUMBO_COOKIE_SECURE` | `true` | Set to `false` for local HTTP dev |
| `RUMBO_USER_ID` | *(removed)* | Replaced by session user from JWT |

---

## Data Flow

### Registration
```
POST /auth/register (form: name, email, password, substack_handle?)
  → Pydantic: EmailStr, len(name)≤100, len(password)≥15, handle regex
  → storage.get_user_by_email(email) → conflict? → 400 "Invalid email or password"
  → passlib.hash(password) → hashed_password
  → storage.create_user(email, name, hashed_password, substack_handle)
  → create_access_token(user_id, lifetime=1h or 30d)
  → RedirectResponse("/") + Set-Cookie: access_token=...
```

### Login
```
POST /auth/login (form: email, password, keep_me_logged_in?)
  → slowapi: 5 req/60s per IP → 429 if exceeded
  → storage.get_user_by_email(email) → None? → 401 "Invalid email or password"
  → passlib.verify(password, user.hashed_password) → False? → 401
  → create_access_token(user_id, lifetime=1h or 30d)
  → RedirectResponse("/") + Set-Cookie: access_token=...
```

### Authenticated request
```
GET /  (any protected route)
  → get_current_user(request) dependency:
      → reads request.cookies["access_token"]
      → python-jose: decode + verify signature + check exp
      → storage.get_user_by_id(sub) → None or inactive? → RedirectResponse("/auth/login")
      → returns user dict
  → route handler uses user["id"] in place of CURRENT_USER_ID
```

### Logout
```
POST /auth/logout
  → RedirectResponse("/auth/login") + delete_cookie("access_token")
```

---

## Pydantic Schemas

```python
class RegisterForm:
    name: str              # strip, max_length=100
    email: EmailStr        # normalised to lowercase
    password: str          # min_length=15, no max
    substack_handle: str | None  # regex: ^[a-z0-9][a-z0-9-]{0,38}$ or None

class LoginForm:
    email: EmailStr
    password: str
    keep_me_logged_in: bool = False
```

---

## Rate Limiting (slowapi)

```python
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)

@router.post("/auth/login")
@limiter.limit("5/minute")
async def login(request: Request, ...): ...
```

Renders `auth/login.html` with error "Too many attempts. Try again in a minute." on 429.

---

## Security Notes

- **No user enumeration:** login and registration both return `"Invalid email or password"` for any failure that could reveal whether an email is registered.
- **Constant-time comparison:** `passlib.verify()` uses constant-time comparison internally.
- **XSS:** HttpOnly cookie — `document.cookie` cannot read `access_token`.
- **CSRF:** `SameSite=Strict` — browser will not send cookie on cross-origin POST.
- **SQL injection:** all queries use `?` parameterised SQLite; email/name/handle go through Pydantic before touching DB.
- **HTML injection:** Jinja2 auto-escaping on all rendered fields (default enabled).
- **Secret rotation:** if `RUMBO_SECRET_KEY` changes, all existing sessions are invalidated (stateless JWT).

---

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-31 | `passlib[bcrypt]` + `python-jose` over `fastapi-users` | fastapi-users requires SQLAlchemy; existing storage uses raw SQLite; keeping the same underlying crypto libs avoids a storage layer rewrite |
| 2026-12-31 | Access token only (no refresh rotation) | Personal-tool scale; refresh token rotation adds ~300 lines for marginal gain; noted as future upgrade |
| 2026-12-31 | `RUMBO_COOKIE_SECURE=false` env override | Allows local HTTP dev without breaking cookie set; production always sets `Secure=true` |
| 2026-12-31 | Add `name TEXT` column; keep `first_name`/`last_name` | SQLite cannot ALTER COLUMN to drop NOT NULL; avoids table recreation; schema debt documented |
| 2026-12-31 | `SameSite=Strict` (not Lax) | App is not embedded in iframes and has no cross-site link-click flow; Strict gives full CSRF protection |

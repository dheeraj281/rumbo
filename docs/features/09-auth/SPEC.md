# Feature 09 — Auth

## Goal
Any visitor can register and log in; all dashboard pages require authentication and show only the authenticated user's data; session cannot be hijacked via XSS or CSRF.

---

## Out of Scope
- Magic link / "Email me a sign-in link"
- Forgot password / password reset via email
- OAuth or social login
- Email verification (confirm email before first login)
- Two-factor authentication (TOTP, SMS)
- Admin panel or role-based access control
- Refresh token rotation (future upgrade — current scale does not warrant it)

---

## New Dependencies

| Package | Version | Why |
|---|---|---|
| `fastapi-users[sqlalchemy]` | `>=13.0` | Provides user model, bcrypt hashing (passlib), JWT strategy, CookieTransport with HttpOnly+Secure+SameSite, user CRUD — substantial, audited auth scaffolding the standard library cannot provide |
| `slowapi` | `>=0.1.9` | Rate limiting middleware for FastAPI (wraps `limits`); fastapi-users has no built-in brute-force protection |
| `python-multipart` | `>=0.0.9` | Required by FastAPI for form data parsing (login/register forms POST) |

---

## Data

### Created
- `users` table extended with new columns: `name TEXT`, `hashed_password TEXT NOT NULL`, `is_active INTEGER NOT NULL DEFAULT 1`, `substack_handle TEXT` (nullable)
- Existing `users` table already has `id`, `email`, `created_at`

### Read
- JWT access token from `access_token` HttpOnly cookie on every authenticated request
- User row from DB on token validation

### Changed
- `is_active` can be toggled (future admin use)
- `hashed_password` updated on password change (out of scope, reserved column)

### Deleted
- Cookie cleared on logout (token not revoked server-side — stateless JWT)

### Must Retain
- `hashed_password` stored in DB, never returned in any API response or log line
- Raw password never written anywhere (not to DB, not to logs)

---

## Acceptance Criteria

**Registration — happy path**
- Given a visitor on `GET /auth/register`
- When they submit Name, Email, valid Password (≥15 chars), optional Substack handle
- Then their account is created, they are logged in (access_token cookie set), and redirected to `/`

**Registration — duplicate email**
- Given a visitor attempting to register with an email already in the DB
- When they submit the form
- Then they receive the error "Invalid email or password" (no user enumeration — same message as login failure)

**Registration — weak password**
- Given a visitor submitting a password shorter than 15 characters
- When the form is submitted
- Then they receive the error "Password must be at least 15 characters" and no account is created

**Registration — invalid Substack handle**
- Given a visitor submitting a Substack handle containing characters other than alphanumeric and hyphens
- When the form is submitted
- Then they receive a validation error and no account is created

**Login — happy path**
- Given a registered user on `GET /auth/login`
- When they submit correct email + password without "keep me logged in"
- Then an `access_token` HttpOnly Secure SameSite=Strict cookie is set (1h expiry) and they are redirected to `/`

**Login — keep me logged in**
- Given a registered user checking "Keep me logged in on this device"
- When they log in successfully
- Then the `access_token` cookie expiry is 30 days

**Login — wrong credentials**
- Given a user submitting incorrect email or password
- When the form is submitted
- Then they receive the error "Invalid email or password" (same message regardless of which field is wrong — no user enumeration)

**Login — rate limiting**
- Given an IP address making more than 5 failed login attempts within 60 seconds
- When they attempt a 6th login
- Then they receive HTTP 429 Too Many Requests

**Protected routes — unauthenticated**
- Given a visitor with no cookie (or expired cookie) accessing any existing dashboard page (e.g. `GET /`)
- When the request is made
- Then they are redirected to `GET /auth/login`

**Protected routes — authenticated**
- Given a logged-in user accessing `GET /`
- When the request is made
- Then they see only their own drafts (filtered by their `user_id`)

**Logout**
- Given a logged-in user on any page
- When they click "Log out"
- Then the `access_token` cookie is cleared and they are redirected to `GET /auth/login`

**Cookie flags**
- Given a login response
- When the `Set-Cookie` header is inspected
- Then the cookie has `HttpOnly`, `Secure`, and `SameSite=Strict` flags set

**XSS — token not accessible from JavaScript**
- Given a logged-in user
- When arbitrary JavaScript runs in the browser (e.g. `document.cookie`)
- Then the `access_token` value is NOT readable (HttpOnly enforces this)

**SQL injection — registration**
- Given a registration attempt with `email = "' OR 1=1 --"` and malicious name/handle values
- When the form is submitted
- Then no SQL injection occurs; Pydantic/SQLAlchemy parameterisation rejects or safely handles the input

**HTML injection — name field**
- Given a user with name `<script>alert(1)</script>`
- When their name is rendered in a template
- Then Jinja2 auto-escaping renders it as literal text, not executable script

---

## Must Never

- A secret or API key appears in code, logs, or test fixtures
- A live API call is made during test runs
- `hashed_password` appears in any API response body, log line, or template
- The raw plaintext password is written to DB, logs, or any file
- A login failure reveals whether the email exists or the password was wrong (no user enumeration)
- A route in `delivery/dashboard.py` is accessible without a valid session (no unguarded routes)
- SQL string interpolation is used for any auth-related query (all queries via ORM or parameterised)
- LLM or API Direct is called from any auth module

---

## Open Questions

None — all design decisions resolved before spec was written.

---

## UI Reference

### Login page (`GET /auth/login`)
- Centered single-column form, Rumbo logo top-left (orange flame `#C0391B`)
- Top-right nav: "New to Rumbo? **Create account**" link → `/auth/register`
- Fields: Email, Password with Show/Hide toggle
- Checkbox: "Keep me logged in on this device" (controls token lifetime: 1h vs 30d)
- Primary CTA: orange "Log in" button
- Secondary links: "Email me a sign-in link" (disabled/greyed — out of scope), "Forgot password?" (disabled/greyed — out of scope)

### Register page (`GET /auth/register`)
- Two-column layout (50/50 at ≥768px, stacks on mobile)
- **Left:** form — Name, Email, Password (hint: "Use 15 characters or more. A short phrase works well."), Substack address (optional, hint: "Rumbo learns your voice from your published posts."), orange "Create account" button
- **Right:** grey panel — "What happens next" with 3 numbered steps in Rumbo orange, tagline "Rumbo never posts for you."
- Top-right nav: "Have an account? **Log in**" → `/auth/login`

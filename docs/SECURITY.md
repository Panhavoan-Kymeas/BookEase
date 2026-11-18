# BookEase — Security review

Phase 7 review of the whole application. Each item names where it is enforced and the test that
proves it. "Fixed in Phase 7" marks findings of this review; everything else was already in place.

## 1. Authentication and sessions

| Control | Where | Test |
|---|---|---|
| Passwords hashed with Argon2id; length 10–128 (the upper bound limits hashing cost of attacker input) | `core/security.py`, `users/schemas.py` | `test_auth.py` |
| Login gives the same error for unknown email and wrong password, and still runs a hash for unknown emails (no user enumeration by message or timing) | `auth/service.py` | `test_auth.py` |
| Access token: JWT HS256, 15 min, algorithm pinned on decode, `sub`/`exp`/`iat`/`type` required; no roles inside (roles are read from the DB per request, so a removed member loses access immediately) | `core/security.py`, `api/deps.py` | `test_auth.py`, `test_businesses.py` |
| Access token kept in memory only, never `localStorage` | `frontend/src/auth/tokenStore.ts` | — |
| Refresh token: opaque 256-bit, stored hashed, rotated on every use, reuse detection revokes the whole family | `auth/service.py` | `test_auth.py` |
| Refresh cookie `HttpOnly`, `SameSite=Strict`, `Secure` (configurable for local HTTP), path `/api/v1/auth` | `auth/router.py` | `test_auth.py` |
| Password change revokes all sessions | `users/service.py` | `test_users.py` |
| Invitation tokens: 256-bit, stored hashed, single use, 7-day expiry | `businesses/invitations.py` | `test_invitations.py` |
| Rate limits: login 5/min per IP+email and 20/min per IP, register 10/h per IP, availability 60/min per IP, booking 10/min per user | `core/rate_limit.py` | `test_rate_limit.py` |

## 2. Authorization and tenant isolation

- Every business endpoint resolves the membership through `require_role` (`api/deps.py`) and every
  query filters by `business_id`. Objects of another business return `404`, not `403`, so their
  existence is not revealed.
- Composite foreign keys `(x_id, business_id)` make cross-tenant references impossible in the
  database itself (e.g. an appointment cannot point at another business's employee).
- STAFF may edit only their own schedule and book only into their own calendar; refunds and reports
  are ADMIN+; role changes and member removal are OWNER; the last owner cannot be removed.
- Tests: cross-tenant access in `test_appointments.py`, `test_businesses.py`,
  `test_employees_services.py`, `test_schedules.py`, `test_payments.py`, `test_staff_booking.py`.

## 3. Input handling

- All request bodies are Pydantic models with explicit bounds. **Fixed in Phase 7:** the customer
  search `q` (now ≤ 100 chars), `service_ids` (≤ 500) and `timezone` (≤ 64 chars, then checked
  against the IANA list) had no length limit. The review scanned the generated OpenAPI schema for
  any string or list input without a bound; the remaining hits are constrained by a pattern
  (currency, country), are decimals (price), or are the refresh cookie (hashed before lookup).
- **Fixed in Phase 7:** request bodies over 1 MB are rejected with `413 PAYLOAD_TOO_LARGE`
  (checked on `Content-Length`; a reverse proxy should also cap chunked bodies).
- SQL: only SQLAlchemy expressions with bound parameters. The few `text()` / `literal_column()`
  uses are constants (index predicates, `SELECT 1`, the `'[)'` range bounds). `LIKE` searches
  escape `%`, `_` and `\`.
- The frontend never renders HTML from data (`dangerouslySetInnerHTML` is not used); React escapes
  everything.

## 4. HTTP hardening — *Fixed in Phase 7* (`core/middleware.py::SecurityHeadersMiddleware`)

| Header | Value | Why |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | browsers must not guess content types |
| `X-Frame-Options` + CSP `frame-ancestors` | `DENY` / `'none'` | no clickjacking via framing |
| `Content-Security-Policy` | `default-src 'none'` (not on `/docs`) | the API only returns JSON |
| `Referrer-Policy` | `no-referrer` | invitation tokens in URLs never leak via Referer |
| `Cache-Control` | `no-store` except `/public/*` and health | personal data and tokens are not cached |
| `Strict-Transport-Security` | 1 year, production only | HTTPS only once deployed |

- **Fixed in Phase 7:** in production `/docs` and the OpenAPI schema are disabled, and CORS (only
  used when the SPA is on another origin) lists exact methods and headers instead of `*`.
- Tests: `test_security.py`.

## 5. Errors, logging and secrets

- Errors use one envelope; unexpected exceptions become a generic `500` with a request id; stack
  traces and SQL never reach the client (`core/errors.py`, `core/middleware.py`;
  `test_error_handling.py`).
- Access logs record the path without the query string (it may contain personal data) and never
  log tokens or passwords.
- Configuration only through environment variables; the app refuses to start outside development
  with a weak or default `SECRET_KEY` (`core/config.py`).

## 6. Money and concurrency

- Payment amounts come from the appointment's price snapshot, never from the client.
- A partial unique index allows one `SUCCEEDED` payment per appointment; the appointment row is
  locked while paying; idempotency keys make retries safe (`test_payments.py`, including a real
  concurrency test).
- Double booking is prevented by the PostgreSQL exclusion constraint, not by application checks.

## 7. Dependencies

- Frontend: `pnpm audit` (2026-11-18) reports one high advisory, `picomatch` ≤ 4.0.7 ReDoS
  (GHSA-fc5q-39xc-vjpf), with no patched version yet. **Accepted:** it is pulled in only by
  build and lint tooling (vite, typescript-eslint), never shipped to browsers, and only matches the
  project's own glob patterns. Re-check when a fix is released.
- Backend: run `uvx pip-audit` against the installed packages (not run during this review).
  All versions are pinned in `uv.lock`.

## 8. Known limitations (accepted)

- Concurrent refresh from two tabs can trip reuse detection and log the user out (safe failure;
  see ENGINEERING_DECISIONS.md D6).
- No account lockout beyond rate limiting, no email verification, no MFA: out of scope for the brief.
- Development Docker images run with `--reload` and dev dependencies; a production image is not
  part of this project.

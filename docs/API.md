# API

> **Status:** the *Phase* column shows `✔ n` for implemented endpoints and `n` for planned ones.
> The live, authoritative reference is FastAPI's OpenAPI UI at `/docs`
> (schema: `/api/v1/openapi.json`; the frontend generates its types from it).

## 1. Conventions

| Topic | Convention |
|---|---|
| Base path | `/api/v1` |
| Format | JSON, `snake_case` fields |
| IDs | UUID strings |
| Timestamps | ISO 8601 with offset; API returns UTC (`2026-11-18T09:30:00Z`). Business-local times (schedules) are `HH:MM` + the business `timezone` |
| Money | decimal **string** (`"15.00"`) + `currency` — never JSON floats |
| Auth | `Authorization: Bearer <access JWT>`; refresh token in HttpOnly cookie |
| Pagination | `?limit=20&offset=0` (`limit` max 100) → `{"items": [...], "total": 123, "limit": 20, "offset": 0}` |
| Sorting | `?sort=start_at` or `?sort=-start_at`; each endpoint whitelists sortable fields |
| Filtering | explicit query params (`date_from`, `date_to`, `employee_id`, `status`, `q`) |
| Idempotency | `Idempotency-Key` header, required on `POST /appointments`, optional on `POST /payments` |
| Request id | `X-Request-ID` accepted and echoed on every response |

### Error envelope

```json
{
  "error": {
    "code": "SLOT_UNAVAILABLE",
    "message": "The selected time is no longer available.",
    "details": null,
    "request_id": "6f1c…"
  }
}
```

`details` carries field errors for validation failures: `[{"field": "start_at", "message": "..."}]`.

### Status codes

| Code | When |
|---|---|
| 200 / 201 / 204 | success / created / no content |
| 401 `UNAUTHENTICATED` | missing, invalid or expired token |
| 403 `FORBIDDEN` | authenticated but lacking the role in this business |
| 404 `NOT_FOUND` | resource does not exist **or belongs to another tenant** (no existence leak) |
| 409 | `SLOT_UNAVAILABLE`, `INVALID_STATUS_TRANSITION`, `ALREADY_PAID`, `EMAIL_TAKEN`, … |
| 422 | request validation; business-rule violations on input (`OUTSIDE_WORKING_HOURS`, `EMPLOYEE_NOT_ELIGIBLE`, `OUTSIDE_BOOKING_WINDOW`, `INVALID_START_TIME`, `CANCELLATION_WINDOW_PASSED`, `APPOINTMENT_NOT_STARTED`, `IDEMPOTENCY_KEY_REUSED`) |
| 429 `RATE_LIMITED` | with `Retry-After` header |
| 500 `INTERNAL_ERROR` | no internal details exposed |

## 2. Endpoints

Auth column: **—** public · **U** any authenticated user · **S/A/O** minimum business role (STAFF/ADMIN/OWNER) · **C** owning customer.
"RL" = rate limited → `429 RATE_LIMITED` with `Retry-After` (login 5/min per IP+email and 20/min per
IP; register 10/hour per IP; availability 60/min per IP; booking 10/min per user).

### Health
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| GET | `/health` | — | liveness | ✔ 1 |
| GET | `/health/ready` | — | DB + Redis reachability | ✔ 1 |

### Auth & profile
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| POST | `/auth/register` | — RL | create account → 201 user | ✔ 2 |
| POST | `/auth/login` | — RL | → access token in body, refresh cookie | ✔ 2 |
| POST | `/auth/refresh` | cookie | rotate refresh token, new access token | ✔ 2 |
| POST | `/auth/logout` | cookie | revoke refresh-token family, clear cookie → 204 | ✔ 2 |
| GET / PATCH | `/users/me` | U | view / update profile | ✔ 2 |
| POST | `/users/me/password` | U | change password (revokes all refresh tokens) | ✔ 2 |
| GET | `/users/me/businesses` | U | businesses I belong to, with my role | ✔ 2 |

### Public (discovery & booking support) — cached, no auth
| Method | Path | Purpose | Phase |
|---|---|---|---|
| GET | `/public/businesses?q=&city=` | discover active businesses (paginated) | ✔ 2 |
| GET | `/public/businesses/{business_id}` | public profile | ✔ 2 |
| GET | `/public/businesses/{business_id}/services` | active services | ✔ 3 |
| GET | `/public/businesses/{business_id}/employees?service_id=` | active employees (optionally eligible for a service) | ✔ 3 |
| GET | `/public/businesses/{business_id}/availability?service_id=&employee_id=&date_from=&days=` | available slots (RL) | ✔ 4 |

### Business management
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| POST | `/businesses` | U | create business; caller becomes OWNER | ✔ 2 |
| GET | `/businesses/{business_id}` | S | full business incl. settings | ✔ 2 |
| PATCH | `/businesses/{business_id}` | A | update profile/settings/status | ✔ 2 |
| GET | `/businesses/{business_id}/members` | A | list members | ✔ 2 |
| PATCH / DELETE | `/businesses/{business_id}/members/{member_id}` | O | change role / remove (last owner protected) | ✔ 2 |
| POST / GET | `/businesses/{business_id}/invitations` | A | invite / list. POST emails the accept link and also returns the one-time `token` once; ADMIN may invite STAFF only, OWNER also ADMIN | ✔ 3 |
| DELETE | `/businesses/{business_id}/invitations/{invitation_id}` | A | revoke | ✔ 3 |
| POST | `/invitations/accept` | U | accept with token | ✔ 3 |

### Employees, services, schedules
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| POST / GET | `/businesses/{business_id}/employees` | A / S | add / list (incl. inactive) | ✔ 3 |
| GET / PATCH | `/businesses/{business_id}/employees/{employee_id}` | S / A | view / update, deactivate via `is_active` (response then includes `active_future_appointments`) | ✔ 3 |
| PUT | `/businesses/{business_id}/employees/{employee_id}/services` | A | replace service assignments | ✔ 3 |
| POST / GET | `/businesses/{business_id}/services` | A / S | create / list | ✔ 3 |
| GET / PATCH | `/businesses/{business_id}/services/{service_id}` | S / A | view / update | ✔ 3 |
| GET / PUT | `/businesses/{business_id}/employees/{employee_id}/working-hours` | S / A or self | weekly hours (whole-week replace) | ✔ 3 |
| GET / PUT | `/businesses/{business_id}/employees/{employee_id}/breaks` | S / A or self | weekly breaks | ✔ 3 |
| GET / POST | `/businesses/{business_id}/availability-exceptions?employee_id=&date_from=&date_to=` | S / A or self | days off, holidays, custom hours | ✔ 3 |
| DELETE | `/businesses/{business_id}/availability-exceptions/{exception_id}` | A or self | remove (edit = delete + create; no PATCH) | ✔ 3 |
| GET | `/businesses/{business_id}/employees/{employee_id}/schedule?date_from=&date_to=` | S | effective schedule per local day: `working`, `busy`, `free` UTC intervals (≤ 31 days) | ✔ 5 |

### Appointments
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| POST | `/appointments` | U RL | book (specific or automatic employee); `Idempotency-Key` | ✔ 4 (idempotency ✔ 5) |
| GET | `/appointments?scope=upcoming\|past&status=` | U | my appointments (paginated) | ✔ 4 |
| GET | `/appointments/{appointment_id}` | C or S | details | ✔ 4 |
| PATCH | `/appointments/{appointment_id}/cancel` | C or S(own)/A | cancel with reason | ✔ 4 |
| PATCH | `/appointments/{appointment_id}/reschedule` | C or S(own)/A | new `start_at` (optional `employee_id`) | ✔ 4 |
| PATCH | `/appointments/{appointment_id}/status` | S(own)/A | confirm / complete / no-show | ✔ 4 |
| GET | `/appointments/{appointment_id}/events` | C or S | audit trail | ✔ 4 |
| GET | `/businesses/{business_id}/appointments?date_from=&date_to=&employee_id=&status=&customer_id=&sort=` | S | business appointment list / calendar feed | ✔ 4 |
| GET | `/businesses/{business_id}/availability?service_id=&employee_id=&date_from=&days=` | S | slots for booking on behalf: no online minimum notice, not cached | ✔ 7 |
| POST | `/businesses/{business_id}/appointments` | S | book on behalf of a customer record (STAFF: own calendar only; always CONFIRMED; optional `Idempotency-Key`) | ✔ 6 |

### Customers
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| GET | `/businesses/{business_id}/customers?q=` | S | search (name/email/phone), paginated | ✔ 4 |
| POST | `/businesses/{business_id}/customers` | S | create walk-in customer (`409 CUSTOMER_EXISTS` on duplicate email) | ✔ 6 |
| GET / PATCH | `/businesses/{business_id}/customers/{customer_id}` | S | view / edit (notes) | ✔ 4 |
| GET | `/businesses/{business_id}/customers/{customer_id}/appointments` | S | booking history | ✔ 4 |

### Payments (simulated)
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| POST | `/payments` | C or S | pay appointment with test `card_token` | ✔ 6 |
| GET | `/payments` | U | my payment history | ✔ 6 |
| GET | `/businesses/{business_id}/payments?date_from=&date_to=&status=` | A | business payment history | ✔ 6 |
| POST | `/businesses/{business_id}/payments/{payment_id}/refund` | A | simulated refund (path is business-scoped so RBAC uses the business role) | ✔ 6 |

### Reports
| Method | Path | Auth | Purpose | Phase |
|---|---|---|---|---|
| GET | `/businesses/{business_id}/reports/summary?date_from=&date_to=` | A | counts by status, by employee, utilization | ✔ 6 |
| GET | `/businesses/{business_id}/reports/revenue?date_from=&date_to=&group_by=day\|week\|month` | A | revenue (succeeded − refunded) per period, in business timezone | ✔ 6 |

### Notes on design choices
- `/public/...` vs `/businesses/...` split: see ENGINEERING_DECISIONS.md D5.
- Action endpoints (`/cancel`, `/reschedule`, `/status`) use `PATCH` as in the brief; each runs a
  validated state transition rather than accepting arbitrary field updates.
- Appointment detail/cancel/reschedule live at `/appointments/{id}` for both customers and staff;
  the service authorizes "owning customer **or** member of the appointment's business with
  sufficient role". A user with neither gets `404`.

### Phase 3 behaviour notes
- `GET /businesses/{id}/employees` returns every employee (including inactive) with `service_ids`,
  loaded in one extra query regardless of the number of employees (tested query count).
- Weekly hours/breaks use **whole-week replacement** (`PUT {"intervals": [...]}`); times are
  business-local `HH:MM`, validated for order, whole minutes and no overlap per weekday.
- Availability exceptions: `employee_id` omitted = business-wide closure (ADMIN+). Filtering the
  list by `employee_id` also returns business-wide closures that affect that employee.
- `POST /invitations/accept` requires the logged-in user's email to equal the invited email; it
  creates the membership and links the given employee profile, or creates one for STAFF invites.

### Phase 4 behaviour notes
- `GET /public/businesses/{id}/availability` returns `{service_id, timezone, date_from, days, slots}`;
  each slot has UTC `start_at`/`end_at` and the `employee_ids` who can take it (`days` 1–31,
  default 7; `date_from` defaults to today in the business timezone). Cached in Redis for up to
  60 s, invalidated immediately (after commit) by any booking or schedule/service change.
- `POST /appointments` body: `business_id`, `service_id`, `start_at` (timezone-aware, on the
  business's slot grid), optional `employee_id` (omitted = automatic assignment), `customer_note`.
  Header `Idempotency-Key` (1–255 chars) is **required**; repeating it with the same body replays
  the first `201` response with header `Idempotent-Replayed: true`; with a different body →
  `422 IDEMPOTENCY_KEY_REUSED`. Failed requests don't consume the key. Keys expire after 24 h.
- Appointment responses embed `business`, `service`, `employee`, `customer` as `{id, name}` plus
  `business_timezone`, loaded in the same query (no N+1; tested).
- `/status` accepts `CONFIRMED`, `COMPLETED`, `NO_SHOW`; cancelling uses `/cancel`.

### Phase 6 behaviour notes — payments (simulated)
- `POST /payments` `{appointment_id, card_token}` → `201` payment (amount = appointment price
  snapshot) · `402 CARD_DECLINED` (`tok_decline`; failed attempt recorded, `details.payment_id`) ·
  `409 ALREADY_PAID` / `NOT_PAYABLE` · `422 INVALID_CARD_TOKEN`. Optional `Idempotency-Key`.
- Appointment responses include `paid: bool`.
- Cancelling a paid appointment refunds it automatically.

### Phase 6 behaviour notes — reports
- `date_from`/`date_to` are **local dates in the business timezone**, inclusive, ≤ 366 days.
- Summary: `by_status` (all statuses, zero-filled) and `by_employee` with `booked_minutes`
  (PENDING/CONFIRMED/COMPLETED service time, buffers excluded), `working_minutes` from the same
  schedule engine as availability, and `utilization` (`null` when not scheduled).
- Revenue: per `day|week|month` bucket in the business timezone — `gross` (payments taken, incl.
  later refunded), `refunds` (by refund time), `net`; plus `total_net`. Amounts are simulated.

### Phase 6 behaviour notes — frontend usage
- Dashboard overview and calendar read `GET /businesses/{id}/appointments` in pages of 100 (capped
  at 500 per week view, with a notice if truncated) plus the two report endpoints.

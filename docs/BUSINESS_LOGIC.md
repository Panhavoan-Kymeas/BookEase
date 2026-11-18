# Business Logic

> **Status: DESIGN (proposed, not yet implemented).** This document defines the business rules the
> implementation must follow. When a flow is implemented, mark it **Implemented**, link the code
> (`path/to/file.py`) and the tests that cover it, and correct anything that changed.

## 1. Actors and roles

| Actor | How they are identified | Can do |
|---|---|---|
| Anonymous visitor | no token | browse active businesses, services, employees, availability |
| Customer | any authenticated user | book, view, cancel, reschedule and pay for **their own** appointments |
| STAFF | `business_members.role = STAFF` | view the business's appointments and customers; manage **their own** schedule and the status of **their own** appointments |
| ADMIN | `role = ADMIN` | everything STAFF can, plus manage settings, employees, services, all schedules, all appointments, customers, invitations, reports, refunds |
| OWNER | `role = OWNER` | everything ADMIN can, plus change member roles, remove members, manage admins |

A single user can be a customer everywhere and a member (with different roles) of several businesses.

### Permission matrix (business-scoped operations)

| Operation | OWNER | ADMIN | STAFF |
|---|:-:|:-:|:-:|
| View business private data (appointments, customers) | ✔ | ✔ | ✔ |
| Update business settings | ✔ | ✔ | ✘ |
| Change member roles / remove members | ✔ | ✘ | ✘ |
| Invite members | ✔ | ✔ (STAFF only) | ✘ |
| Create / update / deactivate employees and services | ✔ | ✔ | ✘ |
| Edit schedules | any employee | any employee | own employee record only |
| Business-wide holidays | ✔ | ✔ | ✘ |
| Change appointment status / reschedule / cancel | any | any | own appointments only |
| Book on behalf of a customer | ✔ | ✔ | ✔ |
| Reports and revenue | ✔ | ✔ | ✘ |
| Refund payments | ✔ | ✔ | ✘ |

Invariant: a business always has **at least one OWNER** (the last owner cannot be demoted or removed).
*Implemented* for business settings and membership management (`app/api/deps.py::require_role`);
the remaining rows are implemented with their features.

## 2. Business registration — *Implemented* (`app/modules/businesses/service.py::create_business`, tests in `test_businesses.py`)
1. Authenticated user submits name, timezone, address, contact details.
2. Validate timezone against `zoneinfo.available_timezones()`; generate a unique slug.
3. **One transaction:** insert `businesses` (status `ACTIVE`) + insert `business_members` (role `OWNER`).
4. Return the business. The owner is not automatically an employee; they can add themselves as one.

## 3. Employees and invitations — *Implemented* (`app/modules/employees/`, `app/modules/businesses/invitations.py`; tests `test_employees_services.py`, `test_invitations.py`)
- **Add employee** (ADMIN+): creates an `employees` row with no user account — enough to be bookable.
- **Invite employee** (ADMIN+; only OWNER may invite ADMINs): creates a `business_invitations` row
  with a random token stored hashed, valid 7 days. The plain token is returned **once** in the API
  response so the inviter can share the link; the `INVITATION` email notification is added in
  Phase 5. Optionally linked to an existing employee record. Expired open invitations are closed
  automatically when the same email is re-invited.
- **Accept invitation** (authenticated user whose email matches): one transaction — mark accepted,
  create `business_members` row, link or create the `employees` row with `user_id`.
- **Deactivate**: `is_active = false`. Existing future appointments are **not** cancelled
  automatically; the deactivation response includes `active_future_appointments` (PENDING/CONFIRMED
  starting in the future) and the dashboard warns so the business can reassign or cancel them.
- **Assign services**: `PUT .../employees/{id}/services` replaces the assignment set atomically
  (employee row locked); unknown or foreign service ids → `422 UNKNOWN_SERVICES`, and composite
  FKs guarantee at the database level that both sides belong to the same business (tested).

## 4. Services — *Implemented* (`app/modules/service_catalog/`)
- Fields: name (unique per business), description, duration (5–1440 min), buffer (0–240 min,
  applied **after** the service), price (≥ 0), active flag.
- Changing price or duration does **not** modify existing appointments (they hold snapshots).
- Deactivating a service hides it from public listings and blocks new bookings; existing bookings remain.

## 5. Schedules — *Storage and editing implemented* (`app/modules/schedules/`); the effective-interval computation below is implemented with availability in Phase 4

Effective working intervals of an employee on a business-local date `D`:

1. If any business-wide or employee `UNAVAILABLE` whole-day exception covers `D` → no availability.
2. Base intervals = employee `CUSTOM_HOURS` exceptions covering `D` if any exist, otherwise weekly
   `employee_working_hours` for `D.isoweekday()`.
3. Subtract weekly `employee_breaks` for that weekday (breaks also apply to custom hours).
4. Subtract partial-day `UNAVAILABLE` exceptions covering `D`.
5. Convert each local interval to UTC with the business timezone (`zoneinfo`).
   DST: a local time that does not exist (spring forward) is shifted forward; an ambiguous time
   (fall back) uses the first occurrence (`fold=0`).

Weekly hours and breaks are edited as a **whole-week set** (`PUT`), validated (no overlapping
ranges per weekday, start < end) and replaced in one transaction.

## 6. Availability calculation — *Implemented* (`app/modules/availability/engine.py` pure functions, `service.py` loading; tests `unit/test_availability_engine.py`, `test_availability.py`)

Input: business, service, optional employee, local date range (max 14 days per request).

1. **Load (constant number of queries, independent of number of employees or days):**
   1. business + service (must be active) — 1 query
   2. eligible employees: active **and** assigned to the service (optionally the one requested) — 1 query
   3. working hours, breaks for those employees — 2 queries (`WHERE employee_id = ANY(:ids)`)
   4. exceptions overlapping the range (employee + business-wide) — 1 query
   5. active appointments (`PENDING`/`CONFIRMED`) overlapping the UTC window — 1 query
2. **Compute (pure Python, no I/O — unit-testable):** for each employee and date, build effective
   intervals (§5), subtract busy intervals `[start_at, blocked_until)`, then emit candidate start
   times aligned to `slot_interval_minutes` (in local time) such that
   `[start, start + duration + buffer)` fits entirely inside a free interval.
3. **Filter by booking window:** `start >= now + booking_min_notice_minutes` and
   `start <= now + booking_max_advance_days`.
4. **Result:** for a specific employee → list of slots. For "any employee" → union of slots, each
   with the list of employees able to take it (used for auto-assignment).

Availability results may be **cached** (short TTL, see ENGINEERING_DECISIONS.md), but booking never
trusts the cache.

## 7. Appointment booking — *Implemented* (`app/modules/appointments/service.py::book` → shared core `_place`)
Request: `business_id`, `service_id`, `start_at` (UTC instant, must match a slot boundary),
optional `employee_id`, optional `customer_note`, header `Idempotency-Key`.

1. **Idempotency check** (see ENGINEERING_DECISIONS.md §Idempotency).
2. Begin transaction.
3. Load business (`ACTIVE`), service (`is_active`, belongs to business) → `422`/`404` otherwise.
4. Compute `end_at = start_at + duration`, `blocked_until = end_at + buffer`.
5. Validate the booking window (min notice, max advance) → `422 OUTSIDE_BOOKING_WINDOW`.
6. Resolve candidate employees:
   - specific employee: must be active and assigned to the service → `422 EMPLOYEE_NOT_ELIGIBLE`;
   - automatic: all active employees assigned to the service.
7. For each candidate, validate the interval lies within their effective schedule (§5) using
   **fresh database state** (same pure functions as availability). Specific employee failing →
   `422 OUTSIDE_WORKING_HOURS` (covers breaks, days off, holidays).
8. Get or create the business-scoped `customers` row for the current user (name/email from profile).
9. `INSERT` the appointment with status `CONFIRMED` if `auto_confirm_bookings`, else `PENDING`,
   with price/currency snapshots.
   - The exclusion constraint is the final authority: on `23P01` → `409 SLOT_UNAVAILABLE`.
10. Insert `appointment_events(CREATED)` and a `BOOKING_CONFIRMATION` notification row.
11. Store the idempotency record (same transaction), commit.
12. After commit: enqueue notification task, bump the business availability cache version, log
    `appointment.created`.

### 7a. Walk-in customers and booking on behalf — *Implemented* (`book_on_behalf`, `customers/service.py::create_customer`; tests `test_staff_booking.py`)
- `POST /businesses/{id}/customers` (STAFF+) creates a customer record without an account. Email
  is optional, lower-cased, unique per business (`409 CUSTOMER_EXISTS`). If that person later
  registers with the same email and books online, their account is linked to this record (§7 step 8).
- `POST /businesses/{id}/appointments` (STAFF+) books for an existing customer record of the
  business (other business's customer → `404`). Same steps as §7, except:
  - status is always `CONFIRMED` (the business made it), regardless of `auto_confirm_bookings`;
  - the online minimum notice does not apply (a walk-in can be booked into the next slot), but the
    start must still be in the future, on the slot grid and within the maximum advance;
  - **STAFF** may only book into their own calendar (`employee_id` defaults to, and must be,
    their own employee record → otherwise `403`), consistent with "STAFF manage own appointments
    only". ADMIN+ may choose any employee or automatic assignment.
  - The `CREATED` event records `on_behalf: true`; `booked_by_user_id` is the member.
  - Optional `Idempotency-Key` (scope separate from customer booking).
- `GET /businesses/{id}/availability` (STAFF+) returns slots for this kind of booking: same engine
  and parameters as the public endpoint, but without the minimum notice (from now on), and not
  cached (staff need exact, current data). The dashboard "New booking" panel uses it, so the
  slots it offers are exactly what the booking accepts.
  - The booking email goes to the customer's email if there is one.

### Automatic employee assignment
- Candidates = eligible employees whose schedule covers the interval (step 7).
- Ordering (load balancing, deterministic): fewest active appointments on that local date, then
  employee id.
- Try each candidate inside a **SAVEPOINT** (`session.begin_nested()`); on `23P01` roll back to the
  savepoint and try the next. If all fail → `409 SLOT_UNAVAILABLE`.
- Because the final decision is made by the constraint, two concurrent auto-assigned requests for the
  same slot correctly end up with two different employees (or one `409` if only one is free).

## 8. Status transitions — *Implemented* (`TRANSITIONS` table in `appointments/service.py`)

```
PENDING   ──confirm──▶ CONFIRMED ──complete──▶ COMPLETED
   │                       │ └────no-show────▶ NO_SHOW
   └──────cancel──────┐    └──cancel──┐
                      ▼               ▼
                   CANCELLED      CANCELLED
```

| From | Allowed to | Who | Extra rules |
|---|---|---|---|
| PENDING | CONFIRMED | STAFF (own) / ADMIN+ | |
| PENDING, CONFIRMED | CANCELLED | customer (own), STAFF (own), ADMIN+ | customers only until `cancellation_notice_minutes` before start |
| CONFIRMED | COMPLETED, NO_SHOW | STAFF (own) / ADMIN+ | only after `start_at` |
| CANCELLED, COMPLETED, NO_SHOW | — | — | terminal |

Implemented as a single transition table in the appointments domain; invalid transitions →
`409 INVALID_STATUS_TRANSITION`. Every transition is recorded in `appointment_events` in the same
transaction. Status updates lock the row (`SELECT ... FOR UPDATE`) to serialize concurrent changes.

## 9. Cancellation — *Implemented*
1. Lock appointment row; check permission and transition.
2. Set `CANCELLED`, `cancelled_at`, `cancelled_by`, `cancellation_reason`.
3. If a `SUCCEEDED` payment exists → simulated refund in the same transaction (`REFUNDED`,
   event `REFUNDED` after `CANCELLED`). *Implemented* — also for the system's stale-PENDING expiry.
4. Insert event + `CANCELLATION` notification; commit; enqueue; bump availability cache version.

## 10. Rescheduling — *Implemented except notification (Phase 5)*. Duration, buffer and price stay as booked; automatic reassignment on reschedule is not offered (same employee unless `employee_id` is given)
Implemented as an **in-place update** of the same appointment (history is kept in `appointment_events`),
so references (payments, notifications) remain valid.
1. Lock row; must be `PENDING`/`CONFIRMED`; customer must be before the cancellation notice cutoff.
2. Validate new `start_at` exactly like booking steps 4–7 (same employee by default; optional
   `employee_id` or automatic reassignment).
3. `UPDATE start_at, end_at, blocked_until[, employee_id]` — the exclusion constraint re-checks the
   new range (the row's own old range doesn't conflict with itself because it is the same row).
4. Event `RESCHEDULED` with old/new times + `RESCHEDULE` notification; commit.
5. The reminder `dedupe_key` includes `start_at`, so a rescheduled appointment gets a fresh reminder.

## 11. Simulated payments — *Implemented* (`app/modules/payments/`; tests `test_payments.py`, concurrency in `test_booking_concurrency.py`)
- `POST /payments` with `appointment_id` and a test `card_token`:
  `tok_success` → `SUCCEEDED`; `tok_decline` → `FAILED` (`card_declined`); anything else → `422`.
- Amount = appointment price snapshot (client cannot choose the amount).
- One transaction: lock the appointment row (`FOR UPDATE`), verify it is payable
  (not `CANCELLED`/`NO_SHOW`, not already paid), insert payment, insert event.
  The partial unique index on `(appointment_id) WHERE status='SUCCEEDED'` is the hard guarantee
  against double charging.
- Refund (ADMIN+): lock payment row, `SUCCEEDED → REFUNDED`, event; anything else → `409`.
- Failed payments are recorded (history) and do not change appointment status. The API answers
  `402 CARD_DECLINED` with `details.payment_id`; the failed row is committed before the error.
- Payable statuses: PENDING, CONFIRMED, COMPLETED (pay before or after the visit); otherwise
  `409 NOT_PAYABLE`. Who: the owning customer or any member of the business.
- Optional `Idempotency-Key` (same mechanism as booking). A declined attempt does not consume the
  key; only a successful payment is replayed.
- A refunded appointment can be paid again (the unique index only covers `SUCCEEDED`).

## 12. Notifications — *Implemented* (`app/modules/notifications/`, `appointments/notifications.py`; tests `test_notifications.py`)
1. Business operations insert a `notifications` row (status `PENDING`, unique `dedupe_key`) **in the
   same transaction** as the change — the notification exists iff the change committed.
2. After commit, `send_notification.delay(notification_id)` is enqueued.
3. The task claims the row with `SELECT ... FOR UPDATE SKIP LOCKED WHERE status='PENDING'`; if no row
   is returned it was already sent or is being processed → exit (duplicate execution is harmless).
4. Send via the configured email backend; on success `SENT`, `sent_at`.
5. On error: `attempts += 1`, `last_error` (sanitized: exception class + message);
   **`scheduled_for` moves forward with exponential backoff** (1, 2, 4, 8 min) and the sweeper
   retries it — retry state lives in the row, not in a Celery countdown that a lost message would
   forget. After 5 attempts → `FAILED` (visible for inspection, can be re-queued manually).
6. A periodic **sweeper** (every minute) re-enqueues due `PENDING` rows created more than a minute ago (covers a crash between
   commit and enqueue, or a lost broker message).
7. **Reminders:** a periodic task finds active appointments starting in the next 24 h and inserts
   `REMINDER` notifications with `dedupe_key = reminder:{id}:{start_at}` using
   `INSERT ... ON CONFLICT DO NOTHING` — running the job twice never creates two reminders.

Emails sent: booking received/confirmed (on booking, and when staff confirm a PENDING booking),
cancellation (customer, business or system), reschedule, reminder (24 h ahead), invitation.
Walk-in customers without an email get none. Payload values are rendered at creation (times in
the business timezone), so delivery needs no other tables. The invitation payload holds the accept
link with the one-time token only until it is sent, then the link is replaced.

Delivery is **at-least-once**: a crash after the email is handed to the provider but before the row
is marked `SENT` can cause a duplicate email. This is documented and accepted; the notification id is
sent as the message identifier so a real provider could de-duplicate.

## 13. Scheduled appointment processing — *Implemented* (`appointments/service.py::expire_stale_pending`, `queue_reminders`)
- Stale `PENDING` appointments whose `start_at` has passed without confirmation → `CANCELLED`
  (`cancelled_by = SYSTEM`, reason `not_confirmed`). Runs periodically, idempotent by its `WHERE` clause.
- Appointments are **not** auto-completed; completion/no-show is a staff decision.

## 14. Assumptions (to revisit if requirements change)
- An appointment must fit within one local day's working interval (no bookings across midnight).
- A specific-employee booking whose schedule fits but whose slot is taken returns `409
  SLOT_UNAVAILABLE`; one outside their schedule returns `422 OUTSIDE_WORKING_HOURS`.
- Customer records are linked by user id; a staff-created record with the same email (Phase 6) is
  linked to the user on their first booking.
- Booking requires an account; there is no guest checkout.
- Overnight shifts (crossing midnight) are not supported.
- Buffer time is applied after a service only.
- One employee performs one appointment at a time (no group classes / capacity > 1).
- Prices are in the business's single currency; no tax handling.
- Business hard-deletion is not supported (deactivate instead).

# Database Design

> **Status:** each table heading shows `[✔ migration]` once implemented or `[Phase n]` while planned.
> Keep this document in sync with the SQLAlchemy models (`backend/app/modules/*/models.py`) and
> Alembic migrations, and update the ER diagram in
> [../PROJECT_CONTEXT.md](../PROJECT_CONTEXT.md#4-database-design).
> Full crow's foot ERD with every column: [diagrams/erd.drawio.png](diagrams/erd.drawio.png),
> regenerated from the live schema with `scripts/diagrams/build.sh erd`.

## 1. Conventions

| Concern | Convention | Reason |
|---|---|---|
| Primary keys | `UUID`, default `gen_random_uuid()` | IDs appear in URLs of a multi-tenant API; UUIDs are not enumerable and leak no row counts. Trade-off: larger and less index-local than `BIGINT`; acceptable at portfolio scale. |
| Timestamps | `TIMESTAMPTZ`, stored as UTC instants. `created_at` / `updated_at` default `now()` | One unambiguous representation of an instant. Business-local times are derived using the business timezone. |
| Local schedule times | `TIME` (no zone) + ISO weekday / `DATE` | Working hours are *wall-clock rules* ("Mon 09:00–17:00 local"), not instants. They are converted to UTC per date during availability calculation, which handles DST correctly. |
| Timezone | `businesses.timezone` — IANA name (e.g. `Asia/Phnom_Penh`), validated against `zoneinfo` | Offsets alone cannot express DST rules. |
| Money | `NUMERIC(10,2)` + `CHAR(3)` ISO 4217 currency | Exact decimal arithmetic; never floating point. API serializes money as decimal strings. |
| Enumerations | `VARCHAR` + `CHECK` constraint (SQLAlchemy `Enum(native_enum=False, create_constraint=True)`) | Same integrity as native enums, but adding a value is a simple constraint change instead of `ALTER TYPE`. |
| Emails | Normalized to lower case in the application before storage; unique index on the column | Avoids the `citext` extension while still guaranteeing case-insensitive uniqueness. |
| Weekdays | `SMALLINT` 1–7, ISO (1 = Monday), matches Python `date.isoweekday()` | |
| Naming | snake_case, plural table names; constraint names follow a SQLAlchemy `naming_convention` so Alembic migrations are deterministic | |
| Extensions | `btree_gist` (needed for the appointment exclusion constraint) — migration `0001` | |

### Cascade policy

- **Configuration data** owned by a parent (memberships, schedules, service assignments) → `ON DELETE CASCADE` from that parent.
- **Transactional / historical records** (appointments, payments) → `ON DELETE RESTRICT`. Businesses, employees and services are *deactivated*, never hard-deleted through the API, so history is preserved.
- **Optional actor references** (`*_user_id` on audit-style columns, `customers.user_id`, `employees.user_id`) → `ON DELETE SET NULL`.

### Tenant integrity at the database level

Tables that belong to a business carry `business_id`. Where a row references two business-owned
entities (e.g. an appointment referencing an employee *and* a service), **composite foreign keys**
`(employee_id, business_id) → employees(id, business_id)` are used. This makes it impossible — even
through a bug in application code — to create an appointment whose employee belongs to business A
and whose service belongs to business B. Each referenced table therefore has a
`UNIQUE (id, business_id)` constraint.

## 2. Tables

Phase in brackets = when the table is planned to be introduced.

### users  [✔ 0002]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| email | varchar(320) | lower-cased, **UNIQUE** |
| password_hash | varchar(255) | Argon2id hash; never the plaintext |
| full_name | varchar(200) | |
| phone | varchar(32) null | |
| is_active | bool default true | |
| created_at, updated_at | timestamptz | |

### refresh_tokens  [✔ 0002] *(additional table)*
Opaque refresh tokens are stored **hashed** so a database leak does not leak usable tokens.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users CASCADE | |
| token_hash | char(64) | SHA-256 of the token, **UNIQUE** (lookup on refresh) |
| family_id | uuid | all tokens produced by rotation from one login share a family; indexed for reuse-detection revocation |
| expires_at | timestamptz | |
| revoked_at | timestamptz null | |
| replaced_by_id | uuid null FK → refresh_tokens | rotation chain |
| created_at | timestamptz | |

Indexes: `UNIQUE(token_hash)`, `(user_id)`, `(family_id)`.

### businesses  [✔ 0002]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| name | varchar(200) | |
| slug | varchar(100) | **UNIQUE**, URL-friendly |
| description | text null | |
| address_line1, address_line2, city, region, postal_code, country | varchar | country = ISO 3166-1 alpha-2 |
| phone, email, website | varchar null | contact information |
| timezone | varchar(64) | IANA name |
| currency | char(3) default 'USD' | |
| status | varchar CHECK in (`ACTIVE`, `INACTIVE`) | only `ACTIVE` businesses are publicly visible / bookable |
| *(checks)* | | `currency ~ '^[A-Z]{3}$'` plus the range checks listed per column |
| booking_min_notice_minutes | int default 60, CHECK ≥ 0 | |
| booking_max_advance_days | int default 60, CHECK 1–365 | |
| slot_interval_minutes | int default 15, CHECK in (5,10,15,20,30,60) | granularity of offered start times |
| cancellation_notice_minutes | int default 120, CHECK ≥ 0 | customers cannot cancel/reschedule later than this before start |
| auto_confirm_bookings | bool default true | true → new bookings are `CONFIRMED`, false → `PENDING` |
| created_at, updated_at | timestamptz | |

### business_members  [✔ 0002]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses CASCADE | |
| user_id | uuid FK → users CASCADE | |
| role | varchar CHECK in (`OWNER`, `ADMIN`, `STAFF`) | |
| created_at | timestamptz | |

Constraints / indexes: `UNIQUE(business_id, user_id)` — one role per user per business; also the
index used by **every** authorization check. `(user_id)` — "businesses I belong to".

### business_invitations  [✔ 0003] *(additional table)*
Needed because invitations have their own lifecycle (pending → accepted / revoked / expired) and the
invitee may not have an account yet.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses CASCADE | |
| email | varchar(320) | lower-cased |
| role | varchar CHECK in (`ADMIN`, `STAFF`) (`ck_business_invitations_invitable_role`) | owners cannot be invited |
| employee_id | uuid null | links the accepting user to an existing employee record; composite FK `(employee_id, business_id)` |
| token_hash | char(64) **UNIQUE** | |
| invited_by_user_id | uuid FK → users SET NULL | |
| expires_at, accepted_at, revoked_at | timestamptz | |
| created_at | timestamptz | |

Partial unique index: `(business_id, email) WHERE accepted_at IS NULL AND revoked_at IS NULL` — at most one open invitation per email per business.

### employees  [✔ 0003]
An employee is a *bookable resource*. It may or may not be linked to a user account (a barber who
never logs in is still bookable).

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses RESTRICT | |
| user_id | uuid null FK → users SET NULL | |
| display_name | varchar(200) | |
| email, phone | varchar null | |
| bio | text null | |
| is_active | bool default true | inactive employees are not bookable |
| created_at, updated_at | timestamptz | |

Constraints: `UNIQUE(id, business_id)` (composite FK target); partial `UNIQUE(business_id, user_id) WHERE user_id IS NOT NULL` (one profile per member). Index `(business_id)` — list employees of a business.

### services  [✔ 0003]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses RESTRICT | |
| name | varchar(200) | |
| description | text null | |
| duration_minutes | int CHECK 5–1440 | |
| buffer_minutes | int default 0, CHECK 0–240 | cleanup/preparation time **after** the service |
| price | numeric(10,2) CHECK ≥ 0 | currency comes from the business |
| is_active | bool default true | |
| created_at, updated_at | timestamptz | |

Constraints: `UNIQUE(id, business_id)`; `UNIQUE(business_id, name)` — also serves "services of a business" lookups (leading column `business_id`).

### employee_services  [✔ 0003]
| Column | Type | Notes |
|---|---|---|
| employee_id | uuid | PK part; composite FK `(employee_id, business_id)` → employees CASCADE |
| service_id | uuid | PK part; composite FK `(service_id, business_id)` → services CASCADE |
| business_id | uuid | guarantees both sides belong to the same business |

Indexes: PK `(employee_id, service_id)` serves "services of an employee"; `(service_id)` serves "eligible employees for a service" (the availability and auto-assignment hot path).

### employee_working_hours  [✔ 0003]
Recurring weekly hours. Multiple rows per weekday allow split shifts.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| employee_id | uuid FK → employees CASCADE | |
| weekday | smallint CHECK 1–7 | |
| start_time, end_time | time | CHECK `start_time < end_time` (overnight shifts not supported — see assumptions) |

Index `(employee_id, weekday)`. Non-overlap of ranges on the same weekday is validated in the API schema (the set is replaced atomically under a row lock on the employee — see BUSINESS_LOGIC.md). A DB-level exclusion constraint would need a custom `timerange` type; judged not worth it for configuration data edited only through one code path.

### employee_breaks  [✔ 0003]
Recurring weekly breaks (e.g. lunch). Same shape and constraints as working hours. Index `(employee_id, weekday)`.

### availability_exceptions  [✔ 0003]
Date-based overrides: days off, holidays, vacations, temporary schedule changes.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses CASCADE | |
| employee_id | uuid null | NULL = applies to the whole business (holiday / closure). Composite FK `(employee_id, business_id)` CASCADE |
| kind | varchar CHECK in (`UNAVAILABLE`, `CUSTOM_HOURS`) | |
| start_date, end_date | date | inclusive, business-local; CHECK `start_date <= end_date` |
| start_time, end_time | time null | both NULL = whole day; CHECK both-or-neither and `start_time < end_time` |
| reason | varchar(200) null | |
| created_at | timestamptz | |

Additional CHECKs: `kind = 'CUSTOM_HOURS'` requires times and a non-NULL `employee_id` (business-wide rows may only be `UNAVAILABLE`).
Index `(business_id, start_date, end_date)` — serves the per-business date-range listing; to be re-validated with `EXPLAIN ANALYZE` in Phase 5 (tables are small per business, so it may turn out unnecessary).

### customers  [✔ 0004]
Business-scoped customer records. The same person booking at two businesses has two customer rows —
each business owns its own customer data (notes, history), which is the isolation requirement.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses RESTRICT | |
| user_id | uuid null FK → users SET NULL | NULL for walk-in customers created by staff |
| full_name | varchar(200) | |
| email | varchar(320) null | lower-cased |
| phone | varchar(32) null | |
| notes | text null | internal, visible to business members only |
| created_at, updated_at | timestamptz | |

Constraints: `UNIQUE(id, business_id)`; partial `UNIQUE(business_id, user_id) WHERE user_id IS NOT NULL`; partial `UNIQUE(business_id, email) WHERE email IS NOT NULL`. Index `(user_id)` — "my appointments" for a logged-in customer across businesses.
Index `(business_id, full_name)` (migration `0007`) serves listing/searching a business's customers ordered by name — added after `EXPLAIN ANALYZE` (§Index verification). A trigram (`pg_trgm`) index for `ILIKE '%q%'` is **not** added: the scan is already bounded to one business's customers.

### appointments  [✔ 0004]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses RESTRICT | |
| employee_id | uuid | composite FK `(employee_id, business_id)` RESTRICT |
| service_id | uuid | composite FK `(service_id, business_id)` RESTRICT |
| customer_id | uuid | composite FK `(customer_id, business_id)` RESTRICT |
| booked_by_user_id | uuid null FK → users SET NULL | who created it (customer or staff) |
| start_at | timestamptz | UTC instant |
| end_at | timestamptz | `start_at + duration`; CHECK `end_at > start_at` |
| blocked_until | timestamptz | `end_at + buffer`; CHECK `blocked_until >= end_at`. The employee is unavailable on `[start_at, blocked_until)` |
| status | varchar CHECK in (`PENDING`,`CONFIRMED`,`CANCELLED`,`COMPLETED`,`NO_SHOW`) | |
| price | numeric(10,2) | **snapshot** at booking time; later price changes don't rewrite history |
| currency | char(3) | snapshot |
| customer_note | text null | |
| cancellation_reason | varchar(500) null | |
| cancelled_by | varchar null CHECK in (`CUSTOMER`,`BUSINESS`,`SYSTEM`) | |
| cancelled_at | timestamptz null | |
| created_at, updated_at | timestamptz | |

#### The overlap constraint (core integrity guarantee)

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;

ALTER TABLE appointments ADD CONSTRAINT appointments_no_overlap
  EXCLUDE USING gist (
    employee_id WITH =,
    tstzrange(start_at, blocked_until, '[)') WITH &&
  )
  WHERE (status IN ('PENDING', 'CONFIRMED'));
```

- **What it guarantees:** no two *active* (`PENDING`/`CONFIRMED`) appointments for the same employee
  can have intersecting `[start_at, blocked_until)` ranges. Half-open ranges mean back-to-back
  bookings (10:00–10:30 and 10:30–11:00) are allowed.
- **Why it works under concurrency:** exclusion constraints are enforced by the index. When two
  transactions insert conflicting rows concurrently, the second one **waits** for the first to
  commit or roll back, then either fails with SQLSTATE `23P01` (`exclusion_violation`) or proceeds.
  This holds at the default `READ COMMITTED` isolation level — no `SERIALIZABLE` retries, no
  application-level locks, and no race window between "check" and "insert". The same applies to
  `UPDATE` (rescheduling) and to status changes that re-activate a row.
- **Why the partial `WHERE`:** cancelled / completed / no-show appointments must not block the slot.
- **Why `blocked_until` instead of `end_at`:** buffer time must also be protected, otherwise two
  appointments could legally sit inside each other's cleanup window.
- **Application mapping:** `23P01` is translated into HTTP `409 Conflict` (`SLOT_UNAVAILABLE`); for
  automatic assignment it triggers a retry with the next candidate inside a SAVEPOINT.
- The GiST index backing the constraint also accelerates "busy intervals of employee X within a time
  window" queries used by availability calculation.

#### Indexes (created in `0004`; all confirmed in use — see §Index verification)
| Index | Serves |
|---|---|
| GiST `(employee_id, tstzrange(start_at, blocked_until))` partial | overlap constraint; employee busy-interval lookups |
| `(business_id, start_at)` | dashboard: today's/upcoming appointments, date-range filters, reports |
| `(customer_id, start_at)` | customer booking history (per business and, via `customers.user_id`, across businesses) |
| `(employee_id, start_at)` | staff "my appointments" lists ordered by time (GiST cannot serve ordered pagination) — candidate |
| `(start_at) WHERE status IN ('PENDING','CONFIRMED')` | reminder scheduling and stale-PENDING expiry jobs |

No standalone index on `status`: it has 5 values, so on its own it is not selective; it is used as a
filter on top of the indexes above or as a partial-index predicate.

### appointment_events  [✔ 0004]
Append-only audit trail of an appointment's lifecycle.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| appointment_id | uuid FK → appointments CASCADE | |
| event_type | varchar CHECK in (`CREATED`,`CONFIRMED`,`CANCELLED`,`RESCHEDULED`,`COMPLETED`,`NO_SHOW`,`PAYMENT_SUCCEEDED`,`PAYMENT_FAILED`,`REFUNDED`) | |
| from_status, to_status | varchar null | |
| actor_user_id | uuid null FK → users SET NULL | NULL = system |
| data | jsonb | e.g. `{"old_start_at": ..., "new_start_at": ...}` |
| created_at | timestamptz | |

Index `(appointment_id, created_at)`. `created_at` defaults to `clock_timestamp()` (not `now()`, which is
fixed per transaction) so several events written in one transaction keep their order.

### payments  [✔ 0008]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses RESTRICT | |
| appointment_id | uuid | composite FK `(appointment_id, business_id)` RESTRICT |
| amount | numeric(10,2) CHECK > 0 | |
| currency | char(3) | |
| status | varchar CHECK in (`SUCCEEDED`,`FAILED`,`REFUNDED`) | |
| method | varchar default `SIMULATED_CARD` | |
| failure_reason | varchar(100) null | e.g. `card_declined` |
| provider_reference | varchar(64) | simulated gateway transaction id |
| refunded_at | timestamptz null | |
| created_by_user_id | uuid null FK → users SET NULL | |
| created_at, updated_at | timestamptz | |

`appointments` gained `UNIQUE(id, business_id)` in `0008` as the composite-FK target.
Constraints: partial `UNIQUE(appointment_id) WHERE status = 'SUCCEEDED'` — an appointment can never be
charged twice, even under concurrent requests. Indexes: `(appointment_id)`, `(business_id, created_at)` — payment history and revenue reports.

### notifications  [✔ 0006]
Outbox-style table: the row is written in the same transaction as the business change, then delivered by Celery.

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| business_id | uuid FK → businesses CASCADE | |
| appointment_id | uuid null FK → appointments CASCADE | |
| type | varchar CHECK in (`BOOKING_CONFIRMATION`,`CANCELLATION`,`RESCHEDULE`,`REMINDER`,`INVITATION`) | |
| channel | varchar default `EMAIL` | |
| recipient | varchar(320) | |
| payload | jsonb | template variables (no secrets) |
| dedupe_key | varchar(200) **UNIQUE** | e.g. `reminder:{appointment_id}:{start_at}` — guarantees a logical notification is created once |
| status | varchar CHECK in (`PENDING`,`SENT`,`FAILED`) | `FAILED` = retries exhausted |
| attempts | int default 0 | |
| last_error | varchar(500) null | sanitized |
| scheduled_for | timestamptz | |
| sent_at | timestamptz null | |
| created_at, updated_at | timestamptz | |

Index: partial `(scheduled_for) WHERE status = 'PENDING'` — the sweeper's query.

### idempotency_records  [✔ 0005]
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| user_id | uuid FK → users CASCADE | keys are scoped per user |
| scope | varchar(100) | operation, e.g. `appointments.create` |
| key | varchar(255) | client-supplied `Idempotency-Key` |
| request_hash | char(64) | SHA-256 of the canonicalized request body |
| response_status | int null | NULL only inside the creating transaction |
| response_body | jsonb null | replayed verbatim |
| resource_id | uuid null | e.g. created appointment id |
| created_at | timestamptz | |
| expires_at | timestamptz | `created_at + 24h` |

Constraints: `UNIQUE(user_id, scope, key)`. Index `(expires_at)` for the cleanup job.

## Index verification (Phase 5)

Method: [`backend/scripts/explain_indexes.sql`](../backend/scripts/explain_indexes.sql) seeds, inside a
transaction that is rolled back, 50 businesses × 8 employees, 10 000 customers with accounts,
**584 000 appointments** (4 per employee per day over a year, realistic status mix) and 292 000
notifications; runs `ANALYZE`; then `EXPLAIN (ANALYZE, BUFFERS)` on the queries the application
issues. Run it with
`docker compose exec -T db psql -U bookease bookease -f - < backend/scripts/explain_indexes.sql`.

| # | Query (where in code) | Plan | Time |
|---|---|---|---|
| Q1 | dashboard list, one business, one week, page + count (`list_business_appointments`) | Index Scan / Index Only Scan `ix_appointments_business_id_start_at` | 0.8 / 0.6 ms |
| Q2 | customer history (`/customers/{id}/appointments`) | BitmapAnd of `ix_appointments_customer_id_start_at` and the business index | 2.4 ms |
| Q3 | my upcoming appointments, join via `customers.user_id` | `ix_customers_user_id` → `ix_appointments_customer_id_start_at` | 0.7 ms |
| Q4 | availability busy intervals (`load_busy`), 8 employees, 9-day window | **before:** GiST used for `employee_id` only, range checked as a filter (376 rows/employee) | **11.5 ms** |
| Q4b | same, rewritten with the constraint's own expression `tstzrange(start_at, blocked_until, '[)') && tstzrange(…)` | GiST `appointments_no_overlap` with the range in the *Index Cond* (32 rows/employee) | **0.4 ms** |
| Q5 | auto-assign load balancing, active per employee on one day | `ix_appointments_employee_id_start_at` | 2.2 ms |
| Q6 | reminders, active in next 24 h, all businesses | partial `ix_appointments_active_start_at` | 3.7 ms (1 601 rows) |
| Q7 | stale PENDING expiry, `FOR UPDATE SKIP LOCKED` | partial `ix_appointments_active_start_at` | 0.03 ms |
| Q8 | notification sweeper | partial `ix_notifications_pending_scheduled_for` (292k rows, only PENDING indexed) | 0.3 ms |
| Q9 | customer search within a business | **before:** Seq Scan over all customers | 0.9 ms (grows with *all* customers) |
| Q9b | same with `(business_id, full_name)` | Bitmap Index Scan on the new index | 0.4 ms |
| Q10 | staff "my appointments" by employee, ordered | `ix_appointments_employee_id_start_at` | 0.5 ms |

Findings and actions:
1. **Busy-interval query rewritten (Q4 → Q4b, ~28× faster).** A GiST index can only answer the
   time range if the query uses the *same expression* as the index. The original
   `start_at < end AND blocked_until > start` is logically equivalent but only `employee_id` was an
   index condition, so the cost grew with how far ahead an employee is booked. The `'[)'` bound
   must be a literal (a bind parameter would not match the index expression). Guarded by
   `test_query_plans.py`.
2. **Added `ix_customers_business_id_full_name`** (migration `0007`): without it customer search
   scans every business's customers.
3. Every appointment index is used by at least one query (no unused indexes). No standalone
   `status` index is needed: the partial indexes cover the status-driven jobs.
4. Q2 combines two indexes (2.4 ms); the business filter is redundant once the customer is known to
   belong to the business, but it is kept as a defence-in-depth tenancy guard — acceptable.

## 3. Migrations

- Alembic, one migration per logical schema change, autogenerate **reviewed by hand**
  (autogenerate does not detect exclusion constraints, partial-index predicates or extensions
  reliably — those are written explicitly with `op.execute` / `op.create_exclude_constraint`).
- Migrations must be reversible (`downgrade` implemented).
- The test suite builds its schema by running migrations (not `metadata.create_all`), so migrations
  are tested on every run.

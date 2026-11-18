-- Index verification on realistic volumes (docs/DATABASE.md §Index verification).
-- Seeds data INSIDE a transaction, runs ANALYZE + EXPLAIN on the queries the app issues, then
-- ROLLS BACK: nothing is left behind. Run against the dev database:
--   docker compose exec -T db psql -U bookease bookease -f - < backend/scripts/explain_indexes.sql
\set ON_ERROR_STOP on
\timing off
BEGIN;

-- 50 businesses x 8 employees; 200 customers (with accounts) per business ----------------------
INSERT INTO businesses (name, slug, timezone)
SELECT 'Perf ' || b, 'perf-' || b || '-' || md5(random()::text), 'Asia/Phnom_Penh'
FROM generate_series(1, 50) b;
CREATE TEMP TABLE pb AS SELECT id, row_number() OVER (ORDER BY id) AS rn FROM businesses WHERE slug LIKE 'perf-%';

INSERT INTO services (business_id, name, duration_minutes, buffer_minutes, price)
SELECT id, 'Service', 45, 15, 20 FROM pb;

INSERT INTO employees (business_id, display_name)
SELECT pb.id, 'Employee ' || e FROM pb, generate_series(1, 8) e;
CREATE TEMP TABLE pe AS
SELECT e.id, e.business_id, row_number() OVER (PARTITION BY e.business_id ORDER BY e.id) AS rn
FROM employees e JOIN pb ON pb.id = e.business_id;

INSERT INTO users (email, password_hash, full_name)
SELECT 'perf' || pb.rn || '-' || c || '@example.com', 'x', 'Customer ' || pb.rn || '-' || c
FROM pb, generate_series(1, 200) c;
INSERT INTO customers (business_id, user_id, full_name, email)
SELECT pb.id, u.id, u.full_name, u.email
FROM pb JOIN users u ON u.email LIKE 'perf' || pb.rn || '-%@example.com';
CREATE TEMP TABLE pc AS
SELECT id, business_id, (row_number() OVER (PARTITION BY business_id ORDER BY id)) - 1 AS idx
FROM customers WHERE business_id IN (SELECT id FROM pb);
CREATE INDEX ON pc (business_id, idx);

-- 4 appointments per employee per day for a year around "now" (~584k rows) ----------------------
INSERT INTO appointments (business_id, employee_id, service_id, customer_id, start_at, end_at,
                          blocked_until, status, price, currency)
SELECT pe.business_id, pe.id, s.id, pc.id, t.start_at, t.start_at + interval '45 min',
       t.start_at + interval '60 min',
       CASE WHEN t.start_at < now()
            THEN (ARRAY['COMPLETED','COMPLETED','COMPLETED','CANCELLED','NO_SHOW'])[1 + n % 5]
            ELSE CASE WHEN n % 10 = 0 THEN 'PENDING' ELSE 'CONFIRMED' END END,
       20, 'USD'
FROM pe
JOIN services s ON s.business_id = pe.business_id
CROSS JOIN generate_series(0, 365 * 4 - 1) n
CROSS JOIN LATERAL (SELECT date_trunc('day', now()) - interval '270 days' + (n / 4) * interval '1 day'
                           + interval '2 hour' + (n % 4) * interval '2 hour' AS start_at) t
JOIN pc ON pc.business_id = pe.business_id AND pc.idx = (n * 7 + pe.rn) % 200;

-- Notifications: one per second appointment, nearly all SENT, a few PENDING ---------------------
INSERT INTO notifications (business_id, appointment_id, type, recipient, payload, dedupe_key,
                           status, scheduled_for, sent_at)
SELECT a.business_id, a.id, 'BOOKING_CONFIRMATION', 'x@example.com', '{}', 'perf:' || a.id,
       CASE WHEN row_number() OVER () % 1000 = 0 THEN 'PENDING' ELSE 'SENT' END,
       a.created_at, a.created_at
FROM appointments a WHERE a.business_id IN (SELECT id FROM pb) AND random() < 0.5;

ANALYZE businesses, employees, services, users, customers, appointments, notifications;

SELECT (SELECT count(*) FROM appointments) AS appointments,
       (SELECT count(*) FROM customers) AS customers,
       (SELECT count(*) FROM notifications) AS notifications;

SELECT pb.id AS biz FROM pb WHERE rn = 7 \gset
SELECT id AS emp FROM pe WHERE business_id = :'biz' AND rn = 3 \gset
SELECT id AS cust, user_id AS usr FROM customers WHERE business_id = :'biz' LIMIT 1 \gset

\echo '=== Q1 dashboard: business appointments for one week (page + count)'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT * FROM appointments WHERE business_id = :'biz'
  AND start_at >= now() AND start_at < now() + interval '7 days'
ORDER BY start_at, id LIMIT 25;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT count(*) FROM appointments WHERE business_id = :'biz'
  AND start_at >= now() AND start_at < now() + interval '7 days';

\echo '=== Q2 customer history (newest first)'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT * FROM appointments WHERE business_id = :'biz' AND customer_id = :'cust'
ORDER BY start_at DESC, id LIMIT 20;

\echo '=== Q3 my upcoming appointments (customer account, across businesses)'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT a.* FROM appointments a JOIN customers c ON c.id = a.customer_id
WHERE c.user_id = :'usr' AND a.start_at >= now()
ORDER BY a.start_at, a.id LIMIT 20;

\echo '=== Q4 availability: busy intervals of the business employees for 7 days'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT employee_id, start_at, blocked_until FROM appointments
WHERE employee_id IN (SELECT id FROM pe WHERE business_id = :'biz')
  AND status IN ('PENDING', 'CONFIRMED')
  AND start_at < now() + interval '8 days' AND blocked_until > now() - interval '1 day';

\echo '=== Q5 auto-assign: active appointments per employee on one day'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT employee_id, count(*) FROM appointments
WHERE employee_id IN (SELECT id FROM pe WHERE business_id = :'biz')
  AND status IN ('PENDING', 'CONFIRMED')
  AND start_at >= date_trunc('day', now()) + interval '2 days'
  AND start_at < date_trunc('day', now()) + interval '3 days'
GROUP BY employee_id;

\echo '=== Q6 reminders: active appointments in the next 24 h (all businesses)'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT id FROM appointments
WHERE status IN ('PENDING', 'CONFIRMED') AND start_at > now() AND start_at <= now() + interval '24 hours';

\echo '=== Q7 stale PENDING expiry'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT id FROM appointments WHERE status = 'PENDING' AND start_at <= now()
ORDER BY start_at LIMIT 200 FOR UPDATE SKIP LOCKED;

\echo '=== Q8 notification sweeper'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT id FROM notifications
WHERE status = 'PENDING' AND scheduled_for <= now() AND created_at <= now() - interval '1 minute'
ORDER BY scheduled_for LIMIT 500;

\echo '=== Q9 customer search within a business'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT * FROM customers WHERE business_id = :'biz'
  AND (full_name ILIKE '%7-1%' OR email ILIKE '%7-1%' OR phone ILIKE '%7-1%')
ORDER BY full_name, id LIMIT 20;

\echo '=== Q10 staff "my appointments" by employee, ordered'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT * FROM appointments WHERE business_id = :'biz' AND employee_id = :'emp' AND start_at >= now()
ORDER BY start_at, id LIMIT 25;

\echo '=== Q4b busy intervals using the exclusion-constraint expression (range operator)'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT employee_id, start_at, blocked_until FROM appointments
WHERE employee_id IN (SELECT id FROM pe WHERE business_id = :'biz')
  AND status IN ('PENDING', 'CONFIRMED')
  AND tstzrange(start_at, blocked_until, '[)')
      && tstzrange(now() - interval '1 day', now() + interval '8 days', '[)');

\echo '=== Q9b customer search with an index on (business_id, full_name)'
CREATE INDEX ix_customers_business_id_full_name ON customers (business_id, full_name);
ANALYZE customers;
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT * FROM customers WHERE business_id = :'biz'
  AND (full_name ILIKE '%7-1%' OR email ILIKE '%7-1%' OR phone ILIKE '%7-1%')
ORDER BY full_name, id LIMIT 20;
SET enable_seqscan = off;  -- what the plan becomes once the table is large
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF, SUMMARY ON)
SELECT * FROM customers WHERE business_id = :'biz'
  AND (full_name ILIKE '%7-1%' OR email ILIKE '%7-1%' OR phone ILIKE '%7-1%')
ORDER BY full_name, id LIMIT 20;
RESET enable_seqscan;

ROLLBACK;

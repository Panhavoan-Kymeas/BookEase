"""Guards the index usage verified with EXPLAIN ANALYZE (docs/DATABASE.md §Index verification).

Tables are tiny in tests, so sequential scans are disabled to see which index the planner *can*
use; the assertion is about the plan shape, not timings.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.modules.availability.service import busy_intervals_stmt


def explain(db: Session, sql: str) -> str:
    db.execute(text("SET LOCAL enable_seqscan = off"))
    return "\n".join(row[0] for row in db.execute(text("EXPLAIN " + sql)))


def test_busy_interval_query_uses_the_exclusion_index_for_the_time_range(db_session: Session):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    stmt = busy_intervals_stmt([uuid4(), uuid4()], start, start + timedelta(days=7))
    sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    plan = explain(db_session, sql)
    assert "appointments_no_overlap" in plan
    index_cond = next(line for line in plan.splitlines() if "Index Cond" in line)
    assert "&&" in index_cond  # the range itself is answered by the index, not a filter


def test_customer_search_can_use_business_name_index(db_session: Session):
    plan = explain(
        db_session,
        "SELECT * FROM customers WHERE business_id = '00000000-0000-0000-0000-000000000001' "
        "ORDER BY full_name LIMIT 20",
    )
    assert "ix_customers_business_id_full_name" in plan

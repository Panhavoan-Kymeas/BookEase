"""Enable PostgreSQL extensions.

btree_gist lets a GiST index combine scalar equality (employee_id WITH =) with range overlap
(tstzrange WITH &&); it is required by the appointment exclusion constraint (Phase 4).

Revision ID: 0001
Revises:
Create Date: 2026-11-18
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS btree_gist")

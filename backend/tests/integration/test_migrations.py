from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, text

from app.db.models import Base
from tests.helpers import alembic_config


def test_database_is_at_latest_revision(engine: Engine, test_database_url: str):
    head = ScriptDirectory.from_config(alembic_config(test_database_url)).get_current_head()
    with engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == head


def test_btree_gist_extension_installed(engine: Engine):
    with engine.connect() as conn:
        installed = conn.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")
        ).scalar()
    assert installed == 1


def test_models_match_migrations(engine: Engine):
    """Fails if a model was changed without a corresponding migration."""
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_migrations_downgrade_and_upgrade_cleanly(engine: Engine, test_database_url: str):
    config = alembic_config(test_database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    test_database_is_at_latest_revision(engine, test_database_url)

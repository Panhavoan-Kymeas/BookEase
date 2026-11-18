"""Imports every ORM model so `Base.metadata` is complete (used by Alembic and tests).

Add an import here whenever a module defines new models.
"""

from app.core.database import Base

__all__ = ["Base"]

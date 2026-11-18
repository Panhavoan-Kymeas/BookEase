"""Imports every ORM model so `Base.metadata` is complete (used by Alembic and tests).

Add an import here whenever a module defines new models.
"""

from app.core.database import Base
from app.modules.auth.models import RefreshToken
from app.modules.businesses.models import Business, BusinessInvitation, BusinessMember
from app.modules.employees.models import Employee, EmployeeService
from app.modules.schedules.models import (
    AvailabilityException,
    EmployeeBreak,
    EmployeeWorkingHours,
)
from app.modules.service_catalog.models import Service
from app.modules.users.models import User

__all__ = [
    "AvailabilityException",
    "Base",
    "Business",
    "BusinessInvitation",
    "BusinessMember",
    "Employee",
    "EmployeeBreak",
    "EmployeeService",
    "EmployeeWorkingHours",
    "RefreshToken",
    "Service",
    "User",
]

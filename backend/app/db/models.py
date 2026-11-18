"""Imports every ORM model so `Base.metadata` is complete (used by Alembic and tests).

Add an import here whenever a module defines new models.
"""

from app.core.database import Base
from app.modules.appointments.models import Appointment, AppointmentEvent
from app.modules.auth.models import RefreshToken
from app.modules.businesses.models import Business, BusinessInvitation, BusinessMember
from app.modules.customers.models import Customer
from app.modules.employees.models import Employee, EmployeeService
from app.modules.idempotency.models import IdempotencyRecord
from app.modules.notifications.models import Notification
from app.modules.payments.models import Payment
from app.modules.schedules.models import (
    AvailabilityException,
    EmployeeBreak,
    EmployeeWorkingHours,
)
from app.modules.service_catalog.models import Service
from app.modules.users.models import User

__all__ = [
    "Appointment",
    "AppointmentEvent",
    "AvailabilityException",
    "Base",
    "Business",
    "BusinessInvitation",
    "BusinessMember",
    "Customer",
    "Employee",
    "EmployeeBreak",
    "EmployeeService",
    "EmployeeWorkingHours",
    "IdempotencyRecord",
    "Notification",
    "Payment",
    "RefreshToken",
    "Service",
    "User",
]

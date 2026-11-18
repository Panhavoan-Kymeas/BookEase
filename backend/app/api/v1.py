"""Aggregates all routers mounted under /api/v1."""

from fastapi import APIRouter

from app.api import health
from app.modules.appointments.router import business_router as business_appointments_router
from app.modules.appointments.router import router as appointments_router
from app.modules.auth.router import router as auth_router
from app.modules.availability.router import public_router as public_availability_router
from app.modules.availability.router import router as availability_router
from app.modules.businesses.router import invitations_router
from app.modules.businesses.router import public_router as public_business_router
from app.modules.businesses.router import router as business_router
from app.modules.customers.router import router as customers_router
from app.modules.employees.router import public_router as public_employee_router
from app.modules.employees.router import router as employee_router
from app.modules.payments.router import business_router as business_payments_router
from app.modules.payments.router import router as payments_router
from app.modules.reports.router import router as reports_router
from app.modules.schedules.router import router as schedule_router
from app.modules.service_catalog.router import public_router as public_service_router
from app.modules.service_catalog.router import router as service_router
from app.modules.users.router import router as users_router

api_router = APIRouter(prefix="/api/v1")
for router in (
    health.router,
    auth_router,
    users_router,
    business_router,
    invitations_router,
    employee_router,
    service_router,
    schedule_router,
    availability_router,
    appointments_router,
    business_appointments_router,
    customers_router,
    payments_router,
    business_payments_router,
    reports_router,
    public_business_router,
    public_service_router,
    public_employee_router,
    public_availability_router,
):
    api_router.include_router(router)

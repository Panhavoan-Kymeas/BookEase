import uuid

from fastapi import APIRouter, status

from app.api.deps import AdminContext, DbSession, StaffContext
from app.modules.businesses.service import get_public_business
from app.modules.employees import service
from app.modules.employees.schemas import (
    EmployeeCreate,
    EmployeePublic,
    EmployeeRead,
    EmployeeServicesUpdate,
    EmployeeUpdate,
)

router = APIRouter(prefix="/businesses/{business_id}/employees", tags=["employees"])
public_router = APIRouter(prefix="/public/businesses/{business_id}/employees", tags=["public"])


@router.get("", response_model=list[EmployeeRead])
def list_employees(ctx: StaffContext, db: DbSession):
    """All employees including inactive ones, with their assigned service ids."""
    return service.list_employees(db, ctx.business.id)


@router.post("", response_model=EmployeeRead, status_code=status.HTTP_201_CREATED)
def create_employee(data: EmployeeCreate, ctx: AdminContext, db: DbSession):
    return service.create_employee(db, ctx.business.id, data)


@router.get("/{employee_id}", response_model=EmployeeRead)
def get_employee(employee_id: uuid.UUID, ctx: StaffContext, db: DbSession):
    employee = service.get_employee(db, ctx.business.id, employee_id)
    return service.to_read(
        employee, service.service_ids_by_employee(db, [employee.id]).get(employee.id, [])
    )


@router.patch("/{employee_id}", response_model=EmployeeRead)
def update_employee(employee_id: uuid.UUID, data: EmployeeUpdate, ctx: AdminContext, db: DbSession):
    """Update details; set `is_active=false` to deactivate (no longer bookable)."""
    return service.update_employee(db, ctx.business.id, employee_id, data)


@router.put("/{employee_id}/services", response_model=EmployeeRead)
def set_services(
    employee_id: uuid.UUID, data: EmployeeServicesUpdate, ctx: AdminContext, db: DbSession
):
    """Replace the set of services this employee performs."""
    return service.set_employee_services(db, ctx.business.id, employee_id, data.service_ids)


@public_router.get("", response_model=list[EmployeePublic])
def list_public_employees(
    business_id: uuid.UUID, db: DbSession, service_id: uuid.UUID | None = None
):
    """Active employees, optionally only those who perform `service_id`."""
    get_public_business(db, business_id)
    return service.list_public_employees(db, business_id, service_id)

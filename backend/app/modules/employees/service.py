"""Employees (bookable resources) and their service assignments."""

import logging
import uuid
from collections import defaultdict

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import cache, clock
from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.businesses.models import BusinessMember
from app.modules.employees.models import Employee, EmployeeService
from app.modules.employees.schemas import EmployeeCreate, EmployeeRead, EmployeeUpdate
from app.modules.service_catalog.models import Service

logger = logging.getLogger(__name__)


def get_employee(
    db: Session, business_id: uuid.UUID, employee_id: uuid.UUID, *, for_update: bool = False
) -> Employee:
    """Tenant-scoped lookup: an employee of another business is indistinguishable from missing."""
    stmt = select(Employee).where(Employee.id == employee_id, Employee.business_id == business_id)
    if for_update:
        stmt = stmt.with_for_update()
    employee = db.scalar(stmt)
    if employee is None:
        raise NotFoundError("Employee not found.")
    return employee


def service_ids_by_employee(
    db: Session, employee_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """One query for any number of employees (avoids N+1 in list endpoints)."""
    result: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    if employee_ids:
        rows = db.execute(
            select(EmployeeService.employee_id, EmployeeService.service_id)
            .where(EmployeeService.employee_id.in_(employee_ids))
            .order_by(EmployeeService.service_id)
        )
        for employee_id, service_id in rows:
            result[employee_id].append(service_id)
    return result


def to_read(employee: Employee, service_ids: list[uuid.UUID]) -> EmployeeRead:
    return EmployeeRead.model_validate({**employee.__dict__, "service_ids": service_ids})


def list_employees(
    db: Session, business_id: uuid.UUID, include_inactive: bool = True
) -> list[EmployeeRead]:
    stmt = select(Employee).where(Employee.business_id == business_id)
    if not include_inactive:
        stmt = stmt.where(Employee.is_active.is_(True))
    employees = list(db.scalars(stmt.order_by(Employee.display_name, Employee.id)))
    services = service_ids_by_employee(db, [e.id for e in employees])
    return [to_read(e, services.get(e.id, [])) for e in employees]


def list_public_employees(
    db: Session, business_id: uuid.UUID, service_id: uuid.UUID | None
) -> list[Employee]:
    stmt = select(Employee).where(Employee.business_id == business_id, Employee.is_active.is_(True))
    if service_id is not None:
        stmt = stmt.join(EmployeeService, EmployeeService.employee_id == Employee.id).where(
            EmployeeService.service_id == service_id
        )
    return list(db.scalars(stmt.order_by(Employee.display_name, Employee.id)))


def create_employee(db: Session, business_id: uuid.UUID, data: EmployeeCreate) -> EmployeeRead:
    if data.user_id is not None:
        is_member = db.scalar(
            select(BusinessMember.id).where(
                BusinessMember.business_id == business_id, BusinessMember.user_id == data.user_id
            )
        )
        if is_member is None:
            raise BusinessRuleError(
                "Only members of this business can be linked to an employee.",
                code="USER_NOT_MEMBER",
            )
        if db.scalar(
            select(Employee.id).where(
                Employee.business_id == business_id, Employee.user_id == data.user_id
            )
        ):
            raise BusinessRuleError(
                "This member already has an employee profile.", code="EMPLOYEE_EXISTS"
            )
    employee = Employee(business_id=business_id, **data.model_dump())
    db.add(employee)
    cache.invalidate_availability(db, business_id)
    db.commit()
    logger.info(
        "employee.created", extra={"business_id": str(business_id), "employee_id": str(employee.id)}
    )
    return to_read(employee, [])


def update_employee(
    db: Session, business_id: uuid.UUID, employee_id: uuid.UUID, data: EmployeeUpdate
) -> EmployeeRead:
    employee = get_employee(db, business_id, employee_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(employee, field, value)
    cache.invalidate_availability(db, business_id)
    db.commit()
    result = to_read(employee, service_ids_by_employee(db, [employee.id]).get(employee.id, []))
    if data.is_active is False:
        from app.modules.appointments.models import ACTIVE_STATUSES, Appointment

        result.active_future_appointments = db.scalar(
            select(func.count()).where(
                Appointment.employee_id == employee.id,
                Appointment.status.in_(ACTIVE_STATUSES),
                Appointment.start_at >= clock.now(),
            )
        )
        logger.info(
            "employee.deactivated",
            extra={"employee_id": str(employee_id), "future": result.active_future_appointments},
        )
    return result


def set_employee_services(
    db: Session, business_id: uuid.UUID, employee_id: uuid.UUID, service_ids: list[uuid.UUID]
) -> EmployeeRead:
    """Replaces the assignment set atomically. Services must belong to the same business
    (also guaranteed by the composite foreign key)."""
    employee = get_employee(db, business_id, employee_id, for_update=True)
    wanted = set(service_ids)
    found = (
        set(
            db.scalars(
                select(Service.id).where(Service.business_id == business_id, Service.id.in_(wanted))
            )
        )
        if wanted
        else set()
    )
    if missing := wanted - found:
        raise BusinessRuleError(
            "Some services do not exist in this business.",
            code="UNKNOWN_SERVICES",
            details={"service_ids": sorted(map(str, missing))},
        )
    db.execute(delete(EmployeeService).where(EmployeeService.employee_id == employee.id))
    db.add_all(
        EmployeeService(employee_id=employee.id, service_id=sid, business_id=business_id)
        for sid in wanted
    )
    cache.invalidate_availability(db, business_id)
    db.commit()
    return to_read(employee, sorted(wanted))

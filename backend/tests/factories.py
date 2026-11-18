"""Plain factory functions that insert rows directly (faster than going through the API).

They `commit()`, which inside a test only releases a SAVEPOINT (see conftest): this keeps setup
data intact when the code under test rolls back its own transaction after an expected error.
"""

import itertools
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import clock
from app.core.security import create_access_token, hash_password
from app.modules.businesses.models import Business, BusinessMember, MemberRole
from app.modules.employees.models import Employee, EmployeeService
from app.modules.service_catalog.models import Service
from app.modules.users.models import User

DEFAULT_PASSWORD = "correct-horse-battery"
_counter = itertools.count(1)


def make_user(
    db: Session,
    *,
    email: str | None = None,
    password: str = DEFAULT_PASSWORD,
    full_name: str = "Test User",
    is_active: bool = True,
) -> User:
    n = next(_counter)
    user = User(
        email=(email or f"user{n}@example.com").lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        is_active=is_active,
    )
    db.add(user)
    db.commit()
    return user


def make_business(
    db: Session,
    *,
    owner: User | None = None,
    name: str | None = None,
    timezone: str = "UTC",
    **fields: object,
) -> Business:
    n = next(_counter)
    business = Business(
        id=uuid.uuid4(),
        name=name or f"Business {n}",
        slug=f"business-{n}-{uuid.uuid4().hex[:6]}",
        timezone=timezone,
        **fields,
    )
    db.add(business)
    db.commit()
    if owner is not None:
        add_member(db, business, owner, MemberRole.OWNER)
    return business


def add_member(db: Session, business: Business, user: User, role: MemberRole) -> BusinessMember:
    member = BusinessMember(business_id=business.id, user_id=user.id, role=role)
    db.add(member)
    db.commit()
    return member


def auth_headers(user: User) -> dict[str, str]:
    # PyJWT validates iat/exp against the real time, so tokens are always issued with the real
    # clock, even in tests that freeze `clock.now` for business rules.
    frozen = clock.now
    clock.now = lambda: datetime.now(UTC)
    try:
        token, _ = create_access_token(user.id)
    finally:
        clock.now = frozen
    return {"Authorization": f"Bearer {token}"}


def make_employee(
    db: Session,
    business: Business,
    *,
    user: User | None = None,
    display_name: str = "Employee",
    is_active: bool = True,
) -> Employee:
    employee = Employee(
        business_id=business.id,
        user_id=user.id if user else None,
        display_name=display_name,
        is_active=is_active,
    )
    db.add(employee)
    db.commit()
    return employee


def make_service(
    db: Session,
    business: Business,
    *,
    name: str | None = None,
    duration_minutes: int = 30,
    buffer_minutes: int = 0,
    price: str = "15.00",
    is_active: bool = True,
) -> Service:
    service = Service(
        business_id=business.id,
        name=name or f"Service {next(_counter)}",
        duration_minutes=duration_minutes,
        buffer_minutes=buffer_minutes,
        price=Decimal(price),
        is_active=is_active,
    )
    db.add(service)
    db.commit()
    return service


def assign(db: Session, employee: Employee, *services: Service) -> None:
    db.add_all(
        EmployeeService(employee_id=employee.id, service_id=s.id, business_id=employee.business_id)
        for s in services
    )
    db.commit()

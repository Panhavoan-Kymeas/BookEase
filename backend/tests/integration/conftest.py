from datetime import time

import pytest
from sqlalchemy.orm import Session

from app.modules.businesses.models import MemberRole
from app.modules.schedules.models import EmployeeBreak, EmployeeWorkingHours
from tests.factories import (
    add_member,
    assign,
    make_business,
    make_employee,
    make_service,
    make_user,
)


@pytest.fixture
def team(db_session: Session) -> dict:
    """A business with an owner, an admin, a staff member, plus an outsider."""
    owner, admin, staff, outsider = (make_user(db_session) for _ in range(4))
    business = make_business(db_session, owner=owner)
    add_member(db_session, business, admin, MemberRole.ADMIN)
    add_member(db_session, business, staff, MemberRole.STAFF)
    return {
        "business": business,
        "owner": owner,
        "admin": admin,
        "staff": staff,
        "outsider": outsider,
    }


@pytest.fixture
def shop(db_session: Session, team: dict):
    """Anna (STAFF user, Monday 9-17, lunch 12-13) and Ben (Monday 9-17) offer a 30 + 15 min
    service in a UTC business on a 30-minute grid; plus a customer account."""
    business = team["business"]
    business.slot_interval_minutes = 30
    service = make_service(
        db_session, business, duration_minutes=30, buffer_minutes=15, price="20.00"
    )
    anna = make_employee(db_session, business, user=team["staff"], display_name="Anna")
    ben = make_employee(db_session, business, display_name="Ben")
    for employee in (anna, ben):
        assign(db_session, employee, service)
        db_session.add(
            EmployeeWorkingHours(
                employee_id=employee.id, weekday=1, start_time=time(9), end_time=time(17)
            )
        )
    db_session.add(
        EmployeeBreak(employee_id=anna.id, weekday=1, start_time=time(12), end_time=time(13))
    )
    db_session.commit()
    return {
        **team,
        "service": service,
        "anna": anna,
        "ben": ben,
        "customer": make_user(db_session, full_name="Cara Customer"),
    }

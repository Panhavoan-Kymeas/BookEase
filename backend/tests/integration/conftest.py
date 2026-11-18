import pytest
from sqlalchemy.orm import Session

from app.modules.businesses.models import MemberRole
from tests.factories import add_member, make_business, make_user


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

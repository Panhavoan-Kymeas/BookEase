from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.modules.businesses import service as business_service
from app.modules.businesses.schemas import BusinessSummary, MyBusiness
from app.modules.users import service
from app.modules.users.schemas import PasswordChange, UserRead, UserUpdate

router = APIRouter(prefix="/users/me", tags=["users"])


@router.get("", response_model=UserRead)
def get_me(user: CurrentUser):
    return user


@router.patch("", response_model=UserRead)
def update_me(data: UserUpdate, user: CurrentUser, db: DbSession):
    return service.update_profile(db, user, data)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(data: PasswordChange, user: CurrentUser, db: DbSession) -> None:
    """Changes the password and revokes all refresh tokens (logs out other sessions)."""
    service.change_password(db, user, data)


@router.get("/businesses", response_model=list[MyBusiness])
def my_businesses(user: CurrentUser, db: DbSession):
    """Businesses the caller belongs to, with their role in each."""
    return [
        MyBusiness(business=BusinessSummary.model_validate(m.business), role=m.role)
        for m in business_service.list_my_businesses(db, user)
    ]

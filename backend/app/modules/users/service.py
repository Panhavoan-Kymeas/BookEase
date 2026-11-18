import logging

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.security import hash_password, verify_password
from app.modules.auth import service as auth_service
from app.modules.users.models import User
from app.modules.users.schemas import PasswordChange, UserUpdate

logger = logging.getLogger(__name__)


def update_profile(db: Session, user: User, data: UserUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)
    if "full_name" in changes and changes["full_name"] is None:
        raise BusinessRuleError("Full name cannot be empty.", code="VALIDATION_ERROR")
    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    return user


def change_password(db: Session, user: User, data: PasswordChange) -> None:
    if not verify_password(data.current_password, user.password_hash):
        raise BusinessRuleError("The current password is incorrect.", code="INVALID_PASSWORD")
    user.password_hash = hash_password(data.new_password)
    # A password change logs out every other session.
    auth_service.revoke_all_refresh_tokens(db, user.id)
    db.commit()
    logger.info("user.password_changed", extra={"user_id": str(user.id)})

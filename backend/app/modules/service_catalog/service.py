import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import cache
from app.core.errors import ConflictError, NotFoundError
from app.modules.service_catalog.models import Service
from app.modules.service_catalog.schemas import ServiceCreate, ServicePublic, ServiceUpdate

logger = logging.getLogger(__name__)


def _name_taken() -> ConflictError:
    return ConflictError("A service with this name already exists.", code="SERVICE_NAME_TAKEN")


def get_service(db: Session, business_id: uuid.UUID, service_id: uuid.UUID) -> Service:
    service = db.scalar(
        select(Service).where(Service.id == service_id, Service.business_id == business_id)
    )
    if service is None:
        raise NotFoundError("Service not found.")
    return service


def list_services(db: Session, business_id: uuid.UUID, active_only: bool = False) -> list[Service]:
    stmt = select(Service).where(Service.business_id == business_id)
    if active_only:
        stmt = stmt.where(Service.is_active.is_(True))
    return list(db.scalars(stmt.order_by(Service.name)))


def create_service(db: Session, business_id: uuid.UUID, data: ServiceCreate) -> Service:
    service = Service(business_id=business_id, **data.model_dump())
    db.add(service)
    cache.invalidate_availability(db, business_id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _name_taken() from exc
    logger.info(
        "service.created", extra={"business_id": str(business_id), "service_id": str(service.id)}
    )
    return service


def update_service(
    db: Session, business_id: uuid.UUID, service_id: uuid.UUID, data: ServiceUpdate
) -> Service:
    """Existing appointments keep their price/duration snapshots (Phase 4)."""
    service = get_service(db, business_id, service_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(service, field, value)
    cache.invalidate_availability(db, business_id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _name_taken() from exc
    return service


def list_public_services_cached(db: Session, business_id: uuid.UUID) -> list[dict]:  # type: ignore[type-arg]
    """Active services as JSON, cached 10 min; invalidated after commit of any service change."""
    return cache.cached_public(  # type: ignore[no-any-return]
        business_id,
        "services",
        cache.PUBLIC_TTL_SECONDS,
        lambda: [
            ServicePublic.model_validate(s).model_dump(mode="json")
            for s in list_services(db, business_id, active_only=True)
        ],
    )

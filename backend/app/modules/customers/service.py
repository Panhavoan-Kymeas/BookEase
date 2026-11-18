import uuid

from sqlalchemy import Select, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.pagination import PageParams, paginate
from app.modules.customers.models import Customer
from app.modules.customers.schemas import CustomerCreate, CustomerUpdate
from app.modules.users.models import User


def get_or_create_for_user(db: Session, business_id: uuid.UUID, user: User) -> Customer:
    """The business-scoped customer record of a user; links a staff-created record with the same
    email, otherwise creates one (inside a SAVEPOINT so a concurrent first booking can't fail)."""
    customer = db.scalar(
        select(Customer).where(Customer.business_id == business_id, Customer.user_id == user.id)
    )
    if customer is not None:
        return customer
    by_email = db.scalar(
        select(Customer)
        .where(
            Customer.business_id == business_id,
            Customer.email == user.email,
            Customer.user_id.is_(None),
        )
        .with_for_update()
    )
    if by_email is not None:
        by_email.user_id = user.id
        db.flush()
        return by_email
    try:
        with db.begin_nested():
            customer = Customer(
                business_id=business_id,
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                phone=user.phone,
            )
            db.add(customer)
    except IntegrityError:  # created concurrently by another booking of the same user
        customer = db.scalar(
            select(Customer).where(Customer.business_id == business_id, Customer.user_id == user.id)
        )
        if customer is None:
            raise
    return customer


def get_customer(db: Session, business_id: uuid.UUID, customer_id: uuid.UUID) -> Customer:
    customer = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.business_id == business_id)
    )
    if customer is None:
        raise NotFoundError("Customer not found.")
    return customer


def search_customers(
    db: Session, business_id: uuid.UUID, q: str | None, params: PageParams
) -> tuple[list[Customer], int]:
    stmt: Select = select(Customer).where(Customer.business_id == business_id)  # type: ignore[type-arg]
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                Customer.full_name.ilike(pattern, escape="\\"),
                Customer.email.ilike(pattern, escape="\\"),
                Customer.phone.ilike(pattern, escape="\\"),
            )
        )
    return paginate(db, stmt.order_by(Customer.full_name, Customer.id), params)


def update_customer(
    db: Session, business_id: uuid.UUID, customer_id: uuid.UUID, data: CustomerUpdate
) -> Customer:
    customer = get_customer(db, business_id, customer_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    db.commit()
    return customer


def create_customer(db: Session, business_id: uuid.UUID, data: CustomerCreate) -> Customer:
    customer = Customer(
        business_id=business_id,
        full_name=data.full_name.strip(),
        email=data.email.lower() if data.email else None,
        phone=data.phone,
        notes=data.notes,
    )
    try:
        with db.begin_nested():
            db.add(customer)
    except IntegrityError:  # partial unique (business_id, email)
        raise ConflictError(
            "A customer with this email already exists.", code="CUSTOMER_EXISTS"
        ) from None
    db.commit()
    return customer

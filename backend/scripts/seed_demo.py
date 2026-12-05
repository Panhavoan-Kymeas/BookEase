"""Demo data for trying BookEase locally: two businesses, staff, schedules and appointments.

    docker compose exec api python -m scripts.seed_demo            # create (skips if present)
    docker compose exec api python -m scripts.seed_demo --reset    # delete demo data, recreate

Every demo account uses the password printed at the end. Only demo rows are touched: everything
belongs to the demo users (emails ending in @demo.example.com) or the demo businesses (slugs
starting with "demo-"). Refuses to run in production.

Rows are inserted directly (like the test factories) because past appointments cannot be booked
through the API. The database constraints still apply: the overlap constraint rejects any
generated appointment that would double-book an employee, and those are simply skipped.
"""

import random
import secrets
import sys
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.modules.appointments.models import (
    Appointment,
    AppointmentEvent,
    AppointmentStatus,
    CancelledBy,
    EventType,
)
from app.modules.businesses.models import Business, BusinessMember, MemberRole
from app.modules.customers.models import Customer
from app.modules.employees.models import Employee, EmployeeService
from app.modules.notifications.models import Notification
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.schedules.models import (
    AvailabilityException,
    EmployeeBreak,
    EmployeeWorkingHours,
    ExceptionKind,
)
from app.modules.service_catalog.models import Service
from app.modules.users.models import User

PASSWORD = "demo-password-123"  # noqa: S105  # public demo password, documented
DOMAIN = "demo.example.com"
S = AppointmentStatus

USERS = {  # key: (email local part, full name)
    "owner": ("owner", "Sophea Chan"),
    "admin": ("admin", "Dara Kim"),
    "staff": ("anna", "Anna Lim"),
    "customer": ("customer", "Chris Novak"),
    "clinic": ("clinic", "Dr. Mealea Sok"),
}

BUSINESSES = [
    {
        "slug": "demo-riverside-hair",
        "name": "Riverside Hair Studio",
        "description": "Cuts, colour and beard care on the riverside. Walk-ins welcome.",
        "city": "Phnom Penh",
        "country": "KH",
        "address_line1": "12 Sisowath Quay",
        "phone": "+855 12 345 678",
        "timezone": "Asia/Phnom_Penh",
        "currency": "USD",
        "owner": "owner",
        "admins": ["admin"],
        "services": [  # name, minutes, buffer, price
            ("Haircut", 30, 10, "12.00"),
            ("Haircut & beard trim", 45, 10, "18.00"),
            ("Colour", 90, 15, "45.00"),
            ("Kids haircut", 20, 5, "8.00"),
        ],
        "employees": [  # name, linked user, service indexes, works Saturday
            ("Anna Lim", "staff", [0, 1, 2, 3], True),
            ("Ben Sok", None, [0, 1, 3], True),
            ("Chantha Ouk", None, [0, 2], False),
        ],
    },
    {
        "slug": "demo-lotus-wellness",
        "name": "Lotus Wellness Clinic",
        "description": "Physiotherapy and massage by licensed therapists.",
        "city": "Siem Reap",
        "country": "KH",
        "address_line1": "45 Pub Street",
        "timezone": "Asia/Phnom_Penh",
        "currency": "USD",
        "owner": "clinic",
        "admins": [],
        "auto_confirm_bookings": False,  # online bookings wait for confirmation
        "services": [
            ("Physiotherapy session", 60, 15, "35.00"),
            ("Sports massage", 60, 10, "30.00"),
            ("Initial assessment", 45, 15, "25.00"),
        ],
        "employees": [
            ("Mealea Sok", "clinic", [0, 2], False),
            ("Rith Chea", None, [0, 1], True),
        ],
    },
]

WALK_INS = [
    "Bopha Heng",
    "Visal Prak",
    "Linda Tran",
    "Marco Rossi",
    "Sreyneang Keo",
    "Tom Becker",
    "Nita Long",
    "Kosal Ly",
    "Emma Dubois",
    "Piseth Nhem",
]


def _user(db: Session, key: str) -> User:
    local, name = USERS[key]
    user = User(email=f"{local}@{DOMAIN}", password_hash=hash_password(PASSWORD), full_name=name)
    db.add(user)
    return user


def _reset(db: Session) -> None:
    biz = select(Business.id).where(Business.slug.like("demo-%"))
    for model in (Notification, Payment):
        db.execute(delete(model).where(model.business_id.in_(biz)))
    appts = select(Appointment.id).where(Appointment.business_id.in_(biz))
    db.execute(delete(AppointmentEvent).where(AppointmentEvent.appointment_id.in_(appts)))
    for model in (Appointment, AvailabilityException, Customer, EmployeeService):
        db.execute(delete(model).where(model.business_id.in_(biz)))
    emps = select(Employee.id).where(Employee.business_id.in_(biz))
    for model in (EmployeeWorkingHours, EmployeeBreak):
        db.execute(delete(model).where(model.employee_id.in_(emps)))
    for model in (Employee, Service, BusinessMember):
        db.execute(delete(model).where(model.business_id.in_(biz)))
    db.execute(delete(Business).where(Business.slug.like("demo-%")))
    db.execute(delete(User).where(User.email.like(f"%@{DOMAIN}")))
    db.commit()


def _schedule(db: Session, employee: Employee, saturday: bool) -> None:
    days = range(1, 7) if saturday else range(1, 6)  # ISO weekday, 1 = Monday
    for weekday in days:
        end = time(14) if weekday == 6 else time(18)
        db.add(
            EmployeeWorkingHours(
                employee_id=employee.id, weekday=weekday, start_time=time(9), end_time=end
            )
        )
        if weekday != 6:
            db.add(
                EmployeeBreak(
                    employee_id=employee.id, weekday=weekday, start_time=time(12), end_time=time(13)
                )
            )


def _works(day: date, saturday: bool, start: time, end: time) -> bool:
    weekday = day.isoweekday()
    if weekday == 7 or (weekday == 6 and not saturday):
        return False
    if weekday == 6:
        return end <= time(14)
    return end <= time(12) or start >= time(13)  # around the lunch break


def _appointments(
    db: Session,
    rng: random.Random,
    business: Business,
    staff: list[tuple],
    customers: list[Customer],
    member: User,
    today: date,
) -> int:
    tz = ZoneInfo(business.timezone)
    now = datetime.now(UTC)
    created = 0
    for offset in range(-21, 15):
        day = today + timedelta(days=offset)
        for employee, services, saturday in staff:
            for _ in range(rng.randint(2, 5)):
                service = rng.choice(services)
                start_local = datetime.combine(day, time(9), tz) + timedelta(
                    minutes=15 * rng.randint(0, 32)
                )
                end_local = start_local + timedelta(minutes=service.duration_minutes)
                if not _works(day, saturday, start_local.time(), end_local.time()):
                    continue
                start = start_local.astimezone(UTC)
                end = end_local.astimezone(UTC)
                if start < now:
                    status = rng.choices([S.COMPLETED, S.NO_SHOW, S.CANCELLED], [85, 5, 10])[0]
                else:
                    status = rng.choices([S.CONFIRMED, S.PENDING, S.CANCELLED], [75, 15, 10])[0]
                    if business.auto_confirm_bookings and status is S.PENDING:
                        status = S.CONFIRMED
                customer = rng.choice(customers)
                # Booked 1-10 days ahead (never in the future): realistic history and reports.
                booked_at = min(
                    start - timedelta(days=rng.randint(1, 10)),
                    now - timedelta(minutes=rng.randint(30, 6 * 24 * 60)),  # spread, not "now"
                )
                appointment = Appointment(
                    created_at=booked_at,
                    updated_at=booked_at,
                    id=uuid.uuid4(),
                    business_id=business.id,
                    employee_id=employee.id,
                    service_id=service.id,
                    customer_id=customer.id,
                    booked_by_user_id=customer.user_id or member.id,
                    start_at=start,
                    end_at=end,
                    blocked_until=end + timedelta(minutes=service.buffer_minutes),
                    status=status,
                    price=service.price,
                    currency=business.currency,
                )
                if status is S.CANCELLED:
                    appointment.cancelled_by = rng.choice(
                        [CancelledBy.CUSTOMER, CancelledBy.BUSINESS]
                    )
                    appointment.cancelled_at = booked_at + (min(start, now) - booked_at) / 2
                    appointment.cancellation_reason = "Schedule change"
                try:
                    with db.begin_nested():  # the overlap constraint rejects double bookings
                        db.add(appointment)
                        db.flush()
                except IntegrityError:
                    continue
                created += 1
                db.add(
                    AppointmentEvent(
                        appointment_id=appointment.id,
                        created_at=booked_at,
                        event_type=EventType.CREATED,
                        to_status=status.value,
                        actor_user_id=appointment.booked_by_user_id,
                    )
                )
                paid = status is S.COMPLETED and rng.random() < 0.7
                if paid or (status is S.CONFIRMED and rng.random() < 0.2):
                    paid_at = end if paid else booked_at  # at the visit, or prepaid online
                    db.add(
                        Payment(
                            created_at=paid_at,
                            updated_at=paid_at,
                            business_id=business.id,
                            appointment_id=appointment.id,
                            amount=service.price,
                            currency=business.currency,
                            status=PaymentStatus.SUCCEEDED,
                            provider_reference="sim_" + secrets.token_hex(12),
                            created_by_user_id=customer.user_id,
                        )
                    )
    return created


def seed(db: Session) -> None:
    rng = random.Random(42)  # noqa: S311  # demo data, not security: same data every run
    users = {key: _user(db, key) for key in USERS}
    db.flush()
    for spec in BUSINESSES:
        business = Business(
            slug=spec["slug"],
            name=spec["name"],
            description=spec["description"],
            city=spec["city"],
            country=spec["country"],
            address_line1=spec["address_line1"],
            phone=spec.get("phone"),
            timezone=spec["timezone"],
            currency=spec["currency"],
            auto_confirm_bookings=spec.get("auto_confirm_bookings", True),
        )
        db.add(business)
        db.flush()
        db.add(
            BusinessMember(
                business_id=business.id, user_id=users[spec["owner"]].id, role=MemberRole.OWNER
            )
        )
        for key in spec["admins"]:
            db.add(
                BusinessMember(
                    business_id=business.id, user_id=users[key].id, role=MemberRole.ADMIN
                )
            )
        services = [
            Service(
                business_id=business.id,
                name=name,
                duration_minutes=minutes,
                buffer_minutes=buffer,
                price=Decimal(price),
            )
            for name, minutes, buffer, price in spec["services"]
        ]
        db.add_all(services)
        db.flush()
        staff = []
        for name, user_key, service_idx, saturday in spec["employees"]:
            user = users[user_key] if user_key else None
            employee = Employee(
                business_id=business.id,
                display_name=name,
                user_id=user.id if user else None,
                email=user.email if user else None,
            )
            db.add(employee)
            db.flush()
            if user and user_key == "staff":
                db.add(
                    BusinessMember(business_id=business.id, user_id=user.id, role=MemberRole.STAFF)
                )
            for i in service_idx:
                db.add(
                    EmployeeService(
                        business_id=business.id, employee_id=employee.id, service_id=services[i].id
                    )
                )
            _schedule(db, employee, saturday)
            staff.append((employee, [services[i] for i in service_idx], saturday))

        today = datetime.now(ZoneInfo(business.timezone)).date()
        holiday = today + timedelta(days=30)
        db.add(
            AvailabilityException(
                business_id=business.id,
                kind=ExceptionKind.UNAVAILABLE,
                start_date=holiday,
                end_date=holiday,
                reason="Public holiday",
            )
        )
        customers = [
            Customer(
                business_id=business.id,
                full_name=name,
                phone=f"+855 9{rng.randint(1000000, 9999999)}",
            )
            for name in WALK_INS
        ]
        chris = users["customer"]
        customers.append(
            Customer(
                business_id=business.id,
                user_id=chris.id,
                full_name=chris.full_name,
                email=chris.email,
                notes="Prefers Anna. Allergic to some hair dyes.",
            )
        )
        db.add_all(customers)
        db.flush()
        member = users[spec["owner"]]
        count = _appointments(db, rng, business, staff, customers, member, today)
        print(
            f"  {business.name}: {len(services)} services, {len(staff)} employees, "
            f"{len(customers)} customers, {count} appointments"
        )
    db.commit()


def main() -> None:
    if get_settings().is_production:
        sys.exit("Refusing to seed demo data in production.")
    with SessionLocal() as db:
        exists = db.scalar(select(User.id).where(User.email.like(f"%@{DOMAIN}")).limit(1))
        if exists and "--reset" not in sys.argv:
            print("Demo data already present (use --reset to recreate it).")
        else:
            if exists:
                _reset(db)
            print("Seeding demo data:")
            seed(db)
    print(f"\nLog in with any of these (password: {PASSWORD}):")
    for key, (local, name) in USERS.items():
        print(f"  {local + '@' + DOMAIN:<28} {name:<16} {key}")


if __name__ == "__main__":
    main()

"""Plain-text email templates. Payload values were rendered to strings when the row was created
(times already in the business timezone), so delivery never needs to reload other tables."""

from app.modules.notifications.models import NotificationType

T = NotificationType

TEMPLATES: dict[NotificationType, tuple[str, str]] = {
    T.BOOKING_CONFIRMATION: (
        "{status_word}: {service} at {business}",
        "Hi {customer},\n\nYour appointment for {service} with {employee} at {business} on "
        "{when} is {status_lower}.\n\nManage it at {url}\n",
    ),
    T.CANCELLATION: (
        "Cancelled: {service} at {business}",
        "Hi {customer},\n\nYour appointment for {service} at {business} on {when} was cancelled."
        "{reason_line}\n\nBook again at {url}\n",
    ),
    T.RESCHEDULE: (
        "Rescheduled: {service} at {business}",
        "Hi {customer},\n\nYour appointment for {service} at {business} was moved to {when} "
        "with {employee}.\n\nManage it at {url}\n",
    ),
    T.REMINDER: (
        "Reminder: {service} at {business} on {when}",
        "Hi {customer},\n\nA reminder of your appointment for {service} with {employee} at "
        "{business} on {when}.\n\nManage it at {url}\n",
    ),
    T.INVITATION: (
        "You're invited to join {business} on BookEase",
        "Hi,\n\n{inviter} invited you to join {business} as {role}.\n\nAccept the invitation "
        "(valid until {expires}): {url}\n\nLog in or register with this email address first.\n",
    ),
}


def render(type_: NotificationType, payload: dict[str, str]) -> tuple[str, str]:
    subject, body = TEMPLATES[type_]
    return subject.format(**payload), body.format(**payload)

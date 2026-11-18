"""Single source of "now". Call `clock.now()` (module attribute) so tests can monkeypatch it."""

from datetime import UTC, datetime


def now() -> datetime:
    return datetime.now(UTC)

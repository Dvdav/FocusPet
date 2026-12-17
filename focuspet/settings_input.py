"""Parse user-entered settings independently of the desktop interface."""
from datetime import date, time


def parse_time(value: str) -> time:
    value = value.strip()
    if len(value) != 5 or value[2] != ":":
        raise ValueError("Use time in HH:MM format (for example 09:30).")
    try:
        return time.fromisoformat(value)
    except ValueError:
        raise ValueError("Enter a time from 00:00 to 23:59.") from None


def parse_optional_date(value: str) -> date | None:
    value = value.strip()
    if not value:
        return None
    try:
        day = date.fromisoformat(value)
    except ValueError:
        day = None
    if day is None or day.isoformat() != value:
        raise ValueError("Enter a valid one-off date in YYYY-MM-DD format.")
    return day

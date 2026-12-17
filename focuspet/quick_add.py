"""Offline grammar for explicit one-time reminders."""
from dataclasses import dataclass
from datetime import datetime, time, timedelta
import re

from .ports import Clock


@dataclass(frozen=True, slots=True)
class QuickReminder:
    title: str
    due: datetime


def parse_reminder(phrase: str, clock: Clock, lead: int = 0) -> QuickReminder:
    text = re.sub(r"^(?:remind me(?: about| to)?|напомни(?: мне)?(?: про)?)\s+", "",
                  phrase.strip(), flags=re.I)
    now = clock.now()
    relative = re.fullmatch(r"(.+?)\s+(?:in|через)\s+(?:(\d{1,4}|an?|один)\s+)?"
                            r"(minutes?|hours?|минут(?:а|у|ы)?|час(?:а|ов)?)", text, re.I)
    absolute = re.fullmatch(r"(.+?)\s+(today|tomorrow|сегодня|завтра)\s+(?:at|в)\s+(\d\d:\d\d)", text, re.I)
    if relative:
        title, count, unit = relative.groups()
        amount = int(count) if count and count.isdigit() else 1
        minutes = amount * (60 if unit.lower().startswith(("hour", "час")) else 1)
        due = now + timedelta(minutes=minutes)
    elif absolute:
        title, day, at = absolute.groups()
        date = clock.local_date(now) + timedelta(days=day.lower() in ("tomorrow", "завтра"))
        wall = time.fromisoformat(at)
        due = clock.resolve(date, wall)
        if due is None or any(clock.local_date(due + timedelta(minutes=m)) == date and
                              clock.local_time(due + timedelta(minutes=m)) == wall
                              for m in (-120, -60, -30, 30, 60, 120)):
            raise ValueError("This local time is skipped or repeated. Use a relative duration.")
    else:
        raise ValueError("Include a time, e.g. Meeting in 10 minutes or Встреча завтра в 09:00.")
    if not 0 <= lead <= 1440 or not 1 <= len(title.strip()) <= 80:
        raise ValueError("Use a title of 1–80 characters and a lead of 0–1440 minutes.")
    due -= timedelta(minutes=lead)
    if due <= now:
        raise ValueError("Choose a reminder time in the future.")
    return QuickReminder(title.strip(), due)

"""Local wall-clock schedules and UTC occurrence timestamps."""
from datetime import date, datetime, time, timezone


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)

    def local_date(self, instant: datetime) -> date:
        return instant.astimezone().date()

    def local_time(self, instant: datetime) -> time:
        return instant.astimezone().time()

    def resolve(self, day: date, at: time) -> datetime | None:
        local = datetime.combine(day, at)
        # datetime.astimezone handles the OS time zone for naive local times.
        utc = local.astimezone(timezone.utc)
        # Avoid firing a nonexistent wall-clock time during a spring-forward gap.
        if utc.astimezone().replace(tzinfo=None) != local:
            return None
        return utc

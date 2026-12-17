"""Domain objects: no UI, storage or operating-system dependencies."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from enum import Enum
from typing import Self
from uuid import uuid4

UTC = timezone.utc


class Status(str, Enum):
    QUEUED = "queued"
    PRESENTED = "presented"
    STARTED = "started"
    SNOOZED = "snoozed"
    DONE = "done"
    SKIPPED = "skipped"
    DISMISSED = "dismissed"
    EXPIRED = "expired"

    @property
    def terminal(self) -> bool:
        return self in {Status.DONE, Status.SKIPPED, Status.DISMISSED, Status.EXPIRED}


@dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int


@dataclass(frozen=True, slots=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    def contains(self, point: Point) -> bool:
        return self.left <= point.x < self.right and self.top <= point.y < self.bottom

    def clamp(self, point: Point, width: int = 0, height: int = 0) -> Point:
        return Point(
            max(self.left, min(point.x, max(self.left, self.right - width))),
            max(self.top, min(point.y, max(self.top, self.bottom - height))),
        )


@dataclass(frozen=True, slots=True)
class Target:
    """An optional application name and a manually calibrated fallback point."""
    application: str = ""
    anchor: Point | None = None

    def __post_init__(self) -> None:
        if len(self.application) > 80:
            raise ValueError("Application name must be at most 80 characters.")


@dataclass(frozen=True, slots=True)
class Schedule:
    at: time
    weekdays: frozenset[int] = frozenset(range(5))
    interval_minutes: int | None = None
    until: time | None = None
    once_on: date | None = None

    def __post_init__(self) -> None:
        for clock in (self.at, self.until):
            if clock is not None and (clock.tzinfo is not None or clock.second or clock.microsecond):
                raise ValueError("Use a local HH:MM schedule.")
        if self.once_on is None and (not self.weekdays or not self.weekdays <= frozenset(range(7))):
            raise ValueError("Select at least one valid weekday.")
        if self.interval_minutes is not None:
            if self.once_on is not None:
                raise ValueError("A one-off task cannot repeat within a day.")
            if not 5 <= self.interval_minutes <= 720:
                raise ValueError("Repeat interval must be 5–720 minutes.")
            if self.until is None or self.until < self.at:
                raise ValueError("A repeating task needs an end time after its start.")
        elif self.until is not None:
            raise ValueError("An end time requires a repeat interval.")

    def slots(self, day: date) -> tuple[time, ...]:
        if self.once_on is not None:
            return (self.at,) if day == self.once_on else ()
        if day.weekday() not in self.weekdays:
            return ()
        if self.interval_minutes is None:
            return (self.at,)
        end = self.until.hour * 60 + self.until.minute
        start = self.at.hour * 60 + self.at.minute
        return tuple(time(value // 60, value % 60)
                     for value in range(start, end + 1, self.interval_minutes))


@dataclass(frozen=True, slots=True)
class Task:
    title: str
    first_step: str
    schedule: Schedule
    target: Target = field(default_factory=Target)
    enabled: bool = True
    id: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self) -> None:
        if not self.id or ":" in self.id:
            raise ValueError("Invalid task ID.")
        if not 1 <= len(self.title.strip()) <= 80:
            raise ValueError("Enter a title of 1–80 characters.")
        if not 1 <= len(self.first_step.strip()) <= 240:
            raise ValueError("Enter a first step of 1–240 characters.")


@dataclass(frozen=True, slots=True)
class Occurrence:
    id: str
    task_id: str
    due_at: datetime
    ready_at: datetime
    status: Status = Status.QUEUED
    demo: bool = False
    override: bool = False
    cue_volume: int = 0

    def __post_init__(self) -> None:
        if type(self.cue_volume) is not int or not 0 <= self.cue_volume <= 100:
            raise ValueError("Choose a volume from 0 to 100.")
        if type(self.override) is not bool:
            raise ValueError("Invalid reminder override.")

        if self.due_at.utcoffset() is None or self.ready_at.utcoffset() is None:
            raise ValueError("Occurrence timestamps must be timezone aware.")

    def present(self) -> Self:
        if self.status not in {Status.QUEUED, Status.SNOOZED}:
            raise ValueError("Only a queued occurrence can be presented.")
        return replace(self, status=Status.PRESENTED)

    def start(self) -> Self:
        if self.status is not Status.PRESENTED:
            raise ValueError("Present the task before starting it.")
        return replace(self, status=Status.STARTED)

    def snooze(self, now: datetime, minutes: int) -> Self:
        if self.status not in {Status.PRESENTED, Status.STARTED}:
            raise ValueError("Only an active task can be deferred.")
        if type(minutes) is not int or not 1 <= minutes <= 120:
            raise ValueError("Snooze must be between 1 and 120 minutes.")
        return replace(self, status=Status.SNOOZED,
                       ready_at=now + timedelta(minutes=minutes))

    def finish(self, status: Status) -> Self:
        if self.status.terminal or status not in {Status.DONE, Status.SKIPPED, Status.DISMISSED, Status.EXPIRED}:
            raise ValueError("Unsupported terminal transition.")
        return replace(self, status=status)


@dataclass(frozen=True, slots=True)
class Settings:
    work_start: time = time(8)
    work_end: time = time(18)
    snooze_minutes: int = 10
    focus_minutes: int = 25
    break_minutes: int = 5
    grace_minutes: int = 90
    motion: bool = True
    idle_roam: bool = False
    auto_locate: bool = True
    feedback_enabled: bool = False
    large_pet: bool = False
    high_contrast: bool = False
    stationary_reminders: bool = False
    hide_focus_character: bool = False
    completion_star: bool = False
    character: str = "Fox"
    movement_speed: int = 600
    frame_rate: int = 25
    quick_shortcut: str = "Off"
    work_self_checks: bool = False

    def __post_init__(self) -> None:
        if any(type(flag) is not bool for flag in (self.large_pet, self.high_contrast, self.stationary_reminders,
                                                         self.hide_focus_character, self.completion_star, self.work_self_checks)):
            raise ValueError("Appearance preferences must be true or false.")
        if type(self.movement_speed) is not int or not 150 <= self.movement_speed <= 900:
            raise ValueError("Movement speed must be 150–900 pixels per second.")
        if type(self.frame_rate) is not int or not 10 <= self.frame_rate <= 40:
            raise ValueError("Animation frame rate must be 10–40 frames per second.")
        if self.quick_shortcut not in ("Off", "F6", "F8"):
            raise ValueError("Invalid quick reminder shortcut.")
        if not isinstance(self.character, str) or not 1 <= len(self.character) <= 64:
            raise ValueError("Invalid character name.")
        if self.work_start >= self.work_end:
            raise ValueError("Work hours must start before they end.")
        for item, high, label in ((self.snooze_minutes, 120, "Snooze"),
                                   (self.focus_minutes, 180, "Focus"),
                                   (self.break_minutes, 60, "Break"),
                                   (self.grace_minutes, 360, "Reminder grace period")):
            if not 1 <= item <= high:
                raise ValueError(f"{label} must be 1–{high} minutes.")

    def permits(self, local_time: time) -> bool:
        return self.work_start <= local_time < self.work_end


class FocusMode(str, Enum):
    WORK = "work"
    BREAK = "break"


@dataclass(frozen=True, slots=True)
class FocusSession:
    mode: FocusMode
    end_at: datetime | None
    paused_seconds: int | None = None
    task_note: str = ""

    def __post_init__(self) -> None:
        if (self.end_at is None) == (self.paused_seconds is None):
            raise ValueError("A focus session is either running or paused.")
        if self.end_at is not None and self.end_at.utcoffset() is None:
            raise ValueError("Focus session end must be timezone aware.")
        if self.paused_seconds is not None and self.paused_seconds < 0:
            raise ValueError("Remaining time cannot be negative.")

    @classmethod
    def begin(cls, mode: FocusMode, now: datetime, minutes: int, note: str = "") -> Self:
        if not 1 <= minutes <= 180:
            raise ValueError("Choose a duration between 1 and 180 minutes.")
        if len(note) > 240:
            raise ValueError("Return note is limited to 240 characters.")
        return cls(mode, now + timedelta(minutes=minutes), task_note=note)

    def remaining(self, now: datetime) -> int:
        if self.end_at is None:
            return self.paused_seconds or 0
        return max(0, int((self.end_at - now).total_seconds() + 0.999))

    def pause(self, now: datetime) -> Self:
        if self.end_at is None:
            return self
        return replace(self, end_at=None, paused_seconds=self.remaining(now))

    def resume(self, now: datetime) -> Self:
        if self.end_at is not None:
            return self
        return replace(self, end_at=now + timedelta(seconds=self.remaining(now)), paused_seconds=None)


@dataclass(frozen=True, slots=True)
class Feedback:
    helpful: int = 0
    distracting: int = 0
    done: int = 0
    later: int = 0
    skipped: int = 0

    def __post_init__(self) -> None:
        counts = (self.helpful, self.distracting, self.done, self.later, self.skipped)
        if any(type(n) is not int or n < 0 for n in counts):
            raise ValueError("Feedback counts cannot be negative.")


@dataclass(frozen=True, slots=True)
class AppState:
    tasks: tuple[Task, ...] = ()
    occurrences: tuple[Occurrence, ...] = ()
    settings: Settings = field(default_factory=Settings)
    quiet_until: datetime | None = None
    focus: FocusSession | None = None
    feedback: Feedback = field(default_factory=Feedback)
    return_note: str = ""
    thoughts: tuple[str, ...] = ()
    current_action: str = ""
    plan: tuple[str, ...] = ()
    feedback_baseline: Feedback | None = None

    def __post_init__(self) -> None:
        if len(self.plan) > 30 or any(not isinstance(step, str) or not step.strip()
                                      or len(step) > 240 for step in self.plan):
            raise ValueError("Use up to 30 actions, each between 1 and 240 characters.")
        for label, text in (("Current action", self.current_action), ("Return note", self.return_note)):
            if not isinstance(text, str) or len(text) > 240:
                raise ValueError(f"{label} is limited to 240 characters.")
        if len(self.thoughts) > 50:
            raise ValueError("Your list has 50 ideas. Remove one to add another.")
        if any(not isinstance(text, str) or not text.strip() or len(text) > 240 for text in self.thoughts):
            raise ValueError("Enter an idea of 1–240 characters.")
        ids = [task.id for task in self.tasks]
        keys = [occurrence.id for occurrence in self.occurrences]
        if len(set(ids)) != len(ids) or len(set(keys)) != len(keys):
            raise ValueError("Duplicate task or occurrence ID.")
        if any(o.task_id not in ids for o in self.occurrences):
            raise ValueError("Occurrence references an unknown task.")
        active = [o for o in self.occurrences if o.status in {Status.PRESENTED, Status.STARTED}]
        if len(active) > 1:
            raise ValueError("Only one reminder can be active.")

"""Optional timer-based prompts during an active work period."""
from datetime import datetime, timedelta

from .domain import FocusMode, FocusSession


class WorkSelfCheck:
    def __init__(self) -> None:
        self.deadline: datetime | None = None
        self.session_end: datetime | None = None
        self.visible = False

    def dismiss(self, now: datetime) -> None:
        self.visible = False
        self.deadline = now + timedelta(minutes=10)

    def update(self, now: datetime, session: FocusSession | None, allowed: bool) -> bool:
        if not allowed or not session or session.mode is not FocusMode.WORK or session.end_at is None:
            self.deadline = self.session_end = None
            self.visible = False
        elif self.deadline is None or self.session_end != session.end_at:
            self.session_end = session.end_at
            self.dismiss(now)
        elif now >= self.deadline:
            self.visible = True
        return self.visible

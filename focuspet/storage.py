"""Versioned, atomic local JSON persistence. No network or telemetry."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, fields
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from .domain import (AppState, Feedback, FocusMode, FocusSession, Occurrence, Point,
                     Schedule, Settings, Status, Target, Task)

SCHEMA_VERSION = 1


def default_state() -> AppState:
    """Disabled examples: the user chooses when real reminders start."""
    return AppState(tasks=(
        Task("Check email", "Open your inbox and scan for messages that need attention.",
             Schedule(time(9)), Target("Outlook"), False, "example-email"),
        Task("Check chat", "Open your chat app and check unread mentions.",
             Schedule(time(11)), Target("Teams"), False, "example-chat"),
        Task("Choose the next task", "Write down one small action you can start now.",
             Schedule(time(14)), Target(), False, "example-next"),
    ))


def local_state_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "FocusPet" / "state.json"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "FocusPet" / "state.json"


class StateCodec:
    @staticmethod
    def _time(value: str) -> time:
        return time.fromisoformat(value)

    @staticmethod
    def _datetime(value: str | None) -> datetime | None:
        if value is None:
            return None
        result = datetime.fromisoformat(value)
        if result.utcoffset() is None:
            raise ValueError("Timestamp must contain a UTC offset.")
        return result

    @classmethod
    def encode(cls, state: AppState) -> dict[str, Any]:
        def special(value: Any) -> Any:
            if isinstance(value, (time, datetime, date)):
                return value.isoformat()
            if isinstance(value, frozenset):
                return sorted(value)
            raise TypeError("Unsupported state value.")
        return {"version": SCHEMA_VERSION, "state": json.loads(json.dumps(asdict(state), default=special))}

    @classmethod
    def decode(cls, document: dict[str, Any]) -> AppState:
        if document["version"] != SCHEMA_VERSION:
            raise ValueError("Unsupported state schema; use a compatible FocusPet version.")
        value = document["state"]
        tasks = tuple(
            Task(id=t["id"], title=t["title"], first_step=t["first_step"],
                 schedule=Schedule(cls._time(t["schedule"]["at"]), frozenset(t["schedule"]["weekdays"]),
                                   t["schedule"]["interval_minutes"],
                                   cls._time(t["schedule"]["until"]) if t["schedule"]["until"] else None,
                                   date.fromisoformat(t["schedule"]["once_on"]) if t["schedule"]["once_on"] else None),
                 target=Target(t["target"]["application"],
                               Point(**t["target"]["anchor"]) if t["target"]["anchor"] else None),
                 enabled=t["enabled"])
            for t in value["tasks"])
        occurrences = tuple(
            Occurrence(id=o["id"], task_id=o["task_id"],
                       due_at=cls._datetime(o["due_at"]), ready_at=cls._datetime(o["ready_at"]),
                       status=Status(o["status"]), demo=o["demo"], override=o.get("override", False),
                       cue_volume=o.get("cue_volume", 0))
            for o in value["occurrences"])
        settings_values = dict(value["settings"])
        for key in ("work_start", "work_end"):
            settings_values[key] = cls._time(settings_values[key])
        for key in ("large_pet", "high_contrast", "stationary_reminders", "hide_focus_character", "completion_star", "work_self_checks"):
            settings_values.setdefault(key, False)
        settings_values.setdefault("quick_shortcut", "Off")
        settings_values.setdefault("movement_speed", 600)
        settings_values.setdefault("frame_rate", 25)
        settings_values.setdefault("character", "Fox")
        settings = Settings(**{f.name: settings_values[f.name] for f in fields(Settings)})
        focus_data = value["focus"]
        focus = (FocusSession(FocusMode(focus_data["mode"]), cls._datetime(focus_data["end_at"]),
                              focus_data["paused_seconds"], focus_data["task_note"])
                 if focus_data else None)
        thoughts = value.get("thoughts", [])
        if not isinstance(thoughts, list):
            raise ValueError("Invalid saved idea list.")
        plan = value.get("plan", [])
        if not isinstance(plan, list):
            raise ValueError("Invalid saved work plan.")
        return AppState(tasks, occurrences, settings, cls._datetime(value["quiet_until"]), focus,
                        Feedback(**value["feedback"]), value["return_note"], tuple(thoughts),
                        current_action=value.get("current_action", ""), plan=tuple(plan),
                        feedback_baseline=Feedback(**value["feedback_baseline"])
                        if value.get("feedback_baseline") is not None else None)


class JsonStateRepository:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> AppState:
        if not self.path.exists():
            return default_state()
        try:
            return StateCodec.decode(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
            raise ValueError("Cannot read FocusPet state. The original file was not modified.") from error

    def save(self, state: AppState) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps(StateCodec.encode(state), indent=2, ensure_ascii=False) + "\n"
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                             dir=self.path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

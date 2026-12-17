"""Application use cases. All side effects enter through ports."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import uuid4

from .domain import AppState, Feedback, FocusMode, FocusSession, Occurrence, Settings, Status, Task
from .quick_add import QuickReminder, parse_reminder
from .domain import Schedule
from .ports import Clock, StateRepository


@dataclass(frozen=True, slots=True)
class Reminder:
    task: Task
    occurrence: Occurrence


@dataclass(frozen=True, slots=True)
class TickResult:
    reminder: Reminder | None
    completed_focus: FocusSession | None


class ReminderPolicy:
    """One visible action, with a bounded catch-up window and user quiet periods."""

    @staticmethod
    def expired(occurrence: Occurrence, now: datetime, settings: Settings) -> bool:
        if occurrence.status.terminal:
            return False
        limit = (timedelta(days=1) if occurrence.status is Status.STARTED
                 else timedelta(minutes=settings.grace_minutes))
        return now >= occurrence.ready_at + limit

    @staticmethod
    def choose(occurrences: tuple[Occurrence, ...], now: datetime, permitted: bool) -> Occurrence | None:
        active = next((o for o in occurrences if o.status in {Status.PRESENTED, Status.STARTED}), None)
        if active:
            return active if permitted or active.demo or active.override else None
        due = [o for o in occurrences
               if o.status in {Status.QUEUED, Status.SNOOZED}
               and o.ready_at <= now and (permitted or o.demo or o.override)]
        return min(due, key=lambda o: (not o.demo, o.ready_at, o.id), default=None)


class Scheduler:
    def __init__(self, clock: Clock, policy: ReminderPolicy):
        self._clock = clock
        self._policy = policy

    def reconcile(self, state: AppState, now: datetime) -> AppState:
        today = self._clock.local_date(now)
        existing = {o.id: o for o in state.occurrences}
        for task in state.tasks:
            if not task.enabled:
                continue
            if any(o.task_id == task.id and o.id.startswith("quick:") for o in existing.values()):
                continue
            for slot in task.schedule.slots(today):
                key = f"{task.id}:{today.isoformat()}:{slot.strftime('%H%M')}"
                due = self._clock.resolve(today, slot)
                if key not in existing and due is not None and due <= now:
                    existing[key] = Occurrence(key, task.id, due, due)
        for key, occurrence in list(existing.items()):
            waiting_quick = occurrence.id.startswith("quick:") and occurrence.status is Status.QUEUED
            if not waiting_quick and self._policy.expired(occurrence, now, state.settings):
                existing[key] = occurrence.finish(Status.EXPIRED)
            if (existing[key].status.terminal
                    and now - existing[key].ready_at > timedelta(days=2)):
                del existing[key]
        # Avoid a burst of repeated reminders after sleep, focus or quiet mode.
        # An explicitly snoozed or started occurrence wins over newer occurrences.
        for task in state.tasks:
            pending = [o for o in existing.values() if o.task_id == task.id
                       and not o.demo and not o.status.terminal]
            held = [o for o in pending if o.status in {Status.PRESENTED, Status.STARTED, Status.SNOOZED}]
            queued = [o for o in pending if o.status is Status.QUEUED]
            keep = None if held else max(queued, key=lambda o: o.due_at, default=None)
            for occurrence in queued:
                if occurrence != keep:
                    existing[occurrence.id] = occurrence.finish(Status.EXPIRED)
        return replace(state, occurrences=tuple(existing.values()))


class FocusPetService:
    def __init__(self, repository: StateRepository, clock: Clock,
                 policy: ReminderPolicy | None = None):
        self._repository = repository
        self._clock = clock
        self._policy = policy or ReminderPolicy()
        self._scheduler = Scheduler(clock, self._policy)
        self._state = repository.load()

    @property
    def state(self) -> AppState:
        return self._state

    @property
    def now(self) -> datetime:
        return self._clock.now()

    def _commit(self, state: AppState) -> None:
        if state != self._state:
            self._repository.save(state)
            self._state = state

    def preview_quick(self, phrase: str, lead: int = 0) -> QuickReminder:
        return parse_reminder(phrase, self._clock, lead)

    def quick_local_time(self, draft: QuickReminder):
        return self._clock.local_date(draft.due), self._clock.local_time(draft.due)

    def save_quick(self, draft: QuickReminder, override: bool = False, volume: int = 0) -> None:
        if draft.due <= self.now:
            raise ValueError("The preview time has passed. Preview again.")
        day, at = self.quick_local_time(draft)
        task = Task(draft.title, draft.title, Schedule(at.replace(second=0, microsecond=0), once_on=day))
        occurrence = Occurrence(f"quick:{task.id}", task.id, draft.due, draft.due,
                                override=override, cue_volume=volume)
        self._commit(replace(self.state, tasks=self.state.tasks + (task,),
                             occurrences=self.state.occurrences + (occurrence,)))

    def save_task(self, task: Task) -> None:
        tasks = [old for old in self.state.tasks if old.id != task.id] + [task]
        # Disabling cancels pending and active reminders, but preserves deduplication.
        occurrences = tuple(o.finish(Status.SKIPPED) if o.task_id == task.id
                            and not task.enabled and not o.status.terminal else o
                            for o in self.state.occurrences)
        previous = next((t for t in self.state.tasks if t.id == task.id), None)
        if previous and previous.schedule != task.schedule:
            occurrences = tuple(o for o in occurrences if o.id != f"quick:{task.id}")
        self._commit(replace(self.state, tasks=tuple(tasks), occurrences=occurrences))

    def remove_task(self, task_id: str) -> None:
        self._commit(replace(self.state,
                            tasks=tuple(t for t in self.state.tasks if t.id != task_id),
                            occurrences=tuple(o for o in self.state.occurrences if o.task_id != task_id)))

    def configure(self, settings: Settings) -> None:
        feedback = self.state.feedback if settings.feedback_enabled else Feedback()
        self._commit(replace(self.state, settings=settings, feedback=feedback,
                             feedback_baseline=self.state.feedback_baseline if settings.feedback_enabled else None))

    def _replace_occurrence(self, state: AppState, occurrence: Occurrence) -> AppState:
        return replace(state, occurrences=tuple(
            occurrence if o.id == occurrence.id else o for o in state.occurrences))

    def tick(self) -> TickResult:
        now = self.now
        state = self._scheduler.reconcile(self.state, now)
        completed = None
        if state.focus and state.focus.end_at is not None and state.focus.end_at <= now:
            completed = state.focus
            state = replace(state, focus=None)
        if state.quiet_until is not None and state.quiet_until <= now:
            state = replace(state, quiet_until=None)
        permitted = (state.focus is None and state.quiet_until is None
                     and state.settings.permits(self._clock.local_time(now)))
        occurrence = self._policy.choose(state.occurrences, now, permitted)
        reminder = None
        if occurrence:
            if occurrence.status in {Status.QUEUED, Status.SNOOZED}:
                if occurrence.id.startswith("quick:") and occurrence.status is Status.QUEUED:
                    occurrence = replace(occurrence, ready_at=now)
                occurrence = occurrence.present()
                state = self._replace_occurrence(state, occurrence)
            task = next(t for t in state.tasks if t.id == occurrence.task_id)
            reminder = Reminder(task, occurrence)
        self._commit(state)
        return TickResult(reminder, completed)

    def demo(self, task_id: str) -> None:
        if not any(t.id == task_id for t in self.state.tasks):
            raise ValueError("Select a task first.")
        if any(not o.status.terminal and o.demo for o in self.state.occurrences):
            raise ValueError("A test reminder is already waiting.")
        if any(o.status in {Status.PRESENTED, Status.STARTED} for o in self.state.occurrences):
            raise ValueError("Finish or defer the current reminder first.")
        now = self.now
        occurrence = Occurrence(f"demo:{uuid4().hex}", task_id, now, now, demo=True)
        self._commit(replace(self.state, occurrences=self.state.occurrences + (occurrence,)))

    def _active(self, occurrence_id: str) -> Occurrence:
        occurrence = next((o for o in self.state.occurrences if o.id == occurrence_id), None)
        if occurrence is None or occurrence.status not in {Status.PRESENTED, Status.STARTED}:
            raise ValueError("The reminder is no longer active.")
        return occurrence

    def start(self, occurrence_id: str) -> None:
        self._commit(self._replace_occurrence(self.state, self._active(occurrence_id).start()))

    def finish(self, occurrence_id: str, done: bool) -> None:
        status = Status.DONE if done else Status.SKIPPED
        self._record_action(self._active(occurrence_id).finish(status))

    def dismiss(self, occurrence_id: str) -> None:
        occurrence = self._active(occurrence_id).finish(Status.DISMISSED)
        self._commit(self._replace_occurrence(self.state, occurrence))

    def snooze(self, occurrence_id: str, minutes: int | None = None) -> None:
        duration = self.state.settings.snooze_minutes if minutes is None else minutes
        self._record_action(self._active(occurrence_id).snooze(self.now, duration))

    def _record_action(self, occurrence: Occurrence) -> None:
        state = self._replace_occurrence(self.state, occurrence)
        if state.settings.feedback_enabled and not occurrence.demo:
            old = state.feedback
            counts = replace(old, done=old.done + (occurrence.status is Status.DONE),
                             skipped=old.skipped + (occurrence.status is Status.SKIPPED),
                             later=old.later + (occurrence.status is Status.SNOOZED))
            state = replace(state, feedback=counts)
        self._commit(state)

    def quiet(self, minutes: int | None) -> None:
        if minutes is not None and not 1 <= minutes <= 480:
            raise ValueError("Choose a quiet period of 1–480 minutes.")
        until = self.now + timedelta(minutes=minutes) if minutes is not None else None
        self._commit(replace(self.state, quiet_until=until))

    def begin_focus(self, mode: FocusMode, minutes: int | None = None, note: str = "") -> None:
        if self.state.focus is not None:
            raise ValueError("End the current session first.")
        if minutes is None:
            minutes = self.state.settings.focus_minutes if mode is FocusMode.WORK else self.state.settings.break_minutes
        session = FocusSession.begin(mode, self.now, minutes, note)
        self._commit(replace(self.state, focus=session, return_note=note or self.state.return_note))

    def pause_or_resume_focus(self) -> None:
        session = self.state.focus
        if session:
            session = session.pause(self.now) if session.end_at is not None else session.resume(self.now)
            self._commit(replace(self.state, focus=session))

    def stop_focus(self) -> None:
        self._commit(replace(self.state, focus=None))

    def set_return_note(self, note: str) -> None:
        self.save_checkpoint(self.state.current_action, note)

    def save_checkpoint(self, current_action: str, next_action: str, pause: bool = False) -> None:
        session = self.state.focus
        if session:
            session = replace(session, task_note=next_action)
            if pause and session.mode is FocusMode.WORK and session.remaining(self.now) > 0:
                session = session.pause(self.now)
        self._commit(replace(self.state, current_action=current_action, return_note=next_action,
                             focus=session))

    def replace_plan(self, actions: tuple[str, ...]) -> None:
        self._commit(replace(self.state, plan=tuple(step.strip() for step in actions)))

    def advance_plan(self) -> None:
        if not self.state.plan:
            raise ValueError("There is no current action.")
        self.replace_plan(self.state.plan[1:])

    def capture_thought(self, text: str) -> None:
        self._commit(replace(self.state, thoughts=self.state.thoughts + (text.strip(),)))

    def remove_thought(self, index: int) -> None:
        thoughts = self.state.thoughts
        if not 0 <= index < len(thoughts):
            raise ValueError("Select an idea to remove.")
        self._commit(replace(self.state, thoughts=thoughts[:index] + thoughts[index + 1:]))

    def record_feedback(self, helpful: bool) -> None:
        if not self.state.settings.feedback_enabled:
            raise ValueError("Enable optional feedback first.")
        old = self.state.feedback
        self._commit(replace(self.state, feedback=replace(old, helpful=old.helpful + int(helpful),
                                                  distracting=old.distracting + int(not helpful))))

    def start_feedback_trial(self) -> None:
        if not self.state.settings.feedback_enabled:
            raise ValueError("Enable optional feedback first.")
        if self.state.feedback_baseline is not None:
            raise ValueError("Clear feedback before starting a new comparison.")
        self._commit(replace(self.state, feedback_baseline=self.state.feedback, feedback=Feedback()))

    def clear_feedback(self) -> None:
        self._commit(replace(self.state, feedback=Feedback(), feedback_baseline=None))

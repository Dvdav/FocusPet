from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
import unittest
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from focuspet.application import FocusPetService
from focuspet.domain import AppState, FocusMode, Schedule, Settings, Status, Task

UTC=timezone.utc
NOW=datetime(2026,12,17,9,0,tzinfo=UTC)


class FakeClock:
    def __init__(self,now=NOW,zone=UTC):
        self.instant,self.zone=now,zone
    def now(self):
        return self.instant
    def local_date(self,instant):
        return instant.astimezone(self.zone).date()
    def local_time(self,instant):
        return instant.astimezone(self.zone).time()
    def resolve(self,day,at):
        local=datetime.combine(day,at,tzinfo=self.zone)
        utc=local.astimezone(UTC)
        if utc.astimezone(self.zone).replace(tzinfo=None)!=local.replace(tzinfo=None):
            return None
        return utc
    def advance(self,minutes):
        self.instant+=timedelta(minutes=minutes)


class MemoryRepository:
    def __init__(self,state):
        self.state=state
        self.saves=0
        self.fail=False
    def load(self):
        return self.state
    def save(self,state):
        if self.fail:
            raise OSError("fake failure")
        self.state=state
        self.saves+=1


def make_task(title="Email",at=time(9),**kwargs):
    return Task(title,"One small step",Schedule(at),**kwargs)


class AppTests(unittest.TestCase):
    def setUp(self):
        self.task=make_task()
        self.clock=FakeClock()
        self.repo=MemoryRepository(AppState(tasks=(self.task,)))
        self.app=FocusPetService(self.repo,self.clock)

    def tick(self):
        return self.app.tick().reminder

    def test_capture_during_focus_preserves_plan_and_reminder(self):
        self.tick()
        self.app.begin_focus(FocusMode.WORK)
        before = self.app.state
        self.app.capture_thought("  Look this up later  ")
        self.assertEqual(self.app.state, replace(before, thoughts=("Look this up later",)))
        self.app.remove_thought(0)
        self.assertEqual(self.app.state, before)

    def test_idea_limits(self):
        for text in ("   ", "a" * 241):
            with self.assertRaises(ValueError):
                self.app.capture_thought(text)
        for index in (-1, 0):
            with self.assertRaises(ValueError):
                self.app.remove_thought(index)
        for _ in range(50):
            self.app.capture_thought("a" * 240)
        before = self.app.state
        with self.assertRaises(ValueError):
            self.app.capture_thought("One more")
        self.assertEqual(self.app.state, before)
        self.app.remove_thought(25)
        self.assertEqual(len(self.app.state.thoughts), 49)

    def test_checkpoint_pauses_and_survives_restart(self):
        self.app.begin_focus(FocusMode.WORK, 10)
        self.clock.advance(3)
        saves = self.repo.saves
        self.app.save_checkpoint("Draft", "Review paragraph", pause=True)
        self.assertEqual(self.repo.saves, saves + 1)
        restarted = FocusPetService(self.repo, self.clock)
        self.assertEqual(restarted.state.current_action, "Draft")
        self.assertEqual(restarted.state.return_note, "Review paragraph")
        self.clock.advance(20)
        restarted.pause_or_resume_focus()
        self.assertEqual(restarted.state.focus.remaining(self.clock.now()), 420)
        restarted.save_checkpoint("", "")
        self.assertEqual(restarted.state.focus.task_note, "")
        self.assertIsNotNone(restarted.state.focus.end_at)

    def test_checkpoint_without_work_timer_and_failed_save(self):
        self.app.save_checkpoint("Draft", "Review", pause=True)
        self.assertIsNone(self.app.state.focus)
        self.app.begin_focus(FocusMode.BREAK)
        self.app.save_checkpoint("Draft", "Edit", pause=True)
        self.assertIsNotNone(self.app.state.focus.end_at)
        self.app.stop_focus()
        self.app.begin_focus(FocusMode.WORK)
        before = self.app.state
        with self.assertRaises(ValueError):
            self.app.save_checkpoint("x" * 241, "", pause=True)
        self.repo.fail = True
        with self.assertRaises(OSError):
            self.app.save_checkpoint("New", "Next", pause=True)
        self.assertEqual(self.app.state, before)
        self.assertEqual(self.repo.state, before)

    def test_plan_progress_and_atomic_replacement(self):
        self.app.replace_plan((" First ", "Second"))
        self.app.advance_plan()
        self.assertEqual(FocusPetService(self.repo, self.clock).state.plan, ("Second",))
        for actions in ((" ",), ("x" * 241,), ("a",) * 31):
            with self.assertRaises(ValueError):
                self.app.replace_plan(actions)
        self.repo.fail = True
        with self.assertRaises(OSError):
            self.app.advance_plan()
        self.assertEqual(self.app.state.plan, ("Second",))
        self.repo.fail = False
        self.app.advance_plan()
        with self.assertRaises(ValueError):
            self.app.advance_plan()

    def test_quick_reminder_cross_midnight_and_restart(self):
        self.clock.instant = NOW.replace(hour=23, minute=55, second=12)
        draft = self.app.preview_quick("Напомни про встречу через 10 минут")
        self.assertEqual(draft.title, "встречу")
        self.app.save_quick(draft)
        self.clock.advance(12)
        self.assertIsNone(self.tick())
        self.clock.advance(480)
        restarted = FocusPetService(self.repo, self.clock)
        reminder = restarted.tick().reminder
        self.assertEqual(reminder.task.title, "встречу")
        self.assertEqual(reminder.occurrence.due_at, draft.due)
        self.assertEqual(restarted.tick().reminder, reminder)
        restarted.finish(reminder.occurrence.id, True)
        restarted.tick()
        self.assertFalse(any(o.task_id == reminder.task.id and not o.status.terminal
                             for o in restarted.state.occurrences))

    def test_quick_override_lead_and_failed_write(self):
        draft = self.app.preview_quick("Remind me about lunch today at 12:00", 10)
        self.assertEqual(draft.due, NOW.replace(hour=11, minute=50))
        self.repo.fail = True
        with self.assertRaises(OSError):
            self.app.save_quick(draft)
        self.assertEqual(self.app.state.tasks, (self.task,))
        self.repo.fail = False
        self.app.save_quick(draft, override=True)
        self.app.quiet(240)
        self.clock.advance(170)
        self.assertEqual(self.tick().task.title, "lunch")
        for phrase in ("meeting later", "meeting today at 09:00", "meeting in 0 minutes"):
            with self.assertRaises(ValueError):
                self.app.preview_quick(phrase)

    def test_quick_dst(self):
        try:
            self.clock.zone = ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            self.skipTest("Missing timezone data")
        for month, day, at in ((3, 8, "02:30"), (11, 1, "01:30")):
            self.clock.instant = datetime(2026, month, day, 4, tzinfo=UTC)
            with self.assertRaises(ValueError):
                self.app.preview_quick(f"meeting today at {at}")
        self.assertEqual(self.app.preview_quick("meeting in an hour").due,
                         self.clock.now() + timedelta(hours=1))

    def test_due_task(self):
        reminder=self.tick()
        self.assertEqual(reminder.task,self.task)
        self.assertEqual(reminder.occurrence.status,Status.PRESENTED)
        self.assertEqual(self.tick().occurrence.id,reminder.occurrence.id)
        self.assertEqual(self.repo.saves,1)

    def test_completed_not_repeated_after_restart(self):
        reminder=self.tick()
        self.app.finish(reminder.occurrence.id,True)
        self.assertIsNone(self.tick())
        other=FocusPetService(self.repo,self.clock)
        self.assertIsNone(other.tick().reminder)

    def test_custom_delay_does_not_change_default(self):
        item = self.tick().occurrence
        original = self.app.state
        for invalid in (0, 121, 1.5, True):
            with self.assertRaises(ValueError):
                self.app.snooze(item.id, invalid)
        self.assertEqual(self.app.state, original)
        self.app.snooze(item.id, 17)
        self.clock.advance(16)
        self.assertIsNone(self.tick())
        self.clock.advance(1)
        self.assertEqual(self.tick().occurrence.id, item.id)
        self.assertEqual(self.app.state.settings, original.settings)

    def test_dismiss_is_terminal_for_this_slot_only(self):
        self.app.configure(replace(self.app.state.settings, feedback_enabled=True))
        item = self.tick().occurrence
        self.app.start(item.id)
        self.app.dismiss(item.id)
        self.assertEqual(self.app.state.occurrences[0].status, Status.DISMISSED)
        self.assertEqual(self.app.state.feedback.skipped, 0)
        self.assertIsNone(FocusPetService(self.repo, self.clock).tick().reminder)
        with self.assertRaises(ValueError):
            self.app.dismiss(item.id)
        self.clock.advance(24 * 60)
        self.assertNotEqual(self.tick().occurrence.id, item.id)

    def test_started_snooze_and_return(self):
        reminder=self.tick()
        self.app.start(reminder.occurrence.id)
        self.assertEqual(self.tick().occurrence.status,Status.STARTED)
        self.app.snooze(reminder.occurrence.id,10)
        self.assertIsNone(self.tick())
        self.clock.advance(9)
        self.assertIsNone(self.tick())
        self.clock.advance(1)
        self.assertEqual(self.tick().occurrence.id,reminder.occurrence.id)

    def test_only_one_visible(self):
        another=make_task("Chat")
        self.app.save_task(another)
        first=self.tick()
        self.assertEqual(sum(o.status is Status.PRESENTED for o in self.app.state.occurrences),1)
        self.app.finish(first.occurrence.id,False)
        second=self.tick()
        self.assertNotEqual(first.task.id,second.task.id)

    def test_quiet_defers_until_expiry(self):
        self.app.quiet(30)
        self.assertIsNone(self.tick())
        self.clock.advance(30)
        self.assertIsNotNone(self.tick())

    def test_focus_suppresses_nonessential_reminders(self):
        self.app.begin_focus(FocusMode.WORK,15,"Resume analysis")
        self.assertIsNone(self.tick())
        self.clock.advance(15)
        result=self.app.tick()
        self.assertEqual(result.completed_focus.mode,FocusMode.WORK)
        self.assertIsNotNone(result.reminder)
        self.assertEqual(self.app.state.return_note,"Resume analysis")

    def test_pause_resume_focus_persisted(self):
        self.app.begin_focus(FocusMode.WORK,25)
        self.clock.advance(5)
        self.app.pause_or_resume_focus()
        self.clock.advance(60)
        self.assertIsNone(self.tick())
        reopened=FocusPetService(self.repo,self.clock)
        self.assertEqual(reopened.state.focus.remaining(self.clock.now()),20*60)
        reopened.pause_or_resume_focus()
        self.assertEqual(reopened.state.focus.end_at,self.clock.now()+timedelta(minutes=20))

    def test_missed_reminder_does_not_burst(self):
        self.clock.advance(100)
        self.assertIsNone(self.tick())
        self.assertEqual(self.app.state.occurrences[0].status,Status.EXPIRED)

    def test_presented_reminder_expires(self):
        self.assertIsNotNone(self.tick())
        self.clock.advance(90)
        self.assertIsNone(self.tick())

    def test_stale_started_does_not_block_tomorrow(self):
        first=self.tick()
        self.app.start(first.occurrence.id)
        self.clock.advance(24*60)
        next_reminder=self.tick()
        self.assertNotEqual(first.occurrence.id,next_reminder.occurrence.id)

    def test_work_hours_boundary(self):
        self.app.configure(Settings(work_start=time(10),work_end=time(18)))
        self.assertIsNone(self.tick())
        self.clock.advance(60)
        self.assertIsNotNone(self.tick())

    def test_disabled_task_not_presented(self):
        self.app.save_task(replace(self.task,enabled=False))
        self.assertIsNone(self.tick())
        self.assertEqual(self.app.state.occurrences,())

    def test_disabling_current_task_cancels(self):
        first=self.tick()
        self.app.save_task(replace(self.task,enabled=False))
        self.assertIsNone(self.tick())
        self.assertEqual(self.app.state.occurrences[0].status,Status.SKIPPED)
        with self.assertRaises(ValueError):
            self.app.finish(first.occurrence.id,True)

    def test_demo_can_test_disabled_task_outside_hours(self):
        self.app.save_task(replace(self.task,enabled=False))
        self.clock.advance(12*60)
        self.app.demo(self.task.id)
        first=self.tick()
        self.assertTrue(first.occurrence.demo)
        self.app.finish(first.occurrence.id,True)
        self.assertIsNone(self.tick())

    def test_removal_cleans_related_occurrences(self):
        self.tick()
        self.app.remove_task(self.task.id)
        self.assertEqual(self.app.state.occurrences,())
        self.assertIsNone(self.tick())

    def test_feedback_requires_consent_and_can_be_erased(self):
        with self.assertRaises(ValueError):
            self.app.record_feedback(True)
        self.app.configure(replace(self.app.state.settings,feedback_enabled=True))
        self.app.record_feedback(True)
        self.app.record_feedback(False)
        self.assertEqual(self.app.state.feedback.helpful,1)
        self.app.configure(replace(self.app.state.settings,feedback_enabled=False))
        self.assertEqual(self.app.state.feedback.helpful,0)

    def test_action_counts_and_comparison(self):
        self.app.configure(replace(self.app.state.settings, feedback_enabled=True))
        occurrence = self.tick().occurrence
        self.app.snooze(occurrence.id, 5)
        self.clock.advance(5)
        self.tick()
        self.app.finish(occurrence.id, True)
        self.app.record_feedback(True)
        self.app.start_feedback_trial()
        baseline = self.app.state.feedback_baseline
        self.assertEqual((baseline.done, baseline.later, baseline.helpful), (1, 1, 1))
        with self.assertRaises(ValueError):
            self.app.start_feedback_trial()
        self.clock.advance(24 * 60)
        occurrence = self.tick().occurrence
        self.repo.fail = True
        with self.assertRaises(OSError):
            self.app.finish(occurrence.id, False)
        self.assertEqual(self.app.state.feedback.skipped, 0)
        self.repo.fail = False
        self.app.finish(occurrence.id, False)
        self.assertEqual(self.app.state.feedback.skipped, 1)
        self.app.configure(replace(self.app.state.settings, feedback_enabled=False))
        self.assertIsNone(self.app.state.feedback_baseline)
        self.assertEqual(self.app.state.feedback.skipped, 0)

    def test_failed_write_does_not_commit_memory_state(self):
        self.repo.fail=True
        with self.assertRaises(OSError):
            self.tick()
        self.assertEqual(self.app.state.occurrences,())

    def test_interval_coalesces_missed_occurrences(self):
        repeat=replace(self.task,schedule=Schedule(time(9),interval_minutes=15,until=time(10)))
        self.app.save_task(repeat)
        self.clock.advance(45)
        reminder=self.tick()
        self.assertEqual(reminder.occurrence.due_at,NOW+timedelta(minutes=45))
        self.assertEqual(sum(o.status is Status.EXPIRED for o in self.app.state.occurrences),3)

    def test_interval_respects_snooze(self):
        self.app.save_task(replace(self.task,schedule=Schedule(time(9),interval_minutes=15,until=time(10))))
        item=self.tick()
        self.app.snooze(item.occurrence.id,30)
        self.clock.advance(15)
        self.assertIsNone(self.tick())
        self.clock.advance(15)
        self.assertEqual(self.tick().occurrence.id,item.occurrence.id)

    def test_one_off_respects_date(self):
        self.app.save_task(replace(self.task,schedule=Schedule(time(9),once_on=date(2026,12,18))))
        self.assertIsNone(self.tick())
        self.clock.advance(24*60)
        self.assertIsNotNone(self.tick())

    def test_dst_nonexistent_slot_is_skipped(self):
        # Europe/Warsaw moves from 02:00 to 03:00 on 2026-03-29.
        try:
            zone=ZoneInfo("Europe/Warsaw")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA zone data not installed; install optional tzdata for DST tests.")
        clock=FakeClock(datetime(2026,3,29,2,0,tzinfo=UTC),zone)
        task=make_task(at=time(2,30))
        task=replace(task,schedule=Schedule(time(2,30),frozenset({6})))
        repo=MemoryRepository(AppState(tasks=(task,),settings=Settings(work_start=time(0),work_end=time(23,59))))
        app=FocusPetService(repo,clock)
        self.assertIsNone(app.tick().reminder)
        self.assertEqual(app.state.occurrences,())

    def test_dst_repeated_hour_deduplicates(self):
        try:
            zone=ZoneInfo("Europe/Warsaw")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA zone data not installed; install optional tzdata for DST tests.")
        clock=FakeClock(datetime(2026,10,25,0,30,tzinfo=UTC),zone)
        task=replace(self.task,schedule=Schedule(time(2,30),frozenset({6})))
        repo=MemoryRepository(AppState(tasks=(task,),settings=Settings(work_start=time(0),work_end=time(23,59))))
        app=FocusPetService(repo,clock)
        first=app.tick().reminder
        self.assertIsNotNone(first)
        app.finish(first.occurrence.id,True)
        clock.advance(60)
        self.assertIsNone(app.tick().reminder)

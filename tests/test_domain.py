from datetime import date, datetime, time, timedelta, timezone
import unittest

from focuspet.animation import Movement
from focuspet.desktop import DesktopPlacement
from focuspet.domain import (AppState, FocusMode, FocusSession, Occurrence, Point, Rect,
                             Schedule, Settings, Status, Task)
from focuspet.settings_input import parse_optional_date, parse_time

NOW=datetime(2026,12,17,9,0,tzinfo=timezone.utc)


class DomainTests(unittest.TestCase):
    def test_companion_states_and_completion_suppression(self):
        from focuspet.animation import PetState, companion_state
        from focuspet.domain import FocusMode

        for mode, quiet, visible, completed, expected in (
                (None, False, True, False, PetState.IDLE),
                (None, False, True, True, PetState.COMPLETED),
                (None, True, True, True, PetState.RESTING),
                (FocusMode.BREAK, False, False, True, PetState.RESTING),
                (FocusMode.WORK, False, True, True, PetState.FOCUS),
                (FocusMode.WORK, False, False, True, PetState.MENU_ONLY)):
            with self.subTest(expected=expected):
                self.assertEqual(companion_state(mode, quiet, visible, completed), expected)

    def test_schedule_validates_weekdays_and_time(self):
        for invalid in [lambda:Schedule(time(9),frozenset()),
                        lambda:Schedule(time(9,0,1)),
                        lambda:Schedule(time(9),frozenset({7})),
                        lambda:Schedule(time(9),interval_minutes=2,until=time(10)),
                        lambda:Schedule(time(9),interval_minutes=30),
                        lambda:Schedule(time(9),until=time(10))]:
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    invalid()

    def test_repeat_and_once(self):
        schedule=Schedule(time(9),frozenset({3}),30,time(10))
        self.assertEqual(schedule.slots(date(2026,12,17)),(time(9),time(9,30),time(10)))
        self.assertEqual(schedule.slots(date(2026,12,18)),())
        one=Schedule(time(9),frozenset(),once_on=date(2026,12,19))
        self.assertEqual(one.slots(date(2026,12,19)),(time(9),))
        self.assertEqual(one.slots(date(2026,12,20)),())
        with self.assertRaises(ValueError):
            Schedule(time(9),interval_minutes=30,until=time(10),once_on=date(2026,12,19))

    def test_new_task_is_validated(self):
        with self.assertRaises(ValueError):
            Task("", "first",Schedule(time(9)))
        with self.assertRaises(ValueError):
            Task("name", " ",Schedule(time(9)))

    def test_occurrence_transitions(self):
        occurrence=Occurrence("key","task",NOW,NOW)
        with self.assertRaises(ValueError):
            occurrence.start()
        current=occurrence.present().start()
        self.assertEqual(current.status,Status.STARTED)
        deferred=current.snooze(NOW,10)
        self.assertEqual(deferred.ready_at,NOW+timedelta(minutes=10))
        terminal=deferred.present().finish(Status.DONE)
        self.assertTrue(terminal.status.terminal)
        with self.assertRaises(ValueError):
            terminal.present()

    def test_settings_validate_ranges(self):
        for f in [lambda:Settings(work_start=time(18),work_end=time(8)),
                  lambda:Settings(snooze_minutes=0),lambda:Settings(focus_minutes=181)]:
            with self.assertRaises(ValueError):
                f()

    def test_focus_pause_resume(self):
        session=FocusSession.begin(FocusMode.WORK,NOW,25,"Return to draft")
        session=session.pause(NOW+timedelta(minutes=5))
        self.assertEqual(session.remaining(NOW+timedelta(minutes=20)),1200)
        session=session.resume(NOW+timedelta(minutes=30))
        self.assertEqual(session.end_at,NOW+timedelta(minutes=50))
        self.assertEqual(session.task_note,"Return to draft")

    def test_appstate_disallows_multiple_active(self):
        task=Task("Task","First",Schedule(time(9)))
        a=Occurrence("a",task.id,NOW,NOW).present()
        b=Occurrence("b",task.id,NOW,NOW).present()
        with self.assertRaises(ValueError):
            AppState(tasks=(task,),occurrences=(a,b))

    def test_optional_one_off_date(self):
        self.assertIsNone(parse_optional_date("  "))
        self.assertEqual(parse_optional_date(" 2028-02-29 "), date(2028, 2, 29))
        for value in ("2027-02-29", "20280229", "2028-W09-2"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "YYYY-MM-DD"):
                parse_optional_date(value)

    def test_ui_time_parser(self):
        self.assertEqual(parse_time("09:05"),time(9,5))
        self.assertEqual(parse_time(" 23:59 "), time(23, 59))
        for value in ("", "09:60", "9:5","25:00","09:05:00","xx:yy"):
            with self.assertRaises(ValueError):
                parse_time(value)


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.placement=DesktopPlacement((Rect(-1920,0,0,1040),Rect(0,0,1920,1040)))

    def test_negative_monitor_coordinates(self):
        self.assertEqual(self.placement.area_for(Point(-100,300)).left,-1920)
        self.assertEqual(self.placement.clamp(Point(-30,1030),110,100),Point(-110,940))

    def test_icon_anchor(self):
        point=self.placement.for_icon(Rect(-200,1040,-150,1080),110,100)
        self.assertEqual(point,Point(-230,936))

    def test_bubble_stays_in_bounds(self):
        result=self.placement.bubble(Point(-100,20),112,315,200)
        self.assertEqual(result.y,130)
        self.assertLessEqual(result.x+315,0)

    def test_disconnected_monitor_reanchors(self):
        placement=DesktopPlacement((Rect(0,0,1000,800),))
        self.assertEqual(placement.clamp(Point(-1800,800),112,102),Point(0,698))

    def test_movement_no_overshoot(self):
        movement=Movement(0,0,Point(100,0),1000)
        self.assertTrue(movement.advance(0.5))
        self.assertEqual(movement.point,Point(100,0))

    def test_movement_clamps_negative_time(self):
        movement=Movement(0,0,Point(50,0))
        self.assertFalse(movement.advance(-1))
        self.assertEqual(movement.point,Point(0,0))

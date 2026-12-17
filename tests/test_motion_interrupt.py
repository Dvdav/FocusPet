import runpy
import sys
import unittest
from unittest.mock import Mock, patch

from focuspet.animation import FrameClock, PetState
from focuspet.domain import Point, Rect
from focuspet.topology import Display


class MotionInterruptTests(unittest.TestCase):
    def setUp(self):
        # Exercise the actual route callbacks without creating a desktop window.
        with patch.dict(sys.modules, {"tkinter": Mock()}):
            view = runpy.run_module("focuspet.pet_view")["PetWindow"]
        pet = self.pet = view.__new__(view)
        pet.root = Mock()
        pet.desktop = Mock()
        area = Rect(0, 0, 1000, 800)
        pet.desktop.work_areas.return_value = (area,)
        pet.desktop.displays.return_value = (Display(area, area),)
        pet.renderer = Mock()
        pet.state = pet._desired_state = PetState.REMINDING
        pet.point = Point(0, 0)
        pet._timer = pet._movement = None
        pet.frame_clock = FrameClock(lambda: 0)
        pet._place = Mock()
        self.goal = Point(500, 300)
        self.arrived = Mock()
        pet.move_to(self.goal, True, self.arrived)

    def test_finish_places_once_and_cancels_pending_frame(self):
        self.pet.finish_motion()
        self.pet.finish_motion()
        self.pet._place.assert_called_with(self.goal)
        self.arrived.assert_called_once_with()
        self.pet.root.after_cancel.assert_called_once()
        self.assertEqual(self.pet.state, PetState.REMINDING)

    def test_disconnect_retargets_closest_visible_point(self):
        remaining = Rect(-1000, 0, 0, 800)
        self.pet.desktop.displays.return_value = (Display(remaining, remaining),)
        self.pet.desktop.work_areas.return_value = (remaining,)
        self.pet.ensure_visible()
        self.pet._place.assert_called_with(Point(-self.pet.width, 300))
        self.pet.root.after_cancel.assert_called_once()
        self.arrived.assert_called_once_with()
        self.assertIsNone(self.pet._movement)

    def test_reordered_monitors_keep_route_and_resizing_replans(self):
        original, = self.pet.desktop.displays.return_value
        other = Rect(1000, 0, 1800, 800)
        layout = (original, Display(other, other))
        self.pet.desktop.displays.return_value = layout
        self.pet.ensure_visible()
        self.pet.root.after_cancel.reset_mock()
        self.pet.desktop.displays.return_value = layout[::-1]
        self.pet.ensure_visible()
        self.pet.root.after_cancel.assert_not_called()
        self.pet.width, self.pet.height = 168, 153
        self.pet.ensure_visible()
        self.pet.root.after_cancel.assert_called_once()
        self.arrived.assert_not_called()
        self.pet.finish_motion()
        self.arrived.assert_called_once_with()

    def test_vertical_round_trip_until_event_queue_is_empty(self):
        pet = self.pet
        pet.cancel_motion()
        upper = Rect(0, -600, 800, 0)
        lower = Rect(0, 0, 800, 600)
        pet.desktop.displays.return_value = (Display(upper, upper), Display(lower, lower))
        now = 0.0
        pet.frame_clock = FrameClock(lambda: now)
        pet._place.side_effect = lambda point, clamp=True: setattr(pet, "point", point)
        pending = []
        def schedule(delay, callback):
            self.assertFalse(pending, "Only one animation callback may be pending")
            pending.append((delay, callback))
            return "animation"
        pet.root.after.side_effect = schedule
        for goal, crossing in ((Point(100, -350), PetState.CLIMBING),
                               (Point(200, 200), PetState.DROPPING)):
            with self.subTest(goal=goal):
                arrived = Mock()
                pet.renderer.reset_mock()
                pet.move_to(goal, True, arrived)
                ticks = 0
                while pending:
                    delay, callback = pending.pop()
                    self.assertGreater(delay, 0)
                    now += delay / 1000
                    callback()
                    ticks += 1
                    self.assertLess(ticks, 200, "Route did not terminate")
                states = [call.args[0] for call in pet.renderer.draw.call_args_list]
                self.assertIn(crossing, states)
                self.assertEqual(PetState.LANDING in states, crossing is PetState.DROPPING)
                self.assertEqual(states[-1], PetState.REMINDING)
                self.assertEqual(pet.point, goal)
                self.assertIsNone(pet._timer)
                self.assertIsNone(pet._movement)
                arrived.assert_called_once_with()

    def test_static_crossing_never_schedules_a_frame(self):
        pet = self.pet
        pet.cancel_motion()
        upper = Rect(0, -600, 800, 0)
        lower = Rect(0, 0, 800, 600)
        pet.desktop.displays.return_value = (Display(upper, upper), Display(lower, lower))
        pet.root.reset_mock()
        pet.renderer.reset_mock()
        goal = Point(100, -350)
        pet.move_to(goal, False, self.arrived)
        pet._place.assert_called_with(goal)
        pet.root.after.assert_not_called()
        pet.renderer.draw.assert_not_called()
        self.arrived.assert_called_once_with()

    def test_cancel_discards_destination_and_callback(self):
        self.pet.cancel_motion()
        self.pet.finish_motion()
        self.arrived.assert_not_called()
        self.assertEqual(self.pet._place.call_count, 1)
        self.assertIsNone(self.pet._movement)

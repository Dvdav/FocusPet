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
        pet._frame = 0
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

    def test_cancel_discards_destination_and_callback(self):
        self.pet.cancel_motion()
        self.pet.finish_motion()
        self.arrived.assert_not_called()
        self.assertEqual(self.pet._place.call_count, 1)
        self.assertIsNone(self.pet._movement)

import unittest
from dataclasses import replace

from focuspet.animation import FrameClock, Movement
from focuspet.domain import Point
from focuspet.storage import StateCodec, default_state


class TimingTests(unittest.TestCase):
    def test_distance_is_independent_of_frame_rate(self):
        for fps in (10, 25, 40):
            now = 0.0
            clock = FrameClock(lambda: now)
            movement = Movement(0, 0, Point(900, 0), speed=300)
            for _ in range(fps):
                now += 1 / fps
                movement.advance(clock.elapsed())
            self.assertEqual(movement.point, Point(300, 0))
            now += 100
            clock.reset()
            self.assertEqual(clock.elapsed(), 0)

    def test_pose_cadence_at_different_refresh_rates(self):
        for fps in (10, 25, 40):
            with self.subTest(fps=fps):
                movement = Movement(0, 0, Point(10000, 0))
                self.assertEqual(movement.sprite_frame, 0)
                for _ in range(fps):
                    movement.advance(1 / fps)
                self.assertEqual(movement.sprite_frame, 8)

    def test_pose_cadence_after_stall_or_negative_delta(self):
        movement = Movement(0, 0, Point(10000, 0))
        movement.advance(0.02)
        movement.advance(-1)
        self.assertEqual(movement.sprite_frame, 0)
        movement.advance(10)
        self.assertEqual(movement.sprite_frame, 1)

    def test_preferences_and_old_snapshots(self):
        state = default_state()
        settings = replace(state.settings, frame_rate=12, movement_speed=275)
        doc = StateCodec.encode(replace(state, settings=settings))
        self.assertEqual(StateCodec.decode(doc).settings, settings)
        for key, invalid in (("movement_speed", -1), ("frame_rate", 41)):
            with self.assertRaises(ValueError):
                replace(settings, **{key: invalid})
            del doc["state"]["settings"][key]
        self.assertEqual(StateCodec.decode(doc).settings, state.settings)

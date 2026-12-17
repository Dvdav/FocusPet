import unittest

from focuspet.animation import PetState
from focuspet.domain import Point, Rect
from focuspet.topology import Display, route


def display(left, top, right, bottom):
    bounds = Rect(left, top, right, bottom)
    return Display(bounds, bounds)


class TopologyTests(unittest.TestCase):
    def test_triangle_selects_requested_upper_display_and_returns(self):
        layout = (display(-800, -600, 0, 0), display(0, -600, 800, 0),
                  display(-400, 0, 400, 600))
        start = Point(-50, 200)
        for goal in (Point(-500, -400), Point(500, -400)):
            with self.subTest(goal=goal):
                up = route(layout, start, goal, 112, 102)
                self.assertEqual(up[-1].end, goal)
                self.assertEqual(up[1].state, PetState.CLIMBING)
                self.assertEqual(up[0].end.x, up[1].end.x)
                down = route(layout, goal, start, 112, 102)
                self.assertEqual(down[1].state, PetState.DROPPING)
                self.assertEqual(down[-1].end, start)

    def test_gap_and_insufficient_edge_use_instant_fallback(self):
        first = display(0, 0, 500, 500)
        for second in (display(510, 0, 1010, 500), display(500, 490, 1000, 990)):
            goal = Point(second.work.left + 5, second.work.top + 5)
            self.assertEqual(route((first, second), Point(0, 0), goal, 112, 102), ())

    def test_horizontal_route_via_intermediate_display(self):
        layout = tuple(display(i, 0, i + 500, 500) for i in (-500, 0, 500))
        legs = route(layout, Point(-400, 100), Point(600, 100), 112, 102)
        self.assertEqual(len(legs), 5)
        self.assertTrue(all(leg.state is PetState.WALKING for leg in legs))

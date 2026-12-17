"""Small, testable pet movement engine."""
from dataclasses import dataclass
from enum import Enum
from math import hypot

from .domain import Point


class PetState(str, Enum):
    IDLE = "idle"
    WALKING = "walking"
    REMINDING = "reminding"
    FOCUS = "focus"
    RESTING = "resting"


@dataclass(slots=True)
class Movement:
    x: float
    y: float
    destination: Point
    speed: float = 600.0

    @property
    def point(self) -> Point:
        return Point(round(self.x), round(self.y))

    def advance(self, seconds: float) -> bool:
        """Return True on arrival; no overshoot or unbounded catch-up."""
        dx, dy = self.destination.x - self.x, self.destination.y - self.y
        distance = hypot(dx, dy)
        travel = self.speed * max(0, min(seconds, 0.1))
        if distance <= travel or distance == 0:
            self.x, self.y = self.destination.x, self.destination.y
            return True
        self.x += travel * dx / distance
        self.y += travel * dy / distance
        return False

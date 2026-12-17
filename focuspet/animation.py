"""Small, testable pet movement engine."""
from dataclasses import dataclass, field
from enum import Enum
from math import hypot
from typing import Callable

from .domain import FocusMode, Point


class PetState(str, Enum):
    IDLE = "idle"
    WALKING = "walking"
    CLIMBING = "climbing"
    DROPPING = "dropping"
    LANDING = "landing"
    REMINDING = "reminding"
    FOCUS = "focus"
    RESTING = "resting"
    MENU_ONLY = "menu_only"
    COMPLETED = "completed"


def companion_state(mode: FocusMode | None, quiet: bool, show_during_work: bool, completion: bool) -> PetState:
    if mode is FocusMode.WORK:
        return PetState.FOCUS if show_during_work else PetState.MENU_ONLY
    if mode is FocusMode.BREAK or quiet:
        return PetState.RESTING
    return PetState.COMPLETED if completion else PetState.IDLE


class FrameClock:
    def __init__(self, monotonic: Callable[[], float]):
        self.monotonic = monotonic
        self.reset()

    def reset(self) -> None:
        self.previous = self.monotonic()

    def elapsed(self) -> float:
        now = self.monotonic()
        seconds = now - self.previous
        self.previous = now
        return seconds


@dataclass(slots=True)
class Movement:
    x: float
    y: float
    destination: Point
    speed: float = 600.0
    _elapsed_ns: int = field(default=0, init=False, repr=False)

    @property
    def sprite_frame(self) -> int:
        # Preserve the original pose cadence of three updates at 25 FPS.
        return self._elapsed_ns // 120_000_000

    @property
    def point(self) -> Point:
        return Point(round(self.x), round(self.y))

    def advance(self, seconds: float) -> bool:
        """Return True on arrival; no overshoot or unbounded catch-up."""
        dx, dy = self.destination.x - self.x, self.destination.y - self.y
        distance = hypot(dx, dy)
        elapsed = max(0, min(seconds, 0.1))
        self._elapsed_ns += round(elapsed * 1_000_000_000)
        travel = self.speed * elapsed
        if distance <= travel or distance == 0:
            self.x, self.y = self.destination.x, self.destination.y
            return True
        self.x += travel * dx / distance
        self.y += travel * dy / distance
        return False

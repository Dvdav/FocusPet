"""Plan safe pet movement between monitor work areas in virtual coordinates."""
from collections import deque
from dataclasses import dataclass

from .animation import PetState
from .domain import Point, Rect


@dataclass(frozen=True, slots=True)
class Display:
    bounds: Rect
    work: Rect


@dataclass(frozen=True, slots=True)
class Leg:
    end: Point
    state: PetState


def crossing(a: Display, b: Display, goal: Point, w: int, h: int) -> tuple[Leg, Leg] | None:
    if a.bounds.bottom == b.bounds.top or b.bounds.bottom == a.bounds.top:
        lo, hi = max(a.work.left, b.work.left), min(a.work.right, b.work.right) - w
        if lo <= hi:
            x = max(lo, min(goal.x, hi))
            down = a.bounds.bottom == b.bounds.top
            return (Leg(Point(x, a.work.bottom-h if down else a.work.top), PetState.WALKING),
                    Leg(Point(x, b.work.top if down else b.work.bottom-h),
                        PetState.DROPPING if down else PetState.CLIMBING))
    if a.bounds.right == b.bounds.left or b.bounds.right == a.bounds.left:
        lo, hi = max(a.work.top, b.work.top), min(a.work.bottom, b.work.bottom) - h
        if lo <= hi:
            y = max(lo, min(goal.y, hi))
            right = a.bounds.right == b.bounds.left
            return (Leg(Point(a.work.right-w if right else a.work.left, y), PetState.WALKING),
                    Leg(Point(b.work.left if right else b.work.right-w, y), PetState.WALKING))
    return None


def route(displays: tuple[Display, ...], start: Point, goal: Point, w: int, h: int) -> tuple[Leg, ...]:
    source = next((d for d in displays if d.work.contains(start)), None)
    destination = next((d for d in displays if d.work.contains(goal)), None)
    if source is None or destination is None:
        return ()
    queue = deque([(source, ())])
    visited = {source}
    while queue:
        current, path = queue.popleft()
        if current == destination:
            return path + (Leg(goal, PetState.WALKING),)
        for neighbor in displays:
            if neighbor in visited:
                continue
            edge = crossing(current, neighbor, goal, w, h)
            if edge:
                visited.add(neighbor)
                queue.append((neighbor, path + edge))
    return ()

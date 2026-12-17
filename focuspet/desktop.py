"""Desktop geometry and optional, narrowly scoped Windows taskbar discovery."""
from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from typing import Callable

from .topology import Display
from .domain import Point, Rect


class DesktopPlacement:
    """Pure geometry: select the nearest work area and keep windows on-screen."""

    def __init__(self, areas: tuple[Rect, ...]):
        if not areas:
            raise ValueError("At least one work area is required.")
        self.areas = areas

    def area_for(self, point: Point) -> Rect:
        def distance(area: Rect) -> int:
            projected = area.clamp(point)
            return (point.x - projected.x) ** 2 + (point.y - projected.y) ** 2
        return next((area for area in self.areas if area.contains(point)), None) or min(self.areas, key=distance)

    def clamp(self, point: Point, width: int, height: int) -> Point:
        return self.area_for(point).clamp(point, width, height)

    def for_icon(self, icon: Rect, width: int, height: int) -> Point:
        center = Point((icon.left + icon.right) // 2, (icon.top + icon.bottom) // 2)
        point = Point(center.x - width // 2, icon.top - height - 4)
        return self.area_for(center).clamp(point, width, height)

    def bubble(self, pet: Point, pet_width: int, bubble_width: int, bubble_height: int, pet_height: int = 102) -> Point:
        area = self.area_for(pet)
        above = Point(pet.x + (pet_width - bubble_width) // 2, pet.y - bubble_height - 8)
        below = Point(above.x, pet.y + pet_height + 8)
        preferred = above if above.y >= area.top else below
        return area.clamp(preferred, bubble_width, bubble_height)


class StaticDesktop:
    """Fallback used on non-Windows systems or when native geometry isn't available."""

    def __init__(self, work_area: Callable[[], Rect]):
        self._work_area = work_area

    def work_areas(self) -> tuple[Rect, ...]:
        return (self._work_area(),)

    def displays(self) -> tuple[Display, ...]:
        return tuple(Display(area, area) for area in self.work_areas())

    def locate(self, application: str) -> Rect | None:
        return None


class MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


class WindowsDesktop:
    """Enumerates monitors; UIA searches only Explorer's taskbar button names/rectangles.

    No foreground window inspection, application contents, screenshots, clicks or keys.
    pywinauto is optional; unsupported/ambiguous taskbars return no match.
    """

    def __init__(self, fallback: StaticDesktop):
        self._fallback = fallback

    def work_areas(self) -> tuple[Rect, ...]:
        return tuple(display.work for display in self.displays())

    def displays(self) -> tuple[Display, ...]:
        if os.name != "nt":
            return self._fallback.displays()
        try:
            user32 = ctypes.windll.user32
            areas: list[Display] = []
            callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                               ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

            @callback_type
            def callback(monitor, _dc, _rect, _data):
                info = MonitorInfo()
                info.cbSize = ctypes.sizeof(info)
                if user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                    r = info.rcWork
                    m = info.rcMonitor
                    areas.append(Display(Rect(m.left, m.top, m.right, m.bottom),
                                         Rect(r.left, r.top, r.right, r.bottom)))
                return True

            user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
            user32.GetMonitorInfoW.restype = wintypes.BOOL
            user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                                   callback_type, wintypes.LPARAM]
            user32.EnumDisplayMonitors.restype = wintypes.BOOL
            user32.EnumDisplayMonitors(None, None, callback, 0)
            return tuple(areas) or self._fallback.displays()
        except (AttributeError, OSError, TypeError):
            return self._fallback.displays()

    def locate(self, application: str) -> Rect | None:
        if os.name != "nt" or not application.strip():
            return None
        try:
            # Import on demand: running without optional dependencies is supported.
            from pywinauto import Desktop
            from comtypes import CoInitializeEx, CoUninitialize
            CoInitializeEx(0)
            try:
                desktop = Desktop(backend="uia")
                matches: set[Rect] = set()
                token = application.casefold().strip()
                for cls in ("Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
                    # Top-level selectors are restricted to the Explorer taskbar classes.
                    for bar in desktop.windows(class_name=cls, visible_only=True):
                        for button in bar.descendants(control_type="Button"):
                            name = (button.element_info.name or "").casefold()
                            if token not in name:
                                continue
                            r = button.rectangle()
                            rectangle = Rect(r.left, r.top, r.right, r.bottom)
                            if rectangle.right > rectangle.left and rectangle.bottom > rectangle.top:
                                matches.add(rectangle)
                return next(iter(matches)) if len(matches) == 1 else None
            finally:
                CoUninitialize()
        except Exception:
            # UIA may be disabled, blocked, or incompatible with a Windows build.
            # Do not log accessible button names or contents.
            return None


class WindowPositioner:
    """Tk coordinate adapter; Windows uses physical virtual-desktop coordinates."""

    @staticmethod
    def configure_dpi() -> None:
        if os.name == "nt":
            try:
                # Best effort before creating Tk. Never change OS settings.
                method = ctypes.windll.user32.SetProcessDpiAwarenessContext
                method.argtypes = [ctypes.c_void_p]
                method.restype = wintypes.BOOL
                method(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
            except (AttributeError, OSError):
                pass

    @staticmethod
    def _hwnd(window) -> int:
        user32 = ctypes.windll.user32
        user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        user32.GetAncestor.restype = wintypes.HWND
        handle = window.winfo_id()
        return user32.GetAncestor(handle, 2) or handle  # GA_ROOT

    @classmethod
    def no_activate(cls, window) -> None:
        if os.name != "nt":
            return
        try:
            user32 = ctypes.windll.user32
            getter = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            setter = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            getter.argtypes = [wintypes.HWND, ctypes.c_int]
            getter.restype = ctypes.c_ssize_t
            setter.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            setter.restype = ctypes.c_ssize_t
            hwnd = cls._hwnd(window)
            style = getter(hwnd, -20)
            setter(hwnd, -20, style | 0x08000000 | 0x80)  # NOACTIVATE | TOOLWINDOW
        except (AttributeError, OSError):
            pass

    @classmethod
    def place(cls, window, point: Point) -> None:
        if os.name == "nt":
            try:
                method = ctypes.windll.user32.SetWindowPos
                method.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
                method.restype = wintypes.BOOL
                flags = 0x0001 | 0x0004 | 0x0010  # NOSIZE | NOZORDER | NOACTIVATE
                if method(cls._hwnd(window), None, point.x, point.y, 0, 0, flags):
                    return
            except (AttributeError, OSError):
                pass
        window.geometry(f"+{max(0, point.x)}+{max(0, point.y)}")

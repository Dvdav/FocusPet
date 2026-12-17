"""Tk desktop overlay and original vector-drawn fox character."""
from __future__ import annotations

import os
import time
import tkinter as tk
from typing import Callable

from .topology import route
from .characters import CharacterCatalog
from .animation import FrameClock, Movement, PetState
from .desktop import DesktopPlacement, WindowPositioner
from .domain import Point
from .ports import DesktopLocator

KEY = "#ff00ff"
BG = "#fbf5eb"
INK = "#26352e"
ACCENT = "#315e4c"


class PetWindow:
    width, height = 112, 102
    frame_ms = 40
    movement_speed = 600

    def __init__(self, root: tk.Tk, desktop: DesktopLocator,
                 on_menu: Callable[[tk.Event], None], on_settings: Callable[[], None],
                 position_changed: Callable[[], None], characters: CharacterCatalog):
        self.characters = characters
        self.root, self.desktop = root, desktop
        self.position_changed = position_changed
        self.state = PetState.IDLE
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True)
        color = KEY if os.name == "nt" else BG
        self.window.configure(bg=color)
        if os.name == "nt":
            try:
                self.window.attributes("-transparentcolor", KEY)
            except tk.TclError:
                color = BG
                self.window.configure(bg=color)
        self.canvas = tk.Canvas(self.window, width=self.width, height=self.height,
                                bg=color, highlightthickness=0, borderwidth=0,
                                takefocus=False, cursor="hand2")
        self.canvas.pack()
        self.character = "Fox"
        self.renderer = self.characters.create(self.character, self.canvas)
        self.renderer.draw(self.state)
        self.window.geometry(f"{self.width}x{self.height}+0+0")
        self.window.update_idletasks()
        WindowPositioner.no_activate(self.window)
        area = self.desktop.work_areas()[0]
        self.point = Point(area.right-self.width-16, area.bottom-self.height-8)
        self._movement: Movement | None = None
        self._destination: Point | None = None
        self._arrived: Callable[[], None] | None = None
        self._frame = 0
        self._timer = None
        self.frame_clock = FrameClock(time.monotonic)
        self._drag_offset = Point(0,0)
        self._desired_state = PetState.IDLE
        self.canvas.bind("<ButtonPress-1>", self._drag_start)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<Double-Button-1>", lambda _e: on_settings())
        self.canvas.bind("<Button-3>", on_menu)
        self.window.deiconify()
        WindowPositioner.no_activate(self.window)
        self._place(self.point)

    def _place(self, point: Point, clamp: bool = True) -> None:
        self.point = (DesktopPlacement(self.desktop.work_areas()).clamp(
            point, self.width, self.height) if clamp else point)
        WindowPositioner.place(self.window, self.point)
        self.position_changed()

    def set_character(self, name: str) -> None:
        name = self.characters.resolve(name)
        if name != self.character:
            scale = self.renderer.scale
            self.renderer = self.characters.create(name, self.canvas)
            self.character = name
            self.renderer.scale = scale
            self.renderer.draw(self.state)

    def set_timing(self, speed: int, fps: int) -> None:
        self.frame_ms = round(1000 / fps)
        self.movement_speed = speed
        if self._movement:
            self._movement.speed = speed

    def set_large(self, large: bool) -> None:
        scale = 1.5 if large else 1.0
        if self.renderer.scale == scale:
            return
        self.renderer.scale = scale
        self.width, self.height = int(112 * scale), int(102 * scale)
        self.canvas.configure(width=self.width, height=self.height)
        self.window.geometry(f"{self.width}x{self.height}")
        self.renderer.draw(self.state)
        self.ensure_visible()
        self.position_changed()

    def set_state(self, state: PetState) -> None:
        self._desired_state = state
        if not self._movement and self.state is not state:
            self.state = state
            self.renderer.draw(state)

    def move_to(self, point: Point, animated: bool, arrived: Callable[[], None] | None = None) -> None:
        self.cancel_motion()
        self._layout = self.desktop.displays()
        self._route_size = self.width, self.height
        placement = DesktopPlacement(tuple(display.work for display in self._layout))
        destination = placement.clamp(point, self.width, self.height)
        legs = route(self._layout, self.point, destination, self.width, self.height) if animated else ()
        if not legs or self.point == destination:
            self._place(destination)
            if arrived:
                arrived()
            return
        self._destination = destination
        self._arrived = arrived
        self._legs = iter(legs)
        self._next_leg()

    def _next_leg(self) -> None:
        self._timer = None
        leg = next(self._legs, None)
        if leg is None:
            self.finish_motion()
            return
        destination = leg.end
        self._movement = Movement(self.point.x,self.point.y,destination,self.movement_speed)
        self.frame_clock.reset()
        self.state = leg.state
        self._step()

    def _step(self) -> None:
        self._timer = None
        if not self._movement:
            return
        done = self._movement.advance(self.frame_clock.elapsed())
        self._frame += 1
        self._place(self._movement.point, clamp=False)
        self.renderer.draw(self.state,self._frame//3)
        if done:
            delay = self.frame_ms
            if self.state is PetState.DROPPING:
                self.renderer.draw(PetState.LANDING)
                delay = 120
            self._timer = self.root.after(delay, self._next_leg)
        else:
            self._timer = self.root.after(self.frame_ms, self._step)

    def finish_motion(self) -> None:
        destination, arrived = self._destination, self._arrived
        if destination is None:
            return
        self.cancel_motion()
        self._place(destination)
        if arrived:
            arrived()

    def cancel_motion(self) -> None:
        self._destination = None
        self._arrived = None
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        self._movement = None
        if self.state in (PetState.WALKING, PetState.CLIMBING, PetState.DROPPING):
            self.state = self._desired_state
            self.renderer.draw(self.state)

    def _drag_start(self, event: tk.Event) -> None:
        self.cancel_motion()
        self._drag_offset = Point(event.x,event.y)

    def _drag(self, event: tk.Event) -> None:
        self._place(Point(event.x_root-self._drag_offset.x,event.y_root-self._drag_offset.y))

    def ensure_visible(self) -> None:
        if self._movement:
            displays = self.desktop.displays()
            if (set(displays) != set(self._layout)
                    or self._route_size != (self.width, self.height)):
                # Preserve the arrival action when replacing an obsolete route.
                self.move_to(self._destination, True, self._arrived)
            return
        point = DesktopPlacement(self.desktop.work_areas()).clamp(self.point,self.width,self.height)
        if point != self.point:
            self._place(point)


class ReminderWindow:
    width = 315

    def __init__(self, root: tk.Tk, desktop: DesktopLocator, pet: PetWindow):
        self.desktop, self.pet = desktop, pet
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost",True)
        self.panel = tk.Frame(self.window,bg=BG,highlightbackground="#d2c8b7",highlightthickness=1,
                              padx=15,pady=13)
        self.panel.pack(fill="both",expand=True)
        self.title = tk.Label(self.panel,bg=BG,fg=INK,font=("Segoe UI",12,"bold"),
                              wraplength=275,justify="left",anchor="w")
        self.title.pack(fill="x")
        self.message = tk.Label(self.panel,bg=BG,fg=INK,font=("Segoe UI",10),
                                wraplength=275,justify="left",anchor="w")
        self.message.pack(fill="x",pady=(7,10))
        self.actions = tk.Frame(self.panel,bg=BG)
        self.actions.pack(fill="x")
        self.visible = False
        self.high_contrast = False

    def set_contrast(self, enabled: bool) -> None:
        if enabled == self.high_contrast:
            return
        self.high_contrast = enabled
        bg, fg = ("black", "white") if enabled else (BG, INK)
        self.panel.configure(bg=bg, highlightbackground=fg if enabled else "#d2c8b7")
        self.actions.configure(bg=bg)
        for label in (self.title, self.message):
            label.configure(bg=bg, fg=fg)
        for i, button in enumerate(self.actions.winfo_children()):
            self._style_button(button, i)

    def _style_button(self, button, index):
        if self.high_contrast:
            button.configure(bg="white", fg="black", activebackground="black", activeforeground="white")
        else:
            button.configure(bg=ACCENT if index == 0 else "#ede4d6", fg="white" if index == 0 else INK,
                             activebackground="#d5ddcf", activeforeground=INK)

    def show(self, title: str, message: str, actions: list[tuple[str, Callable[[], None]]]) -> None:
        self.title.configure(text=title)
        self.message.configure(text=message)
        for child in self.actions.winfo_children():
            child.destroy()
        for i,(label,callback) in enumerate(actions):
            # Two compact rows; labels always stay within the card width.
            button = tk.Button(self.actions,text=label,command=callback,
                               bg=ACCENT if i==0 else "#ede4d6",fg="white" if i==0 else INK,
                               relief="flat",padx=5,pady=5,activebackground="#d5ddcf",
                               font=("Segoe UI",9),takefocus=True)
            self._style_button(button, i)
            button.grid(row=i//2,column=i%2,sticky="ew",padx=2,pady=2)
        self.actions.grid_columnconfigure(0,weight=1)
        self.actions.grid_columnconfigure(1,weight=1)
        self.window.geometry(f"{self.width}x{self.panel.winfo_reqheight()}")
        self.window.update_idletasks()
        self.window.geometry(f"{self.width}x{self.panel.winfo_reqheight()}")
        self.visible = True
        WindowPositioner.no_activate(self.window)
        self.reposition()
        self.window.deiconify()
        WindowPositioner.no_activate(self.window)
        self.reposition()

    def reposition(self) -> None:
        if not self.visible:
            return
        height = self.panel.winfo_reqheight()
        point = DesktopPlacement(self.desktop.work_areas()).bubble(
            self.pet.point,self.pet.width,self.width,height,self.pet.height)
        WindowPositioner.place(self.window,point)

    def hide(self) -> None:
        self.visible = False
        self.window.withdraw()

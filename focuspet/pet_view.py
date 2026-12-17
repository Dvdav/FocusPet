"""Tk desktop overlay and original vector-drawn fox character."""
from __future__ import annotations

import os
import time
import tkinter as tk
from typing import Callable

from .animation import Movement, PetState
from .desktop import DesktopPlacement, WindowPositioner
from .domain import Point
from .ports import DesktopLocator

KEY = "#ff00ff"
BG = "#fbf5eb"
INK = "#26352e"
ACCENT = "#315e4c"


class FoxRenderer:
    """Original little red fox using simple canvas vector shapes."""

    def __init__(self, canvas: tk.Canvas):
        self.canvas = canvas
        self.scale = 1.0

    def draw(self, state: PetState, frame: int = 0) -> None:
        c = self.canvas
        c.delete("all")
        if state is PetState.MENU_ONLY:
            c.create_oval(5, 5, 39, 39, fill=ACCENT, outline="white")
            c.create_text(22, 21, text="•••", fill="white")
            c.scale("all", 0, 0, self.scale, self.scale)
            return
        bounce = -2 if state is PetState.WALKING and frame % 2 else 0
        def poly(coords, fill, outline=""):
            c.create_polygon(*[v + bounce if i % 2 else v for i, v in enumerate(coords)],
                             fill=fill, outline=outline, width=2, joinstyle="round")
        def oval(x1, y1, x2, y2, color):
            c.create_oval(x1, y1+bounce, x2, y2+bounce, fill=color, outline="")
        rust, orange, cream, dark = "#b94d2e", "#eb864e", "#fff1d5", "#392d2b"
        # Curled tail, seated body and feet.
        poly([72,67, 94,51, 102,58, 103,72, 92,88, 65,86], rust)
        poly([94,51, 102,58, 103,72, 96,80, 90,66], cream)
        oval(30,48,82,92,orange)
        oval(40,57,65,88,cream)
        foot_shift = 5 if state is PetState.WALKING and frame % 2 else 0
        oval(31+foot_shift,84,49+foot_shift,96,dark)
        oval(60-foot_shift,84,78-foot_shift,96,dark)
        # Ears and face.
        poly([25,36, 20,5, 44,19, 62,18, 83,7, 80,39], rust)
        poly([27,15, 30,30, 41,23], "#fcb99b")
        poly([74,16, 65,24, 76,30], "#fcb99b")
        poly([23,33, 40,22, 65,21, 83,33, 83,49, 57,67, 48,66, 22,48], orange)
        poly([23,39, 43,49, 53,58, 62,48, 82,38, 81,50, 57,65, 48,65, 23,50], cream)
        if state in {PetState.RESTING, PetState.FOCUS}:
            c.create_line(37,43+bounce,43,47+bounce,49,43+bounce,width=2,fill=dark,smooth=True)
            c.create_line(60,43+bounce,66,47+bounce,72,43+bounce,width=2,fill=dark,smooth=True)
        else:
            oval(41,40,47,48,dark)
            oval(63,40,69,48,dark)
        oval(50,53,60,59,dark)
        c.create_line(55,59+bounce,55,62+bounce,50,63+bounce,fill=dark,width=1)
        if state is PetState.COMPLETED:
            poly([94,5, 97,12, 104,15, 97,18, 94,25, 91,18, 84,15, 91,12], "#e1b844")
        if state is PetState.REMINDING:
            c.create_oval(87,7,104,24,fill="#315e4c",outline="")
            c.create_text(95,15,text="!",fill="white",font=("Segoe UI",10,"bold"))
        c.scale("all", 0, 0, self.scale, self.scale)


class PetWindow:
    width, height = 112, 102
    FRAME_MS = 40

    def __init__(self, root: tk.Tk, desktop: DesktopLocator,
                 on_menu: Callable[[tk.Event], None], on_settings: Callable[[], None],
                 position_changed: Callable[[], None]):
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
        self.renderer = FoxRenderer(self.canvas)
        self.renderer.draw(self.state)
        self.window.geometry(f"{self.width}x{self.height}+0+0")
        self.window.update_idletasks()
        WindowPositioner.no_activate(self.window)
        area = self.desktop.work_areas()[0]
        self.point = Point(area.right-self.width-16, area.bottom-self.height-8)
        self._movement: Movement | None = None
        self._frame = 0
        self._timer = None
        self._last_frame = time.monotonic()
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
        destination = DesktopPlacement(self.desktop.work_areas()).clamp(point,self.width,self.height)
        if not animated or self.point == destination:
            self._place(destination)
            if arrived:
                arrived()
            return
        # A long jump between monitors should last at most about 2 seconds.
        distance = ((destination.x-self.point.x)**2 + (destination.y-self.point.y)**2)**0.5
        self._movement = Movement(self.point.x,self.point.y,destination,max(600,distance/2))
        self._last_frame = time.monotonic()
        self.state = PetState.WALKING
        self._step(arrived)

    def _step(self, arrived: Callable[[], None] | None) -> None:
        self._timer = None
        if not self._movement:
            return
        now = time.monotonic()
        done = self._movement.advance(now-self._last_frame)
        self._last_frame = now
        self._frame += 1
        self._place(self._movement.point, clamp=done)
        self.renderer.draw(PetState.WALKING,self._frame//3)
        if done:
            self._movement = None
            self.state = self._desired_state
            self.renderer.draw(self.state)
            if arrived:
                arrived()
        else:
            self._timer = self.root.after(self.FRAME_MS, lambda: self._step(arrived))

    def cancel_motion(self) -> None:
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        self._movement = None
        if self.state is PetState.WALKING:
            self.state = self._desired_state
            self.renderer.draw(self.state)

    def _drag_start(self, event: tk.Event) -> None:
        self.cancel_motion()
        self._drag_offset = Point(event.x,event.y)

    def _drag(self, event: tk.Event) -> None:
        self._place(Point(event.x_root-self._drag_offset.x,event.y_root-self._drag_offset.y))

    def ensure_visible(self) -> None:
        if not self._movement:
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
            self.pet.point,self.pet.width,self.width,height)
        WindowPositioner.place(self.window,point)

    def hide(self) -> None:
        self.visible = False
        self.window.withdraw()

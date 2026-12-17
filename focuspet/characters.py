"""Original canvas characters and the built-in renderer registry."""
from __future__ import annotations

from pathlib import Path
from math import ceil
from .skin_pack import SkinPack, load_pack
from typing import TYPE_CHECKING, Callable, Protocol

from .animation import PetState

if TYPE_CHECKING:
    import tkinter as tk

ACCENT = "#315e4c"


class CharacterRenderer(Protocol):
    scale: float

    def draw(self, state: PetState, frame: int = 0) -> None: ...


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
        transition_pose(c, state, frame)
        c.scale("all", 0, 0, self.scale, self.scale)


class AlienRenderer:
    def __init__(self, canvas: tk.Canvas):
        self.canvas = canvas
        self.scale = 1.0

    def draw(self, state: PetState, frame: int = 0) -> None:
        c = self.canvas
        if state is PetState.MENU_ONLY:
            menu = FoxRenderer(c)
            menu.scale = self.scale
            menu.draw(state)
            return
        c.delete("all")
        dy = 2 if state is PetState.WALKING and frame % 2 else 0
        c.create_line(55, 33, 62, 12, fill="#225d80", width=4)
        c.create_oval(57, 6, 69, 17, fill="#72ede4", outline="#225d80")
        for x in (26, 48, 70):
            c.create_oval(x, 73, x + 17, 91, fill="#326f9b", outline="")
        c.create_oval(16, 25, 96, 84, fill="#60bcea", outline="#225d80", width=2)
        c.create_oval(30, 38, 81, 65, fill="#244760", outline="")
        for x in (39, 62):
            if state in (PetState.FOCUS, PetState.RESTING):
                c.create_line(x, 52, x + 8, 52, fill="#b9fff0", width=2)
            else:
                c.create_oval(x, 46, x + 8, 57, fill="#b9fff0", outline="")
        if state in (PetState.REMINDING, PetState.COMPLETED):
            c.create_text(96, 15, text="!" if state is PetState.REMINDING else "★",
                          fill="#856300", font=("Segoe UI", 15, "bold"))
        c.move("all", 0, dy)
        transition_pose(c, state, frame)
        c.scale("all", 0, 0, self.scale, self.scale)


def transition_pose(canvas: tk.Canvas, state: PetState, frame: int) -> None:
    if state is PetState.CLIMBING:
        canvas.move("all", 2 if frame % 2 else -2, -2)
    elif state is PetState.DROPPING:
        canvas.scale("all", 56, 90, 0.96, 1.03)
    elif state is PetState.LANDING:
        canvas.scale("all", 56, 90, 1.04, 0.92)


CHARACTERS: dict[str, Callable[[tk.Canvas], CharacterRenderer]] = {
    "Fox": FoxRenderer,
    "Blue alien": AlienRenderer,
}


def resolve_character(name: str) -> str:
    return name if name in CHARACTERS else "Fox"


def create_renderer(name: str, canvas: tk.Canvas) -> CharacterRenderer:
    return CHARACTERS[resolve_character(name)](canvas)

class SpriteRenderer:
    def __init__(self, canvas: tk.Canvas, pack: SkinPack):
        self.canvas = canvas
        self.pack = pack
        self.scale = 1.0
        self.images = {}
        self.fallback = FoxRenderer(canvas)

    def draw(self, state: PetState, frame: int = 0) -> None:
        import tkinter as tk

        self.fallback.scale = self.scale
        if state is PetState.MENU_ONLY:
            self.fallback.draw(state)
            return
        sequence = self.pack.frames.get(state.value, self.pack.frames["idle"])
        filename = sequence[frame % len(sequence)]
        key = (filename, self.scale)
        if key not in self.images:
            try:
                source = tk.PhotoImage(master=self.canvas, data=self.pack.images[filename], format="png")
                zoom = 3 if self.scale > 1 else 2
                sample = max(2, ceil(zoom * source.width() / (112 * self.scale)),
                             ceil(zoom * source.height() / (102 * self.scale)))
                self.images[key] = source.zoom(zoom).subsample(sample)
            except tk.TclError:
                self.images[key] = None
        image = self.images[key]
        if image is None:
            self.fallback.draw(state, frame)
            return
        self.canvas.delete("all")
        self.canvas.create_image(56 * self.scale, 51 * self.scale, image=image)


class CharacterCatalog:
    def __init__(self, folder: Path):
        self.packs = {}
        try:
            if folder.is_symlink() or folder.resolve() != folder.parent.resolve() / folder.name:
                return
            for child in folder.iterdir():
                if len(self.packs) >= 8:
                    break
                if child.is_symlink() or not child.is_dir() or child.resolve().parent != folder.resolve():
                    continue
                try:
                    pack = load_pack(child)
                except (ValueError, OSError, RecursionError):
                    continue
                if pack.name not in CHARACTERS:
                    self.packs.setdefault(pack.name, pack)
        except OSError:
            pass

    @property
    def names(self) -> tuple[str, ...]:
        return (*CHARACTERS, *self.packs)

    def resolve(self, name: str) -> str:
        return name if name in self.packs else resolve_character(name)

    def create(self, name: str, canvas: tk.Canvas) -> CharacterRenderer:
        if name in self.packs:
            return SpriteRenderer(canvas, self.packs[name])
        return create_renderer(name, canvas)

"""Composition root. Run with python -m focuspet."""
from __future__ import annotations

import argparse
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from .application import FocusPetService
from .clock import SystemClock
from .characters import CharacterCatalog
from .controller import DesktopController
from .desktop import StaticDesktop, WindowsDesktop, WindowPositioner
from .domain import Rect
from .instance import InstanceLock
from .storage import JsonStateRepository, local_state_path


def main() -> int:
    parser=argparse.ArgumentParser(description="FocusPet local desktop companion")
    parser.add_argument("--data-dir",type=Path,help="Use a separate local data directory (for testing).")
    args=parser.parse_args()
    state_path=args.data_dir/"state.json" if args.data_dir else local_state_path()
    WindowPositioner.configure_dpi()
    try:
        root=tk.Tk()
    except tk.TclError:
        print("FocusPet requires Tk and a graphical desktop session.",file=sys.stderr)
        return 1
    root.withdraw()
    try:
        with InstanceLock(state_path.with_suffix(".lock")):
            repository=JsonStateRepository(state_path)
            service=FocusPetService(repository,SystemClock())
            fallback=StaticDesktop(lambda:Rect(0,0,root.winfo_screenwidth(),root.winfo_screenheight()))
            desktop=WindowsDesktop(fallback) if os.name=="nt" else fallback
            controller=DesktopController(root,service,desktop,CharacterCatalog(state_path.parent / "skins"))
            root.protocol("WM_DELETE_WINDOW",controller.close)
            root.mainloop()
    except (ValueError,OSError,RuntimeError) as error:
        # Keep personal data and paths out of output. Don't overwrite unreadable state.
        messagebox.showerror("FocusPet",str(error) if isinstance(error,(ValueError,RuntimeError))
                             else "Cannot access FocusPet local data.",parent=root)
        return 1
    finally:
        try:
            root.destroy()
        except tk.TclError:
            pass
    return 0


if __name__=="__main__":
    raise SystemExit(main())

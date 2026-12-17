"""Prevent two processes from overwriting the same local state."""
from __future__ import annotations

import os
from pathlib import Path


class InstanceLock:
    def __init__(self,path:Path):
        self.path=path
        self.handle=None

    def __enter__(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.handle=self.path.open("a+b")
        try:
            if os.name=="nt":
                import msvcrt
                self.handle.seek(0,os.SEEK_END)
                if self.handle.tell()==0:
                    self.handle.write(b"\0")
                    self.handle.flush()
                self.handle.seek(0)
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            return self
        except OSError as error:
            self.handle.close()
            self.handle=None
            raise RuntimeError("FocusPet is already running with this data folder.") from error

    def __exit__(self,*_):
        if self.handle:
            self.handle.close()  # the OS releases the lock, including on process exit
            self.handle=None

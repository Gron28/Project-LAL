"""What happened in a call, line by line with the time, for whoever wants to find out why something went wrong.

One text file for each start of the program, in the folder “logs”. It holds words, and never sound.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time

KEPT = 30                       # files; older ones are deleted


class Diary:
    def __init__(self, folder):
        self.folder, self.path, self.lock, self.busy = folder, None, threading.Lock(), None

    def __call__(self, what, text=""):
        """One line. A full disk must not stop a call."""
        now = time.time()
        line = f"{time.strftime('%H:%M:%S', time.localtime(now))}.{int(now * 10) % 10}  {what:<12} {' / '.join(str(text).splitlines())}"
        try:
            with self.lock:
                if self.path is None:
                    self.folder.mkdir(parents=True, exist_ok=True)
                    for old in sorted(self.folder.glob("call_*.txt"))[:-KEPT]:
                        old.unlink(missing_ok=True)
                    self.path = self.folder / time.strftime("call_%Y-%m-%d_%H-%M-%S.txt")
                with open(self.path, "a", encoding="utf-8", errors="replace", newline="\n") as file:
                    file.write(line.rstrip() + "\n")
        except OSError:
            pass

    def event(self, kind, data):
        """The same as the journal gets, in words."""
        if kind == "way":
            self("understood", f"{data.get('ability')}, by {data.get('by')}, {data.get('sure', 0):.0%} sure: {data.get('text', '')}")
        else:
            more = {key: value for key, value in data.items() if key not in ("text", "files", "path") and value not in ("", None)}
            self(kind, f"{data.get('text', '')}{'  ' + ', '.join(f'{key} {value}' for key, value in more.items()) if more else ''}")

    def computer(self):
        """How busy the computer is, since the last time this was asked."""
        if sys.platform != "win32":
            return
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        memory = (ctypes.c_ulonglong * 8)()
        ctypes.cast(memory, ctypes.POINTER(ctypes.c_ulong))[0] = 64
        system = ctypes.WinDLL("kernel32")
        if not system.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)) or not system.GlobalMemoryStatusEx(memory):
            return
        now, before = (idle.value, kernel.value + user.value), self.busy
        self.busy = now
        if before and now[1] > before[1]:
            self("computer", f"processor {1 - (now[0] - before[0]) / (now[1] - before[1]):.0%} busy, {memory[2] // 2 ** 20} MB of memory free")


def awake():
    """Windows holds back programs that work behind a window of another program, and a call must not lose sound. This one goes before others."""
    if sys.platform == "win32":
        kernel, state = ctypes.WinDLL("kernel32"), (ctypes.c_ulong * 3)(1, 1, 0)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessInformation(ctypes.c_void_p(kernel.GetCurrentProcess()), 4, state, ctypes.sizeof(state))
        kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x8000)            # above normal

"""The programs that run on this computer, with the memory and the time that each of them takes. Read from the system, never guessed."""
from __future__ import annotations

import os
from pathlib import Path
import sys

WINDOWS = sys.platform == "win32"


def _windows_programs():
    """{process: (name, bytes, seconds of the processor so far)}"""
    import ctypes
    from ctypes import wintypes
    system = ctypes.WinDLL("kernel32", use_last_error=True)
    system.CreateToolhelp32Snapshot.restype = system.OpenProcess.restype = wintypes.HANDLE

    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("a", wintypes.DWORD), ("id", wintypes.DWORD), ("b", ctypes.c_size_t), ("c", wintypes.DWORD),
                    ("d", wintypes.DWORD), ("e", wintypes.DWORD), ("f", wintypes.LONG), ("g", wintypes.DWORD), ("name", ctypes.c_wchar * 260)]

    class Memory(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(name, ctypes.c_size_t) for name in (
            "peak", "working", "a", "b", "c", "d", "page", "e", "private", "own")] + [("shared", ctypes.c_ulonglong)]
    entry, found = Entry(size=ctypes.sizeof(Entry)), {}
    shot = wintypes.HANDLE(system.CreateToolhelp32Snapshot(2, 0))
    more = system.Process32FirstW(shot, ctypes.byref(entry))
    while more:
        if handle := system.OpenProcess(0x1000, False, entry.id):
            handle = wintypes.HANDLE(handle)
            used = Memory(size=ctypes.sizeof(Memory))
            times = [wintypes.FILETIME() for _ in range(4)]
            if not system.K32GetProcessMemoryInfo(handle, ctypes.byref(used), used.size):
                used = Memory(size=ctypes.sizeof(Memory) - 16)          # Windows 10 does not tell what is a program's own
                system.K32GetProcessMemoryInfo(handle, ctypes.byref(used), used.size)
            system.GetProcessTimes(handle, *map(ctypes.byref, times))
            spent = sum((t.dwHighDateTime << 32 | t.dwLowDateTime) / 1e7 for t in times[2:])
            found[entry.id] = (entry.name.removesuffix(".exe"), used.own or used.working, spent)
            system.CloseHandle(handle)
        more = system.Process32NextW(shot, ctypes.byref(entry))
    system.CloseHandle(shot)
    return found


def _linux_programs():
    found, page, tick = {}, os.sysconf("SC_PAGE_SIZE"), os.sysconf("SC_CLK_TCK")
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            head, _, rest = (folder / "stat").read_text(errors="replace").rpartition(")")
            parts = rest.split()
            pages = (folder / "statm").read_text().split()
        except (OSError, ValueError):
            continue            # it has just ended
        found[int(folder.name)] = (head.partition("(")[2], (int(pages[1]) - int(pages[2])) * page, (int(parts[11]) + int(parts[12])) / tick)
    return found


def _called(name):
    return name[:1].upper() + name[1:] if name.islower() else name


def lasting(seconds, say):
    """“2 days and 3 hours”, “1 hour and 5 minutes”, “45 seconds”."""
    seconds = max(1, round(seconds if seconds < 600 else seconds / 60) * (1 if seconds < 600 else 60))
    names = ("día", "hora", "minuto", "segundo") if say.lang == "es" else ("day", "hour", "minute", "second")
    counts = (seconds // 86400, seconds % 86400 // 3600, seconds % 3600 // 60, seconds % 60)
    return (" y " if say.lang == "es" else " and ").join([f"{n} {name}{'s' * (n != 1)}" for n, name in zip(counts, names) if n][:2])


__all__ = ["WINDOWS", "lasting"]

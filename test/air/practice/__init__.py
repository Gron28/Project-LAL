"""A window to practise on, with every kind of control and a record of what really happened to it.

    process = practice.start()              # or "wpf", “paint” for a small paint program, or "page" for the same kind of thing in a browser
    practice.state(process)["values"]       # {"Name": "Ana", "Size": "Large", ...}
    practice.state(process)["log"]          # ["ready", "pressed Save", ...]
    practice.stop(process)

It opens without taking the keyboard. Nothing in it does anything to the computer.
"""
from __future__ import annotations

import contextlib
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

HERE = Path(__file__).resolve().parent
FOLDER = Path(tempfile.gettempdir()) / "lal-air-practice"


def build():
    """Compiles the window once with the compiler of Windows."""
    sources = sorted(HERE.glob("*.cs"))
    program = FOLDER / f"practice-{hashlib.sha256(b''.join(s.read_bytes() for s in sources)).hexdigest()[:12]}.exe"
    if not program.exists():
        FOLDER.mkdir(parents=True, exist_ok=True)
        frame = Path(os.environ["SystemRoot"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319"
        wpf = [f"-r:{frame / 'WPF' / name}.dll" for name in ("PresentationCore", "PresentationFramework", "WindowsBase")]
        done = subprocess.run([frame / "csc.exe", "-nologo", "-codepage:65001", "-target:winexe", f"-out:{program}",
                               "-r:System.Web.Extensions.dll", "-r:System.Xaml.dll", *wpf, *sources],
                              capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if done.returncode:
            raise RuntimeError(done.stdout.decode(errors="replace"))
    return program


def start(kind="forms", at=(60, 40), plain=False, page=HERE / "page.html"):
    """Opens the window and waits until it is ready. `plain`: one that ignores the scaling of the screen."""
    folder = Path(tempfile.mkdtemp(prefix="lal-air-practice-"))
    if kind == "page":
        process = browse(page, folder, at)
    else:
        process = subprocess.Popen([build(), folder / "state.json", kind, *map(str, at), *(["plain"] if plain else [])])
    process.folder = folder
    end = time.monotonic() + 40
    while not window(process) or kind != "page" and "ready" not in state(process)["log"]:
        if process.poll() is not None or time.monotonic() > end:
            stop(process)
            raise RuntimeError("The practice window did not open.")
        time.sleep(0.05)
    return process


def state(process):
    """What the window shows and what happened to it. The page keeps its own record, in the text at its end."""
    for _ in range(20):
        try:
            return json.loads((process.folder / "state.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(0.01)
    return {"log": [], "values": {}}


def stop(process):
    """Ends the window and what belongs to it. A browser is asked first: when it is forced to end, that can take more than a minute."""
    with contextlib.suppress(subprocess.TimeoutExpired):
        if (process.folder / "profile").exists():
            ctypes.windll.user32.PostMessageW(wintypes.HWND(window(process)), 0x10, 0, 0)
            process.wait(5)
    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(20)
    for _ in range(20):
        shutil.rmtree(process.folder, ignore_errors=True)
        if not process.folder.exists():
            break
        time.sleep(0.1)


def browse(page, folder, at=(60, 40), size=(1100, 860)):
    """Opens a local page in a browser window that has a new, empty profile, so nothing of the owner's is in it."""
    return subprocess.Popen([browser(), f"--user-data-dir={folder / 'profile'}", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                             "--disable-extensions", f"--window-position={at[0]},{at[1]}", f"--window-size={size[0]},{size[1]}",
                             f"--app={Path(page).resolve().as_uri()}"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def browser():
    """Edge, or another browser of the same family."""
    places = [Path(os.environ.get(name, "C:/")) for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    parts = ("Microsoft/Edge/Application/msedge.exe", "Microsoft/EdgeCore/*/msedge.exe", "Google/Chrome/Application/chrome.exe")
    found = [p for place in places for part in parts for p in sorted(place.glob(part), reverse=True)]
    if not found:
        raise RuntimeError("Neither Edge nor Chrome is installed.")
    return min(found, key=lambda p: p.name != "msedge.exe")


def window(process):
    """The number of its main window, or 0."""
    user, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def each(handle, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(handle, ctypes.byref(owner))
        if owner.value == process.pid and user.IsWindowVisible(handle) and user.GetWindowTextLengthW(handle):
            found.append(handle)
        return True

    user.EnumWindows(each, 0)
    return found[-1] if found else 0

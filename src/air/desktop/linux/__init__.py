"""The screen helper for Linux desktops with X11: a program of its own beside this one, because it needs the system's Python, which has GTK."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

from ...basics import Trouble
from ..link import Link

HERE = Path(__file__).resolve().parent
PYTHON = "/usr/bin/python3"
INSTALL = "sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 at-spi2-core"
# Which packages are missing, found out by the Python that needs them.
CHECK = """
from importlib.util import find_spec
missing = [] if find_spec("gi") else ["python3-gi"]
if not missing:
    import gi
    found = gi.Repository.get_default().enumerate_versions("Gtk")
    missing = ([] if find_spec("cairo") and find_spec("gi._gi_cairo") else ["python3-gi-cairo"]) + ([] if "3.0" in found else ["gir1.2-gtk-3.0"])
print(*missing)
"""
SERVICE = "dbus-1/services/org.a11y.Bus.service"


def missing():
    """The packages that are not installed and that the screen helper needs."""
    if not os.path.exists(PYTHON):
        return ["python3"]
    done = subprocess.run([PYTHON, "-Es", "-c", CHECK], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    folders = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    service = any(os.path.exists(os.path.join(folder, SERVICE)) for folder in [*folders, "/usr/share"])
    return (done.stdout.split() if not done.returncode else ["python3-gi"]) + ([] if service else ["at-spi2-core"])


def connect(store, stop):
    """A link to the helper, not started yet."""
    if packages := missing():
        raise Trouble("The screen cannot be used yet, because this is not installed: " + ", ".join(packages) + ".", INSTALL)
    log = store.data("logs") / "desk.log"
    if log.exists() and log.stat().st_size > 1_000_000:
        log.unlink()
    return Link([PYTHON, "-Es", HERE / "wire.py"], stop, avoid=store["avoid"], log=log)

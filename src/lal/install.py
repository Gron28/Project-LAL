"""Puts LAL on this computer: `lal install`, or a double click on install.cmd. For its owner alone, without administrator rights.

It makes four things: the program (a copy of src/), the command `lal`, and a shortcut on the desktop and among the programs. The new copy is complete before it
takes the place of an older one, so a stop in the middle leaves a LAL that works. Conversations, tests and settings lie somewhere else and are not touched."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

from . import VERSION, here, server
from .here import Trouble

SOURCE = Path(__file__).resolve().parents[2]
WINDOWS = sys.platform == "win32"


def places():
    """(the program, the command, the entry among the programs)."""
    if WINDOWS:
        local = Path(os.environ["LOCALAPPDATA"])
        # WindowsApps belongs to the owner and is in the search path of every Windows, so nothing has to be changed there.
        return local / "Programs/LAL", local / "Microsoft/WindowsApps/lal.cmd", Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/LAL.lnk"
    home = Path.home() / ".local"
    return home / "lib/lal", home / "bin/lal", home / "share/applications/lal.desktop"


def copy(program):
    new, now, old = program / "src.new", program / "src", program / "src.old"
    if old.exists() and not now.exists():       # the computer went off between the two steps below: this is the only LAL that is left
        old.rename(now)
    for rest in (new, old):
        shutil.rmtree(rest, ignore_errors=True)
    shutil.copytree(SOURCE / "src", new, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if WINDOWS:
        for file in new.rglob("*"):             # or Windows would ask at every start whether to run something from the internet
            Path(f"{file}:Zone.Identifier").unlink(missing_ok=True)
    launcher, airs = ("lal.cmd", "air.cmd") if WINDOWS else ("lal", "air")
    for name in (launcher, airs):               # Air's own installer takes the second one along
        shutil.copy(SOURCE / name, program / name)
        (program / name).chmod(0o755)
    if now.exists():
        now.rename(old)
    try:
        new.rename(now)
    except OSError:
        if old.exists():
            old.rename(now)
        raise
    shutil.rmtree(old, ignore_errors=True)
    return program / launcher


def command(place, launcher):
    """Makes the command `lal`, unless another program has that name. Says whether it did."""
    place.parent.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        if place.exists() and r"Programs\LAL" not in place.read_text("ascii", "replace"):
            return False
        place.write_text('@"%LOCALAPPDATA%\\Programs\\LAL\\lal.cmd" %*\r\n', "ascii", newline="")
        return True
    if (place.exists() or place.is_symlink()) and place.resolve() != launcher.resolve():
        return False
    place.unlink(missing_ok=True)
    place.symlink_to(launcher)
    return True


def main(words):
    program, word, entry = places()
    if SOURCE == program:
        print("This LAL is the installed one already.")
        return 0
    shortcuts = [place for place in (here.shortcut("LAL"), entry) if place == entry or place.parent.is_dir()]       # not every Linux has a desktop
    print(f"LAL {VERSION} will be installed for you alone. This is what it makes:", *(f"  {place}" for place in (program, word, *shortcuts)), sep="\n")
    try:
        if "--yes" not in words and input("Go on? (Enter: yes) ").strip().lower() not in ("", "y", "yes"):
            print("Nothing was changed.")
            return 1
        if not server.end_running():
            print("LAL is running and has something to finish. Install this one when it is done.", file=sys.stderr)
            return 1
        program.mkdir(parents=True, exist_ok=True)
        launcher = copy(program)
        start, icon = [here.python(), str(program / "src/start_lal.py")], here.icon()
        named = command(word, launcher)
        entry.parent.mkdir(parents=True, exist_ok=True)
        for place in shortcuts:
            here.make_shortcut("LAL", start, icon, place)
    except EOFError:
        print("Nothing was changed.")
        return 1
    except (OSError, shutil.Error, Trouble) as error:
        print(f"LAL could not be installed: {error}", file=sys.stderr)
        return 1
    print(f"\nLAL {VERSION} is installed. Open it with “LAL” " + ("on your desktop." if len(shortcuts) == 2 else "among your programs."))
    if not named:
        print(f"Another program has the name lal, so the command is {launcher}")
    elif shutil.which("lal"):
        print("In a new terminal, the command is lal.")
    else:
        print(f"The command is {word}. The folder is not in your search path.")
    return 0

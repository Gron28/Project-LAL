"""Air, the part with the voice and the hands. It is a program of its own, with its own window: LAL installs it, opens it, and leaves it alone.

Air's code comes along with LAL. Its voices and its ears are fetched when it is installed, by its own installer (`start.py install`)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys

from . import here
from .here import Trouble

OURS = Path(__file__).resolve().parents[1]              # the folder with start.py, in which Air came along
PATIENCE = 40           # seconds for the installer to say what it would do


def _program():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "LAL Air" / "src"
    return Path.home() / ".local" / "lib" / "lal-air" / "src"


def version(folder=None):
    """The version of the installed Air, or of the one in `folder`; "" when there is none."""
    try:
        return re.search(r'^VERSION = "([^"]+)"', ((folder or _program()) / "air" / "basics.py").read_text("utf-8"), re.M)[1]
    except (OSError, TypeError):
        return ""


def start():
    """How to open the installed Air, or None."""
    script = _program() / "start.py"
    return [here.python(), str(script), "call"] if script.is_file() else None


def open_():
    if not (command := start()):
        raise Trouble("Air is not installed yet.")
    here.launch(command)


def link():
    if not (command := start()):
        raise Trouble("Air is not installed yet.")
    return here.make_shortcut("LAL Air", command, _program() / "air" / "icon" / "lal-air")


def _installer(*more):
    if not (OURS / "start.py").is_file():
        raise Trouble("This copy of LAL does not include Air.")
    parts = OURS.parent / "parts"               # what was fetched before, so that it is not fetched twice
    command = [sys.executable.replace("pythonw.exe", "python.exe"), str(OURS / "start.py"), "install", *more]
    command += ["--parts", str(parts)] if parts.is_dir() else []
    quiet = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    return subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                            cwd=Path.home(), **quiet)


def _line(text):
    try:
        got = json.loads(text)
        return got if isinstance(got, dict) else {}
    except ValueError:
        return {}


def plan():
    """What an installation would do: {"version", "here", "open", "waits", "parts": [{"name", "mb", "here"}]}."""
    try:
        with _installer("--what") as program:
            try:
                said, _ = program.communicate(timeout=PATIENCE)
            except subprocess.TimeoutExpired:
                program.kill()                  # or it would stay, and one more would come with each look at the page
                raise
    except (OSError, subprocess.SubprocessError) as error:
        raise Trouble("Air's installer does not answer.") from error
    for got in map(_line, said.splitlines()):
        if got.get("trouble"):
            raise Trouble(str(got["trouble"]))
        if "parts" in got:
            return got
    raise Trouble("Air's installer does not answer.")


def install(job):
    """The work of a job, see jobs.py. Air's installer builds the new version beside the old one, so a stop leaves a working Air."""
    try:
        program = _installer()
    except OSError as error:
        raise Trouble("Air's installer could not be started.") from error
    job.at_stop(program.terminate)
    with program:
        for text in program.stdout:
            got = _line(text)
            if got.get("trouble"):
                raise Trouble(str(got["trouble"]))
            if got.get("ok"):
                state = "ready. Close Air and open it again to use it." if got.get("waits") else "installed."
                yield 1, 1, f"Air {got.get('version', '')} is {state}"
                return
            if "say" in got:
                yield got.get("done", 0), got.get("all", 0), str(got["say"])
    raise Trouble("The installation ended too early. Your previous Air still works.")

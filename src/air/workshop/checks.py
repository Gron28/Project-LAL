"""Runs a program to its end and tells what became of it. One that could not run is no result: neither a success nor a mistake."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import re
import subprocess
import sys
import threading
import time

from ..basics import which
from ..brain import Stopped
from .project import Check

# Variables that hold keys and passwords. Code that a model has just written has no business with them.
HELD = re.compile(r"TOKEN|SECRET|PASSW|CREDENTIAL|COOKIE|KEY|(?<!X)AUTH|_DSN$|_PAT$", re.I)


@dataclass
class Ran:
    """One check that was run."""
    check: Check
    status: int | None = None           # None: it did not come to an end
    output: str = ""
    failing: frozenset = frozenset()    # the names of what failed
    trouble: str = ""                   # why this says nothing about the code
    facts: dict = field(default_factory=dict)       # what else was seen, when a program was tried

    @property
    def good(self):
        return self.status == 0 and not self.trouble


def run(command, folder, seconds, stop, keep=(), enough=None):
    """Runs a program to its end, to its time limit, or until the owner stops it. What it started itself ends with it.
    Returns (status, output); the status is None when it did not end by itself. Of variables with keys it gets only those in `keep`. `enough` says of
    its output so far that no more is needed."""
    program = str(folder / command[0]) if command[0].startswith("./") else command[0] if os.path.isabs(command[0]) else which(command[0])
    if not program:
        raise FileNotFoundError(command[0])
    # No colours, nobody at the keyboard, no watching for changes, no caches in the owner's folder.
    env = {key: value for key, value in os.environ.items() if key != "FORCE_COLOR" and (key in keep or not HELD.search(key))}
    env.update(CI="1", NO_COLOR="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", GOPROXY="off",
               PYTEST_ADDOPTS=(env.get("PYTEST_ADDOPTS", "") + " -p no:cacheprovider --continue-on-collection-errors").strip())
    windows = sys.platform == "win32"
    process = subprocess.Popen([program, *command[1:]], cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               start_new_session=not windows, creationflags=0x08000004 if windows else 0)       # no window; suspended
    end_all = _leash(process) if windows else lambda: _end_group(process.pid)
    heard = bytearray()

    def listen():
        while data := process.stdout.read1(65536):
            heard.extend(data)
            if len(heard) > 4_000_000:
                del heard[1_000_000:2_000_000]      # the beginning and the end say most

    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    end = time.monotonic() + seconds
    try:
        while process.poll() is None and time.monotonic() < end and not (enough and enough(bytes(heard))):
            if stop.wait(0.03):
                raise Stopped()
        status = process.poll()
        if status is not None:
            listener.join(1)            # a server that a test forgot would hold the line open for ever
    finally:
        end_all()
        process.wait()
        listener.join(2)
        if not listener.is_alive():
            process.stdout.close()
    text = bytes(heard).decode("utf-8", "replace").replace("\r\n", "\n")
    return status, re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


def _end_group(pid):
    try:
        os.killpg(pid, 9)
    except (ProcessLookupError, PermissionError):
        pass


def _leash(process):
    """Ties a suspended process and all its children to a job of Windows, then lets it run. The job ends them all, also when LAL Air itself is closed."""
    import ctypes
    import struct
    kernel, handle = ctypes.WinDLL("kernel32"), ctypes.c_void_p(int(process._handle))
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    limits = ctypes.create_string_buffer(144)
    struct.pack_into("<I", limits, 16, 0x2000)      # end everything when the job is closed
    kernel.SetInformationJobObject(job, 9, limits, 144)
    kernel.AssignProcessToJobObject(job, handle)
    ctypes.WinDLL("ntdll").NtResumeProcess(handle)
    return lambda: kernel.CloseHandle(job)


def noted(output):
    """What stage.py wrote down in the box: (the mistakes as one text, the other facts)."""
    line = re.search(r"\n@@(\{.*)\s*$", output)
    facts = json.loads(line[1]) if line else {}
    return "\n".join(facts.pop("errors", ())), facts

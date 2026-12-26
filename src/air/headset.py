"""A button of the owner's headset that opens and closes the microphone of a call, so that they can talk to LAL Air from another room.

Windows gives the buttons of a headset to one program alone, and never as keys. desktop/windows/headset is that program while a call window is open;
the buttons that are not ours it hands on to the player that they belong to. call.py decides what a press means.
"""
from __future__ import annotations

from contextlib import suppress
import json
import subprocess
import sys
import threading

from .basics import Trouble

TRIES, REST = 3, 5              # so often in a row it is started again when it ends by itself, and so many seconds later


class Headset:
    """Listens for one button until close(). pressed(microphone) is called for each press, with the name of the microphone in that headset, or ""."""

    def __init__(self, store, button, pressed, note=lambda text: None, program=None):
        self.store, self.button, self.pressed, self.note, self.program = store, button, pressed, note, program
        self.over, self.process, self.charge = threading.Event(), None, False
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def rest(self, on):
        """What plays pauses while the owner talks through the headset, which sounds like a telephone then, and goes on afterwards."""
        with suppress(OSError, ValueError, AttributeError):
            self.process.stdin.write("rest\n" if on else "go on\n")
            self.process.stdin.flush()

    def close(self):
        self.over.set()
        if process := self.process:
            try:
                process.stdin.close()           # it ends by itself then
                process.wait(2)
            except (OSError, subprocess.TimeoutExpired):
                process.kill()

    def _command(self):
        if self.program:
            return self.program
        if sys.platform != "win32":
            raise Trouble("The button of a headset works only on Windows so far.")
        from .desktop import windows
        folder = self.store.data("desk")
        return [windows.headset(folder), self.button, folder]

    def _run(self):
        tries = 0
        try:
            command = [str(part) for part in self._command()]
        except Trouble as problem:
            return self.note(str(problem))
        while not self.over.is_set() and tries < TRIES:
            tries += 1
            try:
                self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8",
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as problem:
                return self.note(f"The button of the headset does not work: {problem.strerror or problem}")
            if self.over.is_set():              # it was closed while this one started
                return self.close()
            with self.process.stdout as lines:
                for line in lines:
                    try:
                        told = json.loads(line)
                    except ValueError:
                        continue
                    tries, self.charge = 0, told.get("charge", self.charge)
                    if told.get("press") == self.button and not self.over.is_set():
                        self.pressed(str(told.get("microphone") or ""))
            self.process.wait()
            with suppress(OSError):
                self.process.stdin.close()
            self.over.wait(REST)
        if not self.over.is_set():
            self.note("The button of the headset does not work now, because its helper keeps ending.")

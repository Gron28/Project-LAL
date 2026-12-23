"""Starts a Sky session (private desktop or the owner's) and connects an interface to it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

from . import sandbox
from .display import Display

STATE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "lal2/sky"
WORKSPACE = Path.home() / "LAL-Sky"


class Session:
    """on_event receives every event dictionary, on a background thread."""

    def __init__(self, on_event, *, workspace=WORKSPACE, private=True, online=False, watch=False, auto_deny=False,
                 steps=30, minutes=20):
        self.on_event, self.display = on_event, None
        workspace, home, runs = Path(workspace).expanduser().resolve(), STATE / "home", STATE / "runs"
        if workspace in (Path.home(), Path("/")) or Path.home().is_relative_to(workspace):
            raise RuntimeError("Choose a dedicated workspace folder, not your whole home folder")
        for folder in (workspace, home, runs):
            folder.mkdir(parents=True, exist_ok=True)
        STATE.chmod(0o700)
        environment = dict(os.environ)
        if private:
            self.display = Display(workspace, home, network=online, watch=watch)
            environment.update(self.display.env)
        command = [sys.executable, str(Path(__file__).with_name("agent.py")), "--workspace", str(workspace),
                   "--home", str(home), "--runs", str(runs), "--steps", str(steps), "--minutes", str(minutes)]
        command += [flag for flag, on in (("--private", private), ("--online", online), ("--auto-deny", auto_deny)) if on]
        try:
            self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            text=True, env=environment, start_new_session=True)
        except BaseException:
            if self.display:
                self.display.close()
            raise
        self.errors = []
        threading.Thread(target=self._stderr, daemon=True).start()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _stderr(self):
        for line in self.process.stderr:
            self.errors = (self.errors + [line])[-40:]

    def _read(self):
        for line in self.process.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event["type"] == "launch":
                self.display.launch(event["command"])
                continue
            self.on_event(event)
        code = self.process.wait()
        self.on_event({"type": "closed", "code": code, "text": "".join(self.errors[-8:]) if code else ""})

    def send(self, cmd, **data):
        try:
            self.process.stdin.write(json.dumps({"cmd": cmd, **data}) + "\n")
            self.process.stdin.flush()
        except (BrokenPipeError, ValueError):
            pass

    def close(self):
        try:
            self.process.stdin.close()
            self.process.wait(3)
        except (subprocess.TimeoutExpired, OSError):
            sandbox.kill_group(self.process)
            self.process.wait()
        if self.display:
            self.display.close()

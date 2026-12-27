"""A stronger model on another computer of the owner, and the one on this computer whenever that one does not answer.

The other computer is reached only through a tunnel of ssh, which the owner has set up with a key of their own: what the model is asked, and that can be a
picture of the screen, travels encrypted and only between computers of the owner. LAL Air can open the tunnel itself (`Tunnel`). Nothing is needed for
the work: without these settings, or while the other computer is off, everything runs here as before.
"""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

from .brain import Brain, BrainError, Stopped
from .claude import Claude
from .localmodel import Settings

LOOK = 2.0              # seconds in which the other computer has to say that it is there
AGAIN = 45              # seconds until it is asked again after it did not answer
PATIENCE = 30           # seconds without a word from it until this computer takes over
STARTS, MINUTES = 150, 90       # seconds that a model there may take until it is ready, and minutes after which it ends in any case
NAME, PROGRAM = re.compile(r"[A-Za-z0-9][\w.:-]*"), re.compile(r"[~/\w][\w./-]*")      # what may stand in a command there, and nothing else
WHO = re.compile(r"[A-Za-z0-9_][\w.-]*@[A-Za-z0-9][\w.-]*|[A-Za-z0-9][\w.-]*")       # NAME@COMPUTER; never an option of ssh


class Tunnel:
    """The line to the other computer. It ends with LAL Air, and is opened again when it broke."""

    def __init__(self, who, key="", here=11436, there=11500, run=subprocess.Popen, program=""):
        self.program = str(program).strip()     # what lists and starts the models there (models.py); empty: the owner does it
        self.who, self.key, self.here, self.there, self.run = str(who).strip(), str(key).strip(), int(here), int(there), run
        self.process, self.tried = None, -1e9

    def command(self):
        """What is run, or None when the settings are none for ssh."""
        begin = self._ssh()
        return begin and [*begin, "-N", "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3",
                          "-L", f"127.0.0.1:{self.here}:127.0.0.1:{self.there}", "--", self.who]

    def _ssh(self):
        """It never asks for a password: nobody would see the question."""
        program = shutil.which("ssh")
        if not program or not WHO.fullmatch(self.who):
            return None
        key = ["-i", str(Path(self.key).expanduser()), "-o", "IdentitiesOnly=yes"] if self.key else []
        return [program, "-T", *key, "-o", "BatchMode=yes", "-o", "ConnectTimeout=8"]

    def _tell(self, *words, seconds):
        """Runs the owner's program there and returns what it writes. An OSError when the other computer or the program does not answer."""
        begin = self._ssh()
        if not begin or not PROGRAM.fullmatch(self.program) or not all(NAME.fullmatch(word) for word in words):
            raise OSError("The settings for the other computer cannot be used.")
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        try:
            done = subprocess.run([*begin, "--", self.who, self.program, *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  timeout=seconds, encoding="utf-8", errors="replace", **hidden)
        except subprocess.SubprocessError as error:
            raise OSError("The other computer does not answer.") from error
        if done.returncode:
            raise OSError(done.stdout.strip()[-300:] or "The other computer does not answer.")
        return done.stdout

    def models(self):
        """[(name, what it is called)] of the models there."""
        rows = [row.split("\t") for row in self._tell("list", seconds=15).splitlines()]
        return [(row[0], row[1].strip()) for row in rows if len(row) == 2 and NAME.fullmatch(row[0])]

    def begin(self, name):
        """Makes this model ready there. It takes up to some minutes."""
        self._tell("start", name, str(MINUTES), seconds=STARTS)

    def open(self):
        """Opens the line when there is none, without waiting for it."""
        if self.process and self.process.poll() is None or time.monotonic() - self.tried < AGAIN / 3 or _answers(self.here):
            return
        self.tried = time.monotonic()
        if command := self.command():
            hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
            with suppress(OSError):
                self.process = self.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **hidden)

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            with suppress(subprocess.TimeoutExpired):
                self.process.wait(3)
        self.process = None


def _answers(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
    except OSError:
        return False
    return True


class Both(Brain):
    """A Brain that asks the other computer as long as it answers, and this one otherwise. For whoever asks it, it is one model."""

    def __init__(self, near, far, stop=None, emit=None, tunnel=None):
        super().__init__(near, stop, emit)
        self.near, self.far, self.tunnel = self.settings, far, tunnel
        Brain(far)                              # says at once when the address is none on this end of the tunnel
        self.places = {}                        # what is known of each server: kind, sees, thinks
        self.wanted, self.started = True, -1e9  # whether the owner wants the other computer, and when a model was last started there
        self.away, self.asked = False, -1e9     # whether the other computer is in use, and when it was last looked for
        self.one = threading.RLock()            # nobody may change the computer while a question is under way

    @property
    def patience(self):
        return PATIENCE if self.away else 300

    def _go(self, away):
        """From now on the questions go to the other computer, or to this one."""
        if away == self.away:
            return
        self.places[self.away] = self.kind, self.sees, self.thinks
        self.kind, self.sees, self.thinks = self.places.get(away, ("", {}, {}))
        self.away, self.settings = away, self.far if away else self.near
        address = urlsplit(self.settings.url)
        self.host, self.port = "127.0.0.1" if address.hostname == "localhost" else address.hostname, address.port or 80

    def _there(self):
        """Whether the other computer has the model ready. Asked beside the work, so that nobody waits longer than LOOK."""
        import http.client
        import json
        address = urlsplit(self.far.url)
        line = http.client.HTTPConnection(address.hostname, address.port or 80, timeout=LOOK)
        try:
            line.request("GET", "/v1/models")
            answer = line.getresponse()
            names = [item.get("id") for item in json.loads(answer.read()).get("data") or []] if answer.status == 200 else []
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            return False
        finally:
            line.close()
        if names and not self.far.mind:
            self.far.mind = names[0]
        return self.far.mind in names

    def _look(self):
        """Goes over to the other computer when it is there. It is looked for at most every AGAIN seconds."""
        if not self.wanted or self.away or time.monotonic() - self.asked < AGAIN:
            return
        if self.tunnel:
            self.tunnel.open()
            end = time.monotonic() + LOOK
            while not _answers(self.tunnel.here) and time.monotonic() < end and not self.stop.is_set():
                time.sleep(0.1)
        self.asked = time.monotonic()
        if self._there():
            self._go(True)
        elif self.tunnel and self.tunnel.program and self.far.mind and time.monotonic() - self.started > STARTS:
            self.started = time.monotonic()     # it ended there because nobody had asked for a while: this computer answers until it is back
            threading.Thread(target=self._begin, args=(self.far.mind,), daemon=True).start()

    def _begin(self, name):
        with suppress(OSError):
            self.tunnel.begin(name)
            self.asked = -1e9

    def take(self, name="", mind=""):
        """From now on the model of this name on the other computer, or without one the model `mind` on this one. An OSError when it does not start."""
        if name:
            self.started = time.monotonic()
            self.tunnel.begin(name)
        with self.one:
            self._go(False)
            self.places.pop(True, None)
            self.wanted, self.asked = bool(name), -1e9
            self.far.mind = name or self.far.mind
            if mind and mind != self.near.mind:
                self.near.mind, self.kind, self.sees, self.thinks = mind, "", {}, {}

    def chosen(self):
        return self.wanted, self.near.mind, self.far.mind

    def back(self, chosen):
        with self.one:
            self._go(False)
            self.places.clear()
            self.wanted, self.near.mind, self.far.mind = chosen
            self.kind, self.sees, self.thinks, self.asked = "", {}, {}, -1e9

    def _alone(self):
        while not self.one.acquire(timeout=0.05):
            if self.stop.is_set():
                raise Stopped()

    def known(self):
        """As long as the other computer is wanted and this one answers, it is looked for again and again."""
        return super().known() and (bool(self.online) or self.away or not self.wanted or time.monotonic() - self.asked < AGAIN)

    def ready(self):
        self._alone()
        try:
            self._look()
            try:
                return super().ready()
            except BrainError:
                if not self.away:
                    raise
                self._home()
                return super().ready()
        finally:
            self.one.release()

    def _home(self):
        self._go(False)
        self.asked = time.monotonic()

    def close(self):
        super().close()
        if self.tunnel:
            self.tunnel.close()


def brain_for(store, stop):
    """The Brain for these settings. It knows the models of the owner's own also while Claude thinks, for the day on which they choose one."""
    brain = _brain_for(store, stop)
    if store["online_mind"]:
        brain.online = Claude(store["online_mind"])
    return brain


def _brain_for(store, stop):
    near = Settings(store["url"], store["mind"], store["context"])
    if not store["far_port"]:
        return Brain(near, stop)
    try:
        port, there, room = int(store["far_port"]), int(store["far_there"]), int(store["far_context"])
    except (TypeError, ValueError):
        return Brain(near, stop)
    tunnel = Tunnel(store["far_ssh"], store["far_key"], port, there, program=store["far_run"]) if store["far_ssh"] else None
    both = Both(near, Settings(f"http://127.0.0.1:{port}", store["far_mind"], room, keep=os.environ.get("LAL_AIR_KEEP", "10m")), stop, tunnel=tunnel)
    both.wanted = store["far_on"] != "no"
    return both

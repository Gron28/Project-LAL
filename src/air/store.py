"""What LAL Air keeps between sessions: settings, the owner's standing instructions, and a journal of the last sessions.

Everything is plain text in one folder that the owner can read, change and delete.
"""
from __future__ import annotations

from contextlib import suppress
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from .basics import Trouble

SESSIONS = 60                   # so many journals are kept
KEPT = 300                      # letters of a sentence in the journal

DEFAULTS = {
    "url": "http://127.0.0.1:11434",    # the server for models on this computer: Ollama, or one that speaks as OpenAI does
    "mind": "",                 # the model there that the owner chose; empty: the best one that is installed
    "context": 16384,           # how much it can read at once
    "online": "ask",            # ask, yes or no: whether research may read public web pages
    "auto": "no",               # yes: works without asking, except before what cannot be taken back (guard.AUTO); the window of the call sets it
    "screen": "yes",            # yes or no: whether programs on the screen may be read and used at all
    "shortcut": "ctrl+shift+space",     # opens the request bar over any program while “air bar” runs; empty: none
    "headset": "",              # previous, next or pause: this button of a headset opens and closes the microphone of a call; empty: none
    "aloud": "no",              # yes or no: whether answers are read aloud
    "language": "",             # en or es: what a call listens to; empty: the language of the last requests, or that of the computer
    "instructions": [],         # what the owner always wants, in their own words
    "avoid": [],                # programs and windows LAL Air must neither read nor touch
    "folder": "",               # where finished files go; empty: “LAL Air” in the home folder
    "map": "yes",               # yes or no: whether a list of the names of the owner's files is kept here, so that they are found at once
    "far_port": "",             # a stronger model on another computer of the owner (far.py): the port of the tunnel on this one; empty: none
    "far_mind": "",             # the name of that model; empty: the one that is there
    "far_context": 16384,       # how much it can read at once; its server there has to be started with as much
    "far_ssh": "",              # NAME@COMPUTER, when LAL Air shall open the tunnel itself; empty: the owner opens it
    "far_key": "",              # the file with the key for it; empty: what ssh uses anyway
    "far_there": 11500,         # the port of the model on that computer
    "far_run": "",              # the owner's program there that lists and starts models (models.py); empty: the owner starts them
    "far_on": "yes",            # yes or no: whether it is used while a model of the owner's own thinks; the window of the call sets it
    "online_mind": "sonnet",    # sonnet, opus or haiku: which Claude thinks, through the owner's own Claude Code (claude.py); empty: a model of the
                                # owner's own, which the window of the call sets when one is chosen
    "quick": "no",              # yes or no: whether Claude thinks less before each step, so that it answers sooner; it may make more mistakes then
}


# What a setting may say. A protection that says something else counts as switched on.
MAY = {"headset": ("", "previous", "next", "pause"),
       "online": ("no", "ask", "yes"), "auto": ("no", "yes"), "screen": ("no", "yes"), "map": ("no", "yes"), "aloud": ("no", "yes"),
       "language": ("", "en", "es"), "online_mind": ("sonnet", "opus", "haiku", ""), "quick": ("no", "yes"), "far_on": ("yes", "no")}
CAREFUL = {"online": "no", "auto": "no", "screen": "no", "map": "no"}


def home():
    """The folder for settings and data."""
    if os.environ.get("LAL_AIR_HOME"):
        return Path(os.environ["LAL_AIR_HOME"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "LAL Air"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "lal-air"


def patiently(job, seconds=1.0):
    """Windows opens and replaces no file that another program has at this moment: a second window of LAL Air, a scanner, a backup. It is free
    again soon, and nothing is wrong with it."""
    end = time.monotonic() + seconds
    while True:
        try:
            return job()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.02)


def held(file):
    """Whether this open file belongs to this program alone from now on. The system lets go of it when the file is closed or the program ends."""
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def write_safely(path, text):
    """Either the whole new file or the whole old one, also when the power fails."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=".new-", suffix=path.suffix)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        patiently(lambda: os.replace(name, path))
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def running(process):
    """Whether a program with this number runs now."""
    if sys.platform != "win32":
        try:
            os.kill(process, 0)
        except (ProcessLookupError, OverflowError):
            return False
        except PermissionError:
            pass
        return True
    import ctypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle, code = kernel.OpenProcess(0x1000, False, ctypes.c_uint32(process)), ctypes.c_uint32()
    if not handle:
        return False
    kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
    kernel.CloseHandle(ctypes.c_void_p(handle))
    return code.value == 259                    # “still active”


def brief(text, good):
    """A sentence for the journal. What a page, a document or an answer says stands behind a colon, and is nothing that must be kept."""
    head = re.split(r":\s", text, maxsplit=1)[0] if good else text
    return f"{head[:KEPT]}… ({len(text)} letters)" if len(head) > KEPT or head != text else text


def fits(key, value):
    """Whether a value is of the kind that the setting needs. Another one would fail much later and far away."""
    if isinstance(DEFAULTS[key], list):
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    return type(value) is type(DEFAULTS[key]) and value in MAY.get(key, (value,))


class Store:
    def __init__(self, folder=None):
        self.home, self.own = Path(folder) if folder else home(), not folder       # own: the one of the owner, and not one that a test has made
        self.path = self.home / "settings.json"
        self.problem, self.damaged, self.closed = "", False, False
        self.values, self.file, self.stamp = dict(DEFAULTS), dict(DEFAULTS), None
        self.now = {}                           # what holds only until this session ends
        self.journal = None
        self.diary = None               # during a call: the same in words, for the owner
        self.refresh()

    def __getitem__(self, key):
        return self.now.get(key, self.values[key])

    def refresh(self):
        """Reads the file when it has changed: the owner, or another window of LAL Air, may have changed a setting meanwhile."""
        try:
            stamp = self.path.stat()
            stamp = stamp.st_mtime_ns, stamp.st_size
        except OSError:
            stamp = None
        if stamp != self.stamp:
            before, self.file = self.file, self._understood(self._read())
            self.stamp = None if self.closed else stamp         # what could not be opened is tried again at the next request
            self.values.update({key: value for key, value in self.file.items() if value != before.get(key)})

    def _read(self):
        """What the file says now, as it is. self.damaged tells that nobody can understand it, and self.closed that it cannot even be opened."""
        self.problem, self.damaged, self.closed = "", False, False
        try:
            saved = json.loads(patiently(lambda: self.path.read_text(encoding="utf-8-sig")))
            if isinstance(saved, dict):
                return saved
            problem = "it must begin with { and end with }"
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            problem, self.closed = str(error), isinstance(error, OSError)
        self.damaged = not self.closed
        self.problem = (f"The settings in {self.path} cannot be read ({problem}). Until that is repaired, I use no program on the screen "
                        "and read no web page, unless you allow it with /screen yes and /online yes.")
        return {}

    def _understood(self, saved):
        """Every setting with a value that can be used. Where one cannot be understood, the protections count as switched on, because nobody knows
        what the owner wanted to be left alone."""
        if self.damaged or self.closed:
            return {**self.file, **CAREFUL}
        if saved.get("online_mind") == "" and not (saved.get("mind") or saved.get("far_mind")):
            saved = {key: value for key, value in saved.items() if key != "online_mind"}        # from the time before Sonnet was the standard
        wrong = [key for key, value in saved.items() if key in DEFAULTS and not fits(key, value)]
        if wrong:
            self.problem = f"These settings in {self.path} cannot be understood: {', '.join(wrong)}."
        careful = {key: CAREFUL[key] for key in CAREFUL if key in wrong or key == "screen" and "avoid" in wrong}
        return {**DEFAULTS, **{key: value for key, value in saved.items() if key not in wrong}, **careful}

    def set(self, key, value):
        self.change(key, lambda _: value)

    def change(self, key, how):
        """Gives one setting the value how(old value). The others stay as they are in the file, where another window may just have changed them."""
        if key not in DEFAULTS:
            raise KeyError(f"There is no setting {key}. Settings: {', '.join(DEFAULTS)}")
        saved = self._read()
        if self.closed:
            raise Trouble(self.problem)         # nothing is wrong with the file, so nothing is put in its place
        if self.damaged:
            self.path.replace(self.path.with_name(time.strftime("settings-damaged-%Y-%m-%d-%H-%M-%S.json")))      # the owner may still need it
        now = self._understood(saved)
        self.data()                             # makes the folder, for the owner alone
        self.now.pop(key, None)
        self.values[key] = how(now[key] if key in saved else self.values[key])
        write_safely(self.path, json.dumps({**now, key: self.values[key]}, indent=2, ensure_ascii=False) + "\n")
        self.refresh()

    def for_now(self, key, value):
        """Another value until this session ends. The file keeps the old one."""
        self.now[key] = value

    def data(self, *names):
        """A folder for data of one part, made when needed."""
        folder = self.home.joinpath(*names)
        folder.mkdir(parents=True, exist_ok=True)
        if sys.platform != "win32" and self.home.stat().st_mode & 0o077:
            with suppress(OSError):
                self.home.chmod(0o700)          # what was asked and done here is nobody else's business
        return folder

    def outbox(self, make=True):
        """Where finished files for the owner go. Who only looks there does not make the folder. A LAL Air with a home of its own, as every test has,
        keeps them there: only the owner's own one writes to the owner's folder."""
        real = self.own and "LAL_AIR_HOME" not in os.environ
        folder = Path(self["folder"]).expanduser() if self["folder"] else Path.home() / "LAL Air" if real else self.home / "out"
        if make:
            folder.mkdir(parents=True, exist_ok=True)
        return folder

    # Standing instructions ---------------------------------------------------------------------------------------------

    def remember(self, text):
        text = " ".join(text.split())
        if text:
            self.change("instructions", lambda lines: lines if text in lines else [*lines, text])

    def forget(self, words):
        """Drops the instructions that contain these words. Returns them."""
        self.refresh()
        gone = [line for line in self["instructions"] if words.lower() in line.lower()]
        if gone:
            self.change("instructions", lambda lines: [line for line in lines if line not in gone])
        return gone

    # Journal -----------------------------------------------------------------------------------------------------------

    def write_down(self, kind, **data):
        """One line in the journal of this session. A full disk must not stop the work."""
        if self.diary:
            self.diary.event(kind, data)
        if kind in ("act", "note", "check", "result"):
            good = data.get("ok", data.get("outcome") in ("done", "answered"))
            data = {key: brief(value, good) if isinstance(value, str) else value for key, value in data.items()}
        try:
            if self.journal is None:
                folder = self.data("sessions")
                for old in sorted(folder.glob("*.jsonl"))[:-SESSIONS]:
                    old.unlink(missing_ok=True)
                self.journal = folder / time.strftime(f"%Y-%m-%d_%H-%M-%S_{os.getpid()}.jsonl")
            with open(self.journal, "a", encoding="utf-8", errors="replace", newline="\n") as file:       # the name of a file can hold half a letter
                file.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, **data}, ensure_ascii=False, default=str) + "\n")
        except OSError as error:
            self.problem = f"The journal cannot be written: {error}"

    def forget_past(self):
        """Deletes what was written down about the owner: the journals, the earlier requests, the map of their files, the ways through programs, the
        pages that were read, and the lists from which changes of files and code are taken back. Returns how many files are gone."""
        self.journal, gone, left = None, 0, []
        kept = ("sessions/*.jsonl", "history.jsonl", "map/*", "ways/*", "logs/*", "goals/*", "study/*.db*", "wander/*", "clerk/*.json",
                "workshop/*/*", "made/*", "made/*/*", "record/**/*")
        for path in [path for form in kept for path in self.home.glob(form) if path.is_file()]:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                try:
                    os.truncate(path, 0)        # another program has it open, such as the helper its log; then it is at least empty
                except OSError:
                    left.append(str(path))
                    continue
            gone += 1
        if left:
            raise Trouble("The rest is deleted, but another program holds these files: " + ", ".join(left))
        return gone

    def _before(self):
        """The journal of the session before this one, line by line. Nothing when it is still at work in another window."""
        journals = [path for path in sorted((self.home / "sessions").glob("*.jsonl")) if path != self.journal][-1:]
        process = journals[0].stem.rpartition("_")[2] if journals else ""
        lines = []
        if journals and not (process.isdigit() and int(process) != os.getpid() and running(int(process))):
            with suppress(OSError):
                for line in journals[0].read_text(encoding="utf-8", errors="replace").split("\n"):
                    with suppress(ValueError):      # the last one may be cut off, when the power failed
                        lines.append(json.loads(line))
        return [line for line in lines if isinstance(line, dict) and "kind" in line]

    def unfinished(self):
        """(request, [what was done on the screen]) when the session before this one ended in the middle of a request, for example because the power
        failed."""
        request, done, ability = "", [], ""
        for line in self._before():
            if line["kind"] == "request":
                request, done, ability = str(line.get("text", "")), [], ""
            elif line["kind"] == "way":
                ability = line.get("ability")
            elif line["kind"] == "act" and line.get("ok") and ability in ("operate", ""):
                done.append(str(line.get("text", "")))
            elif line["kind"] == "result":
                request = ""
        return (request, done) if request else None

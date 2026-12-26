"""This computer: its memory, LAL's folder and settings, and the shortcuts on the desktop."""
from __future__ import annotations

import contextlib
import ctypes
import functools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time

# share: percent of the memory that models may take. length: thousand tokens of conversation. rest: how long a model stays in memory.
# rules: what its owner wants every model to know. ready: the first start is done.
SETTINGS = {"using": "", "dark": False, "ready": False, "share": 60, "length": 16, "rest": "5 minutes", "think": False, "rules": "",
            "letters": "Funnel"}
ALLOWED = {"share": range(30, 81), "length": (4, 8, 16, 32, 64, 128), "rest": ("5 minutes", "1 hour", "Always"),
           "letters": ("Funnel", "Bricolage", "Host", "Familjen")}
LOCK = threading.RLock()        # held while one of LAL's files is read or written, so that no two threads do it at the same time


class Trouble(Exception):
    """Something the owner can read."""


def home():
    if os.environ.get("LAL_HOME"):
        return Path(os.environ["LAL_HOME"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "LAL"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "lal"


# LAL's files ---------------------------------------------------------------------------------------------------------------

def _patiently(do):
    """On Windows a file can be neither read nor replaced for the moment in which another program has it open, such as a virus scanner."""
    for wait in (.01, .02, .05, .1, .2, .4):
        try:
            return do()
        except PermissionError:
            if sys.platform != "win32":
                raise
            time.sleep(wait)
    return do()


def _load(file):
    with LOCK:
        return json.loads(_patiently(lambda: file.read_text("utf-8")))


def read(file, usual):
    """What stands in a file, or `usual` when there is none, when it is damaged, or when it holds something of another kind."""
    try:
        got = _load(file)
    except (OSError, ValueError, RecursionError):
        return usual
    return got if isinstance(got, type(usual)) else usual


def write(file, what):
    """Writes a file as a whole or not at all: whatever happens in the middle, what was there before is still there."""
    new = file.with_name(f"{file.name}.{os.getpid()}.{threading.get_ident()}.new")
    try:
        for folder in (home(), file.parent):
            folder.mkdir(0o700, parents=True, exist_ok=True)        # on Linux nobody else who uses this computer may look into it
        with open(new, "w", encoding="utf-8", errors="replace", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
            out.write(json.dumps(what, ensure_ascii=False, indent=1))
            out.flush()
            os.fsync(out.fileno())              # or a power cut could leave the new name with nothing in it
        with LOCK:
            _patiently(lambda: new.replace(file))
    except OSError as error:
        with contextlib.suppress(OSError):
            new.unlink(missing_ok=True)
        raise Trouble(f"LAL could not write into its folder: {error.strerror or error}.") from error


def _lock(file, on):
    """Takes or gives back the lock on an open file. Raises an OSError when somebody else has it."""
    if sys.platform == "win32":
        import msvcrt
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK if on else msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB if on else fcntl.LOCK_UN)


def delete(file):
    try:
        with LOCK:
            _patiently(lambda: file.unlink(missing_ok=True))
    except OSError as error:
        raise Trouble(f"LAL could not delete that: {error.strerror or error}.") from error


@contextlib.contextmanager
def alone(name="files", patience=5):
    """Only one LAL at a time does what follows, also when the command runs beside the window. A LAL that was killed holds no lock."""
    with LOCK, contextlib.ExitStack() as ends:
        with contextlib.suppress(OSError):      # without a lock it goes on: a disk that is full or knows no locks is no reason to stop
            home().mkdir(0o700, parents=True, exist_ok=True)
            file = ends.enter_context(open(home() / f"{name}.lock", "ab"))
            end = time.monotonic() + patience
            while time.monotonic() < end:
                try:
                    _lock(file, True)
                    ends.callback(_lock, file, False)
                    break
                except (BlockingIOError, PermissionError):
                    time.sleep(.01)
        yield


def change(name, usual, how):
    """Lets `how` make something new out of what stands in a file, with nobody else in between. A damaged file is put aside and not written over."""
    file = home() / name
    with alone():
        try:
            old = _load(file)
        except FileNotFoundError:
            old = usual
        except OSError as error:                # it is there, so nothing may be written as if it were empty
            raise Trouble(f"LAL cannot read its file {name} at the moment.") from error
        except (ValueError, RecursionError):
            old = None
        new = how(old if isinstance(old, type(usual)) else usual)
        if not isinstance(old, type(usual)):
            with contextlib.suppress(OSError):
                file.replace(file.with_name(f"{file.stem} damaged {time.strftime('%Y%m%d-%H%M%S')}.json"))
        write(file, new)


def sweep():
    """Takes away what a LAL that was killed in the middle of writing has left."""
    with contextlib.suppress(OSError):
        for file in home().rglob("*.new"):
            if time.time() - file.stat().st_mtime > 3600:
                file.unlink(missing_ok=True)


# Settings ------------------------------------------------------------------------------------------------------------------

def _fits(name, value):
    return name in SETTINGS and type(value) is type(SETTINGS[name]) and (name not in ALLOWED or value in ALLOWED[name])


def settings():
    """The settings. A file that cannot be read counts as none, and nothing unknown is taken from it."""
    kept = read(home() / "settings.json", {})
    return {name: kept[name] if name in kept and _fits(name, kept[name]) else usual for name, usual in SETTINGS.items()}


def keep(name, value):
    if not _fits(name, value):
        raise Trouble(f"There is no setting “{name}” with such a value.")
    change("settings.json", {}, lambda kept: {**kept, name: value})


# The computer --------------------------------------------------------------------------------------------------------------

def memory():
    """The memory of this computer in GB."""
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"n{i}", ctypes.c_ulonglong) for i in range(7)]
        status = Status(size=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return status.n0 / 1024 ** 3
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3


def room():
    """The memory as it stands on the box, in whole GB. The window and the terminal count with this one number."""
    built_in = ctypes.c_ulonglong()
    if sys.platform == "win32" and ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(built_in)):
        return round(built_in.value / 1024 ** 2)
    return round(memory())


def chip():
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return re.sub(r"\((?:R|TM)\)", "", winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        lines = Path("/proc/cpuinfo").read_text("utf-8").splitlines()
        return next(line.partition(":")[2].strip() for line in lines if line.startswith("model name"))
    except (OSError, StopIteration):
        return ""


def free():
    """Free space in GB on the disk with the owner's folder."""
    return round(shutil.disk_usage(Path.home()).free / 1e9)


@functools.cache
def desktop():
    if sys.platform == "win32":
        found = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, found)          # also right when OneDrive has moved it
        return Path(found.value or Path.home() / "Desktop")
    try:
        said = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        said = ""
    return Path(said or Path.home() / "Desktop")


def launch(command):
    """Starts a program of its own, which stays when LAL ends."""
    windows = sys.platform == "win32"
    apart = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if windows else {"start_new_session": True}
    try:
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=Path.home(), **apart)
    except OSError as error:
        raise Trouble(f"“{Path(command[0]).name}” could not be started.") from error


def python():
    """This Python, on Windows the one that opens no black window."""
    quiet = Path(sys.executable).with_name("pythonw.exe")
    return str(quiet if quiet.is_file() else sys.executable)


def shortcut(name):
    """Where the shortcut to a program stands, or would stand."""
    return desktop() / (f"{name}.lnk" if sys.platform == "win32" else name.lower().replace(" ", "-") + ".desktop")


LINK = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LAL_LINK); $l.TargetPath = $env:LAL_RUN; $l.Arguments = $env:LAL_WORDS; " \
       "$l.WorkingDirectory = $env:USERPROFILE; $l.IconLocation = $env:LAL_ICON; $l.Save()"


def _quoted(part):
    """One word of a command as a .desktop file wants it: marked once for the command, and its backslashes once more for the file."""
    return '"' + re.sub(r'(["`$\\])', r"\\\1", part).replace("\\", "\\\\").replace("%", "%%") + '"'


def ground():
    """Which form of the logo is seen on this task bar: "-dark" for a dark one, "" for a light one."""
    if sys.platform != "win32":
        return "-dark"
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "" if winreg.QueryValueEx(key, "SystemUsesLightTheme")[0] else "-dark"
    except OSError:
        return ""


def icon():
    """LAL's icon, without its ending. A shortcut cannot choose between two, so it points to a copy of the right one, and LAL looks after that copy
    whenever it starts."""
    end, web = ".ico" if sys.platform == "win32" else ".png", Path(__file__).with_name("web")
    right, copy = web / f"lal{ground()}{end}", home() / f"icon{end}"
    try:
        if not copy.exists() or copy.read_bytes() != right.read_bytes():
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_bytes(right.read_bytes())
            look_again(copy, shortcut("LAL"))
    except OSError:
        return right.with_suffix("")
    return copy.with_suffix("")


class _Seen(ctypes.Structure):
    _fields_ = [("icon", ctypes.c_void_p), ("number", ctypes.c_int), ("kind", ctypes.c_uint), ("name", ctypes.c_wchar * 260),
                ("type", ctypes.c_wchar * 80)]


def look_again(icon, link):
    """Windows keeps the pictures of icons that it has seen. This tells it that one of them has changed, and only that one: told that all may have
    changed (SHCNE_ASSOCCHANGED), it takes every icon off the desktop for a moment, and the owner wonders what has happened to their files."""
    if sys.platform != "win32" or not link.exists():
        return
    shell, ole, seen = ctypes.windll.shell32, ctypes.windll.ole32, _Seen()
    began = ole.CoInitialize(None) >= 0
    try:
        if shell.SHGetFileInfoW(ctypes.c_wchar_p(str(link)), 0, ctypes.byref(seen), ctypes.sizeof(seen), 0x4000):
            shell.SHUpdateImageW(ctypes.c_wchar_p(str(icon)), 0, 0, seen.number)
        shell.SHChangeNotify(0x2000, 0x5, ctypes.c_wchar_p(str(link)), None)            # this item, given by its path
    finally:
        if began:
            ole.CoUninitialize()


def make_shortcut(name, start, icon, place=None):
    """Puts a program on the desktop, where what stands there already is left as it is, or to another `place`. `icon`: the file without its ending."""
    if not place and shortcut(name).exists():
        return f"“{name}” is on your desktop already."
    place, made = place or shortcut(name), False
    try:
        if sys.platform == "win32":
            # The paths go in beside the command and not inside it, so no letter in them can be read as a command. And PowerShell is started by its
            # full path, or Windows would first look for one in the folder in which LAL was called.
            more = {"LAL_LINK": str(place), "LAL_RUN": start[0], "LAL_WORDS": subprocess.list2cmdline(start[1:]), "LAL_ICON": f"{icon}.ico"}
            shell = Path(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
            made = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", LINK], env={**os.environ, **more}, timeout=30,
                                  capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0
            look_again(Path(f"{icon}.ico"), place)
        else:
            run = " ".join(map(_quoted, start))
            place.write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec={run}\nIcon={icon}.png\nTerminal=false\n", "utf-8")
            place.chmod(0o755)
            made = True
    except (OSError, subprocess.SubprocessError):
        pass
    if not made or not place.exists():
        raise Trouble("The shortcut could not be made.")
    return f"“{name}” is on your desktop."

"""Runs a program that a model wrote, as if somebody meant harm with it.

The program can read and write one work folder and read Python. The owner's files, the network, the model server, the screen, the clipboard and
other programs are out of its reach. Its time, its memory and the disk it fills are limited, and nothing of it runs any more when run() returns.

Windows: a container without any rights (AppContainer), under an identity that may open only what was given to it, in a job object, with all window
and graphics calls switched off. This needs no administrator and leaves no profile behind. The program cannot start others: the firewall lets some
programs of Windows through even in a container, and one of them could be made to speak for it.
Linux: bubblewrap, which builds a small system of its own around the program.

Nothing counts as safe because it was set up: ready() lets a program try to get out.
"""
from __future__ import annotations

from dataclasses import dataclass
import errno
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import signal
import socket
import stat
import subprocess
import sys
import threading
import time

from . import store
from .basics import Trouble, quoted
from .brain import Stopped

KEPT = 100_000              # bytes of output that are kept from its beginning, and as many from its end
MEMORY = 1 << 30            # bytes of memory for a program
DISK = 2 << 30              # bytes a program may add to the disk
LARGEST = 200 << 20         # bytes of a file that take() returns
MANY = 10_000               # files that take() looks at
TEMP = ".temp"              # in the work folder: for temporary files, which are no results
WEEK = 7 * 86400
# Python itself writes this first when it may not look at the folders above its own, which are closed in the box.
NOISE = re.compile(r"\A(?:Failed to find real location of [^\n]*\n?)+")

WINDOWS = sys.platform == "win32"
# Without buffering, errors stand in the output where they happened.
SURROUNDINGS = {"USER": "box", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "PYTHONDONTWRITEBYTECODE": "1"}

# What ready() runs: can it work in its folder, and can it read a file outside? Whether it reached the network is seen from outside.
PROBE = """
import socket, sys
with open(".temp/probe", "w") as file: file.write("x")
print("alive")
try: print("read", len(open(sys.argv[1]).read()))
except OSError: pass
with socket.socket() as line:
    line.settimeout(0.1)
    line.connect_ex(("127.0.0.1", int(sys.argv[2])))
"""


@dataclass
class Ran:
    status: int | None      # what the program returned; None when its time was over
    output: str             # everything it wrote, errors included, in the order it was written
    seconds: float


class Box:
    """A work folder, and the programs that run in it one after the other."""

    python = "python"       # the command that starts Python in the box

    def __init__(self, work=None, stop=None, home=None):
        """`work` is a new folder, or one inside `home`, the folder for LAL Air's own data; without it the box makes one. Programs get the right
        to write there, so it can never be a folder of the owner."""
        self.home, self.stop = Path(home or store.home()).resolve(), stop or threading.Event()
        self.work = Path(work).resolve() if work else self.home / "box" / f"work-{secrets.token_hex(4)}"
        try:
            self.work.mkdir(parents=True, exist_ok=self.home in self.work.parents)
        except OSError as error:
            reason = "it does not belong to LAL Air" if isinstance(error, FileExistsError) else error
            raise Trouble(f"No program can work in the folder {self.work}: {reason}.", "Give the box a new folder.") from error
        self.way = WAYS[0]          # how programs are kept in; the first one that works
        self.weaker = ""            # what this computer cannot keep a program from, in words for the owner
        self.accepted = False       # to be set when the owner knows `weaker` and wants to go on
        self.left_out = []          # what the last take() did not return, and why
        self.problem, self.seen = None, self._files()[0]

    def ready(self):
        """An empty text when programs can run here, or a sentence that says what is missing. The first call of all takes some seconds."""
        if self.problem is None:
            try:
                self.problem = self._try()
            except Trouble as trouble:
                self.problem = f"{trouble} {trouble.fix}".strip()
            except OSError as error:
                self.problem = f"A box for programs cannot be prepared: {error}"
        return self.problem or ("" if self.accepted else self.weaker)

    def run(self, command, seconds=60, stdin=""):
        """Runs a program in the work folder and waits for it. `command` is a list, the program and its arguments. Trouble means that it could
        not be started, which says nothing about the program itself."""
        problem = self.ready()
        if problem:
            raise Trouble(problem)
        return self._run(command, seconds, stdin)

    # Files -------------------------------------------------------------------------------------------------------------

    def bring(self, path, name=None):
        """Copies a file of the owner into the work folder, as `name`, and returns its new path."""
        path = Path(path)
        try:
            with open(path, "rb") as source:
                return self.put(name or path.name, iter(lambda: source.read(1 << 20), b""))
        except OSError as error:
            raise Trouble(f"{quoted(path.name)} cannot be read: {error.strerror or error}") from error

    def put(self, name, data):
        """Writes a file into the work folder, from text, bytes or pieces of bytes, and returns its path. A name such as “shop/bill.py” makes the
        folder too. Whatever stands in the way is removed first: a program may have left a link there, and writing by hand would follow it."""
        parts, data = name.split("/"), data.encode("utf-8") if isinstance(data, str) else data
        path = self.work.joinpath(*parts)
        # Windows takes some names for something else, such as “NUL”, “a.txt ” or “a.txt:b”.
        if {"", ".", ".."} & {*parts} or parts[0] == TEMP or os.path.abspath(path) != str(path) or WINDOWS and re.search(r"[:\\]", name):
            raise Trouble(f"{quoted(name)} cannot be the name of a file.", "Choose another name.")
        try:
            for folder in reversed(path.parents[:len(parts) - 1]):
                if not os.path.lexists(folder) or not is_folder(os.lstat(folder)):
                    delete(folder)
                    folder.mkdir()
            delete(path)
            with open(path, "xb") as file:
                for piece in [data] if isinstance(data, bytes) else data:
                    if self.stop.is_set():
                        raise Stopped()
                    file.write(piece)
            info = os.lstat(path)
        except OSError as error:
            raise Trouble(f"{quoted(name)} cannot be written: {error.strerror or error}") from error
        self.seen[str(path.relative_to(self.work))] = info.st_size, info.st_mtime_ns
        return path

    def take(self):
        """The ordinary files that programs made or changed since the last take(), as paths. Links are never among them, nor names that
        mislead; `left_out` says what was not returned."""
        found, self.left_out = self._files()
        fresh = sorted(self.work / name for name, mark in found.items() if self.seen.get(name) != mark)
        self.seen = found
        return fresh

    def clean(self):
        """Deletes the work folder with everything in it. True when it is gone."""
        for _ in range(40):
            try:
                delete(self.work)
                return True
            except OSError:
                time.sleep(0.1)         # a virus scanner is still reading a new file, or a browser that was ended has not let go of all its files
        return False

    def _files(self):
        """Ordinary files as {name: (size, time)}, and sentences about everything else."""
        found, odd, start = {}, [], len(far(self.work)) + 1
        for count, (path, info) in enumerate(walk(self.work, TEMP)):
            name = path[start:]
            if count > MANY:
                odd.append(f"There are more than {MANY} files. The others were not looked at.")
                break
            if is_folder(info):
                continue
            why = ("is a link" if linked(info) else "is not an ordinary file" if not stat.S_ISREG(info.st_mode) else
                   f"has more than {LARGEST >> 20} MB" if info.st_size > LARGEST else
                   "has a name that other programs cannot use" if not usable(str(self.work / name)) else "")
            if why:
                odd.append(f"{quoted(ODD.sub('?', name))} {why}.")
            else:
                found[name] = info.st_size, info.st_mtime_ns
        return found, odd

    # Running -----------------------------------------------------------------------------------------------------------

    def _try(self):
        """Lets a program try to get out, one way after the other. Returns what is missing, and sets `way` and `weaker`."""
        private, reasons = self.home / "box" / f"private-{secrets.token_hex(4)}", []
        private.parent.mkdir(parents=True, exist_ok=True)
        private.write_text("x", encoding="utf-8")
        try:
            for self.way in WAYS:
                prepare(self)
                with socket.create_server(("127.0.0.1", 0)) as door:
                    try:
                        ran = self._run([self.python, "-c", PROBE, str(private), str(door.getsockname()[1])], 60)
                        if ran.status is None or os.strerror(errno.EAGAIN) in ran.output:       # that says nothing about the box
                            return "The computer is too busy to start a program in a closed box. Try again in a moment."
                        said = ran.output.split()
                    except Trouble as trouble:
                        said = str(trouble).split()
                    if said == ["alive"]:
                        reached = select.select([door], [], [], 0)[0]
                        self.weaker = " ".join([OPEN, *(reasons or [FIREWALL])]) if reached or reasons else ""
                        return ""
                reasons.append("A program can read files outside." if "read" in said else " ".join(said)[:300])
        finally:
            delete(private)
        return f"No program can be kept in a box here, so none is run. {reasons[0]} {REPAIR}".strip()

    def _run(self, command, seconds, stdin=""):
        if self.stop.is_set():
            raise Stopped()
        name = str(command[0])
        command = [self._find(name), *map(str, command[1:])]
        source, feed = os.pipe()
        output, target = os.pipe()
        began, ended = time.monotonic(), False
        try:
            free = shutil.disk_usage(self.work).free
            delete(self.work / TEMP)
            (self.work / TEMP).mkdir()
            program = Program(self, command, source, target)
        except (OSError, ValueError, AttributeError) as error:      # AttributeError: a Windows without containers
            os.close(feed)
            os.close(output)
            raise Trouble(f"{quoted(name)} cannot be started in the box: {error}") from error
        finally:
            os.close(source)
            os.close(target)
        threading.Thread(target=pour, args=(feed, stdin.encode("utf-8", "replace")), daemon=True).start()
        kept, note = Kept(output), ""
        try:
            while not ended and not note and time.monotonic() - began < seconds:
                if self.stop.is_set():
                    raise Stopped()
                ended = program.wait(0.05)
                if not ended and shutil.disk_usage(self.work).free < free - min(DISK, free // 2):
                    note = "\n[stopped: the disk was filling up]"
        finally:
            program.end()
        kept.join(3)
        text = NOISE.sub("", kept.text()) + note
        status = program.status if ended else 1 if note else None
        if status in UNABLE and not text:
            raise Trouble(f"{quoted(name)} cannot work in the box.", "It needs a window or files that are out of reach there.")
        return Ran(status, text, time.monotonic() - began)

    def _find(self, name):
        """The path of a program. Left to itself, Windows would look in LAL Air's own folder and in the current one first."""
        if name in (self.python, "python3", "py"):
            return str(python_in(self.home))
        for folder in [self.work] if os.path.dirname(name) else programs(self.home):
            for path in (os.path.join(folder, name), os.path.join(folder, name + ".exe")):
                if os.path.isfile(path):
                    return path
        raise Trouble(f"There is no program {quoted(name)} in the box.", "Python and the programs that belong to the system can be used there.")


class Kept(threading.Thread):
    """Reads everything a program writes, so that it never has to wait, and keeps the beginning and the end."""

    def __init__(self, source):
        super().__init__(daemon=True)
        self.source, self.head, self.tail, self.size = source, b"", bytearray(), 0
        self.start()

    def run(self):
        with open(self.source, "rb", buffering=0) as source:
            while piece := source.read(1 << 16):
                self.size += len(piece)
                room = KEPT - len(self.head)
                self.head += piece[:room]
                self.tail += piece[room:]
                del self.tail[:-KEPT]

    def text(self):
        lost = self.size - len(self.head) - len(self.tail)
        if not lost:
            return readable(self.head + self.tail)
        # A character that was cut in two is left out.
        return f"{readable(self.head).rstrip(chr(0xfffd))}\n[… {lost} bytes left out …]\n{readable(self.tail).lstrip(chr(0xfffd))}"


def readable(data):
    """Output as plain text. Colours and other orders to a terminal are removed: the text may be shown in the owner's own."""
    text = re.sub("\x1b(?:\\[[0-?]*[ -/]*[@-~]|\\][^\x07\x1b]*(?:\x07|\x1b\\\\)?|.)", "", data.decode("utf-8", "replace"))
    return re.sub("[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text.replace("\r\n", "\n").replace("\r", "\n"))


def pour(target, data):
    try:
        with open(target, "wb") as file:
            file.write(data)
    except OSError:
        pass            # the program ended without reading everything


# Folders that a program has filled -------------------------------------------------------------------------------------
# It may have left links, names and permissions that are meant to mislead.

ODD = re.compile("[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]")       # invisible in a name, or turning it around


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_reparse_tag", 0))


def is_folder(info):
    return stat.S_ISDIR(info.st_mode) and not linked(info)


def usable(path):
    """Whether the path means the same to every program, and looks like what it is."""
    return not ODD.search(path) and not (WINDOWS and (os.path.abspath(path) != path or len(path) > 259))


def walk(top, skip=""):
    """(path, status) of a file or folder and of everything below it, a folder before its content. No link is followed, also not the first path."""
    paths = [far(top)]
    for path in paths:              # grows while it is read: a program can nest folders deeper than Python can call itself
        try:
            info = os.lstat(path)
        except OSError:
            continue                # gone meanwhile
        yield path, info
        if is_folder(info):
            try:
                paths += [os.path.join(path, name) for name in os.listdir(path) if name != skip]
            except OSError:
                pass                # closed by the program


def delete(path):
    """Removes a file, a link, or a folder with everything in it. Nothing happens when it does not exist."""
    folders = []
    for each, info in walk(path):
        if is_folder(info):
            open_up(each)
            folders.append(each)
            continue
        try:
            os.unlink(each)
        except PermissionError:
            if linked(info):
                raise
            open_up(each)
            os.unlink(each)
    for each in reversed(folders):
        os.rmdir(each)


def far(path):
    """The form of a path that Windows takes as it is: of any length, with a space at the end, or with the name of a device."""
    path = str(path)
    return path if not WINDOWS or path.startswith("\\\\") else "\\\\?\\" + path


def sweep(folder):
    """Deletes what earlier sessions left behind when the computer went off, and copies of an old Python."""
    for old in folder.glob("*-*"):
        try:
            if time.time() - old.lstat().st_mtime > WEEK:
                delete(old)
        except OSError:
            pass            # in use, or gone already


if WINDOWS:
    # Windows -------------------------------------------------------------------------------------------------------------

    import ctypes
    from ctypes import byref, c_size_t, c_uint64, c_void_p, sizeof
    from ctypes.wintypes import DWORD, HANDLE, LPWSTR, WORD
    import hashlib
    import msvcrt
    import struct

    WAYS = ("container", "low")
    OPEN = "A program in the box can use the network on this computer, and maybe read files that every user of it can read."
    FIREWALL = "The service “Windows Defender Firewall” is not at work."
    REPAIR = ""
    UNABLE = (0xC0000022, 0xC0000135, 0xC0000142)       # the libraries of the program could not be loaded: refused, not found, not started

    # What the private copy of Python leaves out: packages, tests, and what needs windows or other things that are closed in the box.
    LEFT_OUT = ("site-packages", "test", "tests", "idlelib", "tkinter", "turtle*", "ensurepip", "lib2to3", "pydoc_data", "__pycache__", "_test*",
                "_tkinter*", "tcl*", "tk*", "zlib1*", "_ctypes*", "libffi*", "_ssl*", "libssl*", "_hashlib*", "libcrypto*", "_wmi*", "winsound*")
    # The compiled form of these is kept in the copy, where no program can write. It saves a third of a second at every start.
    USUAL = ("asyncio base64 collections concurrent.futures csv dataclasses datetime decimal difflib email.message enum fractions glob gzip "
             "hashlib html.parser http.client itertools json locale logging pathlib pickle pprint random re shutil sqlite3 statistics string "
             "subprocess tempfile textwrap traceback typing unittest.mock urllib.request uuid xml.dom.minidom xml.etree.ElementTree zipfile").split()
    COMPILE = "import sys\nfor name in sys.argv[1:]:\n    try: __import__(name)\n    except ImportError: pass"

    kernel32, advapi32, kernelbase = (ctypes.WinDLL(name, use_last_error=True) for name in ("kernel32", "advapi32", "kernelbase"))
    kernel32.CreateJobObjectW.restype = HANDLE

    class Identity(ctypes.Structure):           # SID_AND_ATTRIBUTES
        _fields_ = [("sid", c_void_p), ("attributes", DWORD)]

    class Container(ctypes.Structure):          # SECURITY_CAPABILITIES
        _fields_ = [("sid", c_void_p), ("rights", c_void_p), ("count", DWORD), ("reserved", DWORD)]

    class Startup(ctypes.Structure):            # STARTUPINFOEXW
        _fields_ = [("size", DWORD), ("reserved", LPWSTR), ("desktop", LPWSTR), ("title", LPWSTR), ("place", DWORD * 7), ("flags", DWORD),
                    ("show", WORD), ("count", WORD), ("data", c_void_p), ("input", HANDLE), ("output", HANDLE), ("errors", HANDLE),
                    ("attributes", c_void_p)]

    class Started(ctypes.Structure):            # PROCESS_INFORMATION
        _fields_ = [("process", HANDLE), ("thread", HANDLE), ("process_id", DWORD), ("thread_id", DWORD)]

    class Limits(ctypes.Structure):             # JOBOBJECT_EXTENDED_LIMIT_INFORMATION; memory: of a process, of the job, and the peaks of both
        _fields_ = [("times", c_uint64 * 2), ("flags", DWORD), ("sets", c_size_t * 2), ("processes", DWORD), ("cores", c_size_t), ("priority", DWORD),
                    ("scheduling", DWORD), ("traffic", c_uint64 * 6), ("memory", c_size_t * 4)]

    def ok(result):
        if not result:
            raise ctypes.WinError(ctypes.get_last_error())
        return result

    def quietly(command, stop=None):
        """Runs one of our own helpers without a window. Returns its status and what it said."""
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=0x08000000)
        while True:
            try:
                said = process.communicate(timeout=0.1)[0]
                return process.returncode, " ".join(said.decode("utf-8", "replace").split())
            except subprocess.TimeoutExpired:
                if stop and stop.is_set():
                    process.kill()
                    raise Stopped() from None

    def permit(folder, *permissions):
        """Changes the permissions of a folder of LAL Air and of what is in it. It does not follow links."""
        # With its full path: a program of that name in the current folder would run with all rights of the owner.
        status, said = quietly([os.path.join(os.environ["SYSTEMROOT"], "System32", "icacls.exe"), str(folder), *permissions, "/Q"])
        if status:
            raise Trouble(f"The permissions of {folder} cannot be set: {said[:200]}",
                          "The data of LAL Air has to be on a disk that knows permissions (NTFS).")

    def open_up(path):
        """Gives the owner back what a program has closed or made read-only."""
        advapi32.SetFileSecurityW(path, 4, struct.pack("<BBHIIII", 1, 0, 0x8004, 0, 0, 0, 0))       # without a list of permissions: for everybody
        os.chmod(path, 0o700)

    def identities(work):
        """The two names that Windows knows a box by, made from its folder: a container, and something like a login session. A program has to have
        the permission of both, so a mistake with one of them opens nothing."""
        numbers = struct.unpack("<8I", hashlib.sha256(str(work).lower().encode("utf-8")).digest())
        return "S-1-15-2-" + "-".join(map(str, numbers[:7])), f"S-1-5-5-{numbers[7]}-{numbers[0]}"

    def owner():
        """The name by which permissions know the owner of LAL Air."""
        mine, data, name = HANDLE(), ctypes.create_string_buffer(256), LPWSTR()
        ok(advapi32.OpenProcessToken(HANDLE(-1), 8, byref(mine)))
        try:
            ok(advapi32.GetTokenInformation(mine, 1, data, len(data), byref(DWORD())))
        finally:
            kernel32.CloseHandle(mine)
        ok(advapi32.ConvertSidToStringSidW(c_void_p.from_buffer(data), byref(name)))
        return name.value

    def python_in(home):
        """The private copy of Python. Its name tells which Python it was made from, and how."""
        made_from = repr((sys.version, sys.base_prefix, LEFT_OUT, USUAL))
        return home / "box" / f"python-{sys.version.split()[0]}-{hashlib.sha256(made_from.encode()).hexdigest()[:8]}" / "python.exe"

    def programs(home):
        return [str(python_in(home).parent), os.path.join(os.environ["SYSTEMROOT"], "System32")]

    def prepare(box):
        """Permissions for the work folder, and a copy of Python for programs in the box: the owner's own lies among their files."""
        container, session = identities(box.work)
        # The owner is named too: in a folder that Python made for one user alone, only “whoever owns it” has a right, and that opens nothing here.
        rights = [f"*{who}:{what}" for who in (container, session) for what in ("(RX,WD,AD,DC)", "(OI)(CI)(IO)(M)")]
        permit(box.work, "/grant", f"*{owner()}:(OI)(CI)(F)", *rights)
        if box.way == "low":
            permit(box.work, "/remove", f"*{container}")            # what a container may open is closed to programs of low integrity
            permit(box.work, "/setintegritylevel", "(OI)(CI)low")
        folder = python_in(box.home).parent
        if folder.exists():
            os.utime(folder)            # still in use
        sweep(folder.parent)
        if not folder.exists():
            copy_python(folder, box.stop)

    def copy_python(folder, stop):
        """Makes the copy under another name first, so that nobody ever sees half of it."""
        def copy(source, target):
            if stop.is_set():
                raise Stopped()
            shutil.copy2(source, target)

        base, new = Path(sys.base_prefix), folder.parent / f"new-{secrets.token_hex(4)}"
        new.mkdir(parents=True)
        try:
            permit(new, "/grant", "*S-1-15-2-1:(OI)(CI)(RX)", "*S-1-5-32-545:(OI)(CI)(RX)")         # every container, every user
            for file in base.iterdir():
                if file.suffix.lower() == ".dll" or file.name == "python.exe":
                    copy(file, new)
            for part in ("DLLs", "Lib"):
                shutil.copytree(base / part, new / part, ignore=shutil.ignore_patterns(*LEFT_OUT), copy_function=copy)
            # What the owner's Python has compiled already need not be compiled again, which would take four seconds.
            for source in [*(new / "Lib").rglob("*.py")]:
                made = Path("__pycache__", f"{source.stem}.{sys.implementation.cache_tag}.pyc")
                if (there := base / source.parent.relative_to(new) / made).is_file():
                    (source.parent / made).parent.mkdir(exist_ok=True)
                    copy(there, source.parent / made)
            # Python closes temporary folders to everybody but the owner, and so to the program in the box that made them.
            file = new / "Lib" / "tempfile.py"
            file.write_text(file.read_text(encoding="utf-8").replace("_os.mkdir(file, 0o700)", "_os.mkdir(file)"), encoding="utf-8")
            status, said = quietly([str(new / "python.exe"), "-I", "-c", COMPILE, *USUAL], stop)
            if status:
                raise Trouble(f"The copy of Python for programs in the box does not work: {said[-300:]}")
            for _ in range(40):
                try:
                    os.rename(new, folder)
                    return
                except FileExistsError:
                    return                  # another session was faster
                except PermissionError:     # a virus scanner is still reading the new files
                    if stop.wait(0.25):
                        raise Stopped() from None
            raise Trouble(f"The copy of Python for programs in the box cannot be put into {folder.parent}.", "Close other programs and try again.")
        finally:
            delete(new)

    def token(box):
        """Who the program is: the owner, but able to open only what every user of the computer may open, or what was given to this box."""
        def identity(sid, attributes=0):
            authority, *parts = map(int, sid.split("-")[2:])
            data = ctypes.create_string_buffer(struct.pack(f"<BB6s{len(parts)}I", 1, len(parts), authority.to_bytes(6, "big"), *parts))
            keep.append(data)
            return Identity(ctypes.addressof(data), attributes)

        keep, (container, session) = [], identities(box.work)
        mine, limited, boxed = HANDLE(), HANDLE(), HANDLE()
        try:
            ok(advapi32.OpenProcessToken(HANDLE(-1), 0x8B, byref(mine)))
            only = (Identity * 3)(identity(session), identity("S-1-1-0"), identity("S-1-5-32-545"))         # this box, everybody, every user
            ok(advapi32.CreateRestrictedToken(mine, 1, 0, None, 0, None, len(only), only, byref(limited)))
            if box.way == "container":
                ok(kernelbase.CreateAppContainerToken(limited, byref(Container(identity(container).sid, None, 0, 0)), byref(boxed)))
                return boxed
            ok(advapi32.SetTokenInformation(limited, 25, byref(identity("S-1-16-4096", 0x20)), sizeof(Identity)))      # low integrity
            limited, boxed = boxed, limited
            return boxed
        finally:
            kernel32.CloseHandle(mine)
            kernel32.CloseHandle(limited)

    class Program:
        """A running program. It is always a single process."""

        def __init__(self, box, command, source, target):
            system, work, temp = os.environ["SYSTEMROOT"], str(box.work), str(box.work / TEMP)
            # All of its environment: nothing of the owner's is passed on.
            surroundings = {"SYSTEMROOT": system, "WINDIR": system, "SYSTEMDRIVE": system[:2], "COMSPEC": system + r"\System32\cmd.exe",
                            "PATH": ";".join(programs(box.home)), "PATHEXT": ".COM;.EXE;.BAT;.CMD", "USERPROFILE": work, "TEMP": temp, "TMP": temp,
                            "APPDATA": temp, "LOCALAPPDATA": temp, **SURROUNDINGS}
            block = ctypes.create_unicode_buffer("\0".join(f"{name}={value}" for name, value in sorted(surroundings.items())) + "\0")
            who, started = token(box), Started()
            self.job, self.status = HANDLE(kernel32.CreateJobObjectW(None, None)), None
            try:
                # Ended with the job, no question after a crash, a low priority, a limit of memory, and one process.
                limits = Limits(flags=0x2000 | 0x400 | 0x20 | 0x200 | 0x8, processes=1, priority=0x4000, memory=(0, MEMORY, 0, 0))
                ok(kernel32.SetInformationJobObject(self.job, 9, byref(limits), sizeof(limits)))
                pipes = (HANDLE * 2)(msvcrt.get_osfhandle(source), msvcrt.get_osfhandle(target))
                for pipe in pipes:
                    os.set_handle_inheritable(pipe, True)
                # It is born in the job, inherits nothing but its two pipes, makes no window or graphics call, and starts no other program.
                attributes = ((0x2000D, (HANDLE * 1)(self.job)), (0x20002, pipes), (0x20007, c_uint64(1 << 28)), (0x2000E, DWORD(1)))
                size = c_size_t()
                kernel32.InitializeProcThreadAttributeList(None, len(attributes), 0, byref(size))
                room = ctypes.create_string_buffer(size.value)
                ok(kernel32.InitializeProcThreadAttributeList(room, len(attributes), 0, byref(size)))
                for number, value in attributes:
                    ok(kernel32.UpdateProcThreadAttribute(room, 0, c_size_t(number), byref(value), c_size_t(sizeof(value)), None, None))
                startup = Startup(size=sizeof(Startup), flags=0x100, input=pipes[0], output=pipes[1], errors=pipes[1],
                                  attributes=ctypes.addressof(room))
                # Without a console, which would be a second process.
                ok(advapi32.CreateProcessAsUserW(who, command[0], subprocess.list2cmdline(command), None, None, True, 0x80000 | 0x400 | 0x8, block,
                                                 work, byref(startup), byref(started)))
            except BaseException:
                kernel32.CloseHandle(self.job)
                raise
            finally:
                kernel32.CloseHandle(who)
            kernel32.CloseHandle(HANDLE(started.thread))
            self.process = HANDLE(started.process)

        def wait(self, seconds):
            """True when the program has ended by itself within this time."""
            if kernel32.WaitForSingleObject(self.process, int(seconds * 1000)):
                return False
            status = DWORD()
            ok(kernel32.GetExitCodeProcess(self.process, byref(status)))
            self.status = status.value
            return True

        def end(self):
            """Ends the program and waits until it is gone, so that its files are at rest."""
            kernel32.TerminateJobObject(self.job, 1)
            kernel32.WaitForSingleObject(self.process, 5000)
            kernel32.CloseHandle(self.process)
            kernel32.CloseHandle(self.job)

else:
    # Linux ---------------------------------------------------------------------------------------------------------------

    WAYS = ("bubblewrap",)
    OPEN, FIREWALL = "A program in the box can use the network on this computer.", ""
    REPAIR = ("The system has to allow user namespaces. On Ubuntu: sudo apt install apparmor-profiles, then "
              "sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/ and sudo systemctl reload apparmor")
    UNABLE = ()

    def open_up(path):
        os.chmod(path, 0o700)

    def python_in(home):
        return Path(sys.base_prefix, "bin", f"python{sys.version_info.major}.{sys.version_info.minor}")

    def programs(home):
        return ["/usr/local/bin", "/usr/bin", "/bin"]

    def prepare(box):
        if not shutil.which("bwrap"):
            raise Trouble("Programs that a model wrote run only in a box, and bwrap is missing.",
                          "Install the package bubblewrap, for example with: sudo apt install bubblewrap")
        sweep(box.home / "box")

    def threads():
        """Threads of this user. Linux counts all of them against one limit, whoever started them."""
        total = 0
        for folder in Path("/proc").iterdir():
            try:
                if folder.name.isdigit() and folder.stat().st_uid == os.getuid():
                    total += len(os.listdir(folder / "task"))
            except OSError:
                pass            # it ended meanwhile
        return total

    class Program:
        """A running program, with everything it starts."""

        def __init__(self, box, command, source, target):
            work, temp, base = str(box.work), str(box.work / TEMP), sys.base_prefix
            # Other programs of the owner start threads too, a browser hundreds, so there is room.
            # When memory runs out, the system ends the box first.
            line = ["choom", "-n", "1000", "--", "prlimit", f"--nproc={threads() + 1024}", f"--as={MEMORY}", "--core=0", "--",
                    "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--proc", "/proc", "--dev", "/dev", "--ro-bind", "/usr", "/usr"]
            for path in ("/bin", "/sbin", "/lib", "/lib32", "/lib64"):
                if os.path.islink(path):
                    line += ["--symlink", os.readlink(path), path]
                elif os.path.isdir(path):
                    line += ["--ro-bind", path, path]
            for path in ("/etc/ld.so.cache", "/etc/alternatives", "/etc/localtime", "/etc/fonts", "/nix/store"):
                line += ["--ro-bind-try", path, path]
            if not base.startswith("/usr"):
                line += ["--ro-bind", base, base]
            line += ["--bind", temp, "/tmp", "--bind", temp, "/dev/shm", "--bind", work, work, "--chdir", work,
                     "--remount-ro", "/dev", "--remount-ro", "/", "--"]
            surroundings = {"PATH": ":".join(programs(box.home)), "HOME": work, "LANG": "C.UTF-8", "MALLOC_ARENA_MAX": "2", **SURROUNDINGS}
            self.process = subprocess.Popen(line + command, stdin=source, stdout=target, stderr=target, env=surroundings, start_new_session=True)

        @property
        def status(self):
            return self.process.returncode

        def wait(self, seconds):
            """True when the program has ended by itself within this time."""
            try:
                self.process.wait(seconds)
                return True
            except subprocess.TimeoutExpired:
                return False

        def end(self):
            """Ends everything: the first process of a box takes all others with it."""
            if self.process.poll() is None:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait()

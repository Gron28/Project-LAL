r"""A map of the owner's files: names, sizes and times as plain text, so that a name is found at once, wherever it lies.

A quiet process of its own makes the map and brings it up to date (`start`). It reads folders, never a file. Plain code looks through the text and
checks on the disk what it found (`find`), so a model sees only the best few hits. The folder “map” in LAL Air's home holds

    7.txt       the map. The highest number with an end is the present one; one without an end is being made, or was given up
    busy        locked by the process that is at work

There is a block for each folder, the usual ones first: a line for the folder, then one for each thing in it. ⇥ is a tab.

    > documents invoices ⇥C:\Users\ana\Documents\Invoices⇥1766470000123456700⇥1     its words, its path, its last change, how deep it lies
    1766470000 pdf acme march ⇥Acme_March.pdf⇥48213         the last change, the ending (“.”: none, “/”: a folder), the words, the name, the size
    . {"form": 1, ...}                                      the end: how the map was made, and a sum that shows damage
"""
from __future__ import annotations

from collections import deque
from contextlib import contextmanager, suppress
import heapq
import json
import mmap
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import threading
import time
from typing import NamedTuple
import zlib

from . import places
from .basics import plain, words
from .dates import MONTHS
from .places import NAMES, far
from .speech import EN, ES
from .store import Store

WINDOWS = sys.platform == "win32"
FORM = 1                        # of the text; a map of another form is made anew
AGAIN = 10 * 60                 # seconds until the map is brought up to date again
ANEW = 7 * 86400                # after so long every folder is read again: not every disk marks a folder when something in it changes
MOST = 1_000_000                # lines of a map
PIECE = 0.05                    # seconds of work between two pauses
NOW, LONG = 0.05, 3             # seconds to look into the folders themselves: always, and when the map does not have it
CUT = 500                       # so many hits are looked at on the disk

USUAL = ("desktop", "documents", "downloads", "pictures", "music", "videos")
# Folders that programs keep for themselves: wherever they are, at the top of a disk, at the top of Linux and macOS, and in the home folder.
LEFT = frozenset("node_modules|__pycache__|site-packages|cache|caches|code cache|gpucache|cachestorage|appdata|application data|local settings|"
                 "lost+found|$recycle.bin|recycler|system volume information|windows.old|windowsapps".split("|"))
SYSTEM = frozenset("windows|program files|program files (x86)|programdata|perflogs|recovery|msocache|config.msi|documents and settings|intel|amd|"
                   "nvidia|inetpub".split("|"))
ROOT = frozenset("applications bin boot cores dev etc lib lib32 lib64 libx32 library media mnt network nix opt private proc root run sbin snap srv "
                 "sys system tmp usr var volumes".split())
AT_HOME = frozenset({"win32": ["scoop"], "darwin": ["library"]}.get(sys.platform, ["snap"]))
# A folder with one of these in it is software. It is in the map; what is in it is not.
SOFTWARE = re.compile(r"\.git|\.hg|\.svn|node_modules|package\.json|pyproject\.toml|setup\.py|cargo\.toml|go\.mod|pom\.xml|build\.gradle|makefile|"
                      r"cmakelists\.txt|composer\.json|gemfile|pyvenv\.cfg|conda-meta|site-packages|.*\.(?:sln|csproj|vcxproj|xcodeproj)")
BUNDLE = re.compile(r"\.(?:app|bundle|framework|photoslibrary|musiclibrary|sparsebundle)$")         # looks like one file on a Mac
HIDDEN, CLOUD, FAR, LINKS = 0x2 | 0x4, 0x1000 | 0x40000 | 0x400000, 0x40000, (0xA0000003, 0xA000000C)       # as Windows marks them
DISKS = frozenset("ext2 ext3 ext4 btrfs xfs f2fs jfs reiserfs bcachefs ntfs ntfs3 fuseblk vfat exfat".split())
NETS = frozenset("nfs nfs4 cifs smb3 9p afs ceph glusterfs davfs fuse.sshfs fuse.rclone fuse.davfs2 fuse.gvfsd-fuse".split())

HEAD = re.compile(rb"\n>( [^\t\n]* )\t([^\t\n]+)\t(\d+)\t(\d+)(?=\n|\Z)")
LINE = re.compile(rb"\n(\d{10}) (\S+) ([^\t\n]*)\t([^\t\n]+)\t(\d+|-)(?=\n|\Z)")
INNER = re.compile(rb"\n\d{10} / [^\t\n]*\t([^\t\n]+)\t0(?=\n|\Z)")
SIGN = re.compile(r"[^\w\s.,;()'’-]")               # “C++ notes” are not “C# notes”
PLURAL = re.compile(r"(?<=[^\W\d_]{4})ies$|(?<=[^\W\d_]{3})e?s$")
SMALL = EN | ES | set("file files document folder archivo archivos documento carpeta called named llamado llamada".split())


class Hit(NamedTuple):
    path: Path
    size: int
    time: int               # the last change, in nanoseconds
    folder: bool
    cloud: bool             # only its name is on this computer; opening it would download it
    fit: str                # how well it fits. Only the first two are certainly what was asked for
    #   name    exactly this name
    #   same    the same but for its ending, capitals, accents, - and _
    #   words   all words stand in the name, and others too
    #   place   some of them stand only in the names of the folders above
    #   near    a word is written a little differently


# The text --------------------------------------------------------------------------------------------------------------------------------------


def _os(path):
    """The path as Windows takes it also when it is very long, or when a name ends with a dot or a space."""
    long = WINDOWS and not path.startswith("\\\\") and (len(path) > 240 or re.search(r"[. ](?:\\|$)", path))
    return "\\\\?\\" + path if long else path


def _bytes(text):
    return text.encode("utf-8", "surrogatepass")        # Linux allows names that are no text


def _text(data):
    try:
        return data.decode("utf-8", "surrogatepass")
    except UnicodeDecodeError:
        return data.decode("utf-8", "replace")          # the map is damaged; nothing has a name like this


def _line(name, moment=0, size=0, folder=False):
    """What stands in the map about a file or folder."""
    stem, _, ending = name.rpartition(".")
    if folder or not stem or not re.fullmatch("[A-Za-z0-9]{1,12}", ending):
        stem, ending = name, "/" if folder else "."
    return f"\n{min(max(int(moment), 0), 9999999999):010} {ending.lower()} {' '.join(words(stem))} \t{name}\t{size}"


def _avoids(store):
    return [f" {' '.join(words(name))} " for name in store["avoid"] if words(name)]


def _avoided(name, avoid):
    """Whether a folder has a name that the owner wants to be left alone."""
    return bool(avoid) and any(each in f" {' '.join(words(name))} " for each in avoid)


def _read(folder, depth, cut, avoid=(), before=0, never=(), whole=False):
    """The block of a folder; None when it has not changed since `before`; b"" when it is gone. The first `cut` letters of the path tell nothing.
    `whole`: also what the map leaves out, which is links and what lies in software."""
    try:
        info = os.stat(_os(folder))
        stamp = info.st_mtime_ns
        if before == stamp:
            return None
        with os.scandir(_os(folder)) as found:
            entries = list(found)
    except PermissionError:
        entries, stamp = [], 0              # perhaps it is open the next time
    except (OSError, ValueError):
        return b""
    if stamp > time.time_ns() - 3 * 10 ** 9:
        stamp = 0                           # what changes in the same moment would not be noticed, so it is read again the next time
    lines, names = [], [entry.name.lower() for entry in entries]
    for entry, low in zip(entries, names):
        with suppress(OSError):
            about = entry.stat(follow_symlinks=whole)
            marks, inner = getattr(about, "st_file_attributes", 0), stat.S_ISDIR(about.st_mode)
            if low.startswith(".") or marks & HIDDEN or re.search(r"[\0-\x1f]", low):
                continue
            if stat.S_ISLNK(about.st_mode) or getattr(about, "st_reparse_tag", 0) in LINKS and not whole:
                stamp = 0                   # links are not in the map, so whoever wants to see them has to look here every time
            elif stat.S_ISREG(about.st_mode):
                lines.append(_line(entry.name, about.st_mtime, about.st_size))
            elif inner and low not in LEFT and low not in never and not _avoided(low, avoid) and (WINDOWS or whole or about.st_dev == info.st_dev):
                lines.append(_line(entry.name, about.st_mtime, "-" if marks & FAR or BUNDLE.search(low) else 0, True))
    program = any(name.endswith(".exe") for name in names) and any(name.endswith(".dll") or name.startswith("unins") for name in names)
    if depth and not whole and (program or any(map(SOFTWARE.fullmatch, names))):
        lines = []
    return _bytes(f"\n> {' '.join(words(folder[cut:]))} \t{folder}\t{stamp}\t{depth}" + "".join(lines))


def _blocks(data):
    """(the match of its first line, where it ends) for each folder of a map."""
    head = HEAD.search(data)
    while head:
        after = HEAD.search(data, head.end())
        yield head, after.start() if after else len(data)
        head = after


# Making it ------------------------------------------------------------------------------------------------------------------------------------


def start(store, tops=None):
    """Lets a process of its own make the map or bring it up to date when that is due, or deletes the map when the owner wants none. Returns at once.
    For sessions, not for a single request. `tops`: other folders than those of the owner, for tests. Without them a test maps nothing."""
    if not store.own and tops is None:
        return

    def begin():
        with suppress(OSError):
            if store["map"] != "yes":
                return erase(store)
            if not _due(store):
                return
            code = "import sys; sys.path.insert(0, sys.argv[1]); from air.filemap import work; work(*sys.argv[2:])"
            command = [sys.executable, "-IS", "-c", code, str(Path(__file__).resolve().parents[1]), str(store.home), json.dumps(tops)]
            quiet = {"creationflags": 0x08000000 | 0x40} if WINDOWS else {"start_new_session": True}        # no window, idle priority
            with open(store.data("logs") / "map.log", "wb") as log:
                process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=log, cwd=store.home, **quiet)
            process.wait()
    threading.Thread(target=begin, daemon=True).start()


def work(home, tops):
    """What the process of its own does: the map, after everybody else who wants the processor or the disk."""
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.GetCurrentThread.restype = ctypes.c_void_p
        ctypes.windll.kernel32.SetThreadPriority(ctypes.c_void_p(ctypes.windll.kernel32.GetCurrentThread()), 0x10000)
    else:
        os.nice(19)
        with suppress(AttributeError, OSError):
            os.sched_setscheduler(0, os.SCHED_IDLE, os.sched_param(0))
    make(Store(home), json.loads(tops))


def make(store, tops=None):
    """Makes the map or brings it up to date, unless another process is at it or it is not due. Returns whether there is a new one."""
    folder = store.data("map")
    if not WINDOWS:
        folder.chmod(0o700)             # nobody else can look into it
    with open(folder / "busy", "a", encoding="utf-8") as busy:
        if store["map"] != "yes" or not _alone(busy) or not _due(store):
            return False
        before, about = _present(store)
        path = folder / f"{max((int(old.stem) for old in _maps(folder)), default=0) + 1}.txt"
        _delete(old for old in _maps(folder) if old != before or not about)         # what was given up in the middle
        try:
            with open(path, "xb") as file, _opened(before if about else None) as data:
                whole = _write(store, file, tops or _tops(), data, about)
        except BaseException:
            _delete([path])
            raise
        if whole:
            _delete(old for old in _maps(folder) if old != path)
            return True
    erase(store)                    # the owner does not want it any more
    return False


def _write(store, file, tops, data, about):
    """Writes the map in short pieces of work with pauses between them, so that nobody notices. False when it was switched off meanwhile."""
    now, avoid = int(time.time()), _avoids(store)
    if (about.get("form"), about.get("avoid"), about.get("sum")) != (FORM, avoid, zlib.crc32(memoryview(data)[:about.get("size", 0)])) or (
            abs(now - about.get("anew", 0)) > ANEW):
        data, about = b"", {"anew": now}        # another form, damaged, or too long ago
    file.write("LAL Air: the names of your files, so that they are found at once. “/map no” switches it off.".encode())
    count, usual, began, asked, pause = 0, None, time.monotonic(), time.monotonic(), 1 + 3 * _on_battery()
    for number, block, _ in _walk(tops, data, avoid):
        if number and usual is None:
            usual = file.tell()
        file.write(block)
        count += block.count(b"\n")
        if count > MOST:
            break
        if (worked := time.monotonic() - began) > PIECE:
            time.sleep(min(1, worked * pause))
            began = time.monotonic()
            if began - asked > 1:
                asked, pause = began, 1 + 3 * _on_battery()
                file.flush()                    # what is there already can be used
                store.refresh()
                if store["map"] != "yes":
                    return False
    file.flush()
    os.fsync(file.fileno())                     # the end stands on the disk only when all before it does
    size = file.tell()
    with _opened(file.name) as text:
        end = {"form": FORM, "avoid": avoid, "anew": about["anew"], "size": size, "usual": usual or size, "sum": zlib.crc32(text)}
    file.write(_bytes(f"\n. {json.dumps(end)}\n"))
    file.flush()
    os.fsync(file.fileno())
    return True


def _walk(tops, data, avoid, deepest=999, whole=False):
    """(the number of its group, its block, whether it had to be read) for each folder in these groups of folders, the upper ones first. The block of
    a folder that has not changed is taken from the map."""
    old, home = {}, os.path.normcase(os.path.realpath(Path.home()))
    for head, end in _blocks(data):
        if int(head[4]) > deepest:
            break                               # the usual folders come first, and in them the upper ones
        if not whole or end > head.end():       # why nothing is in it is not known: it may be software
            old[head[2]] = head.start(), end, int(head[3])
    given = {os.path.normcase(top) for group in tops for top in group}
    for number, group in enumerate(tops):
        waiting = deque((top, 0, len(top) if number else len(os.path.dirname(top))) for top in group if not _avoided(os.path.basename(top), avoid))
        while waiting:
            folder, depth, cut = waiting.popleft()
            first, last, stamp = old.get(_bytes(folder), (0, 0, 0))
            never = {home: AT_HOME, "/": ROOT}.get(os.path.normcase(folder), SYSTEM) if number and not depth else ()
            new = _read(folder, depth, cut, avoid, stamp or -1, never, whole)
            block = data[first:last] if new is None else new
            yield number, block, new is not None
            for name in INNER.findall(block) if depth < deepest else ():
                inner = os.path.join(folder, _text(name))
                key = os.path.normcase(inner)
                if key not in given and not home.startswith(key + os.sep):         # those have their own turn
                    waiting.append((inner, depth + 1, cut))


def erase(store):
    """Deletes the map. A process that is making one looks at the setting every second and deletes it by itself."""
    _delete([*_maps(store.home / "map"), store.home / "map" / "busy"])
    with suppress(OSError):
        (store.home / "map").rmdir()


def _delete(paths):
    for path in paths:
        with suppress(OSError):                 # somebody reads it right now
            path.unlink()


def _maps(folder):
    """The files of the map, the latest first."""
    return sorted((path for path in folder.glob("*.txt") if path.stem.isdigit()), key=lambda path: -int(path.stem))


def _present(store):
    """(the latest finished map, what it says about itself), or else (one that is not finished or None, {})."""
    maps = _maps(store.home / "map")
    for path in maps:
        with suppress(OSError, ValueError), open(path, "rb") as file:
            file.seek(max(0, file.seek(0, 2) - 100_000))
            before, mark, end = file.read().rpartition(b"\n. ")
            if mark and end.endswith(b"}\n"):
                return path, json.loads(end)
    return next(iter(maps), None), {}


def _due(store):
    """Whether it is time to look again. A time that lies ahead comes from a clock that was wrong."""
    path, about = _present(store)
    return not about or abs(time.time() - path.stat().st_mtime) > AGAIN or about.get("avoid") != _avoids(store)


def _alone(file):
    """Takes the lock that only one process can have. The system lets go of it when that process ends, however it ends."""
    try:
        if WINDOWS:
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _on_battery():
    if WINDOWS:
        import ctypes
        state = (ctypes.c_byte * 12)()
        ctypes.windll.kernel32.GetSystemPowerStatus(state)
        return state[0] == 0
    with suppress(OSError):
        return any(path.read_text().strip() == "Discharging" for path in Path("/sys/class/power_supply").glob("BAT*/status"))
    return False


# Which folders --------------------------------------------------------------------------------------------------------------------------------


def _tops():
    """[the usual folders, [the home folder], [another disk that is built in], ...]"""
    home = os.path.realpath(Path.home())
    usual = dict.fromkeys(os.path.realpath(path) for path in map(places.known_folder, USUAL) if path and path.is_dir())
    disks = _windows_disks() if WINDOWS else _linux_disks()
    groups = [[path for path in usual if path != home], [home], *([disk] for disk in disks if disk != home)]
    return [[top for top in group if not _distant(top)] for group in groups]


def _windows_disks():
    """Disks on a cable and the drives of cloud programs call themselves fixed as well, but only what is built in names a bus inside the computer."""
    import ctypes
    from ctypes import wintypes
    kernel, found = ctypes.WinDLL("kernel32"), []
    kernel.CreateFileW.restype = wintypes.HANDLE
    for disk in (f"{letter}:" for i, letter in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ") if kernel.GetLogicalDrives() >> i & 1):
        if kernel.GetDriveTypeW(disk + "\\") == 3:
            handle = wintypes.HANDLE(kernel.CreateFileW("\\\\.\\" + disk, 0, 3, None, 3, 0, None))
            ask, answer, size = (ctypes.c_uint32 * 3)(), (ctypes.c_uint32 * 256)(), wintypes.DWORD()
            if kernel.DeviceIoControl(handle, 0x2D1400, ask, 12, answer, 1024, ctypes.byref(size), None) and answer[7] not in (4, 7, 9, 12):
                found.append(disk + "\\")       # not on FireWire, USB, iSCSI or an SD card
            kernel.CloseHandle(handle)
    return found


def _mounts():
    """[(place, kind, source)] of the disks of Linux."""
    with suppress(OSError):
        lines = Path("/proc/self/mountinfo").read_text(encoding="utf-8", errors="surrogateescape").splitlines()
        parts = [(line.split()[4], *line.partition(" - ")[2].split()[:2]) for line in lines]
        return [(re.sub(r"\\(\d{3})", lambda code: chr(int(code[1], 8)), place), *rest) for place, *rest in parts]
    return []


def _linux_disks():
    found = {}
    for place, kind, source in _mounts():
        ours = place.split("/")[1] not in ROOT or place.startswith(("/mnt/", "/media/", "/run/media/"))
        if ours and kind in DISKS and source.startswith("/dev/") and not _plugged(f"/sys/class/block/{os.path.basename(os.path.realpath(source))}"):
            found.setdefault(source, place)
    return list(found.values())


def _plugged(disk):
    """Whether a disk of Linux, or one that it is made of, hangs on a cable or can be taken out."""
    folder = Path(os.path.realpath(disk))
    for each in (folder, folder.parent):
        with suppress(OSError):
            if (each / "removable").read_text().strip() == "1":
                return True
    return "/usb" in folder.as_posix() or any(map(_plugged, folder.glob("slaves/*")))


def _distant(path):
    """Whether a folder lies on another computer."""
    if WINDOWS:
        import ctypes
        return far(path) or ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(path)[0] + "\\") == 4
    kinds = [(len(place), kind) for place, kind, _ in _mounts() if f"{path}/".startswith(place.rstrip("/") + "/")]
    return bool(kinds) and max(kinds)[1] in NETS


# Looking something up -------------------------------------------------------------------------------------------------------------------------


@contextmanager
def _opened(path):
    """The text of a map, without taking it into the memory. b"" when there is none."""
    data = b""
    with suppress(OSError, ValueError):
        with open(path or os.devnull, "rb") as file:
            data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
    try:
        yield data
    finally:
        if data:
            with suppress(BufferError):
                data.close()


class _Word:
    """One word that was asked for. With `slips` also what somebody may have meant who wrote it like this."""

    def __init__(self, word, slips=False):
        stem, month = PLURAL.sub("", word), next((i for i, names in enumerate(MONTHS, 1) if word in names.split("|")), 0)
        other = MONTHS[month - 1].split("|") if month else [name for name in NAMES if NAMES[name] == NAMES.get(word)]
        forms = [re.escape(stem)]
        if slips and len(stem) > 3:             # one letter is wrong or too many, missing, or swapped with the next one; seldom the first, and
            letter = "[^ ]" if stem.isascii() else "[^ ]{1,3}"                  # without that one it would take five times as long
            for i in range(1, len(stem)):
                a, b = stem[:i], stem[i:]
                forms += [f"{a}(?:{letter})?{b[1:]}", f"{a}{letter}{b}", f"{a}{b[1:2]}{b[:1]}{b[2:]}"]
        forms = [f"(?:{'|'.join(forms)})(?:e?s|ies|y|e)?", *other]
        if month:                               # “march” is also 2026-03, 20260315 and 03.2026
            forms += [*(name[:3] for name in other), rf"(?:19|20)\d\d(?: 0?{month}|{month:02}(?:[0-3]\d)?)", rf"0?{month} (?:19|20)\d\d"]
        self.form = re.compile(_bytes(f" (?:{'|'.join(forms)}) "))
        self.part = _bytes(stem if len(stem) > 3 else f" {stem}" if len(stem) > 1 else f" {stem} ")
        self.plain = not other
        self.scan = self.form if other or slips else re.compile(re.escape(self.part))

    def fit(self, said):
        """0 when the word stands there, 1 when it is a part of another one, or None."""
        return 0 if self.form.search(said) else 1 if self.part in said else None


class _Search:
    """What is looked for, in one pass through a text. A hit begins as a row, and the smallest rows are the best: (how well it fits, whether it lies
    outside of the usual folders, minus its time, where its line begins)."""

    def __init__(self, said, folders, kinds, newest, exact, avoid):
        self.said, self.newest, self.exact, self.avoid, asked = said, newest, exact, avoid, words(said)
        self.needed = list(dict.fromkeys(word for word in asked if word not in SMALL)) or asked
        kind = "|".join(re.escape(kind.lower().lstrip(".")) for kind in sorted(kinds)) or {True: "/", False: r"(?!/)\S+", None: r"\S+"}[folders]
        self.line = re.compile(_bytes(rf"\n\d{{10}} (?:{kind}) "))
        self.whole = [_bytes(_line(said, folder=folder)).split(b"\t")[0][11:] for folder in ((False, True) if folders is None else (folders,))]
        self.same = [_bytes(f" {' '.join(each)} ") for each in (asked, self.needed)]
        self.meant(slips=False)

    def meant(self, slips):
        """Takes the words as they are, or also with a slip in them and with another ending."""
        ending = os.path.splitext(self.said.lower())[1] if slips else ""
        needed = [word for word in self.needed if f".{word}" != ending] or self.needed
        self.words = sorted((_Word(word, slips) for word in needed), key=lambda word: (not word.plain, -len(word.part)))
        self.first = re.compile(b"|".join(map(re.escape, self.whole))) if self.exact else self.words[0].scan if self.words else self.line

    def row(self, data, line, edge, well=0):
        moment = -int(data[line + 1:line + 11])
        return (well > 2, 0, moment, line) if self.newest else (well, line >= edge, moment, line)

    def rows(self, data, edge):
        """The rows of what holds all words in its name, and where the other lines with the first word begin."""
        if not self.words:
            return [self.row(data, found.start(), edge) for found in self.first.finditer(data)], []
        rows, others, last = [], [], -1
        for found in self.first.finditer(data):
            line = data.rfind(b"\n", 0, found.start() + 1)
            tab = data.find(b"\t", line)
            if line == last or tab < found.start():
                continue                        # once more in the same line, or only in the name as it is written
            last, above = line, data[line + 1:line + 2] == b">"
            said = data[line + 2 if above else line + 11:tab]
            fits = [word.fit(said) for word in self.words]
            if above or None in fits:
                others.append(line)
            elif self.line.match(data, line):
                well = 0 if said in self.whole else 1 if said[said.find(b" ", 1):] in self.same else 2 + max(fits)
                rows.append(self.row(data, line, edge, well))
        return rows, others

    def below(self, data, edge, starts):
        """The rows of what holds all words only together with the names of the folders above it."""
        rows, head, seen = [], 0, 0
        for start in starts:
            head, seen = max(head, data.rfind(b"\n>", seen, start + 2)), start
            above = data[head + 2:data.find(b"\t", head)]
            missing = [word for word in self.words if word.fit(above) is None]
            end = data.find(b"\n>" if start == head else b"\n", start + 1)
            for found in self.line.finditer(data, start, end if end > 0 else len(data)):
                said = missing and data[found.start() + 11:data.find(b"\t", found.start())]
                if all(word.fit(said) is not None for word in missing):
                    rows.append(self.row(data, found.start(), edge))
        return rows

    def best(self, texts, limit, near=False):
        """The best hits that are really there: by their names, or else by the folders above them."""
        found = [self.rows(*text) for text in texts]
        for fit in ("words", "place"):
            hits = {}
            for *_, line, i in heapq.nsmallest(CUT, ((*row, i) for i, (rows, _) in enumerate(found) for row in rows)):
                hit = self.look(texts[i][0], line, "near" if near else fit)
                if hit and hits.setdefault(hit.path, hit) is hit and len(hits) == limit:
                    break
            if hits or self.exact:
                break
            found = [(self.below(*text, others), []) for text, (_, others) in zip(texts, found)]
        return sorted(hits.values(), key=lambda hit: -hit.time) if self.newest else list(hits.values())

    def look(self, data, line, fit):
        """The hit as it is on the disk now, or None. To ask for it does not download what lies in a cloud."""
        found, head = LINE.match(data, line), HEAD.match(data, max(0, data.rfind(b"\n>", 0, line)))
        if not found or not head:
            return None                         # damaged
        folder, name = _text(head[2]), _text(found[4])
        try:
            info = os.lstat(_os(os.path.join(folder, name)))
            info = os.stat(_os(os.path.join(folder, name))) if stat.S_ISLNK(info.st_mode) else info
        except (OSError, ValueError):
            return None
        inner = stat.S_ISDIR(info.st_mode)
        if inner != (found[2] == b"/") or any(_avoided(part, self.avoid) for part in Path(folder, name if inner else "").parts[1:]):
            return None
        if plain(name) == plain(self.said):
            fit = "name"
        elif self.exact:
            return None
        elif (b" %s " % found[3].strip() in self.same or data[line + 11:found.start(4) - 1] in self.whole) and (
                SIGN.findall(plain(name)) == SIGN.findall(plain(self.said))):
            fit = "same"
        cloud = bool(getattr(info, "st_file_attributes", 0) & CLOUD)
        return Hit(Path(folder, name), 0 if inner else info.st_size, info.st_mtime_ns, inner, cloud, fit)


def find(said, folders=False, kinds=(), newest=False, limit=6, inside=None, here=(os.curdir,), exact=False, store=None):
    """The files that these words mean, the best first, as Hits. Each one is there; its `fit` says how sure it is that this one is meant.

    said        a name, a part of one, or some words in any order; "" for all files, with `kinds`, `newest` or `inside`
    folders     True: folders instead of files; None: both
    kinds       endings such as ("pdf", "docx")
    newest      the last changed ones first
    inside      only what lies in this folder, at any depth
    here        folders that are looked into directly, like the usual ones, because their newest files are not in the map yet
    exact       only what has exactly this name
    """
    store, said = store or Store(), said.strip()
    avoid, (path, about) = _avoids(store), _present(store) if store["map"] == "yes" else (None, {})
    exact = exact or bool(said) and not words(os.path.splitext(said)[0])                # a name such as “!!!.txt”
    own = Path(store["folder"] or Path.home() / "LAL Air").expanduser()                 # there lies what LAL Air made a moment ago
    bases = [*dict.fromkeys(os.path.realpath(base) for base in ([inside] if inside else [*here, *map(places.known_folder, USUAL), own]) if base)]
    if not inside:                              # a program that nobody started in a folder is often in the one of the system
        bases = [base for base in bases if Path(base).parts[1:] and Path(base).parts[1].lower() != "windows"]
    search, new = _Search(said, folders, kinds, newest, exact, avoid), []
    with _opened(path) as data:
        edge = about.get("usual", len(data))
        if inside:
            top = _bytes(os.path.join(bases[0], ""))
            data = b"".join(data[head.start():end] for head, end in _blocks(data) if (head[2] + _bytes(os.sep)).startswith(top))
        walk = _walk([bases], data, avoid, 2, exact)
        for texts, seconds in (([(data, edge)], NOW if data else LONG), ([], LONG)):
            end, count = time.monotonic() + seconds, len(new)
            for _, block, read in walk:
                new += [block] if read else []
                if time.monotonic() > end:
                    break
            if hits := search.best([(b"".join(new[count:]), sys.maxsize), *texts], limit):
                return hits
        if exact:
            return []
        search.meant(slips=True)
        return search.best([(b"".join(new), sys.maxsize), (data, edge)], limit, near=True)

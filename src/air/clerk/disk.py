"""Files and folders as the system sees them: what is known about one, how paths are compared, and which folders are special.

Other modules call these through the module, as in disk.inside(path, folder). Nothing here changes anything.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import errno
import os
from pathlib import Path
import re
import stat
import sys
from typing import NamedTuple

from .. import places, trash
from ..basics import plain

WINDOWS = sys.platform == "win32"
UNIT = 1024 if WINDOWS else 1000        # as the file manager of this system counts
FOLDERS = ("downloads", "desktop", "documents", "pictures", "music", "videos", "home")       # the owner's usual ones
# A folder with one of these is a piece of software. Taking single files out of it breaks it.
PROJECT = frozenset(".git .hg .svn node_modules package.json pyproject.toml setup.py cargo.toml go.mod pom.xml build.gradle makefile cmakelists.txt "
                    "composer.json gemfile".split())
HIDDEN, CLOUD, JUNCTION = 0x2 | 0x4, 0x1000 | 0x40000 | 0x400000, 0xA0000003            # file attributes and the mark of a junction in Windows
JUNK = frozenset(("desktop.ini", "thumbs.db", ".ds_store"))         # what systems put into folders


class Item(NamedTuple):
    path: str
    size: int
    time: int               # the last change, in nanoseconds
    folder: bool = False
    cloud: bool = False     # only its name is on this computer; reading it would download it

    @property
    def name(self):
        return os.path.basename(self.path)

    @property
    def ending(self):
        return os.path.splitext(self.path)[1][1:].lower()


@dataclass
class Step:
    """One change. All that is needed to do it, to see whether it was done, and to take it back."""
    do: str                 # make, move, copy, throw (into the bin), pack, take (out of a zip file)
    path: str
    to: str = ""
    size: int = 0
    time: int = 0
    folder: bool = False
    done: bool = False
    place: str = ""         # where it lies in the recycle bin
    parts: list = field(default_factory=list)       # what a zip file is made from, or the place in one


def shown(text):
    """On Linux a name is a row of bytes, and some of them may be no letters. Shown as they are they would end every answer and every zip file."""
    return re.sub("[\ud800-\udfff]", "\ufffd", text)


def line(text):
    """One line of a list. On Linux a name may hold line breaks, and could write lines of its own into the question."""
    return re.sub(r"[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]+", "⏎", text)


def exact(path):
    """The path as the system takes it also when it is very long, or when a name ends with a dot or a space."""
    if WINDOWS and not path.startswith("\\\\") and (len(path) > 240 or re.search(r"[. ](?:\\|$)", path)):
        return "\\\\?\\" + path
    return path


def key(path):
    """For comparing paths as the system does."""
    return os.path.normcase(path)


def item(path):
    try:
        info = os.lstat(exact(path))
    except (OSError, ValueError):
        return None
    return Item(path, 0 if stat.S_ISDIR(info.st_mode) else info.st_size, info.st_mtime_ns, stat.S_ISDIR(info.st_mode), is_far(info))


def same(item, step):
    """Whether this is still the file of the step. Sticks keep times only to two seconds."""
    return item is not None and item.folder == step.folder and (item.folder or item.size == step.size and abs(item.time - step.time) <= 2 * 10 ** 9)


def inside(path, folder):
    path, folder = key(path), key(folder).rstrip(os.sep)
    return path == folder or path.startswith(folder + os.sep)


def is_far(info):
    """Whether only the name of a file is on this computer; reading it would download it."""
    return bool(getattr(info, "st_file_attributes", 0) & CLOUD)


def is_link(entry, info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == JUNCTION


def mark(path):
    """The note with which Windows remembers that a file came from the internet. Programs are careful with such a file, so whatever is copied or
    unpacked from it needs the same note."""
    try:
        with open(f"{exact(path)}:Zone.Identifier", "rb") as file:
            return file.read(1 << 16) if WINDOWS else b""
    except OSError:
        return b""


def is_software(names):
    """Whether a folder with these names in it is a program or a software project. Single files taken out of it would break it."""
    names = {name.lower() for name in names}
    return bool(names & PROJECT) or any(name.endswith((".sln", ".csproj", ".vcxproj")) for name in names) or (
        any(name.endswith(".exe") for name in names) and any(name.endswith(".dll") or name.startswith("unins") for name in names))


def natural(name):
    """For the order in which people count: 2 before 10."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", plain(name)) if part]


def bad_name(name):
    """The key of the sentence that says why a file cannot have this name, or ""."""
    if WINDOWS and re.search(r'[<>:"/\\|?*\x00-\x1f]', name) or "/" in name or "\0" in name:
        return "bad signs"
    if WINDOWS and re.fullmatch(r"(?i)(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?", name) or name in (".", ".."):
        return "reserved"
    return ""


def why(error):
    """The kind of trouble, one of WHY, or the system's own words."""
    if isinstance(error, trash.Unsuitable):
        return "bin"
    code, number = getattr(error, "winerror", 0) or 0, error.errno
    for why, codes, numbers in (
            ("open", (32, 33), (errno.ETXTBSY, errno.EBUSY)), ("full", (112, 39), (errno.ENOSPC,)), ("gone", (2, 3), (errno.ENOENT,)),
            ("name", (123, 206, 161), (errno.ENAMETOOLONG, errno.EINVAL)), ("taken", (183, 80), (errno.EEXIST,)),
            ("denied", (5, 19), (errno.EACCES, errno.EPERM, errno.EROFS)), ("cloud", (362, 389, 395, 426), ()), ("link", (), (errno.ELOOP,))):
        if code in codes or not code and number in numbers:
            return why
    return error.strerror or str(error)


def names_in(folder):
    try:
        return os.listdir(exact(folder))
    except OSError:
        return []


def known():
    """{kind: path} of the owner's usual folders."""
    found = {kind: places.known_folder(kind) for kind in FOLDERS}
    return {kind: os.path.abspath(path) for kind, path in found.items() if path}


def system_folders():
    """The folders of the system, in which nothing is changed."""
    if WINDOWS:
        names = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData")
        drive = os.environ.get("SystemDrive", "C:") + "\\"
        found = [os.environ[name] for name in names if os.environ.get(name)]
        return [*found, str(Path.home() / "AppData"), drive + "$Recycle.Bin", drive + "Recovery"]
    return ["/bin", "/boot", "/dev", "/etc", "/lib", "/lib32", "/lib64", "/opt", "/proc", "/root", "/sbin", "/snap", "/sys", "/usr", "/var"]

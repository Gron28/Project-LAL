"""The recycle bin. What is deleted goes there and can be fetched again; nothing is deleted for good here.

Windows: the shell's own file operation, asked through ctypes. Linux: the trash rules of freedesktop.org, which all desktops there follow. Both say
where each thing lies now, so that it can come back, also after a restart.
"""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import stat
import sys
import threading
import time
from urllib.parse import quote


class Unsuitable(OSError):
    """This place has no recycle bin, such as a USB stick or a network drive. Deleting there would be for good, so it is not done."""


class Linux:
    """Trash/files holds the things, Trash/info says for each one where it came from and when."""

    def __init__(self, home=None):
        self.home = Path(home or Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Trash")

    def throw(self, paths, each, stop):
        """Calls each(path, place, error) for every path: `place` is where it lies now, or `error` says why it is still there."""
        for path in paths:
            if stop.is_set():
                return
            try:
                each(path, self._throw(Path(os.path.abspath(path))), None)
            except OSError as error:
                each(path, "", error)

    def _throw(self, path):
        folder, origin = self._for(path)
        for part in ("files", "info"):
            (folder / part).mkdir(mode=0o700, parents=True, exist_ok=True)
        # The name is told by bytes: on Linux a name can hold some that are no letters. With “.trashinfo” it may have 255 of them.
        ending = path.suffix if len(os.fsencode(path.suffix)) < 40 else ""
        stem = path.name.removesuffix(ending)
        name, number = os.fsdecode(os.fsencode(stem)[:200]) + ending, 1
        while True:
            info = folder / "info" / f"{name}.trashinfo"
            try:
                # The information comes first and reserves the name, as the rules want it.
                with open(info, "x", encoding="utf-8", newline="\n") as file:
                    file.write(f"[Trash Info]\nPath={quote(os.fsencode(origin))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
                if not os.path.lexists(folder / "files" / name):
                    break
                info.unlink()
            except FileExistsError:
                pass
            number += 1
            name = f"{os.fsdecode(os.fsencode(stem)[:200])} {number}{ending}"
        try:
            os.rename(path, folder / "files" / name)
        except OSError:
            info.unlink()
            raise
        return str(folder / "files" / name)

    def _for(self, path):
        """(the trash on the same disk, the path as it is written there). Another disk has a trash of its own at its top."""
        home = next(folder for folder in (self.home, *self.home.parents) if folder.exists())
        disk = os.lstat(path).st_dev
        if disk == home.stat().st_dev:
            return self.home, path.as_posix()
        top = path.parent
        while top != top.parent and top.parent.stat().st_dev == disk:
            top = top.parent
        shared, user = top / ".Trash", str(os.getuid())
        try:
            found = shared.lstat()
            safe = stat.S_ISDIR(found.st_mode) and found.st_mode & stat.S_ISVTX
        except OSError:
            safe = False
        folder = shared / user if safe else top / f".Trash-{user}"
        try:
            folder.mkdir(mode=0o700, exist_ok=True)
        except OSError as error:
            raise Unsuitable(error.errno, "no trash", str(path)) from error
        return folder, path.relative_to(top).as_posix()

    def fetch(self, place, path):
        """Puts a thing back where it was. Never replaces what lies there now."""
        place, path = Path(place), Path(path)
        if os.path.lexists(path):
            raise FileExistsError(17, "taken", str(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        os.rename(place, path)
        (place.parent.parent / "info" / f"{place.name}.trashinfo").unlink(missing_ok=True)


# Windows -----------------------------------------------------------------------------------------------------------------------------

FILE_OPERATION = "{3ad05575-8857-4850-9277-11b85bdb8e09}"
I_FILE_OPERATION = "{947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8}"
I_SHELL_ITEM = "{43826d1e-e718-42ee-bc55-a1e261c37bfe}"
I_SINK = "{04b0f1a7-9490-44bc-96e1-4296a31252e2}"
I_UNKNOWN = "{00000000-0000-0000-c000-000000000046}"
QUIET = 0x0004 | 0x0010 | 0x0200 | 0x0400       # no progress window, no questions, no error windows
RECYCLE = 0x0040 | 0x00080000                   # with a way back; always into the recycle bin
WILL_RECYCLE = 0x80                             # what the shell says about an item just before it is deleted
FILE_PATH = 0x80058000
ABORT, NO_INTERFACE = -2147467260, -2147467262
P, D, W, H = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.c_long


def _call(thing, method, types=(), *given):
    """Calls the method with this number of a COM object."""
    table = ctypes.cast(ctypes.cast(thing, ctypes.POINTER(P))[0], ctypes.POINTER(P))
    return ctypes.WINFUNCTYPE(ctypes.HRESULT, P, *types)(table[method])(thing, *given)


def _guid(text):
    guid = (ctypes.c_byte * 16)()
    ctypes.oledll.ole32.CLSIDFromString(text, guid)
    return guid


def _path(item):
    """Where a shell item lies."""
    text = P()
    _call(item, 5, (D, P), FILE_PATH, ctypes.byref(text))
    try:
        return ctypes.wstring_at(text.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(text)


class _Sink:
    """What the shell tells about each file while it works. An answer below zero ends the work."""

    def __init__(self, before, after):
        known = [bytes(_guid(name)) for name in (I_SINK, I_UNKNOWN)]

        def query(me, wanted, out):
            fits = ctypes.string_at(wanted, 16) in known
            ctypes.cast(out, ctypes.POINTER(P))[0] = me if fits else None
            return 0 if fits else NO_INTERFACE

        fine, one = lambda *_: 0, lambda *_: 1
        renaming, moving = ((fine, (D, P, W)), (fine, (D, P, W, H, P))), ((fine, (D, P, P, W)), (fine, (D, P, P, W, H, P)))
        methods = ((query, (P, P)), (one, ()), (one, ()), (fine, ()), (fine, (H,)), *renaming, *moving, *moving,
                   (lambda me, flags, item: before(flags, item), (D, P)), (lambda me, flags, item, error, new: after(item, error, new), (D, P, H, P)),
                   (fine, (D, P, W)), (fine, (D, P, W, W, D, H, P)), (fine, (D, D)), (fine, ()), (fine, ()), (fine, ()))
        self.kept = [ctypes.WINFUNCTYPE(H, P, *types)(method) for method, types in methods]
        self.table = (P * len(methods))(*(ctypes.cast(method, P).value for method in self.kept))
        self.me = P(ctypes.addressof(self.table))
        self.address = ctypes.addressof(self.me)


class Windows:
    def throw(self, paths, each, stop):
        """Calls each(path, place, error) for every path: `place` is where it lies now, or `error` says why it is still there."""
        waiting = list(paths)
        while waiting and not stop.is_set():
            done, trouble = {}, []

            def work():
                try:
                    done.update(self._operate(waiting, stop, QUIET | RECYCLE))
                except OSError as error:
                    trouble.append(error)
            # The shell wants a thread of its own kind, and this one may already be of another.
            thread = threading.Thread(target=work)
            thread.start()
            thread.join()
            if trouble:
                done = {path: ("", trouble[0]) for path in waiting}
            if not done:
                return
            for path, (place, error) in done.items():
                each(path, place, error)
            waiting = [path for path in waiting if path not in done]

    def _operate(self, paths, stop, flags):
        """{path: (place, error)} for the paths that were reached. One that cannot be recycled ends the work; the caller goes on with the rest."""
        ole32, found, by_name = ctypes.oledll.ole32, {}, {}

        def before(flags, item):
            if stop.is_set():
                return ABORT
            if flags & WILL_RECYCLE:
                return 0
            here = os.path.normcase(_path(item))        # one of our paths, or something in a folder of ours
            path = by_name.get(here) or next(path for name, path in by_name.items() if here.startswith(name + os.sep))
            found[path] = "", Unsuitable(0, "no recycle bin", path)
            return ABORT

        def after(item, error, new):
            path = by_name.get(os.path.normcase(_path(item)))
            if path and path not in found:
                found[path] = (_path(new), None) if error >= 0 and new else ("", _why(path))
            return 0

        ole32.CoInitializeEx(None, 0x2 | 0x4)
        operation, sink, items = P(), _Sink(before, after), []
        try:
            ole32.CoCreateInstance(_guid(FILE_OPERATION), None, 23, _guid(I_FILE_OPERATION), ctypes.byref(operation))
            _call(operation, 5, (D,), flags)
            for path in paths:
                item = P()
                try:
                    ctypes.oledll.shell32.SHCreateItemFromParsingName(W(path), None, _guid(I_SHELL_ITEM), ctypes.byref(item))
                except OSError:
                    # The shell knows no longer paths than this.
                    found[path] = "", OSError(0, "too long", path, 206) if len(path) > 259 else _why(path)
                    continue
                items.append(item)
                by_name[os.path.normcase(_path(item))] = path
                _call(operation, 18, (P, P), item, sink.address)
            if items:
                try:
                    _call(operation, 21)
                except OSError:
                    pass        # what became of each file is known from the sink
        finally:
            for thing in (*items, operation):
                if thing:
                    _call(thing, 2)
            ole32.CoUninitialize()
        if not stop.is_set() and not found:
            found = {path: ("", _why(path)) for path in paths}
        return found

    def fetch(self, place, path):
        """Puts a thing back where it was. Never replaces what lies there now."""
        place, path = Path(place), Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.rename(place, path)
        if place.name.startswith("$R"):
            # Beside each thing lies a small file that says where it came from. It would stay in the list of the bin.
            place.with_name("$I" + place.name[2:]).unlink(missing_ok=True)
            ctypes.windll.shell32.SHUpdateRecycleBinIcon()


def _why(path):
    """The reason why a file cannot be taken away, as the system gives it. A new name that is the old one changes nothing and needs the same right."""
    try:
        os.rename(path, path)
    except OSError as error:
        return error
    return PermissionError(13, "not deleted", str(path))


def system():
    return Windows() if sys.platform == "win32" else Linux()

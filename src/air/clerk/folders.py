"""The usual folders, what lies in a folder, and which folders are left alone."""
from __future__ import annotations

import os
from pathlib import Path
import stat
import tempfile
import time

from ..basics import Trouble, quoted
from . import disk
from .disk import FOLDERS, HIDDEN, JUNK, Item
from .wording import Wording


class Folders(Wording):
    """Knows the folders, and looks into them."""

    def _usual(self):
        """The folder the owner works in and the usual ones, none of them inside another."""
        known, found = disk.known(), []
        for path in ([] if self._is_whole(self.folder) else [self.folder]) + [known[kind] for kind in FOLDERS[:-1] if kind in known]:
            if os.path.isdir(path) and not any(disk.inside(path, other) for other in found):
                found = [other for other in found if not disk.inside(other, path)] + [path]
        return found

    def _goal(self, path):
        """Where things go: a folder that is there, or the path of one that has to be made. Raises Trouble when its disk is not there."""
        if not os.path.isabs(path) or not os.path.isdir(os.path.splitdrive(path)[0] + os.sep):       # on Linux “a:b” has no disk, and nothing above it
            raise Trouble(self._t("no folder", name=quoted(path)))
        return path

    def _is_whole(self, path):
        """Whether a folder is a whole disk, the home folder or one that holds it."""
        return disk.key(path) == disk.key(os.path.dirname(path)) or disk.inside(str(Path.home()), path)

    def _guard(self, path, goal=False):
        """Raises Trouble for what is not ours to change: the system, and whole disks. Things may go to the home folder or a stick."""
        whole = self._is_whole(path) and not (goal and disk.key(os.path.splitdrive(path)[0]) != disk.key(os.path.splitdrive(str(Path.home()))[0]))
        if goal and disk.key(path) == disk.key(str(Path.home())):
            whole = False
        if whole or any(disk.inside(path, folder) for folder in disk.system_folders()) and not disk.inside(path, tempfile.gettempdir()):
            raise Trouble(self._t("system", name=quoted(path)))

    def _scan(self, folder, full=None):
        """(files, folders, whether it is software) of what lies directly in a folder. Hidden and system files and links are left out. `full` collects
        the folders that hold anything else than folders."""
        try:
            with os.scandir(disk.exact(folder)) as found:
                entries = list(found)
        except OSError:
            self.skipped["closed"] += 1
            entries = []
            if full is not None:
                full.add(folder)
        files, folders = [], []
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            inner = stat.S_ISDIR(info.st_mode)
            hidden = entry.name.startswith(".") or getattr(info, "st_file_attributes", 0) & HIDDEN
            if hidden or disk.is_link(entry, info) or not (inner or stat.S_ISREG(info.st_mode)):
                if full is not None and entry.name.lower() not in JUNK:
                    full.add(folder)
            else:
                (folders if inner else files).append(Item(os.path.join(folder, entry.name), 0 if inner else info.st_size, info.st_mtime_ns, inner,
                                                          disk.is_far(info)))
        if full is not None and files:
            full.add(folder)
        return files, folders, disk.is_software(entry.name for entry in entries)

    def _too_late(self):
        """Whether somebody has set an end to the looking and it has come, or the owner has stopped it. What is only listed may be incomplete."""
        if self.until and (time.monotonic() > self.until or self.stop.is_set()):
            self.late = True
        return self.late

    def _walk(self, base, deep=True, folders=False, full=None):
        """What lies in a folder. Programs and software projects in it are left out as a whole. With `folders` the folders are given too."""
        waiting, count = [Item(base, 0, 0, True)], 0
        while waiting and not self._too_late():
            here = waiting.pop()
            self._status("looking", name=self._at(base), count=self._number(count))
            files, inner, software = self._scan(here.path, full)
            top = here.path == base
            if not top:
                if software:
                    self.skipped["software"] += 1
                    if full is not None:
                        full.add(here.path)
                    continue
                if folders:
                    yield here
            if top or deep:
                count += len(files)
                yield from files
                if deep or folders:
                    waiting += reversed(inner)

"""Which files an order means: by kind, name, time and size, by the words in them, and which of them are there twice."""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
import re
import stat

from ..basics import Trouble, plain, quoted
from ..brain import Stopped
from . import contents, disk
from .folders import Folders
from .kinds import ENDINGS, READABLE, SCREENSHOT

COPIED = re.compile(r"\((?:\d+|copy|copia)\)|\bcop(?:y|ia)\b|\bcopia de\b|\d+(?=\.\w+$)(?<=[ _]\d)")


class Finding(Folders):
    """Finds the files that an order means."""

    def _find(self, order):
        """(what is meant, the folders that were looked through)"""
        if order.things:
            return list(dict.fromkeys(self._thing(path) for path in order.things)), []
        usual, here = self._usual() or [self.folder], [] if self._is_whole(self.folder) else [self.folder]
        missed = Counter()
        for bases in [order.folders] if order.folders else [here, usual] if here and here != usual else [usual]:
            items = self._in(bases, order)
            if items:
                return items, bases
            missed, self.skipped = self.skipped, Counter()          # the next folders may hold these; nothing is counted twice
        self.skipped = missed
        return [], bases

    def _in(self, bases, order):
        if "empty folders" in order.kinds:
            return [item for base in bases for item in self._empties(base)]
        whole, found = bool({"all", "folders"} & set(order.kinds)), []
        for base in bases:
            if whole and not order.deep:
                found += [item for part in self._scan(base)[:2] for item in part]           # to look at, software is a folder like others
            else:
                found += self._walk(base, order.deep, whole)
        return self._narrowed(order, found)

    def _thing(self, path):
        """One certain file or folder. Raises Trouble when it is not there."""
        if not (item := disk.item(path)):
            raise Trouble(self._t("no file", name=quoted(os.path.basename(path)), where=quoted(os.path.dirname(path))))
        return item

    @staticmethod
    def _is(item, kind):
        if item.folder or kind in ("files", "all", "folders", "duplicates"):
            return kind in ("folders", "all") if item.folder else kind != "folders"
        if kind.startswith("*."):
            return item.name.lower().endswith(kind[1:])
        return item.ending in ENDINGS[kind] and (kind != "screenshots" or bool(
            SCREENSHOT.match(plain(item.name)) or SCREENSHOT.match(plain(os.path.basename(os.path.dirname(item.path))))))

    def _narrowed(self, order, items):
        """Those that meet every condition. The cheap conditions come first, reading files last."""
        kinds = [kind for kind in order.kinds if kind != "duplicates"]
        if kinds:
            items = [item for item in items if any(self._is(item, kind) for kind in kinds)]
        for text in map(plain, order.names):
            items = [item for item in items if text in plain(item.name)]
        dated = bool(order.begin or order.end)
        if dated or order.least or order.most:
            items = [self._whole(item) if item.folder else item for item in items]
        items = [item for item in items if (not order.least or item.size > order.least) and (not order.most or item.size < order.most)]
        if dated:
            for n, item in enumerate(items if kinds and set(kinds) <= {"photos", "videos", "screenshots"} else ()):
                self._status("reading", n=self._number(n), all=self._number(len(items)))
                items[n] = item._replace(time=contents.taken_at(item))
            # Windows knows no moment before 1970: 1 is older than every file, and 0 means that no time was said.
            begin, end = (0 if not moment else int(moment.timestamp() * 10 ** 9) if moment.year > 1970 else 1 for moment in (order.begin, order.end))
            items = [item for item in items if item.time >= begin and (not end or item.time < end)]
        if order.inside:
            items = self._holding(order.inside, items)
        return self._extra(items) if "duplicates" in order.kinds else items

    def _whole(self, folder):
        """A folder with the size of all that is in it, and the time of its last change."""
        size, last = 0, 0
        for path, info in self._contents(folder.path):
            if not stat.S_ISDIR(info.st_mode):
                size, last = size + info.st_size, max(last, info.st_mtime_ns)
        return folder._replace(size=size, time=last or folder.time)

    def _contents(self, base):
        """(path, information) of everything in a folder, hidden things too; links are named and not followed."""
        waiting = [base]
        while waiting:
            folder = waiting.pop()
            self._status("looking", name=self._at(base), count="")
            try:
                with os.scandir(disk.exact(folder)) as found:
                    entries = list(found)
            except OSError:
                self.skipped["closed"] += 1
                continue
            for entry in entries:
                try:
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                path = os.path.join(folder, entry.name)
                yield path, info
                if stat.S_ISDIR(info.st_mode) and not disk.is_link(entry, info):
                    waiting.append(path)

    def _holding(self, text, items):
        """The files with this text in them, or in their names. Four are read at the same time, because each PDF needs a program of its own."""
        def look(item):
            if item.folder or self._too_late():
                return ""
            if wanted in plain(item.name):
                return "found"
            if item.cloud:
                return "cloud"
            if item.ending in READABLE or few and item.ending in ENDINGS["photos"] \
                    or item.size < 1 << 20 and item.ending not in ENDINGS["photos"] | ENDINGS["videos"] | ENDINGS["music"]:
                words = contents.text_of(item, self.stop)
                return "found" if words and wanted in plain(words) else "unread" if words is None and item.ending in READABLE else ""
            return ""

        few = sum(item.ending in ENDINGS["photos"] for item in items) <= 40         # reading the words in a picture takes seconds
        found, wanted, pool = [], plain(text), ThreadPoolExecutor(4)
        try:
            for n, (item, seen) in enumerate(zip(items, pool.map(look, items))):
                self._status("reading", n=self._number(n + 1), all=self._number(len(items)))
                if seen == "found":
                    found.append(item)
                elif seen:
                    self.skipped[seen] += 1
        finally:
            pool.shutdown(cancel_futures=True)
        return found

    def _extra(self, items):
        """The second and further copies of files with exactly the same content. The one that looks most like the original is kept."""
        self.first, extra, sizes = {}, [], {}
        for item in items:
            if item.size and not item.folder:
                if item.cloud:
                    self.skipped["cloud"] += 1
                else:
                    sizes.setdefault(item.size, []).append(item)
        waiting = [same for same in sizes.values() if len(same) > 1]
        total, n = sum(map(len, waiting)), 0
        for same in waiting:
            for limit in (1 << 16, 0):
                groups = {}
                for item in same:
                    n += limit > 0
                    self._status("comparing", n=self._number(n), all=self._number(total))
                    if digest := self._digest(item.path, limit):
                        groups.setdefault(digest, []).append(item)
                same = [item for group in groups.values() if len(group) > 1 for item in group]
                if limit and same and same[0].size <= limit:
                    break
            for group in groups.values():
                if len(group) > 1:
                    first, *rest = sorted(group, key=lambda item: (bool(COPIED.search(plain(item.name))), item.time, len(item.path), item.path))
                    extra += rest
                    self.first.update({item.path: first.path for item in rest})
        return sorted(extra, key=lambda item: self.first[item.path])

    def _digest(self, path, limit):
        digest = hashlib.blake2b()
        try:
            with open(disk.exact(path), "rb") as file:
                while block := file.read(limit or 1 << 20):
                    digest.update(block)
                    if limit:
                        break
                    if self.stop.is_set():
                        raise Stopped()
        except OSError:
            self.skipped["unread"] += 1
            return b""
        return digest.digest()

    def _empties(self, base):
        """The folders in which there is nothing but empty folders; only the uppermost of them, because the others go with it."""
        full, folders = set(), []
        for item in self._walk(base, folders=True, full=full):
            if item.folder:
                folders.append(item)
        for path in list(full):
            while (path := os.path.dirname(path)) not in full and disk.inside(path, base):
                full.add(path)
        empty = {item.path for item in folders if item.path not in full}
        return [item for item in folders if item.path in empty and os.path.dirname(item.path) not in empty]

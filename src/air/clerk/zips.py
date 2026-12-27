"""Packs files into a zip file, and takes them out of one."""
from __future__ import annotations

from datetime import datetime
import os
import re
import stat
import zipfile

from ..basics import Trouble, quoted
from . import disk
from .changes import Changes
from .disk import JUNCTION, JUNK, Step
from .kinds import OFFICE


class Zips(Changes):
    """Packs files into a zip file, and takes them out of one."""

    def _zip(self, order):
        """One zip file beside the things that go into it."""
        items, _ = self._find(order)
        cloud = [item for item in items if item.cloud]
        self.skipped["cloud"] += len(cloud)
        items = [item for item in items if not item.cloud]
        if not items:
            return self._nothing(order)
        base = os.path.dirname(items[0].path)
        self._guard(base, goal=True)
        usual = os.path.splitext(items[0].name)[0] if len(items) == 1 else os.path.basename(base.rstrip("\\/")) or "Files"
        name = re.sub(r"(?i)\.zip$", "", order.to) or usual
        self._check_name(name)
        goal = self._free(os.path.join(base, f"{name}.zip"), set())
        parts, total = [], 0
        for item in items:
            root = os.path.dirname(item.path) if len(items) == 1 or not disk.inside(item.path, base) else base
            parts.append((item.path, os.path.relpath(item.path, root), item.size))
            for path, info in self._contents(item.path) if item.folder else ():
                if disk.is_far(info):
                    self.skipped["cloud"] += 1
                elif stat.S_ISDIR(info.st_mode) and getattr(info, "st_reparse_tag", 0) != JUNCTION or stat.S_ISREG(info.st_mode):
                    parts.append((path, os.path.relpath(path, root), 0 if stat.S_ISDIR(info.st_mode) else info.st_size))
        total = sum(size for _, _, size in parts)
        self._room(base, total)
        to = self._t("to file", name=quoted(os.path.basename(goal)))
        return self._ask_and_do("zip", order, items, [Step("pack", base, goal, parts=parts)], to, quiet=total < 1 << 30)

    def _unzip(self, order):
        """Each zip file into a folder of its own, unless it holds only one thing."""
        items, _ = self._find(order)
        steps, taken, boxes = [], set(), []
        try:
            for item in items:
                if not zipfile.is_zipfile(disk.exact(item.path)) or item.ending in OFFICE:
                    raise Trouble(self._t("broken zip" if item.ending == "zip" else "only zip", name=quoted(item.name)))
                box = zipfile.ZipFile(disk.exact(item.path))
                boxes.append(box)
                base = self._goal(order.to) if order.to else os.path.dirname(item.path)
                self._guard(base, goal=True)
                steps += [step for step in self._folders_to(base) if step.path not in {other.path for other in steps}]
                steps += self._out_of(box, item, base, taken)
            total = sum(step.size for step in steps)
            self._room(base, total)
            goal = os.path.dirname(steps[0].to) if len(items) > 1 else next((step.to for step in steps if step.folder and step.place), base)
            to = f"{self._t('to folder', name=quoted(goal))} ({self._big(total)})"
            # A small zip that becomes huge may have been made to fill the disk.
            quiet = len(steps) < 5000 and total < max(50 << 20, min(1 << 30, 100 * sum(item.size for item in items)))
            return self._ask_and_do("unzip", order, items, steps, to, goal=goal, quiet=quiet)
        except zipfile.BadZipFile:
            raise Trouble(self._t("broken zip", name=quoted(items[0].name))) from None
        finally:
            for box in boxes:
                box.close()

    def _out_of(self, box, item, base, taken):
        """The steps that take everything out of a zip file. Nothing can leave the folder: names with “..” or a drive are cut to what is safe."""
        inside = []
        for info in box.infolist():
            if info.flag_bits & 1:
                raise Trouble(self._t("locked zip", name=quoted(item.name)))
            parts = [part for part in re.split(r"[\\/]", info.filename) if part not in ("", ".", "..")]
            parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", part).rstrip(". ") or "_" for part in parts]
            if parts and parts[0] != "__MACOSX" and parts[-1].lower() not in JUNK:
                inside.append((info, parts))
        tops = {parts[0] for _, parts in inside}
        if len(tops) == 1:
            top = self._free(os.path.join(base, next(iter(tops))), taken)
        else:
            top = self._free(os.path.join(base, os.path.splitext(item.name)[0]), taken)
        steps, made, names = [], set(), set()

        def folder(path):
            if disk.key(path) not in made and disk.inside(path, top):
                folder(os.path.dirname(path))
                made.add(disk.key(path))
                steps.append(Step("make", path, path, folder=True, place="zip"))

        for info, parts in inside:
            path = os.path.join(top, *(parts[1:] if len(tops) == 1 else parts))
            if info.is_dir():
                folder(path)
                continue
            if path != top:
                folder(os.path.dirname(path))
            try:
                moment = int(datetime(*info.date_time).timestamp() * 10 ** 9)
            except (ValueError, OverflowError, OSError):
                moment = item.time
            steps.append(Step("take", item.path, self._free(path, names), info.file_size, moment, parts=[box, info]))
        return steps

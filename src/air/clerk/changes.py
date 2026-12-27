"""Plans for new folders, for moving, copying, renaming and deleting. Everything is worked out first, down to each new name, and nothing is touched.

Zip files have a module of their own that builds on this one.
"""
from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import re
import shutil
import time

from ..basics import Result, Trouble, quoted
from . import disk
from .disk import Step
from .doing import Doing
from .wording import WHY


class Changes(Doing):
    """Plans for new folders, for moving, copying and deleting, and what every plan needs."""

    def _make(self, order):
        """One new folder. That hurts nobody, so it is not asked."""
        path = self._goal(order.to)
        self._guard(path, goal=True)
        steps = self._folders_to(path)
        if steps and (problems := self._change(steps)):
            return self._report("make", steps, problems, "")
        text = self._t("made" if steps else "made already", name=quoted(os.path.basename(path)), path=path)
        return Result("done" if steps else "answered", text, proof=[path] if steps else [], files=[Path(path)])

    def _folders_to(self, path):
        """The steps that make a folder and those above it that are missing. A name that the system does not take is refused here."""
        steps = []
        while not os.path.isdir(disk.exact(path)):
            self._check_name(os.path.basename(path) or path)        # “a:b” is on a disk that is not there, and nothing is above that
            if os.path.lexists(disk.exact(path)):
                raise Trouble(self._t("bad name", name=quoted(os.path.basename(path)), why=WHY["taken"][self.es][0]))
            steps.insert(0, Step("make", path, path, folder=True))
            path = os.path.dirname(path)
        return steps

    def _check_name(self, name):
        if why := disk.bad_name(name):
            signs = " ".join(sorted(set(re.findall(r'[<>:"/\\|?*]', name))))
            raise Trouble(self._t("bad name", name=quoted(name), why=self._t(why, signs=signs)))

    @staticmethod
    def _free(path, taken, leaving=()):
        """This path, or with “ (2)” behind the name when it is taken on the disk or in the plan. Those `leaving` make room."""
        stem, ending = os.path.splitext(path)
        number, free = 1, path
        while disk.key(free) in taken or os.path.lexists(disk.exact(free)) and disk.key(free) not in leaving:
            number += 1
            free = f"{stem} ({number}){ending}"
        taken.add(disk.key(free))
        return free

    def _movable(self, items, do="move"):
        """Raises Trouble for a folder that the system needs as it is. A copy takes nothing away."""
        kept = {disk.key(path) for path in disk.known().values()} if do != "copy" else set()
        for item in items:
            if item.folder and (disk.key(item.path) in kept or self._is_whole(item.path)):
                raise Trouble(self._t("own folder", name=quoted(item.name)))
            if do != "copy":
                self._guard(os.path.dirname(item.path), goal=True)

    def _move(self, order, do="move"):
        items, _ = self._find(order)
        self._movable(items, do)
        goal = self._goal(order.to)
        self._guard(goal, goal=True)
        base = os.path.dirname(items[0].path)
        steps, taken, moving, away = self._folders_to(goal), set(), [], self._disk(goal) != self._disk(base)
        for item in items:
            if item.folder and disk.inside(goal, item.path):
                raise Trouble(self._t("in itself", name=quoted(item.name)))
            if do == "move" and disk.key(os.path.dirname(item.path)) == disk.key(goal):
                continue
            if item.cloud and (do == "copy" or not (disk.inside(goal, base) and disk.inside(item.path, base))):
                self.skipped["cloud"] += 1
                continue
            moving.append(item)
            steps += self._steps(do, item, self._free(os.path.join(goal, item.name), taken))
        if not moving:
            return Result("answered", self._t("nothing to do", why=self._t("are there")) + self._notes(), data={"count": 0})
        if do == "copy" or away:
            moving = [self._whole(item) if item.folder else item for item in moving]
            self._room(goal, sum(item.size for item in moving))
        return self._ask_and_do(do, order, moving, steps, self._into(goal, steps), goal=goal)

    def _copy(self, order):
        return self._move(order, "copy")

    def _into(self, goal, steps):
        """“into Taxes” or “into the new folder Taxes”"""
        return self._t("to new" if any(step.do == "make" and step.path == goal for step in steps) else "to folder", name=self._at(goal))

    @staticmethod
    def _disk(path):
        while not os.path.exists(disk.exact(path)):
            path = os.path.dirname(path)
        return os.stat(disk.exact(path)).st_dev

    def _room(self, goal, need):
        while not os.path.isdir(disk.exact(goal)):
            goal = os.path.dirname(goal)
        free = shutil.disk_usage(goal).free
        if need > free - (50 << 20):
            raise Trouble(self._t("no room", name=os.path.splitdrive(goal)[0] or goal, need=self._big(need), free=self._big(free)))

    def _delete(self, order):
        items, _ = self._find(order)
        self._movable(items)
        for item in [item for item in items if item.cloud]:
            self.skipped["cloud"] += 1
            items.remove(item)
        if not items:
            return self._nothing(order)
        items = [self._whole(item) if item.folder else item for item in items]
        steps = [Step("throw", item.path, "", 0 if item.folder else item.size, item.time, item.folder) for item in items]
        return self._ask_and_do("delete", order, items, steps, "")

    def _rename(self, order, pairs):
        """`pairs`: [(the file or folder, its new name)]"""
        pairs = [(item, name) for item, name in pairs if name != item.name]
        if not pairs:
            return Result("answered", self._t("nothing to do", why=self._t("so called")), data={"count": 0})
        leaving, taken, steps = {disk.key(item.path) for item, _ in pairs}, set(), []
        for item, name in pairs:
            self._check_name(name)
            path = self._free(os.path.join(os.path.dirname(item.path), name), taken, leaving)
            steps.append(Step("move", item.path, path, 0 if item.folder else item.size, item.time, item.folder))
        items, names = [item for item, _ in pairs], [quoted(os.path.basename(step.to)) for step in steps]
        to = ", ".join(names[:3]) + (", …" if len(names) > 3 else "")
        return self._ask_and_do("rename", order, items, _in_turn(steps), to)

    def _nothing(self, order):
        """What is told when nothing is left to be done."""
        return Result("answered", self._t("none", what=self._n(2).split()[1], where=self._ats([os.path.dirname(path) for path in order.things])) + self._notes(),
                      data={"count": 0})


def _in_turn(steps):
    """New names in an order in which each is free when it is needed. In a ring, such as a to b and b to a, one file waits under a name of its own."""
    at, result, placed = {disk.key(step.path): step for step in steps}, [], set()
    for step in steps:
        chain = []
        while step and disk.key(step.path) not in placed:
            placed.add(disk.key(step.path))
            chain.append(step)
            step = at.get(disk.key(step.to))
        first = chain[0] if chain else None
        if first and step is first and len(chain) > 1:
            aside = os.path.join(os.path.dirname(first.path), f".aside-{time.monotonic_ns()}{os.path.splitext(first.path)[1]}")
            result.append(replace(first, to=aside, place="aside"))
            result += reversed(chain[1:])
            result.append(replace(first, path=aside))
        else:
            result += reversed(chain)
    return result

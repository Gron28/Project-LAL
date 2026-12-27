"""Does what was planned: asks, writes the plan down, does it, looks at the disk again and tells what is really there. And takes it back.

A plan is a list of steps. It is in the journal before the first of them is done, so that a change can be taken back even when the computer went off
in the middle of it.
"""
from __future__ import annotations

from collections import Counter
import contextlib
import errno
import json
import os
from pathlib import Path
import shutil
import stat
import time
import zipfile

from ..basics import Result, quoted
from ..brain import Stopped
from ..store import write_safely
from . import disk
from .disk import JUNCTION, Step
from .finding import Finding
from .wording import FAILED, TEXTS, WHY

DETAILED = 12           # files that a question shows
KEPT = 40               # changes that can be taken back
PACKED = frozenset("zip 7z rar gz xz bz2 jpg jpeg png webp heic mp3 m4a aac ogg mp4 mov mkv avi webm docx xlsx pptx pdf".split())     # small already


def _journal(steps):
    return json.dumps([[step.do, step.path, step.to, step.size, step.time, step.folder, step.done, step.place] for step in steps])


class Doing(Finding):
    """Carries out the steps of a plan, and takes them back."""

    def _steps(self, do, item, to):
        """What has to be done for one file or folder. A folder is moved as a whole, and copied file by file."""
        if do == "move" or not item.folder:
            return [Step(do, item.path, to, item.size if not item.folder else 0, item.time, item.folder)]
        steps = [Step("make", to, to, folder=True)]
        for path, info in self._contents(item.path):
            goal = os.path.join(to, os.path.relpath(path, item.path))
            if stat.S_ISDIR(info.st_mode) and getattr(info, "st_reparse_tag", 0) != JUNCTION:
                steps.append(Step("make", goal, goal, folder=True))
            elif stat.S_ISREG(info.st_mode) and disk.is_far(info):
                self.skipped["cloud"] += 1
            elif stat.S_ISREG(info.st_mode):
                steps.append(Step("copy", path, goal, info.st_size, info.st_mtime_ns))
        return steps

    def _ask_and_do(self, do, order, items, steps, to, goal="", quiet=False):
        """The common end of every change: ask, do, tell. `goal` is the folder where things go."""
        base = os.path.dirname(items[0].path)
        where, what = self._at(base), self._what(items, order) if do == "rename" else self._sized(items, order)
        detail = [self._t("from", path=base)]
        if goal:
            detail.append(self._t("goes to", path=goal))
        if disk.is_software(disk.names_in(base)):
            detail.append(self._t("project"))
        goals = {step.path: step.to for step in steps if step.do in ("move", "copy")}
        for item in items[:DETAILED]:
            line, name = item.name + (os.sep if item.folder else ""), os.path.basename(goals.get(item.path, ""))
            if name and name != item.name:
                line += f" → {name}"
            elif do == "delete":
                line += (f", {self._big(item.size)}" if item.size else "") + f", {self._day(item.time)}"
            detail.append(disk.line(f"- {line}"))
        if len(items) > DETAILED:
            detail.append(self._t("and more", more=self._number(len(items) - DETAILED)))
        problems = self._change(steps, "" if quiet else self._t(f"ask {do}", what=what, to=to, where=where), detail)
        if problems is None:
            return Result("declined", self._t("did nothing"))
        return self._report(do, steps, problems, to, order, items, where, goal)

    def _change(self, steps, question="", detail=()):
        """Asks when there is a question, writes the plan down, carries it out and looks at the result. Returns {number of the step: why it is not
        done}, or None after a no."""
        if question and not self.owner.allows(disk.shown(question), disk.shown("\n".join(detail))):
            return None
        problems, last = {}, time.monotonic()
        self._record(steps)
        thrown = {step.path: n for n, step in enumerate(steps) if step.do == "throw"}

        def told(path, place, error):
            nonlocal last
            if error:
                problems[thrown[path]] = disk.why(error)
            steps[thrown[path]].place = place
            if not self.stop.is_set():
                self._status("working", n=self._number(thrown[path] + 1), all=self._number(len(steps)))
            if time.monotonic() - last > 2:         # where things lie in the bin is known only now, and must outlive a sudden end
                last = time.monotonic()
                self._save(self.record, [*self.changed, *steps])

        try:
            if thrown:
                self.trash.throw(list(thrown), told, self.stop)
            for n, step in enumerate(steps if not thrown else ()):
                self._status("working", n=self._number(n + 1), all=self._number(len(steps)))
                try:
                    self._one(step)
                except OSError as error:
                    problems[n] = disk.why(error)
        except Stopped:
            pass                    # what was done until now is told, and can be taken back
        goals = {disk.key(step.to) for step in steps if step.do == "move"}
        for n, step in enumerate(steps):
            step.done = self._is_true(step, goals)
            if not step.done and n not in problems and not self.stop.is_set():
                problems[n] = "changed"
        if any(step.done for step in steps):
            self.changed += steps
        if self.changed:
            self._save(self.record, self.changed)
        else:
            self.record.unlink(missing_ok=True)
            self.record = None
        failed = [step.path for n, step in enumerate(steps) if n in problems and step.do == "make"]
        for n, step in enumerate(steps):            # without the folder nothing can go into it, and that is the reason to tell
            if n in problems and step.do != "make" and failed and any(disk.inside(step.to, path) for path in failed):
                problems[n] = next(problems[m] for m, other in enumerate(steps) if other.path in failed and m in problems)
        return problems

    @staticmethod
    def _is_true(step, goals):
        """Whether a step has really happened, as the disk shows it."""
        if step.do == "make":
            return os.path.isdir(disk.exact(step.path))
        if step.do == "throw":
            return not os.path.lexists(disk.exact(step.path))
        if step.do == "pack":
            return os.path.isfile(disk.exact(step.to))
        away = step.do != "move" or not os.path.lexists(disk.exact(step.path)) or disk.key(step.path) in goals
        return away and disk.same(disk.item(step.to), step)

    def _one(self, step):
        """Does one step. Nothing is ever replaced, and a file has its name only when it is complete."""
        if step.do == "make":
            os.mkdir(disk.exact(step.path))
        elif step.do == "move":
            self._shift(step.path, step.to, step.folder)
        elif step.do == "copy":
            with open(disk.exact(step.path), "rb") as source:
                self._write(step.to, source, disk.mark(step.path))
            shutil.copystat(disk.exact(step.path), disk.exact(step.to))
        elif step.do == "take":
            box, info = step.parts
            try:
                with box.open(info) as source:
                    self._write(step.to, source, disk.mark(box.filename))
            except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as error:
                raise OSError(errno.EIO, str(error)) from error
            os.utime(disk.exact(step.to), ns=(step.time, step.time))
        elif step.do == "pack":
            self._pack(step)

    def _write(self, path, source, mark=b""):
        if os.path.lexists(disk.exact(path)):
            raise FileExistsError(errno.EEXIST, "taken", path)
        part = os.path.join(os.path.dirname(path), f".part-{os.getpid()}-{time.monotonic_ns()}")
        try:
            with open(disk.exact(part), "xb") as file:
                while block := source.read(4 << 20):
                    if self.stop.is_set():
                        raise Stopped()
                    file.write(block)
            if mark:
                # Most sticks have no place for such a note.
                with contextlib.suppress(OSError), open(f"{disk.exact(part)}:Zone.Identifier", "wb") as file:
                    file.write(mark)
            os.rename(disk.exact(part), disk.exact(path))
        except BaseException:
            if os.path.lexists(disk.exact(part)):
                os.unlink(disk.exact(part))
            raise

    def _shift(self, path, to, folder):
        """Moves one thing, to another disk too."""
        if os.path.lexists(disk.exact(to)) and disk.key(path) != disk.key(to):
            raise FileExistsError(errno.EEXIST, "taken", to)
        try:
            os.rename(disk.exact(path), disk.exact(to))
            return
        except OSError as error:
            if error.errno != errno.EXDEV and getattr(error, "winerror", 0) != 17:
                raise
        inner = [info for _, info in self._contents(path)] if folder else []
        if any(disk.is_link(None, info) for info in (os.lstat(disk.exact(path)), *inner)):
            raise OSError(errno.ELOOP, "a link", path)                  # what lies behind it would be taken away there
        if any(map(disk.is_far, inner)):
            raise OSError(errno.EIO, "in the cloud", path, 362)         # without them it would not be the whole folder
        steps = self._steps("copy", disk.item(path), to)
        for step in steps:
            self._one(step)
        if not all(self._is_true(step, ()) for step in steps):
            raise OSError(errno.EIO, "not complete", path)
        # Only now, when everything is there, the old one goes.
        for step in reversed(steps):
            old = disk.exact(step.path if step.do == "copy" else os.path.normpath(os.path.join(path, os.path.relpath(step.path, to))))
            if step.do == "make":
                os.rmdir(old)
            else:
                if not os.access(old, os.W_OK):
                    os.chmod(old, stat.S_IWRITE)
                os.unlink(old)

    def _pack(self, step):
        """Writes a zip file. A file that cannot be read ends it, because a zip in which something is missing would be taken for a whole one."""
        part = f"{step.to}.part"
        try:
            with zipfile.ZipFile(disk.exact(part), "x", zipfile.ZIP_DEFLATED) as box:
                for n, (path, name, _) in enumerate(step.parts):
                    self._status("working", n=self._number(n + 1), all=self._number(len(step.parts)))
                    info = zipfile.ZipInfo.from_file(disk.exact(path), disk.shown(name), strict_timestamps=False)
                    if info.is_dir():
                        box.writestr(info, b"")
                        continue
                    info.compress_type = zipfile.ZIP_STORED if os.path.splitext(name)[1][1:].lower() in PACKED else zipfile.ZIP_DEFLATED
                    with open(disk.exact(path), "rb") as source, box.open(info, "w") as goal:
                        while block := source.read(1 << 20):
                            if self.stop.is_set():
                                raise Stopped()
                            goal.write(block)
            os.rename(disk.exact(part), disk.exact(step.to))
        except BaseException:
            if os.path.lexists(disk.exact(part)):
                os.unlink(disk.exact(part))
            raise
        made = disk.item(step.to)
        step.size, step.time = made.size, made.time

    def _report(self, do, steps, problems, to, order=None, items=(), where="", goal=""):
        """What is really different now."""
        main = [step for step in steps if step.do != "make"] or steps
        done = [step for step in main if step.done and step.place != "aside"]
        failed = [(step, problems[n]) for n, step in enumerate(steps) if n in problems and (step.do != "make" or main is steps)]
        shown = list(items) if done else []
        if do in ("move", "rename", "delete") or do == "copy" and not any(item.folder for item in items):
            moved = {step.path for step in done}
            shown = [item for item in items if item.path in moved]
        lines = []
        if shown and do == "rename" and len(shown) == 1:
            lines.append(self._t("did rename, one", old=quoted(shown[0].name), new=quoted(os.path.basename(done[0].to))))
        elif shown and do == "zip":
            path, size = steps[-1].to, self._big(steps[-1].size)
            lines.append(self._t("did zip", what=self._what(shown, order), name=quoted(os.path.basename(path)), size=size, path=path))
        elif shown and do == "unzip":
            lines.append(self._t("did unzip", what=self._what(shown, order), path=goal, count=self._n(len(done))))
        elif shown:
            what = self._sized(shown, order) if do == "delete" else self._what(shown, order)
            lines.append(self._t(f"did {do}", what=what, to=to, where=where))
        if do in ("move", "copy"):
            names = {item.name for item in items}
            numbered = [name for step in steps if step.done and (name := os.path.basename(step.to)) and (
                name != os.path.basename(step.path) or step.do == "make" and os.path.dirname(step.to) == goal and name not in names)]
            if numbered:
                lines.append(self._t("numbered", names=self._names(numbered)))
        for why in dict.fromkeys(why for _, why in failed):
            lines.append(self._failed(do, [os.path.basename(step.path if step.do != "take" else step.to) for step, one in failed if one == why], why))
        text = "\n".join(lines) or self._t("did nothing")
        stopped = self.stop.is_set() and len(done) < len(main)
        if stopped:
            text = self._t("when stopped", done=text)
        if shown:
            text += "\n" + self._t("undo hint")
        goals = Counter(os.path.dirname(step.to) for step in done if step.to).most_common(12)
        proof = [f"{os.path.basename(folder) or folder}: {self._n(count)}" for folder, count in goals] or lines[:1]
        outcome = "stopped" if stopped else "failed" if not done else "partial" if failed else "done"
        return Result(outcome, text + self._notes(), proof, [Path(step.to) for step in done[:50] if step.to], data={"count": len(done)})

    # The journal, and taking back ------------------------------------------------------------------------------------------------------------

    def _record(self, steps):
        """Writes a plan down before the first step of it is done. All that one request changes is in one record, so one “undo” takes it back."""
        if not self.record:
            book = self.store.data("clerk")
            for old in sorted(book.glob("*.json"))[:-KEPT + 1]:
                old.unlink(missing_ok=True)
            self.record = book / f"{time.time_ns()}.json"
        write_safely(self.record, _journal([*self.changed, *steps]))        # when this fails, nothing is done

    def _save(self, record, steps):
        """Notes down what became of a plan. When the disk is full, the plan itself is still there."""
        try:
            write_safely(record, _journal(steps))
        except OSError:
            self.skipped["journal"] = 1

    def undo(self):
        """Takes back what the last request changed. What changed since then is left alone, and that is told."""
        self.skipped = Counter()
        for record in sorted(self.store.data("clerk").glob("*.json"), reverse=True):
            try:
                steps = [Step(*parts) for parts in json.loads(record.read_text(encoding="utf-8"))]
            except (OSError, ValueError, TypeError):
                steps = []
            result = self._take_back(record, steps)
            if result:
                return result
            record.unlink(missing_ok=True)          # nothing of it had been done, or it cannot be read
        return Result("answered", self._t("no undo"), path="code")

    def _take_back(self, record, steps):
        """Undoes the steps of one record in reverse. None when there was nothing to undo."""
        counts, problems, left = Counter(), [], []
        moved = {disk.key(step.to): n for n, step in reversed([*enumerate(steps)]) if step.do == "move" and step.place != "aside"}
        for n, step in reversed([*enumerate(steps)]):
            try:
                self._status("working", n=self._number(len(steps) - n), all=self._number(len(steps)))
                became = self._back(step)
                if became != "back" or moved.get(disk.key(step.path), n) >= n:         # a file that was moved and then renamed is one file
                    counts[became] += 1
            except Stopped:
                left.append(step)
            except OSError as error:
                problems.append((step, disk.why(error)))
                left.append(step)
        kind = "all" if any(step.folder and step.do != "make" for step in steps) else "files"
        if counts["folder"] and not counts["back"] + counts["gone again"]:
            kind, counts["gone again"], counts["folder"] = "folders", counts["folder"], 0
        good = counts["back"] + counts["gone again"]
        if not (good or left or counts["changed since"]):
            return None
        said = {key: self._t(f"{key}, one" if count == 1 else key, count=self._n(count, kind)) for key, count in counts.items()
                if count and key in TEXTS}
        since = said.pop("changed since", "")
        whole = not left and not since
        text = self._t("undone" if whole else "undone partly", what=self._list_of(list(said.values()))) if said else self._t("undone nothing")
        text += f"\n{since}" if since else ""
        for why in dict.fromkeys(why for _, why in problems):
            text += "\n" + self._failed("undo", [os.path.basename(step.path) for step, one in problems if one == why], why)
        if left:
            self._save(record, left[::-1])          # another “undo” tries the rest again
        else:
            record.unlink(missing_ok=True)
        outcome = "stopped" if left and self.stop.is_set() else "done" if whole else "partial" if good else "failed"
        return Result(outcome, text, path="code", data={"count": good})

    def _failed(self, do, names, why):
        """“a.txt” and “b.txt” could not be moved: they are open in another program."""
        reason = WHY[why][self.es][len(names) > 1] if why in WHY else why
        return FAILED[do][self.es].format(count=self._names(names), why=reason, pudo="pudo" if len(names) == 1 else "pudieron")

    def _back(self, step):
        """Takes one step back and says what became of it: back, gone again, folder, changed since, or "" when it had never happened."""
        if step.do == "make":
            try:
                os.rmdir(disk.exact(step.path))
                return "folder"
            except OSError:
                return ""                   # it holds something that was not ours
        if step.do == "throw":
            if not step.place or not os.path.lexists(disk.exact(step.place)):
                return "changed since" if step.done else ""
            if os.path.lexists(disk.exact(step.path)):
                raise FileExistsError(errno.EEXIST, "taken", step.path)
            self.trash.fetch(step.place, step.path)
            return "back"
        now = disk.item(step.to)
        if now is None and not step.done:
            return ""
        if not disk.same(now, step):
            return "changed since"
        if step.do == "move":
            self._shift(step.to, step.path, step.folder)
            return "back" if step.place != "aside" else ""
        if step.do in ("copy", "take") and not os.path.lexists(disk.exact(step.path)):
            return "changed since"          # the original is gone, so this may be the only one
        if not os.access(disk.exact(step.to), os.W_OK):
            os.chmod(disk.exact(step.to), stat.S_IWRITE)
        os.unlink(disk.exact(step.to))
        return "gone again"

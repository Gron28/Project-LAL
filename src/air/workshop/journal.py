"""What the workshop wrote, with what was there before, so that all of it can be taken back.

Every task has a folder of its own in the data of LAL Air: the list of the files it touched, and their old content byte for byte. The list
is written before the file itself, so a task that was interrupted can be undone as well, even after the power failed.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import time

from ..basics import Trouble
from ..store import write_safely

KEPT = 40       # tasks that can be looked up again


class Stale(Trouble):
    """A file is not as it was when it was read. Somebody else changed it, and their work is not overwritten."""


def _digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else ""


def _content(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _put(path, data):
    """Either the whole new file or the whole old one. It keeps its rights, such as being a program."""
    fresh = path.with_name(f".new-{os.getpid()}-{path.name}")
    try:
        with open(fresh, "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if path.exists():
            shutil.copymode(path, fresh)
        for wait in (0.05, 0.2, 0.6, 0):        # a virus scanner or an editor holds a file for a moment
            try:
                os.replace(fresh, path)
                return
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)
    except OSError as error:
        raise Trouble(f"{path} cannot be written: {error.strerror or error}", "Is it open in another program, or protected?") from error
    finally:
        fresh.unlink(missing_ok=True)


class Task:
    """The files that one task touched."""

    def __init__(self, home, record):
        self.home, self.record = home, record
        self.folder, self.words, self.files = Path(record["folder"]), record["words"], record["files"]

    def write(self, name, data, seen):
        """Gives a file new content, or takes it away with None. `seen` is the content it had when somebody last looked, None for no file."""
        path = self.folder / name
        now = _content(path)
        if now != seen:
            raise Stale(f"{name} was changed by somebody else in the meantime. I did not touch it.")
        if now == data:
            return
        self.home.mkdir(parents=True, exist_ok=True)
        if name not in self.files:
            if now is not None:
                (self.home / str(len(self.files))).write_bytes(now)
            self.files[name] = {"copy": str(len(self.files)) if now is not None else "", "before": _digest(now), "ours": []}
        self.files[name]["ours"].append(_digest(data))
        made = [folder for folder in (path.parent, *path.parent.parents) if not folder.exists()] if data is not None else []
        self.record["folders"] = [*(str(folder) for folder in made), *self.record["folders"]]
        self._save()
        if data is None:
            path.unlink()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            _put(path, data)

    def before(self, name):
        """The content a file had when the task began; None when there was none."""
        copy = self.files[name]["copy"]
        return (self.home / copy).read_bytes() if copy else None

    def changed(self):
        """The files that are different now from what they were."""
        return [name for name, row in self.files.items() if _digest(_content(self.folder / name)) != row["before"]]

    def undo(self):
        """Puts back everything, or nothing when one of the files is no longer as the task left it. Returns the files."""
        states = {name: _digest(_content(self.folder / name)) for name in self.files}
        foreign = [name for name, row in self.files.items() if states[name] not in (row["before"], *row["ours"])]
        if foreign:
            raise Stale(f"{' and '.join(foreign)} changed after that. Taking my work back would destroy that change, so I left everything as it is.")
        back = [name for name, row in self.files.items() if states[name] != row["before"]]
        for name in back:
            content = self.before(name)
            if content is None:
                (self.folder / name).unlink(missing_ok=True)
            else:
                (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
                _put(self.folder / name, content)
        for folder in self.record["folders"]:
            try:
                os.rmdir(folder)
            except OSError:
                pass            # something else lives there by now
        self.record["undone"] = True
        self._save()
        return back

    def _save(self):
        write_safely(self.home / "task.json", json.dumps(self.record, ensure_ascii=False, indent=1))


class Journal:
    def __init__(self, home, folder):
        """`home` is where the records are kept, `folder` the project they are about."""
        self.home, self.folder = Path(home), Path(folder)

    def begin(self, words):
        """A new task. Nothing is written for it before it touches its first file."""
        for old in self._tasks()[KEPT:]:
            shutil.rmtree(old, ignore_errors=True)
        # In the order of time, also when the clocks are changed, and never the folder of another session that begins in the same moment.
        now = time.time_ns()
        name = f"{time.strftime('%Y-%m-%d_%H-%M-%S', time.gmtime(now // 10 ** 9))}-{now % 10 ** 9 // 1000:06d}-{secrets.token_hex(2)}"
        return Task(self.home / name, {"folder": str(self.folder), "words": words, "undone": False, "files": {}, "folders": []})

    def last(self):
        """The last task in this folder that left something behind and was not undone, or None."""
        for home in self._tasks():
            try:
                record = json.loads((home / "task.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if record["folder"] == str(self.folder) and not record["undone"]:
                task = Task(home, record)
                if any(row["ours"] and row["ours"][-1] != row["before"] for row in task.files.values()):
                    return task
        return None

    def _tasks(self):
        """Newest first."""
        return sorted((path for path in self.home.iterdir() if path.is_dir()), reverse=True) if self.home.is_dir() else []

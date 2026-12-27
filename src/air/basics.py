"""The words every part of LAL Air shares: what is on the screen, what an action did, what a task led to."""
from __future__ import annotations

from dataclasses import dataclass, field
import os
import re
import sys
import unicodedata

VERSION = "1.0"

# One vocabulary of controls for every system. Helpers translate their own names into these.
ROLES = ("button", "check box", "radio button", "choice", "field", "text area", "password", "number", "slider", "tab", "menu", "menu item",
         "list item", "tree item", "cell", "link", "text", "image", "group", "document", "terminal", "canvas")
# A canvas is a place that a program paints itself and in which a person draws, places or moves things: the sheet of a paint program, a slide, a map,
# a board, a picture that is being edited. Pressing a tool changes nothing there; the tool has to be used on it.
WRITABLE = ("field", "text area", "number", "document", "terminal", "cell")
PRESSABLE = ("button", "check box", "radio button", "choice", "tab", "menu", "menu item", "list item", "tree item", "cell", "link", "image")
STATES = ("focused", "checked", "selected", "expanded", "disabled", "readonly")


def plain(text):
    """For comparing words: small letters, no accents, single spaces."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.lower().replace("’", "'").split())


def words(text):
    return re.findall(r"[^\W_]+", plain(text))


def values(text):
    """Every number in a text, in each way it can be meant: “1,204.50” is 1204.5, “1.204” is 1.204 or 1204."""
    found = set()
    for number in re.findall(r"\d+(?:[.,\u202f\u00a0' ]\d+)*", str(text)):
        number = re.sub(r"(?<!\d{4})[\u202f\u00a0' ](?=\d{3}(?!\d))", "", number)          # “1 439 323”, but not “2021 2022”
        for part in number.split():
            marks = re.findall(r"[.,]", part)
            if not marks:
                found.add(float(part))
                continue
            head, last, tail = part.rpartition(marks[-1])
            whole = re.sub(r"[.,]", "", head)
            if len(marks) == 1 or marks[-1] != marks[-2]:
                found.add(float(f"{whole}.{tail}"))
            if len(tail) == 3 and len(set(marks)) == 1:
                found.add(float(whole + tail))
    return found


# Letters that give orders to a terminal: control characters, and marks that turn the direction of writing around or cannot be seen.
ORDERS = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u200b\u200e\u200f\u2028-\u202e\u2060-\u2069\ufeff]")


def clean(text):
    """A text from anywhere, without what would steer the terminal. A web page could otherwise fill the clipboard, or paint over a question."""
    return ORDERS.sub("", str(text))


def quoted(text, limit=60):
    """A name as the owner reads it. It cannot end its own quotation marks and go on as if LAL Air were speaking."""
    text = re.sub("[“”\"]", "'", " ".join(clean(text).split()))
    return "“" + (text if len(text) <= limit else text[:limit - 1] + "…") + "”"


def unpacked(archive, name, limit=50_000_000):
    """One file out of a zip, as bytes. A small zip can hold gigabytes of nothing, and they would take the whole memory."""
    if archive.getinfo(name).file_size > limit:
        raise ValueError(f"{name} is too large")
    return archive.read(name)


def which(name):
    """The program of this name in the search path, or "". Windows and shutil.which would first take one that lies in the current folder, and in a
    downloaded project that can be anything."""
    endings = os.environ.get("PATHEXT", ".EXE;.BAT;.CMD").split(";") if sys.platform == "win32" else [""]
    folders = [folder for folder in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(folder)]
    places = [os.path.join(folder, name + ending) for folder in folders for ending in endings]
    return next((path for path in places if os.path.isfile(path) and os.access(path, os.X_OK)), "")


@dataclass
class App:
    name: str
    key: str                    # what the helper needs to start it
    hint: str = ""              # other words for it: "web browser", "spreadsheet"


@dataclass
class Window:
    id: str
    title: str
    app: str = ""               # the program behind it, such as "firefox"
    box: tuple = (0, 0, 0, 0)   # x, y, width, height in pixels of the whole desktop
    front: bool = False


@dataclass
class Element:
    key: str                    # the helper's own handle; good as long as the control exists
    role: str                   # one of ROLES
    name: str
    value: str = ""
    states: frozenset = frozenset()
    box: tuple = (0, 0, 0, 0)
    place: str = ""             # the group, toolbar or caption it belongs to
    keys: str = ""              # its shortcut, as the program writes it: “Ctrl+S”

    @property
    def centre(self):
        x, y, width, height = self.box
        return x + width // 2, y + height // 2

    def called(self, limit=60):
        """button “Save”"""
        name = self.name or self.place or self.value
        return f"{self.role} {quoted(name, limit)}" if name else f"{self.role} without a name"

    def line(self, limit=60):
        """As a model reads it: check box “Dark mode” (checked)"""
        value = f" = {quoted(self.value, limit)}" if self.value and self.value != self.name else ""
        states = [s for s in STATES if s in self.states]
        return self.called(limit) + value + (f" ({', '.join(states)})" if states else "")


@dataclass
class View:
    """One look at the screen. Pictures are fetched only when somebody needs them."""
    number: int = 0
    front: Window | None = None
    windows: list = field(default_factory=list)     # front one first
    elements: list = field(default_factory=list)    # in reading order
    area: tuple = (0, 0, 0, 0)                      # the monitor that was looked at
    picture: bytes = b""                            # PNG or JPEG of that monitor, possibly reduced; empty when not asked for
    size: tuple = (0, 0)                            # size of the picture in its own pixels
    looks: bytes = b""                              # a small grey thumbnail, to notice changes that no control reports
    cut: bool = False                               # there were more controls than could be read in time
    stuck: str = ""                                 # the title of a program that does not answer

    def find(self, key):
        return next((e for e in self.elements if e.key == key), None)

    def focused(self):
        return next((e for e in self.elements if "focused" in e.states), None)


@dataclass
class Snap:
    """How a part of the front window looked at one moment. Later it shows what was drawn there."""
    number: int                                     # the helper's own handle
    box: tuple = (0, 0, 0, 0)                       # the part, in pixels of the whole desktop
    grid: tuple = (48, 32)                          # it is told in this many columns and rows
    busy: bytes = b""                               # for each cell, row by row, how far apart its pixels are: 0 is one plain colour
    mean: bytes = b""                               # for each cell its mean colour, as red, green and blue


@dataclass
class Change:
    """What is different from a Snap."""
    box: tuple | None = None                        # around everything that changed, or None
    share: float = 0.0                              # of all pixels, 0 to 1
    points: tuple = ()                              # for each place that was asked about, whether something changed right there
    cells: bytes = b""                              # for each cell how much of it changed, 0 to 255


@dataclass
class Act:
    """What one action really did, as the computer shows it."""
    ok: bool
    text: str                                       # one finished sentence for the owner and for the model
    kind: str = "done"                              # done, already, unchanged, missing, unclear, disabled, refused, blocked, failed
    changes: list = field(default_factory=list)     # what is different now, in words
    near: list = field(default_factory=list)        # names that come close, when something is missing
    led: str = ""                                   # "opened" when a menu, a list or a window came up, "armed" when only a tool was chosen


@dataclass
class Result:
    """How a request ended."""
    outcome: str                                    # done, answered, partial, failed, declined, stopped
    text: str
    proof: list = field(default_factory=list)       # what shows it, in words
    files: list = field(default_factory=list)       # files that were made or changed
    path: str = ""                                  # which part did it: code, model, eyes
    data: dict = field(default_factory=dict)


class Stopped(Exception):
    """The owner stopped the work. Never caught as an ordinary failure."""


class Trouble(RuntimeError):
    """Something the owner should know about and can often repair. `fix` says how."""

    def __init__(self, text, fix=""):
        super().__init__(text)
        self.fix = fix

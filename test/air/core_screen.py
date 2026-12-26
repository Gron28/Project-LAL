"""A pretend desktop for the brake of the core: windows with controls at places, the highest first. It judges nothing; it only says what lies where,
as the helpers do, and it can become another one at any moment."""
import pathlib
import sys
from dataclasses import dataclass, field, replace

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from air.basics import Element, Trouble, View, Window
from air.core import gestures
from air.core.kinds import Pane, Sent, Shot, Spot

AREA = (0, 0, 1920, 1080)


@dataclass
class Room:
    """One window with what is in it."""
    window: Window
    elements: list = field(default_factory=list)
    kind: str = "window"
    private: bool = False
    higher: bool = False
    away: bool = False
    owner: str = ""
    silent: bool = False            # its program tells nothing about what is in it
    cut: bool = False

    @property
    def pane(self):
        return Pane(self.window, self.kind, self.private, self.higher, self.away, self.owner)

    def find(self, name):
        return next(e for e in self.elements if e.name == name)


def room(title, *parts, app="program", id="", box=(100, 100, 1000, 800), **more):
    """A window with controls: (role, name), (role, name, value), (role, name, value, states, place, box). Without a box they stand in rows."""
    made = []
    for number, part in enumerate(parts):
        role, name, value, states, place, at = (*part, *("", "", "", (), "", None)[len(part):])
        x, y = box[0] + 20 + 330 * (number // 24 % 3), box[1] + 70 + 30 * (number % 24)
        made.append(Element(f"{id or title}/{number}", role, name, value, frozenset([states] if isinstance(states, str) else states), at
            or (x, y, 300, 24), place))
    return Room(Window(id or title, title, app, box), made, **more)


class Screen:
    """`focus` is the key of the control that has the keyboard, in the highest window that can have it."""

    def __init__(self, *rooms, focus=None, pointer=(5, 5)):
        self.rooms, self.focus, self.pointer = list(rooms), focus, pointer
        self.asked, self.breaks, self.before = [], "", None         # which questions came; which one fails; called before every answer

    def _ask(self, what):
        self.asked.append(what)
        if self.before:
            self.before(what)
        if self.breaks == what:
            raise Trouble("The helper does not answer.")

    @property
    def front(self):
        return next((room for room in self.rooms if room.kind in ("window", "desktop") and not room.away), None)

    def shot(self, screen=0, box=None, longest=None, pointer=True):
        self._ask("shot")
        return Shot(b"" if longest == 0 else b"\xff\xd8", (1920, 1080), AREA, 0, [room.pane for room in self.rooms], self.front.window.id
            if self.front else "", self.pointer)

    def spot(self, x=None, y=None):
        self._ask("spot")
        if x is None:
            top = next((room for room in self.rooms if room.kind == "menu" and any(e.key == self.focus for e in room.elements)), self.front)
            if not top:
                return Spot(None)
            return Spot(None, top.pane, None if top.silent else next((e for e in top.elements if e.key == self.focus), None))
        for one in self.rooms:
            left, high, wide, tall = one.window.box
            if one.away or not (left <= x < left + wide and high <= y < high + tall):
                continue
            here = [e for e in one.elements if e.box[0] <= x < e.box[0] + e.box[2] and e.box[1] <= y < e.box[1] + e.box[3]]
            return Spot((x, y), one.pane, None if one.silent or not here else min(here, key=lambda e: e.box[2] * e.box[3]))
        return Spot((x, y))

    def look(self, picture=0, whole=False, limit=300, part=None, window=""):
        self._ask("look")
        one = next((room for room in self.rooms if room.window.id == window), None) if window else self.front
        if not one:
            raise Trouble("This window is gone.")
        elements = [] if one.silent else [replace(e, states=e.states | {"focused"}) if e.key == self.focus else e for e in one.elements]
        return View(1, one.window, [room.window for room in self.rooms if room.window.title], elements, cut=one.cut)


def click(place, button="left", times=1, held=None):
    return gestures.click(place.centre if isinstance(place, Element) else place, button, times, held)


def sent(passed):
    return Sent(len(passed.events), len(passed.events))

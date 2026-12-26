"""The windows on the screen: which ones there are, which one the work happens in, whose they are, and what must be left alone."""
from dataclasses import dataclass
import itertools
import os
import time

import shop
from base import EMPTY, Refused, clean, inside, join, left_over, meet, plain
from x11 import here

CLASS = "lal-air-board"         # the windows of our drawings and of the request bar are called so
KINDS = "DESKTOP", "DOCK", "NOTIFICATION", "TOOLTIP", "DIALOG", "UTILITY"
words, own, last = [], 0, 0     # what to leave alone; our terminal; the window of another program that had the keyboard last


@dataclass
class Window:
    id: int
    title: str
    app: str
    box: tuple                  # as it is seen, with its title bar and without its shadow
    frame: int                  # the window directly on the screen that holds it
    pid: int
    own: bool = False
    private: bool = False
    away: bool = False          # minimised, or on another desktop
    above: bool = False         # always on top
    covered: bool = False

    def told(self, front):
        return {"id": str(self.id), "title": "private" if self.private else self.title, "app": self.app,
                "box": list(EMPTY if self.away or self.covered else self.box), "front": front, "own": self.own}


@dataclass
class Pane:
    """Whatever has a place of its own on the screen, also what its owner would not call a window. See core/kinds.py."""
    window: int
    top: int                    # the window directly on the screen that holds it
    title: str = ""
    app: str = ""
    kind: str = "window"
    box: tuple = EMPTY
    owner: int = 0
    private: bool = False
    away: bool = False
    solid: tuple = ()           # the boxes in which nothing behind it shows through

    def told(self, front):
        return {"id": str(self.window), "title": "private" if self.private else self.title, "app": "" if self.private else self.app,
                "box": list(self.box), "front": self.window == front, "own": self.kind == "terminal", "kind": self.kind, "private": self.private,
                "higher": False, "away": self.away, "owner": str(self.owner or ""), "unseen": False}


# Our own terminal ------------------------------------------------------------------------------------------------------------

def mine(_=None):
    global own
    own = active()
    return {"window": str(own)}


def terminal(pid):
    """A first guess, before the owner has typed anything: the window that the terminal names itself, or the highest one of a program that
    started us."""
    global own
    if own:
        return
    named = os.environ.get("WINDOWID", "")
    found = every()
    guess = next((w.id for w in found if named.isdigit() and int(named) in (w.id, w.frame)), 0)
    if not guess:
        family = parents(pid)
        guess = next((w.id for w in found if w.pid in family), 0)
    own = guess


def no_terminal():
    """Requests come from the request bar now. The terminal that it was started from is a window like any other."""
    global own
    own = -1        # no window has this number


def parents(pid):
    """The program itself and those that started it, without the first one of the system and of the session."""
    family = set()
    while pid > 1 and pid not in family:
        family.add(pid)
        try:
            with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as file:
                pid = int(file.read().rpartition(")")[2].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return family


# Windows ---------------------------------------------------------------------------------------------------------------------

def active():
    """The window that has the keyboard, as the window manager says. One that was just closed is still named there for a few milliseconds."""
    d = here()
    for _ in range(20):
        window = d.number(d.root, "_NET_ACTIVE_WINDOW")
        if not window or d.about(window):
            return window
        time.sleep(0.01)
    return 0


def owner(window):
    """The window that a dialog belongs to, or 0."""
    d = here()
    main = d.number(window, "WM_TRANSIENT_FOR")
    return main if main not in (d.root, window) else 0


def owners(window):
    found = []
    while (window := owner(window)) and window not in found:
        found.append(window)
    return found


def title_of(window):
    return clean(here().text(window, "_NET_WM_NAME", "WM_NAME"))


def name_of(window):
    """Its title, or the name of its program: questions often have no title."""
    d = here()
    return title_of(window) or shop.called(d.text(window, "WM_CLASS"), d.number(window, "_NET_WM_PID"))


def modal(window):
    """Whether it has to be answered before anything else in its program."""
    return here().says(window, "_NET_WM_STATE", "_NET_WM_STATE_MODAL")


def now():
    """The window that has the keyboard. For one without a title that is no dialog it is the window that it belongs to."""
    window = active()
    if title_of(window) or here().says(window, "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DIALOG"):
        return window
    return next((w for w in owners(window)[::-1] if title_of(w)), window)


def frame_box(window):
    """A window as the eye sees it: with the frame of the window manager, or without the shadow that a program draws itself."""
    d = here()
    x, y, w, h = d.box(window)
    around, shadow = d.get(window, "_NET_FRAME_EXTENTS"), d.get(window, "_GTK_FRAME_EXTENTS")
    left, right, top, bottom = around[:4] if len(around) >= 4 else (0, 0, 0, 0)
    if len(shadow) >= 4:
        left, right, top, bottom = (a - b for a, b in zip((left, right, top, bottom), shadow))
    return (x - left, y - top, w + left + right, h + top + bottom) if w else EMPTY


def every():
    """Every window that its owner would call one, the highest first."""
    global last
    d, found, front = here(), [], now()
    desktop = d.number(d.root, "_NET_CURRENT_DESKTOP")
    for window in (d.get(d.root, "_NET_CLIENT_LIST_STACKING") or d.get(d.root, "_NET_CLIENT_LIST"))[::-1]:
        if is_ours(window):
            continue
        kinds, states = d.get(window, "_NET_WM_WINDOW_TYPE"), d.get(window, "_NET_WM_STATE")
        kind = {name for name in KINDS if d.atom("_NET_WM_WINDOW_TYPE_" + name) in kinds}
        state = {name for name in ("HIDDEN", "ABOVE", "SKIP_TASKBAR") if d.atom("_NET_WM_STATE_" + name) in states}
        extra = "SKIP_TASKBAR" in state and not kind and not owner(window) or "DIALOG" not in kind and not title_of(window)
        # The desktop itself is a window only while nothing else is in front.
        if kind & {"DOCK", "NOTIFICATION", "TOOLTIP"} or window != front and (extra or "DESKTOP" in kind):
            continue
        place = d.get(window, "_NET_WM_DESKTOP")
        away = "HIDDEN" in state or bool(place) and place[0] not in (desktop, 0xFFFFFFFF)
        pid = d.number(window, "_NET_WM_PID")
        title = "Desktop" if "DESKTOP" in kind else name_of(window)
        one = Window(window, title, "", frame_box(window), d.top(window), pid, window == own, away=away, above="ABOVE" in state)
        if one.box == EMPTY:
            continue        # it was closed in this moment
        one.app = shop.called(d.text(window, "WM_CLASS"), one.pid)
        one.private = is_private(window, one.app, one.title)
        one.covered = not away and not left_over(one.box, [w.box for w in found if not w.own and not w.away])
        found.append(one)
    if front and front != own and not is_ours(front):
        last = front
    return found


def any_window(window):
    """One that every() does not list, because its owner would not call it a window: a panel, or what it opens. It has buttons all the same."""
    d = here()
    return Window(window, title_of(window), "", frame_box(window), d.top(window), d.number(window, "_NET_WM_PID"), private=is_private(window))


def front_of(windows):
    """The one the work happens in: the window that has the keyboard, or behind our own terminal the highest one. A window that always stays on
    top, such as a clock, only counts there when it was used last."""
    front, open_ = now(), [w for w in windows if not w.own and not w.away]
    return (next((w for w in open_ if w.id == front), None) or next((w for w in open_ if not w.above or w.id == last), None)
            or (open_[0] if open_ else None))


def kin(a, b):
    """Whether two windows come from the same program: the server gives every program a range of numbers for its windows."""
    return a >> 21 == b >> 21


def popups(window):
    """The menus and lists that the program of a window has opened, the highest first. Window managers do not list them."""
    d, found = here(), []
    for one in d.every():
        about = d.about(one)
        if not about or not about.override or about.map_state != 2 or about.kind != 1 or not kin(one, window):
            continue
        box = d.box(one)
        if box[2] > 7 and box[3] > 7 and not d.says(one, "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_TOOLTIP"):
            found.append(one)
    return found


def dialogs(window, windows):
    """The dialogs that a window has opened, the highest first."""
    return [w for w in windows if w.id != window and not w.away and window in owners(w.id)]


def behind(front, windows):
    """The windows that a dialog in front belongs to, when they can still be used beside it."""
    if modal(front.id):
        return []
    return [w for main in owners(front.id) for w in windows if w.id == main and not (w.away or w.private or w.own)]


def over(window, windows):
    """The boxes of what stays above a window when it comes to the front: its own palettes and dialogs, and what is always on top."""
    higher = itertools.takewhile(lambda w: w.id != window.id, windows)
    return [w.box for w in higher if not w.own and not w.away and (w.above or window.id in owners(w.id))]


def is_under(window, windows, area):
    """Whether another program, or our own terminal, lies above a part of this window."""
    higher = []
    for w in windows:
        if w.id == window:
            return any(meet(one.box, area) != EMPTY for one in higher if not one.away)
        higher.append(w)
    return False


def belongs(window, to):
    """Whether what is in front is this window or something that it has opened."""
    if window == to:
        return True
    if not window or not to:
        return False
    if (owners(window) or [window])[-1] == (owners(to) or [to])[-1]:
        return True
    return kin(window, to) and (not title_of(window) or bool(owner(window)))


def is_ours(window):
    """Whether it is a drawing or the request bar of LAL Air."""
    return bool(window) and here().text(window, "WM_CLASS").startswith(CLASS)


def is_ours_at(x, y):
    """Whether a drawing of LAL Air, its request bar or its window of a call lies there. The window manager may have put a frame around it."""
    d, window = here(), 0
    while window := d.at_place(x, y, window):
        if is_ours(window):
            return True
    return False


def is_nobodys(window):
    """The desktop, its panels and what is ours belong to nobody's work."""
    kind = "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DOCK", "_NET_WM_WINDOW_TYPE_DESKTOP"
    return not window or is_ours(window) or here().says(window, *kind)


def at_place(x, y, windows):
    """The window that a click at this place reaches: one from the list, the number of a menu, or None. Our own drawings count as -1."""
    d = here()
    top = d.at_place(x, y)
    if not top:
        return None
    if is_ours_at(x, y):
        return -1
    return next((w for w in windows if top in (w.frame, w.id)), top)


# Everything on the screen, for the bare eyes and hands -----------------------------------------------------------------------

def managed():
    """{the window directly on the screen: the window of a program in it}, for all that the window manager knows."""
    d = here()
    return {d.top(window): window for window in d.get(d.root, "_NET_CLIENT_LIST_STACKING") or d.get(d.root, "_NET_CLIENT_LIST")}


def keyboard(found=None):
    """The window that has the keyboard; the desktop while there is no other."""
    return active() or next((pane.window for pane in (panes() if found is None else found) if pane.kind == "desktop"), 0)


def panes():
    """Everything that lies on the screen, the highest first, and then what is put away."""
    d, inside_, front = here(), managed(), active()
    desktop, found, away = d.number(d.root, "_NET_CURRENT_DESKTOP"), [], []
    for top in dict.fromkeys([*d.every(), *(top for top in inside_ if top)]):
        about, window = d.about(top), inside_.get(top, top)
        if not about or about.kind != 1:
            continue
        kinds, place = d.get(window, "_NET_WM_WINDOW_TYPE"), d.get(window, "_NET_WM_DESKTOP")
        kind = {name for name in KINDS if d.atom("_NET_WM_WINDOW_TYPE_" + name) in kinds}
        gone = top in inside_ and (d.says(window, "_NET_WM_STATE", "_NET_WM_STATE_HIDDEN") or bool(place) and place[0] not in (desktop, 0xFFFFFFFF))
        ours = is_ours(window) or is_ours(top)
        if about.map_state != 2 and not gone or gone and (ours or kind & {"DOCK", "DESKTOP", "NOTIFICATION", "TOOLTIP"}):
            continue
        one = Pane(window, top, away=gone, private=not ours and is_private(window))
        if ours:
            one.kind, one.box = "ours", d.box(top)      # with its shadow, which is ours as well
        elif top in inside_:
            one.kind = ("terminal" if window == own else "desktop" if "DESKTOP" in kind else "taskbar" if "DOCK" in kind
                        else "menu" if kind & {"NOTIFICATION", "TOOLTIP"} else "window")
            one.title, one.owner = "Desktop" if one.kind == "desktop" else name_of(window), owner(window)
            one.box = EMPTY if gone else frame_box(window)
        else:
            one.kind, one.title, one.box = "menu", title_of(window), d.box(top)
            one.owner = owner(window) or (front if front and kin(window, front) else 0)
        if gone:
            away.append(one)
            continue
        if one.box[2] < 4 or one.box[3] < 4 or not ours and not one.private and d.lets_through(top):
            continue
        if not ours:
            one.app = shop.called(d.text(window, "WM_CLASS"), d.number(window, "_NET_WM_PID"))
            one.solid = solid(window, about.depth, one.box)
        found.append(one)
    return found + away


def solid(window, depth, box):
    """Where nothing shows through a window. One with see-through pixels says itself where it has none."""
    if depth != 32:
        return (box,)
    d = here()
    told, (left, top, _, _) = d.get(window, "_NET_WM_OPAQUE_REGION"), d.box(window)
    parts = [meet((left + x, top + y, w, h), box) for x, y, w, h in zip(*[iter(told)] * 4)]
    return tuple(part for part in parts if part != EMPTY)


def at(x, y):
    """The window that a press at this place goes to, as if none of ours lay there: its number as in panes(), or 0. The picture, the question about a
    place and the hand all ask here, or one of them would judge a window and another press the next."""
    d, inside_ = here(), managed()
    ours = lambda top: is_ours(top) or is_ours(inside_.get(top, 0))
    there = d.at_place(x, y)
    if there and ours(there):
        below = itertools.islice(itertools.dropwhile(lambda top: top != there, d.every()), 1, None)
        there = next((top for top in below if not ours(top) and d.shown(top) and inside((x, y), d.box(top)) and not d.lets_through(top)), 0)
    return inside_.get(there, there)


# What must be left alone -----------------------------------------------------------------------------------------------------

def avoid(wanted):
    global words
    words = [word for word in map(plain, map(str, wanted)) if word]


def is_private(window, app=None, title=None):
    if not words:
        return False
    d = here()
    pid, name = d.number(window, "_NET_WM_PID"), d.text(window, "WM_CLASS").replace("\0", "\n")
    told = [title_of(window) if title is None else title, *map(title_of, owners(window)), name, shop.file_of(pid)]
    everything = plain("\n".join([*told, shop.called(name, pid) if app is None else app]))
    return any(word in everything for word in words)


def left_alone():
    return Refused("blocked", "This window is on your list of things to leave alone.", "Take it off the list “avoid” in the settings.")


# Screens ---------------------------------------------------------------------------------------------------------------------

def screens(_=None):
    scale = here().scale()
    return {"screens": [{"box": list(box), "scale": scale, "main": main} for box, main in here().monitors()]}


def monitor(box):
    """The monitor that shows most of a box, or the main one."""
    def share(one):
        part = meet(one[0], box)
        return part[2] * part[3], one[1]
    return max(here().monitors(), key=share)[0]


def whole():
    return join([box for box, _ in here().monitors()])

"""What the parts of the core hand to each other. All places are pixels of the whole desktop, unless it says “of the picture”."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..basics import Element, Window


@dataclass
class Pane:
    """A window as it lies on the screen now. The list of a Shot has the highest first."""
    window: Window
    kind: str = "window"            # window, menu (also lists, and hints without a title), taskbar, desktop, ours (the call, a drawing), terminal
    private: bool = False           # on the owner's list of what is left alone: painted over in every picture, never touched
    higher: bool = False            # runs with more rights than Air, so that the system ignores what is sent to it
    away: bool = False              # minimised, or on another virtual desktop
    owner: str = ""                 # the id of the window that a dialog or a menu belongs to
    unseen: bool = False            # its program keeps it out of pictures: it lies there and takes a press, but the picture shows only flat grey


@dataclass
class Shot:
    """One picture of a monitor or of a part of it, with what the computer knows for certain about that moment."""
    picture: bytes = b""            # JPEG or PNG; empty when none was asked for (longest=0) or none could be made, and then `why` says so
    size: tuple = (0, 0)            # of the picture, in its own pixels
    area: tuple = (0, 0, 0, 0)      # what it shows, in pixels of the desktop
    screen: int = 0                 # which monitor, counted as in Desktop.screens()
    panes: list = field(default_factory=list)
    front: str = ""                 # the id of the window that has the keyboard; the desktop is one, too
    pointer: tuple | None = None    # where the pointer is; it is drawn into the picture when it lies inside
    # its shape: arrow, text, hand, cross, move, wait, no, help, resize ↔, resize ↕, resize ⤡, resize ⤢, hidden; "" for one of the program's own
    cursor: str = ""
    why: str = ""                   # why there is no picture, or what in it is painted over

    def desktop(self, x, y):
        """A place of the picture as a place of the desktop."""
        left, top, width, height = self.area
        wide, high = self.size
        return (left + min(width - 1, max(0, round((float(x) + 0.5) * width / wide - 0.5))),
                top + min(height - 1, max(0, round((float(y) + 0.5) * height / high - 0.5))))

    def of_picture(self, x, y):
        """A place of the desktop as a place of the picture, or None when it lies outside."""
        left, top, width, height = self.area
        if not (left <= x < left + width and top <= y < top + height):
            return None
        return round((x - left + 0.5) * self.size[0] / width - 0.5), round((y - top + 0.5) * self.size[1] / height - 0.5)


@dataclass
class Spot:
    """What lies at one place right now, in whatever window that is. Or what has the keyboard, when it was asked for without a place."""
    at: tuple | None
    pane: Pane | None = None        # None: nothing, or outside of every monitor
    element: Element | None = None  # what the program itself says is there; None when it says nothing
    late: bool = False              # the program did not answer in time: nobody knows what is there, and that is not “nothing”


@dataclass
class Stir:
    """What the screen did while it was watched."""
    changed: bool                   # something became different from the newest of the last Shot and the last Stir. True when nobody can know
    still: bool                     # it had come to rest at the end, apart from what is `restless`
    took: float = 0.0
    box: tuple | None = None        # around what changed
    parts: tuple = ()               # the same, a box for each thing that changed by itself; without them only `box` is known
    restless: tuple | None = None   # around what goes on moving by itself, such as a film, a game or a turning wheel; it is not waited for
    # A box for each thing that looks different now than right before the last press, key or text of the last play(). None: nobody knows
    effect: tuple | None = None


@dataclass
class Sent:
    """What of a list of input events was really sent. It says nothing about whether it worked: that is seen in the next picture."""
    done: int                       # so many events, from the first one
    of: int
    # "" when all were sent; else "owner" (their hand came in), "moved" (another window or control was there), "cut" (Device.cut), "text" (the program
    # shows another text than was typed), "screen" (the monitor of the picture is another one now), "refused", or "unknown" (the helper ended
    # meanwhile, so nobody can say how much was sent)
    why: str = ""
    text: str = ""                  # the reason in one sentence
    took: float = 0.0
    part: int = 0                   # of a text that was broken off: how many letters went out
    heard: str = ""                 # what the program shows of a typed text: "same", "other", "unknown", or "" when nothing was typed
    before: tuple | None = None     # around what had already changed between the last picture and the first event; None: nothing


@dataclass
class Answer:
    """What a tool gives back to the model: texts and pictures, in the order they are to be read."""
    parts: list = field(default_factory=list)       # str or bytes (a picture)
    ok: bool = True

    @property
    def text(self):
        return "\n".join(part for part in self.parts if isinstance(part, str))


__all__ = ["Answer", "Pane", "Sent", "Shot", "Spot", "Stir"]

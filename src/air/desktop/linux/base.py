"""What every part of the helper uses: refusals, words and boxes. A box is (x, y, width, height) in pixels of the whole desktop.

The helper runs under the system's own Python, because only that one has GTK. So nothing in this folder imports the rest of the program,
except __init__.py, which runs there.
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata

EMPTY = (0, 0, 0, 0)
writing, output = threading.Lock(), []      # output: where answers go, once wire.py has begun


class Refused(Exception):
    """The computer did not do it. The kinds are those of desktop/port.py."""

    def __init__(self, kind, text, fix=""):
        super().__init__(text)
        self.kind, self.text, self.fix = kind, text, fix


def say(data):
    """One line to the program that started us."""
    line = json.dumps(data).encode() + b"\n"
    with writing:
        output[0].write(line)
        output[0].flush()


def log(what):
    """To the log file of the program that started us. Never anything that was typed or read."""
    print(time.strftime("%Y-%m-%dT%H:%M:%S"), what, file=sys.stderr, flush=True)


def add_folders():
    """Where Flatpak and Snap list their programs. Some sessions do not say so. To be called before anything else asks for programs."""
    folders = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    more = [f"{home}/flatpak/exports/share", "/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop"]
    os.environ["XDG_DATA_DIRS"] = ":".join([folders, *(f for f in more if f not in folders.split(":") and os.path.isdir(f))])


# Words -------------------------------------------------------------------------------------------------------------------

def clean(text):
    """On one line, without marks that nobody sees: control characters, zero-width spaces, writing directions, places of pictures."""
    seen = (c for c in text or "" if c != "\ufffc" and unicodedata.category(c) != "Cf")
    return " ".join("".join(" " if c.isspace() or unicodedata.category(c) == "Cc" else c for c in seen).split())


def plain(text):
    """For comparing: small letters without accents."""
    return clean("".join(c for c in unicodedata.normalize("NFKD", text or "") if unicodedata.category(c) != "Mn")).lower()


def short(text, most):
    return text if len(text) <= most else text[:most - 1] + "…"


def flat(text):
    """Several lines as one."""
    return re.sub("\r\n|[\r\n\v\u2028\u2029]", "⏎", text.rstrip("\r\n\0")).replace("\ufffc", "").replace("\u200b", "")


def figure(value):
    """A number as people write it: 7, 2.5"""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


# Boxes -------------------------------------------------------------------------------------------------------------------

def meet(a, b):
    """The part that two boxes share, or EMPTY."""
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return (left, top, right - left, bottom - top) if right > left and bottom > top else EMPTY


def join(boxes):
    """The box around all of them."""
    boxes = [box for box in boxes if box[2] > 0 and box[3] > 0]
    if not boxes:
        return EMPTY
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top


def middle(box):
    return box[0] + box[2] // 2, box[1] + box[3] // 2


def inside(place, box):
    return box[0] <= place[0] < box[0] + box[2] and box[1] <= place[1] < box[1] + box[3]


def within(small, large):
    """Whether one box lies in another, up to a pixel."""
    return (small[0] >= large[0] - 1 and small[1] >= large[1] - 1 and small[0] + small[2] <= large[0] + large[2] + 1
            and small[1] + small[3] <= large[1] + large[3] + 1)


def left_over(box, others):
    """What remains of a box when others lie on it, as boxes that do not overlap."""
    rest = [box] if box[2] > 0 and box[3] > 0 else []
    for other in others:
        pieces = []
        for piece in rest:
            both = meet(piece, other)
            if both == EMPTY:
                pieces.append(piece)
                continue
            x, y, w, h = piece
            bx, by, bw, bh = both
            pieces += [p for p in ((x, y, w, by - y), (x, by + bh, w, y + h - by - bh), (x, by, bx - x, bh), (bx + bw, by, x + w - bx - bw, bh))
                       if p[2] > 0 and p[3] > 0]
        rest = pieces
    return rest

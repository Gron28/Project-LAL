"""Pictures of windows and monitors, and whether they change."""
import base64
from collections import OrderedDict
from dataclasses import dataclass
import itertools
import math

import cairo
import gi
gi.require_version("GdkPixbuf", "2.0")          # it warns when nobody says which one
from gi.repository import GdkPixbuf, GLib       # noqa: E402

import board                                    # noqa: E402
from base import EMPTY, Refused, join, left_over, meet      # noqa: E402
import desk                                     # noqa: E402
from x11 import here                            # noqa: E402

ACROSS, DOWN = 64, 40
BESIDE = (0.83, 0.83, 0.83)         # what is told where something else would show
PRIVATE = (0.5, 0.5, 0.5)
MOST, UNLIKE = 8, 24                # pictures that are kept to compare with; how far apart the colours of a pixel are that has changed
shots, numbers = OrderedDict(), itertools.count(1)


def add(answer, front, popups, windows, longest, whole, part=None):
    """Puts the picture, its place and its size into an answer, and what `differ` needs."""
    area, looks = front.box if front and not front.away else EMPTY, b""
    if front and not front.private and area != EMPTY:
        picture, area = window(front, popups)
        if picture:
            looks = grey(picture)
            if longest and not whole:
                encode(answer, cut(picture, area, part), longest)
    if whole and longest:
        picture, area = monitor(front, popups, windows)
        if picture:
            encode(answer, picture, longest)
    answer["area"], answer["looks"] = list(area), base64.b64encode(looks).decode()


def cut(picture, area, part):
    """What a place of the screen shows of a picture of `area`: of a drawing program the sheet alone. All of it when too little would be left."""
    box = meet(area, tuple(part)) if part else EMPTY
    if box[2] < 60 or box[3] < 60:
        return picture
    piece, pen = blank(box)
    pen.set_source_surface(picture, area[0], area[1])
    pen.paint()
    return piece


def surface(found):
    """What the X server gave as a picture that can be drawn."""
    pixels, see_through, width, height = found
    return cairo.ImageSurface.create_for_data(pixels, cairo.FORMAT_ARGB32 if see_through else cairo.FORMAT_RGB24, width, height, width * 4)


def blank(box):
    picture = cairo.ImageSurface(cairo.FORMAT_RGB24, max(1, box[2]), max(1, box[3]))
    pen = cairo.Context(picture)
    pen.set_source_rgb(*BESIDE)
    pen.paint()
    pen.translate(-box[0], -box[1])
    return picture, pen


def window(front, popups):
    """(the front window with its open menus, also where something else lies above it, its place)"""
    d = here()
    parts = [(front.frame, front.box), *((popup, d.box(popup)) for popup in reversed(popups))]
    area = meet(join([box for _, box in parts]), desk.whole())
    picture, pen = blank(area)
    for number, box in parts:
        found = d.contents(number)
        if found:
            place = d.box(number)
            pen.set_source_surface(surface(found), place[0], place[1])
        else:
            found, box = screen(meet(box, area)), meet(box, area)       # as far as it can be seen
            if not found:
                return None, area
            pen.set_source_surface(surface(found), box[0], box[1])
        pen.rectangle(*box)         # without the shadow that some programs draw around their windows
        pen.fill()
    return picture, area


def drawn(front):
    """A function that tells of a part of a window how many of its texts are really drawn there, from 0 to 1. It takes one picture, if any."""
    taken = []

    def share(node):
        if not taken:
            taken.extend(window(front, []))
        picture, area = taken
        texts = [meet(one.box, area) for one in node.every() if one.kind == "label" and one.name]
        found = []
        for x, y, w, h in [box for box in texts if box != EMPTY][:40] if picture else ():
            lines = [picture.get_stride() * line + 4 * (x - area[0]) + 1 for line in range(y - area[1], y - area[1] + h, max(1, h // 8))]
            greens = b"".join(bytes(picture.get_data()[start:start + 4 * w:4]) for start in lines)
            found.append(max(greens) - min(greens) > 40)
        return sum(found) / len(found) if found else 0
    return share


def bare(front):
    """A function that tells of a part of a window whether it is only empty room: nothing but one colour, and not white like a sheet on which
    nothing is drawn yet. It takes one picture, if any."""
    taken = []

    def is_bare(box):
        if not taken:
            taken.extend(window(front, []))
        picture, area = taken
        x, y, w, h = meet(box, area)
        if not picture or not w:
            return False
        data, stride = picture.get_data(), picture.get_stride()
        lines = [bytes(data[stride * line + 4 * (x - area[0]):stride * line + 4 * (x - area[0] + w)])
                 for line in range(y - area[1], y - area[1] + h, max(1, h // 100))]
        return min(lines[0][:3]) < 250 and all(line == lines[0][:4] * w for line in lines)
    return is_bare


def screen(area):
    """What can be seen in a part of the screen, without our own drawings."""
    if area == EMPTY:
        return None
    with board.hidden():
        return here().picture(here().root, area)


def monitor(front, popups, windows):
    """(the monitor with the front window, its place). What must stay private is painted over, where nothing hides it anyway."""
    area = desk.monitor(front.box if front else EMPTY)
    found = screen(area)
    if not found:
        return None, area
    picture, pen = blank(area)
    pen.set_source_surface(surface(found), area[0], area[1])
    pen.paint()
    for i, private in enumerate(windows):
        if private.private and not private.away:
            pen.set_source_rgb(*PRIVATE)
            for part in left_over(private.box, [w.box for w in windows[:i] if not w.private and not w.away]):
                pen.rectangle(*part)
            pen.fill()
    if front and not front.private and desk.is_under(front.id, windows, front.box):
        seen, place = window(front, popups)
        if seen:
            pen.set_source_surface(seen, place[0], place[1])
            pen.paint()
    return picture, area


def smaller(picture, width, height):
    small = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    pen = cairo.Context(small)
    pen.scale(width / picture.get_width(), height / picture.get_height())
    pen.set_source_surface(picture)
    pen.get_source().set_filter(cairo.FILTER_BEST)
    pen.get_source().set_extend(cairo.EXTEND_PAD)
    pen.paint()
    small.flush()
    return small


def encode(answer, picture, longest):
    factor = min(1, longest / max(picture.get_width(), picture.get_height()))
    width, height = max(1, round(picture.get_width() * factor)), max(1, round(picture.get_height() * factor))
    answer["picture"], answer["size"] = base64.b64encode(jpeg(smaller(picture, width, height), 85)).decode(), [width, height]


def jpeg(small, quality):
    pixels, width, height = small.get_data(), small.get_width(), small.get_height()
    colours = bytearray(3 * width * height)
    for i in range(3):
        colours[i::3] = pixels[2 - i::4]
    image = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(colours)), GdkPixbuf.Colorspace.RGB, False, 8, width, height, 3 * width)
    return image.save_to_bufferv("jpeg", ["quality"], [str(quality)])[1]


def grey(picture):
    """The average brightness of 64 × 40 fields."""
    pixels = bytes(smaller(picture, ACROSS, DOWN).get_data())
    return bytes((3 * pixels[i + 2] + 6 * pixels[i + 1] + pixels[i]) // 10 for i in range(0, len(pixels), 4))


def glance():
    """(the front window right now, its brightness), only to notice that it changes."""
    front = desk.front_of(desk.every())
    if not front or front.private or front.box == EMPTY:
        return front.id if front else 0, b""
    picture, _ = window(front, [])
    return front.id, grey(picture) if picture else b""


def differ(a, b):
    """More than a blinking caret or a small turning wheel."""
    return len(a) != len(b) or sum(abs(x - y) > 5 for x, y in zip(a, b)) > 3


# Whether something was drawn -----------------------------------------------------------------------------------------------------

@dataclass
class Shot:
    """How a part of a window looked at one moment."""
    window: int
    frame: tuple                # where the window was
    box: tuple                  # the part
    pixels: bytes               # line by line: blue, green, red and a byte that means nothing
    over: list                  # what lies above the window
    grid: tuple = (1, 1)

    def cells(self):
        """Row by row (left, right, top, bottom) of each cell, counted from the corner of the part."""
        (_, _, w, h), (columns, rows) = self.box, self.grid
        return [(w * i // columns, w * (i + 1) // columns, h * k // rows, h * (k + 1) // rows) for k in range(rows) for i in range(columns)]


def take(part, before=None):
    """A part of the window in front, or of the one behind it when only a palette is in front, without anything that lies above it. `before`: it has
    to be the same window at the same place, or the two cannot be compared."""
    windows = desk.every()
    front = desk.front_of(windows)
    if not front:
        raise Refused("gone", "No window is open.")
    found = [w for w in (front, *desk.behind(front, windows)) if not before or w.id == before.window]
    if not found:
        raise Refused("moved", "Another window came to the front.")
    one = max(found, key=lambda w: math.prod(meet(part, w.box)[2:]))
    if one.private:
        raise desk.left_alone()
    if before and one.box != before.frame:
        raise Refused("moved", "The window is at another place now.")
    picture, area = window(one, [])
    x, y, w, h = box = meet(part, area)
    if not picture or box == EMPTY:
        raise Refused("gone", "This place is not on the screen.")
    data, stride, left = picture.get_data(), picture.get_stride(), 4 * (x - area[0])
    lines = (bytes(data[stride * line + left:stride * line + left + 4 * w]) for line in range(y - area[1], y - area[1] + h))
    return Shot(one.id, one.box, box, b"".join(lines), desk.over(one, windows))


def snap(q):
    """Keeps how a part of the front window looks now, and tells for each cell of a grid its colour and how plain it is. Where another window lies
    above it nothing can be drawn, so that is not plain."""
    now = take(tuple(int(v) for v in q["box"]))
    now.grid = tuple(max(1, min(most, int(wanted))) for wanted, most in zip(q.get("grid") or (48, 32), now.box[2:]))
    busy, mean, width = bytearray(), bytearray(), now.box[2]
    for left, right, top, bottom in now.cells():
        cell = b"".join(now.pixels[4 * (width * line + left):4 * (width * line + right)] for line in range(top, bottom))
        parts = [cell[:4][i::4] if cell == cell[:4] * (len(cell) // 4) else cell[i::4] for i in (2, 1, 0)]
        under = (now.box[0] + left, now.box[1] + top, right - left, bottom - top)
        busy.append(255 if any(meet(under, box) != EMPTY for box in now.over) else max(max(part) - min(part) for part in parts))
        mean.extend(round(sum(part) / len(part)) for part in parts)
    number = next(numbers)
    shots[number] = now
    if len(shots) > MOST:
        shots.popitem(last=False)
    return {"snap": number, "box": list(now.box), "grid": list(now.grid), "busy": base64.b64encode(busy).decode(),
            "mean": base64.b64encode(mean).decode()}


def compare(q):
    """What is different from a picture that was kept."""
    old = shots.get(int(q.get("snap") or 0))
    if not old:
        raise Refused("gone", "This picture is not kept any more.")
    left, top, width, height = old.box
    changed, near = unlike(old.pixels, take(old.box, old).pixels), int(4 if q.get("near") is None else q["near"])
    lines = [changed[width * line:width * (line + 1)] for line in range(height)]
    hit = [(line, at) for line, at in enumerate(lines) if 1 in at]
    first, last = min((at.find(1) for _, at in hit), default=0), max((at.rfind(1) for _, at in hit), default=0)

    def there(x, y):
        """Whether something changed around a point."""
        for line in range(max(0, y - top - near), min(height, y - top + near + 1)):
            reach = math.isqrt(near ** 2 - (line - y + top) ** 2)
            if 1 in lines[line][max(0, x - left - reach):max(0, x - left + reach + 1)]:
                return True
        return False
    counts = [(sum(line[a:b].count(1) for line in lines[c:d]), (b - a) * (d - c)) for a, b, c, d in old.cells()]
    return {"box": [left + first, top + hit[0][0], last - first + 1, hit[-1][0] - hit[0][0] + 1] if hit else None,
            "share": changed.count(1) / len(changed), "points": "".join("01"[there(int(x), int(y))] for x, y in q.get("points") or ()),
            "cells": base64.b64encode(bytes(math.ceil(255 * count / size) for count, size in counts)).decode()}


def unlike(a, b):
    """For each pixel of two pictures 1 when its colours are far apart, or 0. All of them are worked out at once, as numbers of a million digits: one
    after the other would take a second. Each colour gets 16 bits there, of which the highest one says in the end whether the difference is large."""
    every = lambda low, high: int.from_bytes(bytes((low, high)) * (len(a) // 2), "little")
    colour, lift = every(255, 0), every(*(0x7fff - UNLIKE).to_bytes(2, "little"))
    one, other = int.from_bytes(a, "little"), int.from_bytes(b, "little")
    far = lambda a, b: a + lift - b | b + lift - a
    blue_and_red, green = far(one & colour, other & colour), far(one >> 8 & colour, other >> 8 & colour)
    return bytes(((blue_and_red | blue_and_red >> 16 | green) >> 15).to_bytes(len(a) + 4, "little")[:len(a):4]).translate(ODD)


ODD = bytes(i & 1 for i in range(256))

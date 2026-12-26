"""The drawing process: shows the shapes of canvas/shapes.py over the screen, or paints them as a picture. board.py starts it and talks to it.

Each monitor that shows something has one window above all others. It never gets the keyboard, and clicks go through it except on close buttons.

Requests: draw, wipe, measure and paint as in docs/air/design.md, and from the helper itself: hide, which is answered when no drawing is on the screen
any more, show, and mark, which shows where something is pressed. The last two get no answer. Those of the request bar are in bar.py.
"""
import base64
from functools import lru_cache, cache
import io
import json
import math
import os
import re
import sys
import threading
import time
import traceback
import unicodedata

import base
from base import EMPTY, Refused, inside, join, log, meet, say

# It draws in pixels of the screen, whatever the size of everything else, and the accessibility service is not told of it.
os.environ.update(NO_AT_BRIDGE="1", GDK_BACKEND="x11", GDK_SCALE="1", GDK_DPI_SCALE="1")
os.environ.pop("GTK_MODULES", None)
MISSING = ""
try:
    import cairo
    import gi
    for name, version in (("Gdk", "3.0"), ("Gtk", "3.0"), ("PangoCairo", "1.0")):
        gi.require_version(name, version)
    gi.require_foreign("cairo")
    from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo
except (ImportError, ValueError) as error:
    log(f"drawing: {error}")
    MISSING = "Nothing can be drawn, because a part of the system is missing. This installs it: sudo apt install python3-gi-cairo gir1.2-gtk-3.0"

NAME = "lal-air-board"          # desk.CLASS
KINDS = ("box", "oval", "path", "text", "image")
CALL = ("call", "call state", "call level", "call line", "call models", "call ask", "call left", "call unask", "call cards", "aside", "return")
# The first of these that is installed. They look like the letters on Windows.
SANS, MONO = "Open Sans,Noto Sans,Ubuntu,Cantarell,DejaVu Sans,Sans,", "Noto Sans Mono,DejaVu Sans Mono,Liberation Mono,Monospace,"
LEAN = {"middle": 0.5, "center": 0.5, "right": 1}
GLIDE, STAY = 0.14, 0.9         # seconds that the ring of a press takes to its place, and that it stays there
STAYS = "reminder"              # the layer that is only wiped by its name
WRITTEN = 3                     # a pen that writes goes up and down, about three times as far as the word is long
FRAME = 30                      # milliseconds between two pictures of something that grows
AWAY = 3                        # after so many seconds drawings come back by themselves


# The shapes --------------------------------------------------------------------------------------------------------------------

def ink(text):
    if not re.fullmatch(r"#?(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", str(text)):
        raise Refused("unsupported", f"“{text}” is not a colour.")
    digits = str(text).lstrip("#")
    return tuple(int(digits[i:i + 2], 16) / 255 for i in range(0, len(digits), 2)) + (1.0,) * (len(digits) == 6)


def dip(pen, text, solid, line=False):
    """What comes next gets this colour. False when there is nothing to see of it.

    `solid`: without a compositor no window can be see-through. There a pale line gets the colour that it has on white paper, and of a see-through
    ground only every few rows are painted. What is fainter than that, such as a shadow, is left out."""
    red, green, blue, alpha = ink(text)
    if not solid:
        pen.set_source_rgba(red, green, blue, alpha)
    elif line or alpha > 0.5:
        pen.set_source_rgba(*(1 - alpha + alpha * part for part in (red, green, blue)), 1)
    elif alpha < 0.2:
        return False
    else:
        rows = cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, round(1 / alpha))
        row = cairo.Context(rows)
        row.set_source_rgba(red, green, blue, 1)
        row.rectangle(0, 0, 1, 1)
        row.fill()
        pen.set_source_surface(rows, 0, 0)
        pen.get_source().set_extend(cairo.EXTEND_REPEAT)
        pen.get_source().set_filter(cairo.FILTER_NEAREST)
    return True


@cache
def nowhere():
    """Something to measure on."""
    return cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))


def clean(words):
    return str(words or "").replace("\0", "").encode("utf-8", "replace").decode()


def laid(pen, words, font):
    """A text, ready to be measured or shown. Its letters are not moved to whole pixels, so a text is as wide on the screen as it was measured."""
    layout, options = PangoCairo.create_layout(pen), cairo.FontOptions()
    options.set_antialias(cairo.ANTIALIAS_GRAY)
    options.set_hint_metrics(cairo.HINT_METRICS_OFF)
    PangoCairo.context_set_font_options(layout.get_context(), options)
    layout.get_context().set_round_glyph_positions(False)
    layout.set_font_description(font)
    layout.set_single_paragraph_mode(True)
    layout.set_text(clean(words), -1)
    return layout


@cache
def font(size, bold, mono):
    """(a font, how far its letters stand below the top of a line, the height of a line). Signs from other fonts do not change that."""
    letters = Pango.FontDescription(MONO if mono else SANS)
    letters.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
    letters.set_absolute_size(size * Pango.SCALE)
    line = laid(nowhere(), "Hg", letters)
    return letters, line.get_baseline() / Pango.SCALE, line.get_size()[1] / Pango.SCALE


def font_of(s):
    return font(max(1.0, float(s.get("size") or 14)), bool(s.get("bold")), bool(s.get("mono")))


def size_of(s):
    """The width and height of a text."""
    letters, _, height = font_of(s)
    return laid(nowhere(), str(s.get("text") or ""), letters).get_size()[0] / Pango.SCALE, height


def box_of(s):
    return tuple(float(s.get(name) or 0) for name in "xywh")


def curve(points, closed):
    """The parts of a smooth line through all points: [two handles and the end], as GDI+ and most drawing programs make it (Catmull-Rom)."""
    count, parts = len(points), []

    def at(i):
        return points[i % count] if closed else points[max(0, min(count - 1, i))]
    for i in range(count if closed else count - 1):
        before, a, b, after = at(i - 1), at(i), at(i + 1), at(i + 2)
        parts.append((a[0] + (b[0] - before[0]) / 6, a[1] + (b[1] - before[1]) / 6, b[0] - (after[0] - a[0]) / 6, b[1] - (after[1] - a[1]) / 6, *b))
    return parts


def outline(pen, s):
    """The way around a box, an oval or along a path. False when it has none."""
    x, y, w, h = box_of(s)
    if s["kind"] == "path":
        points = [(float(p[0]), float(p[1])) for p in s.get("points") or ()]
        closed, smooth = bool(s.get("closed")) and len(points) > 2, bool(s.get("smooth")) and len(points) > 2
        if len(points) < 2:
            return False
        pen.move_to(*points[0])
        for part in curve(points, closed) if smooth else points[1:]:
            (pen.curve_to if smooth else pen.line_to)(*part)
        if closed:
            pen.close_path()
        return True
    if w <= 0 or h <= 0:
        return False
    r = min(float(s.get("r") or 0), w / 2, h / 2)
    if s["kind"] == "oval":
        pen.save()
        pen.translate(x + w / 2, y + h / 2)
        pen.scale(w / 2, h / 2)
        pen.arc(0, 0, 1, 0, 2 * math.pi)
        pen.close_path()
        pen.restore()           # or its line would be stretched as well
    elif r > 0:
        for turn, (across, down) in enumerate(((x + w - r, y + r), (x + w - r, y + h - r), (x + r, y + h - r), (x + r, y + r)), -1):
            pen.arc(across, down, r, turn * math.pi / 2, (turn + 1) * math.pi / 2)
        pen.close_path()
    else:
        pen.rectangle(x, y, w, h)
    return True


def one(pen, s, solid=False, turn=None):
    """Draws a shape, or with `turn` as much of it as is there by now."""
    pen.new_path()
    pen.set_antialias(cairo.ANTIALIAS_NONE if solid else cairo.ANTIALIAS_DEFAULT)
    if s["kind"] == "text":
        letters, rise, _ = font_of(s)
        layout = laid(pen, str(s.get("text") or ""), letters)
        dip(pen, s.get("color") or "#1b1f24", solid, True)
        # Letters are only sharp when they stand on whole pixels.
        x, foot = float(s.get("x") or 0) - LEAN.get(s.get("align"), 0) * layout.get_size()[0] / Pango.SCALE, round(float(s.get("y") or 0) + rise)
        if turn:
            # The whole text is laid out, and only its first letters are let through: so none of them moves later.
            high = 2 * rise
            pen.save()
            pen.rectangle(x - high, foot - high, high + turn.reach(), 2 * high)
            pen.clip()
        if not turn or turn.letters():
            pen.move_to(x, foot - layout.get_baseline() / Pango.SCALE)
            PangoCairo.show_layout(pen, layout)
        pen.new_path()
        if turn:
            pen.restore()
            pen.arc(x + turn.reach() + (dot(s) if turn.letters() else dot(s) / 2), foot - dot(s) / 2, dot(s) / 2, 0, 2 * math.pi)
            pen.fill()
    elif s["kind"] == "image":
        image(pen, s)
    elif outline(pen, s):
        if s.get("fill") and dip(pen, s["fill"], solid):
            pen.fill_preserve()
        if s.get("line"):
            if turn:
                pen.new_path()
                for i, point in enumerate(turn.drawn()):
                    (pen.line_to if i else pen.move_to)(*point)
            dash = float(s.get("dash") or 0)
            dip(pen, s["line"], solid, True)
            pen.set_line_width(max(0.1, float(s.get("width") or 1)))
            pen.set_line_join(cairo.LINE_JOIN_ROUND)
            pen.set_line_cap(cairo.LINE_CAP_BUTT if dash > 0 else cairo.LINE_CAP_ROUND)
            pen.set_dash([dash, dash] if dash > 0 else [])
            pen.stroke()
        pen.new_path()


def image(pen, s):
    x, y, w, h = box_of(s)
    loader = GdkPixbuf.PixbufLoader()
    try:
        loader.write(base64.b64decode(s.get("data") or ""))
        loader.close()
    except (GLib.Error, ValueError) as error:
        raise Refused("unsupported", "This picture cannot be read.") from error
    picture = loader.get_pixbuf()
    if w > 0 and h > 0:
        pen.save()
        pen.translate(x, y)
        pen.scale(w / picture.get_width(), h / picture.get_height())
        Gdk.cairo_set_source_pixbuf(pen, picture, 0, 0)
        pen.get_source().set_extend(cairo.EXTEND_PAD)       # or its edges would fade
        pen.rectangle(0, 0, picture.get_width(), picture.get_height())
        pen.fill()
        pen.restore()


def reach(s):
    """The pixels that a shape may touch, as a box."""
    x, y, w, h = box_of(s)
    if s["kind"] == "text":
        w, h = size_of(s)
        x -= LEAN.get(s.get("align"), 0) * w
        x, w = x - h / 4, w + h / 2             # the ends of some letters lie outside of their place
    elif s["kind"] == "path":
        points = s.get("points") or [(0, 0)]
        x, y = min(p[0] for p in points), min(p[1] for p in points)
        w, h = max(p[0] for p in points) - x, max(p[1] for p in points) - y
        if s.get("smooth"):                     # a curve swings out beyond its points
            x, y, w, h = x - w / 6 - 4, y - h / 6 - 4, w * 4 / 3 + 8, h * 4 / 3 + 8
    edge = float(s.get("width") or 1) / 2 + 1
    left, top = math.floor(x - edge), math.floor(y - edge)
    return left, top, math.ceil(x + w + edge) - left, math.ceil(y + h + edge) - top


def picture(box, shapes, solid=False, back=""):
    """What lies in a box of the desktop, on nothing or on a ground of one colour."""
    made = cairo.ImageSurface(cairo.FORMAT_ARGB32, box[2], box[3])
    pen = cairo.Context(made)
    if back:
        pen.set_source_rgba(*ink(back))
        pen.paint()
    pen.translate(-box[0], -box[1])
    for s in shapes:
        one(pen, s, solid)
    made.flush()
    return made


# Growing -----------------------------------------------------------------------------------------------------------------------

def dot(s):
    """How high the dot is that stands behind the last letter while a text is written: as high as the small letters."""
    return max(1.0, float(s.get("size") or 14)) / 2


def ends_of(s):
    """How far each letter of a text reaches from its beginning. A sign above or below another one belongs to it."""
    words, letters = clean(s.get("text")), font_of(s)[0]
    layout = laid(nowhere(), words, letters)
    starts = [i for i, c in enumerate(words) if i and not unicodedata.combining(c) and c not in "\u200d\ufe0e\ufe0f" and words[i - 1] != "\u200d"]
    return [layout.index_to_pos(len(words[:i].encode())).x / Pango.SCALE for i in starts] + [layout.get_size()[0] / Pango.SCALE] * bool(words)


def way_of(s):
    """The points along the line of a shape, each with its distance from the beginning: [(x, y, distance)]."""
    pen, points = nowhere(), []
    pen.new_path()
    if outline(pen, s):
        for kind, place in pen.copy_path_flat():
            x, y = points[0][:2] if kind == cairo.PATH_CLOSE_PATH else place
            points.append((x, y, points[-1][2] + math.dist((x, y), points[-1][:2]) if points else 0))
            if kind == cairo.PATH_CLOSE_PATH:
                break
    pen.new_path()
    return points


class Turn:
    """When a shape is drawn by the hand, and how much of it is there by now. `part`: 0 before its turn, 1 when it is finished."""

    def __init__(self, s):
        self.s, self.box, self.start, self.end, self.part, self.way, self.ends, self.length = s, reach(s), 0, 0, 0, [], [], 0
        if s["kind"] == "text":
            self.ends = ends_of(s)
            self.length = WRITTEN * max(self.ends, default=0)
            left, top, width, height = self.box
            self.box = left, top, width + math.ceil(1.5 * dot(s)) + 1, height
        elif s["kind"] != "image" and s.get("line"):
            self.way = way_of(s)
            self.length = self.way[-1][2] if self.way else 0        # what has none is there at once when its turn comes

    def at(self, now):
        self.part = 1 if now >= self.end else 0 if now <= self.start else (now - self.start) / (self.end - self.start)
        if self.ends and 0 < self.part < 1:
            self.part = (self.letters() + 0.5) / len(self.ends)     # nothing to do before the next letter

    def letters(self):
        """How many are written."""
        return min(len(self.ends) - 1, int(self.part * len(self.ends)))

    def reach(self):
        return self.ends[self.letters() - 1] if self.letters() else 0

    def far(self, part):
        return self.length * part * part * (3 - 2 * part)           # a hand begins and ends a line slowly

    def point(self, far):
        i = next((i for i, point in enumerate(self.way) if point[2] >= far), len(self.way) - 1)
        (ax, ay, a), (bx, by, b) = self.way[max(0, i - 1)], self.way[i]
        part = min(1, (far - a) / (b - a)) if b > a else 1
        return ax + (bx - ax) * part, ay + (by - ay) * part

    def between(self, start, end):
        return [self.point(start), *((x, y) for x, y, far in self.way if start < far < end), self.point(end)]

    def drawn(self):
        """The points of what there is of its line."""
        return self.between(0, self.far(self.part))

    def changed(self, before):
        """Where it looks different from the time when this much of it was there."""
        if not self.way or not 0 < self.part < 1 or not before and self.s.get("fill"):
            return self.box
        points = self.between(*sorted((self.far(before), self.far(self.part))))
        return reach({"kind": "path", "points": points, "width": float(self.s.get("width") or 1) + 2})


def shared(turns, grow):
    """Gives each shape its part of the time, by the way that a pen has to go for it. False when there is nothing that could grow."""
    whole, before = sum(turn.length for turn in turns), 0
    for turn in turns if whole else ():
        turn.start, before = before / whole * grow, before + turn.length
        turn.end = before / whole * grow
    return whole > 0


class Easel:
    """A picture in which something grows. What is finished is drawn once and kept, and only where something changes it is painted again."""

    def __init__(self, box, held, solid):
        self.box, self.held, self.solid, self.done, self.parts = box, held, solid, 0, []        # held: [(shape, its box, its turn or None)]
        self.kept, self.made = (cairo.ImageSurface(cairo.FORMAT_ARGB32, box[2], box[3]) for _ in range(2))
        self.paint(box)

    def go(self):
        """Brings it to this moment. Returns the box that has changed."""
        place = join([meet(turn.changed(before), self.box) for (_, _, turn), before in zip(self.held, self.parts) if turn and turn.part != before])
        if place != EMPTY:
            self.paint(place)
        return place

    def paint(self, place):
        self.parts = [turn.part if turn else 1 for _, _, turn in self.held]
        pen = cairo.Context(self.kept)
        pen.translate(-self.box[0], -self.box[1])
        while self.done < len(self.held) and self.parts[self.done] == 1:
            one(pen, self.held[self.done][0], self.solid)
            self.done += 1
        self.kept.flush()
        pen = cairo.Context(self.made)
        pen.translate(-self.box[0], -self.box[1])
        pen.rectangle(*place)
        pen.clip()
        pen.set_operator(cairo.OPERATOR_SOURCE)
        pen.set_source_surface(self.kept, self.box[0], self.box[1])
        pen.paint()
        pen.set_operator(cairo.OPERATOR_OVER)
        for (s, box, turn), part in list(zip(self.held, self.parts))[self.done:]:
            if part and meet(box, place) != EMPTY:
                one(pen, s, self.solid, turn if part < 1 else None)
        self.made.flush()


def shapes_of(q):
    shapes = q.get("shapes") or []
    strange = next((s.get("kind") for s in shapes if s.get("kind") not in KINDS), None)
    if strange is not None:
        raise Refused("unsupported", f"There is no shape “{strange}”.")
    return shapes


# Over the screen -----------------------------------------------------------------------------------------------------------------

class Sheet:
    """A window that is nothing but a picture with see-through parts, above all others."""

    def __init__(self, board):
        self.board, self.box, self.buttons, self.picture = board, EMPTY, (), None
        self.held = None            # the shapes in it, each with its box
        self.easel = None           # while something grows in it
        self.window = window = Gtk.Window(type=Gtk.WindowType.POPUP)
        window.set_type_hint(Gdk.WindowTypeHint.UTILITY)        # some desktops let other kinds fade away slowly
        window.set_accept_focus(False)
        window.set_app_paintable(True)
        window.set_visual(window.get_screen().get_rgba_visual() or window.get_visual())
        window.connect("draw", self.paint)
        window.connect("button-release-event", self.release)
        board.windows.add(self)

    def show(self, box, picture, buttons=()):
        """Shows the picture there. `buttons` are the boxes that take a click; everywhere else it goes to what lies below."""
        left, top, width, height = box
        window = self.window
        window.move(left, top)
        window.resize(width, height)
        if picture is not self.picture:
            self.box, self.picture = box, picture
            self.take(buttons)
            # Without a compositor the window gets the form of what is drawn.
            window.shape_combine_region(None if self.board.see_through() else Gdk.cairo_region_create_from_surface(picture))
            window.queue_draw()
        window.show()
        if buttons:
            window.get_window().set_cursor(Gdk.Cursor.new_for_display(self.board.display, Gdk.CursorType.HAND2))
        window.get_window().restack(None, True)

    def take(self, buttons):
        self.buttons, (left, top) = buttons, self.box[:2]
        self.window.input_shape_combine_region(cairo.Region([cairo.RectangleInt(x - left, y - top, w, h) for x, y, w, h in buttons]))

    def go(self, buttons):
        """The next picture of what grows."""
        x, y, w, h = place = self.easel.go()
        if buttons != self.buttons:
            self.take(buttons)
            self.window.get_window().set_cursor(Gdk.Cursor.new_for_display(self.board.display, Gdk.CursorType.HAND2))
        if place == EMPTY:
            return
        if not self.board.see_through():
            self.window.shape_combine_region(Gdk.cairo_region_create_from_surface(self.picture))
        self.window.queue_draw_area(x - self.box[0], y - self.box[1], w, h)

    def seen(self):
        return self.window.get_visible()

    def leave(self):
        self.window.hide()

    def end(self):
        self.board.windows.discard(self)
        self.window.destroy()
        return False

    def paint(self, _, pen):
        pen.set_operator(cairo.OPERATOR_SOURCE)
        pen.set_source_surface(self.picture, 0, 0)
        pen.paint()
        return True

    def release(self, _, event):
        if event.button == 1:
            self.board.pressed((self.box[0] + event.x, self.box[1] + event.y))
        return True

    def spots(self):
        """A few pixels by which it can be told whether the window is to be seen: [(how colourful, x, y, colour)], the best first."""
        left, top, _, height = self.box
        pixels, stride, found = bytes(self.picture.get_data()), self.picture.get_stride(), []
        middles = {y + h // 2 - top for _, (_, y, _, h) in self.held or ()}
        for y in sorted(y for y in middles if 0 <= y < height)[-20:] or range(0, height, max(1, height // 20)):
            row = pixels[y * stride:(y + 1) * stride]
            covered = [x for x, alpha in enumerate(row[3::4]) if alpha == 255]
            for x in covered[::max(1, len(covered) // 20)]:
                blue, green, red = row[4 * x:4 * x + 3]
                found.append((max(red, green, blue) - min(red, green, blue), left + x, top + y, (red, green, blue)))
        return sorted(found, reverse=True)[:3]


class Layer:
    def __init__(self, name):
        self.name, self.shapes, self.boxes, self.timer = name, [], [], 0
        self.turns, self.seconds, self.grow, self.since = [], 0, 0, None    # turns: None for a shape that does not grow; since: while it does

    def held(self):
        return list(zip(self.shapes, self.boxes, self.turns))


class Board:
    """All drawings that are on the screen."""

    def __init__(self, display):
        self.display, self.screen = display, display.get_default_screen()
        self.layers, self.sheets, self.windows = [], {}, set()      # a sheet for each monitor that shows something; windows: also what is about to go
        self.hides, self.back, self.ring = 0, 0, Ring(self)         # hides: how many want the drawings to be away
        self.panes = set()                                          # the windows of the request bar
        self.pen = 0                                                # the timer that runs while something grows
        for change in ("monitors-changed", "size-changed", "composited-changed"):
            self.screen.connect(change, self.changed)

    def see_through(self):
        return self.screen.is_composited()

    def scale(self):
        """How much larger than usual the owner wants texts to be."""
        return max(1.0, Gtk.Settings.get_default().get_property("gtk-xft-dpi") / 1024 / 96)

    def monitors(self):
        places = [self.display.get_monitor(i).get_geometry() for i in range(self.display.get_n_monitors())]
        return [(place.x, place.y, place.width, place.height) for place in places]

    # Layers ----------------------------------------------------------------------------------------------------------------------

    def draw(self, q):
        shapes, name, seconds = shapes_of(q), str(q.get("layer") or ""), float(q.get("seconds") or 0)
        if q.get("stay") and self.longer(next((layer for layer in self.layers if layer.name == name), None), seconds):
            return
        grow, boxes, turns = float(q.get("grow") or 0), [reach(s) for s in shapes], [None] * len(shapes)
        for s in shapes:
            one(nowhere(), s)               # what cannot be drawn is refused before anything has changed
        if grow > 0 and Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            drawn = [Turn(s) for s in shapes]
            if shared(drawn, grow):
                turns, boxes = drawn, [turn.box for turn in drawn]
        layer = next((layer for layer in self.layers if layer.name == name), None)
        if not layer:
            layer = Layer(name)
            self.layers.append(layer)
        if layer.timer:
            GLib.source_remove(layer.timer)
        layer.shapes, layer.boxes, layer.turns, layer.seconds, layer.grow, layer.timer = shapes, boxes, turns, seconds, grow, 0
        layer.since = time.monotonic() if any(turns) else None
        if any(turns):
            self.pen = self.pen or GLib.timeout_add(FRAME, self.step)
        else:
            self.count(layer)
        if not shapes:
            self.drop(layer)
        self.show()

    def longer(self, layer, seconds):
        """What is there already gets another time, and goes on growing. False when it has gone."""
        if not layer:
            return False
        grows = 0 if layer.since is None else max(0, layer.grow - (time.monotonic() - layer.since))
        layer.seconds = max(0.1, seconds - grows) if seconds > 0 else 0
        if layer.since is None:                 # otherwise step() counts from its end
            if layer.timer:
                GLib.source_remove(layer.timer)
            self.count(layer)
        return True

    def count(self, layer):
        """From now on the time runs after which it goes away by itself."""
        layer.since = None
        layer.timer = GLib.timeout_add(max(1, round(layer.seconds * 1000)), self.over, layer) if layer.seconds > 0 else 0

    def now(self):
        """How much of each shape is there at this moment."""
        for layer in self.layers:
            if layer.since is not None:
                passed = time.monotonic() - layer.since
                for turn in layer.turns:
                    turn.at(math.inf if passed >= layer.grow else passed)

    def step(self):
        """The next picture of what grows. False when nothing does any more. After an error everything stands there at once."""
        failed = False
        try:
            self.now()
            if not self.hides:
                for sheet in self.sheets.values():
                    if sheet.easel:
                        sheet.go([meet(box, sheet.box) for s, box, turn in sheet.easel.held if s.get("close") and (not turn or turn.part)])
        except Exception as error:
            log("".join(traceback.format_exception(type(error), error, error.__traceback__)))
            failed = True
            for turn in [turn for layer in self.layers for turn in layer.turns if turn]:
                turn.at(math.inf)
        for layer in self.layers:
            if layer.since is not None and all(turn.part == 1 for turn in layer.turns):
                self.count(layer)
        if any(layer.since is not None for layer in self.layers):
            return True
        self.pen = 0
        if failed:
            self.show()
        elif not self.hides:
            for sheet in self.sheets.values():
                sheet.easel = None
        return False

    def drop(self, layer):
        if layer.timer:
            GLib.source_remove(layer.timer)
        self.layers.remove(layer)

    def over(self, layer):
        """Its time has come."""
        self.drop(layer)
        self.show()
        return False

    def wipe(self, q):
        name = str(q.get("layer") or "")
        for layer in [layer for layer in self.layers if (layer.name == name if name else layer.name != STAYS)]:
            self.drop(layer)
        self.show()

    def pressed(self, at):
        """A click came through to a drawing: the layer of the highest button there goes away."""
        for layer in reversed(self.layers):
            if any(s.get("close") and inside(at, box) and (not turn or turn.part) for s, box, turn in layer.held()):
                self.drop(layer)
                self.show()
                say({"event": "closed", "layer": layer.name})
                return

    # Windows ---------------------------------------------------------------------------------------------------------------------

    def changed(self, _):
        """Another monitor, another resolution, or the compositor came or went."""
        for sheet in self.sheets.values():
            sheet.end()
        self.sheets = {}
        self.show()

    def show(self):
        """Brings the windows in line with the layers. Each is as small as its shapes allow."""
        if self.hides:
            return
        self.now()
        every, wanted = [one for layer in self.layers for one in layer.held()], {}
        for monitor in self.monitors():
            held = [(s, box, turn) for s, box, turn in every if meet(box, monitor) != EMPTY]
            if held:
                wanted[monitor] = held
        for monitor in [monitor for monitor in self.sheets if monitor not in wanted]:
            self.sheets.pop(monitor).end()
        for monitor, drawn in wanted.items():
            old, held, grows = self.sheets.get(monitor), [(s, box) for s, box, _ in drawn], any(turn and turn.part < 1 for _, _, turn in drawn)
            if old and old.held == held and not old.easel and not grows:
                old.show(old.box, old.picture, old.buttons)
                continue
            area = join([meet(box, monitor) for _, box in held])
            # At a new place a new window is shown and then the old one taken away. A window that moves shows its old picture there for a moment.
            sheet = old if old and old.box == area else Sheet(self)
            sheet.easel = Easel(area, drawn, not self.see_through()) if grows else None
            made = sheet.easel.made if grows else picture(area, [s for s, _ in held], not self.see_through())
            sheet.show(area, made, [meet(box, area) for s, box, turn in drawn if s.get("close") and (not turn or turn.part)])
            sheet.held, self.sheets[monitor] = held, sheet
            if old and old is not sheet:
                GLib.timeout_add(50, old.end)
        for pane in self.panes if wanted else ():       # “Stop” and the questions never lie under a drawing
            if pane.seen() and (window := pane.window.get_window()):
                window.raise_()

    def hide(self, _):
        """Takes everything off the screen while a picture of it is made. Returns when nothing of ours is there any more."""
        self.hides += 1
        if self.back:
            GLib.source_remove(self.back)
        self.back = GLib.timeout_add(AWAY * 1000, self.come_back)
        seen = [window for window in (*self.windows, *self.panes) if window.seen()]
        spots = [next(((x, y, colour) for _, x, y, colour in window.spots() if alike(self.pixel(x, y), colour)), None) for window in seen]
        for window in seen:
            window.leave()
        self.display.sync()
        if seen:
            self.wait([spot for spot in spots if spot])

    def wait(self, spots):
        """Until what was below is painted again. A compositor does that with its next picture, and some let windows fade away; without one each
        program does it itself. The proof is a pixel of each window that has another colour now and keeps it."""
        start, least, most, before = time.monotonic(), 0 if self.see_through() else 0.07, 0.25 if spots else 0.07, None
        while time.monotonic() - start < most:
            time.sleep(0.01)
            now = [self.pixel(x, y) for x, y, _ in spots]
            if spots and now == before and time.monotonic() - start >= least and not any(alike(a, spot[2]) for a, spot in zip(now, spots)):
                return
            before = now

    def pixel(self, x, y):
        """The colour of a pixel of the screen, or None."""
        found = Gdk.pixbuf_get_from_window(self.screen.get_root_window(), x, y, 1, 1)
        return tuple(found.get_pixels()[:3]) if found else None

    def show_again(self, _):
        self.hides = max(0, self.hides - 1)
        if not self.hides and self.back:
            GLib.source_remove(self.back)
            self.come_back()

    def come_back(self):
        self.hides = self.back = 0
        for pane in self.panes:
            pane.back()
        self.show()
        return False

    def mark(self, q):
        if not self.hides:
            self.ring.go(float(q["x"]), float(q["y"]))


def alike(a, b):
    return bool(a) and all(abs(x - y) <= 6 for x, y in zip(a, b))


class Ring:
    """Glides to the place of a press and disappears again."""

    def __init__(self, board):
        self.board, self.sheet, self.start, self.old, self.new = board, None, 0, (0, 0), (0, 0)

    def go(self, x, y):
        _, left, top = self.board.display.get_default_seat().get_pointer().get_position()
        self.old, self.new, self.start = self.now() if self.sheet else (left, top), (x, y), time.monotonic()
        if not self.sheet:
            r = 11 * self.board.scale()
            size = math.ceil(2 * r + 8)
            self.sheet, self.picture = Sheet(self.board), cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
            pen = cairo.Context(self.picture)
            for width, colour in ((r * 0.6, "#ffffffbe"), (r * 0.28, "#2563eb")):
                dip(pen, colour, not self.board.see_through(), True)
                pen.arc(size / 2, size / 2, r, 0, 2 * math.pi)
                pen.set_line_width(width)
                pen.stroke()
            GLib.timeout_add(12, self.step)
        self.step()

    def now(self):
        part = min(1, (time.monotonic() - self.start) / GLIDE)
        eased = 1 - (1 - part) ** 2
        return tuple(a + (b - a) * eased for a, b in zip(self.old, self.new))

    def step(self):
        """To where it should be now. False at the end."""
        passed, size = time.monotonic() - self.start, self.picture.get_width()
        if passed > GLIDE + STAY or self.board.hides:
            self.sheet.end()
            self.sheet = None
            return False
        if passed < GLIDE + 0.05:
            x, y = self.now()
            self.sheet.show((round(x - size / 2), round(y - size / 2), size, size), self.picture)
        return True


# Requests and answers ----------------------------------------------------------------------------------------------------------------

def measure(q):
    return {"sizes": [[round(value, 2) for value in size_of(text)] for text in q.get("texts") or ()]}


def paint(q):
    width, height = (max(1, round(float(value))) for value in q["size"])
    data = io.BytesIO()
    picture((0, 0, width, height), shapes_of(q), back=str(q.get("back") or "#ffffff")).write_to_png(data)
    return {"picture": base64.b64encode(data.getvalue()).decode()}


@lru_cache
def phone(board):
    """The window of a call. It is loaded when there is a call, so that drawings do not have to wait for it."""
    from call import Call
    return Call(board).jobs


def nothing(_):
    raise Refused("unsupported", "Nothing can be drawn over this screen.")


def no_window(_):
    raise Refused("unsupported", "The window of a call cannot be shown, because there is no X11 screen here, and no XWayland that stands in for it.")


def take(line, jobs):
    """One request, on the thread of GTK."""
    number = None
    try:
        try:
            q = json.loads(line)
            number, what = q.get("n"), str(q.get("do") or "")
        except (ValueError, AttributeError):
            found = re.search(rb'"n"\s*:\s*(\d+)', line)
            number = int(found[1]) if found else None
            raise Refused("unsupported", "This request is no valid JSON.") from None
        if what not in jobs:
            raise Refused("unsupported", f"There is no request “{what}”.")
        answer = {"ok": True, **(jobs[what](q) or {})}
    except Refused as why:
        answer = {"ok": False, "kind": why.kind, "error": why.text, "fix": why.fix}
    except Exception as error:              # one drawing that fails must not take the others with it
        log("".join(traceback.format_exception(type(error), error, error.__traceback__)))
        answer = {"ok": False, "kind": "failed", "error": f"The drawing did not work: {error}", "fix": ""}
    if number is not None:
        say({**answer, "n": number})
    return False


def listen(jobs):
    """Passes the requests on, and ends the process together with its input, whatever GTK is doing at that moment."""
    for line in sys.stdin.buffer:
        if line.strip():
            GLib.idle_add(take, line, jobs, priority=GLib.PRIORITY_DEFAULT)
    os._exit(0)


def outlive(parent):
    """Another program may hold the other end of our input, so the end of the helper is noticed as well."""
    if os.getppid() != parent:
        os._exit(0)
    return True


def main():
    base.output.append(os.fdopen(os.dup(1), "wb"))
    os.dup2(2, 1)               # what modules of GTK print must not get between the answers
    if MISSING:
        say({"event": "ready", "problem": MISSING})
        return
    GLib.set_prgname(NAME)
    # Under Wayland a drawing would keep every click for itself. The window of a call is one like any other, and XWayland shows it.
    display, over = Gdk.Display.get_default(), os.environ.get("XDG_SESSION_TYPE") != "wayland"
    jobs = {**dict.fromkeys(("draw", "wipe", "hide", "show", "mark", "listen", "bar", "question", "unask", "answer"), nothing),
            **dict.fromkeys(CALL, no_window), "measure": measure, "paint": paint}
    if display:
        board = Board(display)
        jobs.update(dict.fromkeys(CALL, lambda q: phone(board)[q["do"]](q)))
    if display and over:
        from bar import Bar
        jobs.update(draw=board.draw, wipe=board.wipe, hide=board.hide, show=board.show_again, mark=board.mark, **Bar(board).jobs)
    say({"event": "ready", "problem": "" if display and over else "Nothing can be drawn over the screen, because there is no X11 screen here."})
    threading.Thread(target=listen, args=(jobs,), daemon=True).start()
    GLib.timeout_add_seconds(1, outlive, os.getppid())
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()

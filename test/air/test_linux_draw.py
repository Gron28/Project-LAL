"""The drawing process for Linux without a Linux desktop: what it paints, and how it handles windows, clicks, time limits and pictures of the screen.
GTK and cairo are replaced by small stand-ins that paint real pixels on a pretend screen. The real ones are tried in test/air/linux/live_linux.py."""
import base64
import io
import json
import math
import os
from pathlib import Path
import queue
import struct
import subprocess
import sys
import threading
import time
import types
import unittest
from unittest import mock
import zlib

SOURCE = Path(__file__).resolve().parents[2] / "src"
LINUX = SOURCE / "air" / "desktop" / "linux"
sys.path[:0] = [path for path in (str(SOURCE), str(LINUX)) if path not in sys.path]


# cairo ---------------------------------------------------------------------------------------------------------------------------

class Surface:
    """A picture: blue, green, red and alpha of each pixel, the colours multiplied by alpha."""

    def __init__(self, _, width, height):
        self.width, self.height, self.data = width, height, bytearray(4 * width * height)

    get_width, get_height, get_stride = lambda self: self.width, lambda self: self.height, lambda self: 4 * self.width
    get_data, flush = lambda self: memoryview(self.data), lambda self: None

    def at(self, x, y):
        blue, green, red, alpha = self.data[4 * (y * self.width + x):][:4]
        return red, green, blue, alpha

    def put(self, x, y, colour, replace=False):
        if 0 <= x < self.width and 0 <= y < self.height:
            place, (red, green, blue, alpha) = 4 * (y * self.width + x), colour
            for i, part in enumerate((blue, green, red, alpha)):
                below = 0 if replace else self.data[place + i] * (1 - alpha / 255)
                self.data[place + i] = min(255, round(part + below))

    def write_to_png(self, file):
        rows = b"".join(b"\0" + b"".join(bytes(self.at(x, y)) for x in range(self.width)) for y in range(self.height))
        file.write(png(self.width, self.height, rows))


def png(width, height, rows):
    made = b"\x89PNG\r\n\x1a\n"
    for kind, data in ((b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")):
        made += struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return made


def read_png(data):
    """Only what `png` writes."""
    width, height = struct.unpack(">II", data[16:24])
    rows, made = zlib.decompress(data[data.index(b"IDAT") + 4:-16]), Surface(0, width, height)
    for y in range(height):
        for x in range(width):
            made.put(x, y, rows[y * (4 * width + 1) + 1 + 4 * x:][:4], True)
    return made


class Pattern:
    def __init__(self, colour=None, picture=None, matrix=(1, 1, 0, 0)):
        self.colour, self.picture, self.matrix, self.extend = colour, picture, matrix, ""
    set_filter = lambda self, _: None

    def set_extend(self, extend):
        self.extend = extend

    def at(self, x, y):
        """The colour for a pixel, or None."""
        if self.colour:
            return self.colour
        (across, down, left, top), size = self.matrix, (self.picture.width, self.picture.height)
        x, y = math.floor((x + 0.5 - left) / across), math.floor((y + 0.5 - top) / down)
        if self.extend == "repeat":
            x, y = x % size[0], y % size[1]
        elif self.extend == "pad":
            x, y = max(0, min(size[0] - 1, x)), max(0, min(size[1] - 1, y))
        return self.picture.at(x, y) if 0 <= x < size[0] and 0 <= y < size[1] else None


class Pen:
    """cairo.Context, without soft edges: a pixel gets the colour when its middle lies in the form."""

    def __init__(self, picture):
        self.picture, self.matrix, self.kept, self.parts, self.source = picture, (1, 1, 0, 0), [], [], Pattern((0, 0, 0, 255))
        self.width, self.replace, self.dash, self.free = 2, False, [], None       # free: the box that takes paint, or None for everywhere

    set_antialias = set_line_join = set_line_cap = lambda self, _: None
    new_path = lambda self: self.parts.clear()
    save = lambda self: self.kept.append((self.matrix, self.free))

    def restore(self):
        self.matrix, self.free = self.kept.pop()

    def clip(self):
        """Only for a rectangle."""
        (part,), old = self.parts, self.free or (-math.inf, -math.inf, math.inf, math.inf)
        self.free = max(old[0], part[0][0]), max(old[1], part[0][1]), min(old[2], part[2][0]), min(old[3], part[2][1])
        self.new_path()

    def translate(self, x, y):
        across, down, left, top = self.matrix
        self.matrix = across, down, left + across * x, top + down * y

    def scale(self, x, y):
        across, down, left, top = self.matrix
        self.matrix = across * x, down * y, left, top

    def set_operator(self, operator):
        self.replace = operator == "source"

    def set_dash(self, dash):
        self.dash = dash

    def set_line_width(self, width):
        self.width = width

    def set_source_rgba(self, red, green, blue, alpha):
        self.source = Pattern(tuple(round(255 * alpha * part) for part in (red, green, blue)) + (round(255 * alpha),))

    def set_source_surface(self, picture, x, y):
        across, down, left, top = self.matrix
        self.source = Pattern(None, picture, (across, down, left + across * x, top + down * y))

    def get_source(self):
        return self.source

    # The way

    def point(self, x, y):
        across, down, left, top = self.matrix
        return left + across * x, top + down * y

    def move_to(self, x, y):
        self.parts.append([self.point(x, y)])

    def line_to(self, x, y):
        self.parts[-1].append(self.point(x, y))

    def curve_to(self, *numbers):
        (ax, ay), (bx, by, cx, cy, dx, dy) = self.parts[-1][-1], [v for i in (0, 2, 4) for v in self.point(*numbers[i:i + 2])]
        for i in range(1, 13):
            t = i / 12
            a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
            self.parts[-1].append((a * ax + b * bx + c * cx + d * dx, a * ay + b * by + c * cy + d * dy))

    def arc(self, x, y, r, start, end):
        points = [self.point(x + r * math.cos(start + (end - start) * i / 24), y + r * math.sin(start + (end - start) * i / 24)) for i in range(25)]
        if self.parts:
            self.parts[-1] += points
        else:
            self.parts.append(points)

    def rectangle(self, x, y, w, h):
        self.parts.append([self.point(*p) for p in ((x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y))])

    def close_path(self):
        self.parts[-1].append(self.parts[-1][0])

    def copy_path_flat(self):
        # As cairo does it: a closed way ends with a new beginning at its first point.
        for part in self.parts:
            closed = len(part) > 2 and part[0] == part[-1]
            yield from (("line" if i else "move", point) for i, point in enumerate(part[:-1] if closed else part))
            yield from (("close", ()), ("move", part[0])) if closed else ()

    # The paint

    def colour(self, x, y):
        if self.free and not (self.free[0] <= x + 0.5 < self.free[2] and self.free[1] <= y + 0.5 < self.free[3]):
            return
        colour = self.source.at(x, y)
        if colour:
            self.picture.put(x, y, colour, self.replace)

    def paint(self):
        for y in range(self.picture.height):
            for x in range(self.picture.width):
                self.colour(x, y)

    def fill_preserve(self):
        for y in range(self.picture.height):
            crossings = []
            for part in self.parts:
                for (ax, ay), (bx, by) in zip(part, part[1:] + part[:1]):
                    if (ay <= y + 0.5) != (by <= y + 0.5):
                        crossings.append((ax + (y + 0.5 - ay) * (bx - ax) / (by - ay), 1 if by > ay else -1))
            turns, crossings = 0, sorted(crossings)
            for (left, turn), (right, _) in zip(crossings, crossings[1:]):
                turns += turn
                for x in range(max(0, math.ceil(left - 0.5)), min(self.picture.width, math.ceil(right - 0.5))) if turns else ():
                    self.colour(x, y)

    def fill(self):
        self.fill_preserve()
        self.new_path()

    def stroke(self):
        reach, drawn = self.width / 2, set()
        for part in self.parts:
            for (ax, ay), (bx, by) in zip(part, part[1:]):
                long = (bx - ax) ** 2 + (by - ay) ** 2
                for y in range(max(0, int(min(ay, by) - reach)), min(self.picture.height, int(max(ay, by) + reach) + 1)):
                    for x in range(max(0, int(min(ax, bx) - reach)), min(self.picture.width, int(max(ax, bx) + reach) + 1)):
                        t = max(0, min(1, ((x + 0.5 - ax) * (bx - ax) + (y + 0.5 - ay) * (by - ay)) / long)) if long else 0
                        if math.dist((x + 0.5, y + 0.5), (ax + t * (bx - ax), ay + t * (by - ay))) <= reach:
                            drawn.add((x, y))
        for x, y in drawn:
            self.colour(x, y)
        self.new_path()


class Region:
    def __init__(self, boxes=()):
        self.boxes = list(boxes)

    def __contains__(self, at):
        return any(x <= at[0] < x + w and y <= at[1] < y + h for x, y, w, h in self.boxes)


cairo = types.ModuleType("cairo")
vars(cairo).update(ImageSurface=Surface, Context=Pen, Region=Region, RectangleInt=lambda *box: box, FontOptions=mock.MagicMock, FORMAT_ARGB32=0,
                   OPERATOR_SOURCE="source", OPERATOR_OVER="over", PATH_CLOSE_PATH="close",
                   EXTEND_REPEAT="repeat", EXTEND_PAD="pad", FILTER_NEAREST=0, ANTIALIAS_NONE=0, ANTIALIAS_DEFAULT=1,
                   ANTIALIAS_GRAY=2, HINT_METRICS_OFF=0, LINE_JOIN_ROUND=0, LINE_CAP_BUTT=0, LINE_CAP_ROUND=1)


# Pango: every letter is a block on its line. Signs beyond the usual ones come from another font, whose letters begin higher ------------

class Font:
    def __init__(self, names):
        self.mono, self.bold, self.size = "Mono" in names, False, 0
    set_weight = lambda self, weight: setattr(self, "bold", weight == "bold")
    set_absolute_size = lambda self, size: setattr(self, "size", size / 1024)


class Layout:
    def __init__(self):
        self.font, self.text = None, ""
    get_context = lambda self: mock.MagicMock()
    set_single_paragraph_mode = lambda self, _: None
    set_font_description = lambda self, font: setattr(self, "font", font)

    def set_text(self, text, _):
        if "\0" in text:
            raise ValueError("Pango would take this for the end of the text")
        text.encode()
        self.text = text

    def rise(self):
        return self.font.size * (1.5 if any(ord(c) > 0x2000 for c in self.text) else 1)

    def wide(self):
        return self.font.size * (0.6 if self.font.mono or self.font.bold else 0.5)

    def get_size(self):
        return round(1024 * len(self.text) * self.wide()), round(1024 * (self.rise() + 0.3 * self.font.size))

    def get_baseline(self):
        return round(1024 * self.rise())

    def index_to_pos(self, index):
        return types.SimpleNamespace(x=round(1024 * len(self.text.encode()[:index].decode()) * self.wide()))


def show_layout(pen, layout):
    # The pen stands at the top left corner of the text.
    (x, y), wide = pen.parts[-1][0], layout.wide()
    pen.new_path()
    for i, letter in enumerate(layout.text):
        if letter != " ":
            left, right = x + i * wide, x + (i + 0.8) * wide
            top, foot = y + layout.rise() - 0.7 * layout.font.size, y + layout.rise()
            pen.parts.append([(left, top), (right, top), (right, foot), (left, foot), (left, top)])
    pen.fill()


Pango = types.SimpleNamespace(SCALE=1024, FontDescription=Font, Weight=types.SimpleNamespace(BOLD="bold", NORMAL="normal"))
PangoCairo = types.SimpleNamespace(create_layout=lambda pen: Layout(), context_set_font_options=lambda *_: None, show_layout=show_layout)


# GLib and GTK --------------------------------------------------------------------------------------------------------------------------

class Loop:
    """The main loop. In the tests its time only passes when they say so; run() is for the process and follows the real clock."""
    Error, PRIORITY_DEFAULT = type("GLibError", (Exception,), {}), 0

    def __init__(self):
        self.now, self.timers, self.numbers, self.ready = 100.0, {}, 0, queue.Queue()

    set_prgname = lambda self, name: None
    idle_add = lambda self, what, *data, priority=0: self.ready.put((what, data))
    timeout_add_seconds = lambda self, seconds, what, *data: self.timeout_add(1000 * seconds, what, *data)
    MainLoop = lambda self: types.SimpleNamespace(run=self.run)

    def timeout_add(self, milliseconds, what, *data):
        self.numbers += 1
        self.timers[self.numbers] = self.now + milliseconds / 1000, milliseconds / 1000, what, data
        return self.numbers

    def source_remove(self, number):
        del self.timers[number]             # GLib complains about a source that has ended already, and so does this

    def pass_time(self, seconds):
        end = self.now + seconds
        while due := [(at, number) for number, (at, *_) in self.timers.items() if at <= end + 1e-9]:
            at, number = min(due)
            _, every, what, data = self.timers[number]
            self.now = max(self.now, at)
            if what(*data):
                self.timers[number] = self.now + every, every, what, data
            else:
                self.timers.pop(number, None)
        self.now = max(self.now, end)

    def sleep(self, seconds):
        self.now += seconds                 # what waits like this keeps the loop from doing anything else

    def run(self):
        while True:
            try:
                what, data = self.ready.get(timeout=0.05)
                what(*data)
            except queue.Empty:
                pass


class Screen:
    """The X server with its windows, and a compositor that shows every change a little later."""
    GROUND = (240, 240, 240)

    def __init__(self, monitors, composited=True, late=0.03):
        self.places, self.composited, self.late, self.windows, self.told, self.pointer = monitors, composited, late, [], {}, (5, 5)
        self.areas = []             # the parts of windows that were painted again

    # What GDK offers
    get_default_screen = get_root_window = get_default_seat = get_pointer = lambda self: self
    get_n_monitors, is_composited = lambda self: len(self.places), lambda self: self.composited
    get_position, get_rgba_visual, sync = lambda self: (self, *self.pointer), lambda self: "see-through", lambda self: None
    connect = lambda self, change, what: self.told.setdefault(change, what)

    def get_monitor(self, i):
        x, y, width, height = self.places[i]
        return types.SimpleNamespace(get_geometry=lambda: types.SimpleNamespace(x=x, y=y, width=width, height=height))

    def pixbuf_get_from_window(self, _, x, y, *size):
        return types.SimpleNamespace(get_pixels=lambda: bytes(self.colour(x, y)))

    # What the tests ask
    def shown(self):
        return [w for w in self.windows if w.visible]

    def colour(self, x, y, at_once=False):
        """What the eye sees at a place, or a picture of the screen."""
        found, now = self.GROUND, loop.now - (0 if at_once else self.late)
        for w in self.windows:
            if w.since <= now < w.until and w.x <= x < w.x + w.width and w.y <= y < w.y + w.height:
                inside = x - w.x, y - w.y
                if w.form is None or inside in w.form:
                    red, green, blue, alpha = w.painted().at(*inside)
                    alpha = alpha if self.composited else 255
                    found = tuple(round(part + below * (1 - alpha / 255)) for part, below in zip((red, green, blue), found))
        return found

    def click(self, x, y):
        """The window that gets it, or None when it goes to the program below."""
        for w in reversed(self.shown()):
            if (x - w.x, y - w.y) in w.takes:
                w.told["button-release-event"](w, types.SimpleNamespace(button=1, x=float(x - w.x), y=float(y - w.y)))
                return w


class Window:
    """A Gtk.Window without a frame."""

    def __init__(self, type):
        self.kind, self.told, self.visible, self.since, self.until, self.form, self.picture = type, {}, False, math.inf, math.inf, None, None
        self.takes, self.x, self.y, self.width, self.height = Region([(0, 0, 9999, 9999)]), 0, 0, 1, 1     # without a region it takes every click
        screen.windows.append(self)

    set_type_hint = set_accept_focus = set_app_paintable = set_visual = set_cursor = lambda self, _: None
    get_screen, get_window, get_visible = lambda self: screen, lambda self: self if self.since < math.inf else None, lambda self: self.visible
    connect = lambda self, signal, what: self.told.setdefault(signal, what)
    move = lambda self, x, y: vars(self).update(x=x, y=y)
    resize = lambda self, width, height: vars(self).update(width=width, height=height)
    input_shape_combine_region = lambda self, region: vars(self).update(takes=region)
    shape_combine_region = lambda self, region: vars(self).update(form=region)
    queue_draw = lambda self: vars(self).update(picture=None)

    def queue_draw_area(self, x, y, w, h):
        """Only this part is painted again."""
        old, self.picture = self.picture, None
        if old:
            new, self.picture = self.painted(), old
            for start in range(4 * (y * old.width + x), 4 * ((y + h) * old.width + x), 4 * old.width):
                old.data[start:start + 4 * w] = new.data[start:start + 4 * w]
        screen.areas.append((x, y, w, h))

    def restack(self, _, above):
        screen.windows.remove(self)
        screen.windows.append(self)

    def show(self):
        if not self.visible:
            self.visible, self.since, self.until = True, loop.now, math.inf

    def hide(self):
        if self.visible:
            self.visible, self.until = False, loop.now

    destroy = hide

    def painted(self):
        if not self.picture:
            self.picture = Surface(0, self.width, self.height)
            self.told["draw"](self, Pen(self.picture))
        return self.picture


class Loader:
    """GdkPixbuf.PixbufLoader for the pictures of this file."""

    def write(self, data):
        if not data.startswith(b"\x89PNG"):
            raise Loop.Error("not a picture")
        self.picture = read_png(data)
    close, get_pixbuf = lambda self: None, lambda self: self.picture


def opaque(picture):
    return {(x, y) for y in range(picture.height) for x in range(picture.width) if picture.at(x, y)[3] > 127}


loop, screen = Loop(), None
Gdk = types.SimpleNamespace(Display=types.SimpleNamespace(get_default=lambda: screen), WindowTypeHint=mock.MagicMock(), Cursor=mock.MagicMock(),
                            CursorType=mock.MagicMock(), pixbuf_get_from_window=lambda *a: screen.pixbuf_get_from_window(*a),
                            cairo_region_create_from_surface=opaque, cairo_set_source_pixbuf=lambda pen, *a: pen.set_source_surface(*a),
                            KEY_Return=1, KEY_KP_Enter=2, KEY_ISO_Enter=3, KEY_Escape=4, KEY_Up=5, KEY_Down=6)
settings = types.SimpleNamespace(get_property=lambda name: {"gtk-xft-dpi": 96 * 1024, "gtk-enable-animations": True}[name])
Gtk = types.SimpleNamespace(Window=Window, WindowType=mock.MagicMock(), Settings=types.SimpleNamespace(get_default=lambda: settings))
repository, gi = types.ModuleType("gi.repository"), types.ModuleType("gi")
vars(repository).update(Gdk=Gdk, GLib=loop, Gtk=Gtk, Pango=Pango, PangoCairo=PangoCairo, GdkPixbuf=types.SimpleNamespace(PixbufLoader=Loader))
vars(gi).update(repository=repository, require_version=lambda *_: None, require_foreign=lambda *_: None)

STAND_INS = {"cairo": cairo, "gi": gi, "gi.repository": repository}

# Only here, so that other tests can have stand-ins of their own.
with mock.patch.dict(sys.modules, STAND_INS), mock.patch.dict(os.environ):
    sys.modules.pop("draw", None)
    import draw
    STAND_INS["base"] = draw.base

from air.canvas import shapes, svg          # noqa: E402

RED, BLUE, WHITE = (255, 0, 0), (0, 0, 255), (255, 255, 255)


class Base(unittest.TestCase):
    monitors, composited = [(0, 0, 160, 100), (160, 0, 100, 80)], True

    def setUp(self):
        global screen
        screen, self.said = Screen(self.monitors, self.composited), []
        loop.__init__()
        for patch in (mock.patch.object(draw, "say", self.said.append), mock.patch.object(draw, "log"),
                      mock.patch.object(draw, "time", types.SimpleNamespace(monotonic=lambda: loop.now, sleep=loop.sleep))):
            patch.start()
            self.addCleanup(patch.stop)
        self.board = draw.Board(screen)
        self.jobs = {"draw": self.board.draw, "wipe": self.board.wipe, "hide": self.board.hide, "show": self.board.show_again,
                     "mark": self.board.mark, "measure": draw.measure, "paint": draw.paint}

    def ask(self, what, **data):
        """One request and its answer."""
        self.said.clear()
        draw.take(json.dumps({"n": 1, "do": what, **data}).encode(), self.jobs)
        return next(answer for answer in self.said if "n" in answer)

    def draw(self, layer, *drawn, seconds=0, grow=0):
        answer = self.ask("draw", layer=layer, shapes=drawn, seconds=seconds, grow=grow)
        self.assertTrue(answer["ok"], answer)
        loop.pass_time(0 if grow else 0.1)

    def paint(self, *drawn, size=(60, 40), back="#ffffff"):
        answer = self.ask("paint", shapes=drawn, size=size, back=back)
        self.assertTrue(answer["ok"], answer)
        return read_png(base64.b64decode(answer["picture"]))


class Paint(Base):
    def colours(self, picture, *places):
        return [picture.at(*place)[:3] for place in places]

    def test_boxes_and_ovals(self):
        made = self.paint(shapes.box(10, 5, 30, 20, fill="#ff0000"), shapes.box(42, 5, 16, 16, r=8, fill="#0000ff"),
                          shapes.oval(0, 26, 40, 12, line="#0000ff", width=2))
        self.assertEqual(self.colours(made, (10, 5), (39, 24), (9, 5), (40, 24)), [RED, RED, WHITE, WHITE])
        self.assertEqual(self.colours(made, (42, 5), (57, 5), (57, 20), (50, 5), (50, 12)), [WHITE, WHITE, WHITE, BLUE, BLUE])     # round corners
        self.assertEqual(self.colours(made, (20, 26), (20, 32), (0, 32), (1, 27)), [BLUE, WHITE, BLUE, WHITE])

    def test_a_see_through_colour_mixes_with_the_ground(self):
        made = self.paint(shapes.box(0, 0, 60, 40, fill="#ff000080"))
        self.assertEqual(made.at(5, 5), (255, 127, 127, 255))

    def test_a_sheet_with_a_hole_stays_open_there(self):
        around = [(0, 0), (60, 0), (60, 40), (0, 40), (0, 0)]
        hole = [(20, 10), (20, 30), (40, 30), (40, 10), (20, 10)]
        made = self.paint(shapes.path([*around, *hole, (0, 0)], closed=True, fill="#ff0000"))
        self.assertEqual(self.colours(made, (5, 5), (30, 20), (55, 35)), [RED, WHITE, RED])

    def test_a_smooth_line_is_the_one_that_files_have(self):
        points = [(5, 30), (20, 5), (35, 30), (55, 8)]
        for closed in (False, True):
            parts = draw.curve(points, closed)
            words = "".join("C" + " ".join(f"{svg.number(part[i])} {svg.number(part[i + 1])}" for i in (0, 2, 4)) for part in parts)
            self.assertEqual("M5 30" + words + ("Z" if closed else ""), svg.track(points, closed, True))
        made = self.paint(shapes.path(points, smooth=True, line="#0000ff", width=3))
        self.assertEqual(self.colours(made, (19, 5), (35, 29), (54, 8)), [BLUE] * 3)

    def test_a_closed_line_comes_back_to_its_beginning(self):
        for closed, colour in ((True, BLUE), (False, WHITE)):
            made = self.paint(shapes.path([(5, 5), (50, 5), (50, 35)], closed=closed, line="#0000ff", width=3))
            self.assertEqual(made.at(27, 20)[:3], colour)

    def test_text_stands_where_its_measure_says(self):
        for align, first, last in (("left", 30, 40), ("middle", 20, 30), ("right", 10, 20)):
            made = self.paint(shapes.text(30, 10, "Hi", size=20, color="#0000ff", align=align))
            inked = [x for x in range(60) if made.at(x, 25)[:3] == BLUE]
            self.assertEqual((min(inked), max(inked) // 10 * 10), (first, last), align)

    def test_signs_from_another_font_stand_on_the_same_line(self):
        ends = []
        for words in ("Hi", "H→"):
            made = self.paint(shapes.text(5, 5, words, size=20, color="#0000ff"))
            ends.append(max(y for y in range(40) if made.at(7, y)[:3] == BLUE))
        self.assertEqual(ends[0], ends[1])
        sizes = self.ask("measure", texts=[{"text": "Hi", "size": 20}, {"text": "H→", "size": 20}, {"text": "", "size": 20}])["sizes"]
        self.assertEqual(sizes, [[20, 26], [20, 26], [0, 26]])

    def test_letters_that_nobody_can_write_do_no_harm(self):
        answer = self.ask("measure", texts=[{"text": "a\0b\ud83d", "size": 10}])
        self.assertTrue(answer["ok"], answer)

    def test_a_picture_fills_its_box(self):
        small = Surface(0, 2, 1)
        small.put(0, 0, (*RED, 255))
        small.put(1, 0, (*BLUE, 255))
        file = io.BytesIO()
        small.write_to_png(file)
        made = self.paint(shapes.image(10, 10, 20, 10, base64.b64encode(file.getvalue()).decode()))
        self.assertEqual(self.colours(made, (10, 10), (19, 19), (20, 10), (29, 19), (9, 10), (30, 19)), [RED, RED, BLUE, BLUE, WHITE, WHITE])

    def test_what_cannot_be_drawn_is_refused_and_changes_nothing(self):
        self.draw("card", shapes.box(10, 10, 20, 20, fill="#ff0000"))
        for wrong, words in ((dict(kind="star"), "star"), (shapes.box(1, 1, 9, 9, fill="red"), "red"), (shapes.image(1, 1, 9, 9, "bm8="), "picture")):
            answer = self.ask("draw", layer="card", shapes=[shapes.box(50, 50, 9, 9, fill="#ff0000"), wrong])
            self.assertEqual((answer["ok"], answer["kind"]), (False, "unsupported"))
            self.assertIn(words, answer["error"])
            self.assertEqual(screen.colour(15, 15), RED)
            self.assertEqual(screen.colour(55, 55), screen.GROUND)
            self.draw("other", shapes.box(80, 10, 9, 9, fill="#0000ff"))           # and what comes later works
            self.assertEqual(screen.colour(15, 15), RED)

    def test_lines_that_are_no_requests_get_an_answer(self):
        for line, number, words in ((b'{"n": 5, "do": "draw", ', 5, "JSON"), (b'{"n": 6, "do": "dance"}', 6, "dance")):
            self.said.clear()
            draw.take(line, self.jobs)
            self.assertEqual((self.said[0]["n"], self.said[0]["ok"], self.said[0]["kind"]), (number, False, "unsupported"))
            self.assertIn(words, self.said[0]["error"])


class Windows(Base):
    def test_each_monitor_gets_a_window_as_small_as_its_shapes(self):
        self.draw("marks", shapes.box(20, 30, 40, 10, fill="#ff0000"))
        w, = screen.shown()
        self.assertEqual((w.x, w.y, w.width, w.height), (18, 28, 44, 14))
        self.draw("more", shapes.box(150, 10, 30, 10, fill="#0000ff"))         # over both monitors
        self.assertEqual(sorted((w.x, w.y, w.width, w.height) for w in screen.shown()), [(18, 8, 142, 34), (160, 8, 22, 14)])
        self.assertEqual([screen.colour(*at) for at in ((25, 35), (155, 15), (165, 15), (100, 60))], [RED, BLUE, BLUE, screen.GROUND])

    def test_clicks_go_through_except_on_a_close_button(self):
        self.draw("below", shapes.box(10, 10, 60, 40, fill="#0000ff"), shapes.oval(50, 12, 10, 10, fill="#ffffff", close=True))
        self.draw("card", shapes.box(10, 10, 60, 40, fill="#ff0000"), shapes.oval(50, 12, 10, 10, fill="#ffffff", close=True))
        self.assertIsNone(screen.click(20, 20))
        self.assertIsNone(screen.click(45, 16))
        self.said.clear()
        self.assertIsNotNone(screen.click(55, 17))
        self.assertEqual(self.said, [{"event": "closed", "layer": "card"}])       # the highest one
        loop.pass_time(0.1)
        self.assertEqual(screen.colour(20, 20), BLUE)
        self.draw("mark", shapes.box(40, 5, 30, 30, line="#ff0000"))              # has no button, but lies over one
        self.said.clear()
        screen.click(55, 17)
        closed, = self.said
        self.ask("wipe", layer="mark")
        loop.pass_time(0.1)
        self.assertEqual((closed["layer"], screen.shown()), ("below", []))

    def test_time_limits(self):
        mark = shapes.box(10, 10, 20, 20, fill="#ff0000")
        self.draw("a", mark, seconds=2)
        self.draw("b", shapes.box(80, 10, 20, 20, fill="#0000ff"))
        self.draw("a", mark, seconds=5)                 # the old limit does not count any more
        loop.pass_time(3)
        self.assertEqual(screen.colour(15, 15), RED)
        loop.pass_time(2)
        self.assertEqual((screen.colour(15, 15), screen.colour(85, 15)), (screen.GROUND, BLUE))
        self.draw("c", mark, seconds=1)
        self.assertTrue(self.ask("wipe")["ok"])
        loop.pass_time(2)                               # nothing is left that could fail now
        self.assertEqual((screen.shown(), loop.timers), ([], {}))

    def test_one_layer_goes_and_the_others_stay(self):
        self.draw("a", shapes.box(10, 10, 20, 20, fill="#ff0000"))
        self.draw("b", shapes.box(12, 12, 20, 20, fill="#0000ff"))
        self.ask("wipe", layer="b")
        loop.pass_time(0.1)
        self.assertEqual((screen.colour(15, 15), screen.colour(31, 31)), (RED, screen.GROUND))
        self.ask("draw", layer="a", shapes=[])
        self.assertEqual(screen.shown(), [])

    def test_nothing_blinks_and_nothing_old_shows_at_a_new_place(self):
        self.draw("a", shapes.box(10, 10, 20, 20, fill="#ff0000"))
        first, = screen.shown()
        self.ask("draw", layer="a", shapes=[shapes.box(70, 10, 20, 20, fill="#ff0000")])
        self.assertEqual((first.x, first.visible, len(screen.shown())), (8, True, 2))       # the old one stays until the new one is painted
        loop.pass_time(0.1)
        self.assertEqual((first.visible, len(screen.shown())), (False, 1))
        second, = screen.shown()
        self.draw("a", shapes.box(70, 10, 20, 20, fill="#0000ff"))
        self.assertEqual((screen.shown(), screen.colour(75, 15)), ([second], BLUE))         # the same place: the same window

    def test_other_monitors(self):
        self.draw("a", shapes.box(170, 10, 20, 20, fill="#ff0000"), shapes.box(10, 10, 20, 20, fill="#0000ff"))
        screen.places = screen.places[:1]
        screen.told["monitors-changed"](screen)
        w, = screen.shown()
        self.assertEqual((w.x, screen.colour(15, 15, True)), (8, BLUE))


class Pictures(Base):
    """While a picture of the screen is taken, no drawing is on it."""

    def setUp(self):
        super().setUp()
        self.mark = shapes.box(10, 10, 20, 20, fill="#ff0000")

    def test_the_answer_comes_when_nothing_is_there_any_more(self):
        for late in (0.005, 0.04, 0.12):
            screen.late = late
            self.draw("a", self.mark)
            loop.pass_time(0.2)
            self.assertEqual(screen.colour(15, 15), RED)
            before = loop.now
            self.assertTrue(self.ask("hide")["ok"])
            self.assertEqual(screen.colour(15, 15), screen.GROUND, late)
            self.assertLess(loop.now - before, late + 0.04)                 # and not much later
            self.ask("show")
            loop.pass_time(0.2)
            self.assertEqual(screen.colour(15, 15), RED)

    def test_a_ground_of_the_same_colour_does_not_hold_it_up_for_long(self):
        screen.GROUND = RED
        self.draw("a", self.mark)
        before = loop.now
        self.ask("hide")
        self.assertLess(loop.now - before, 0.3)

    def test_nothing_drawn_costs_nothing(self):
        before = loop.now
        self.ask("hide")
        self.assertEqual(loop.now, before)

    def test_as_many_shows_as_hides(self):
        self.draw("a", self.mark)
        self.ask("hide")
        self.ask("hide")
        self.ask("show")
        self.assertEqual(screen.shown(), [])
        self.ask("show")
        self.assertEqual(len(screen.shown()), 1)

    def test_what_is_drawn_meanwhile_waits(self):
        self.ask("hide")
        self.draw("a", self.mark)
        self.assertEqual(screen.shown(), [])
        self.ask("show")
        loop.pass_time(0.1)
        self.assertEqual(screen.colour(15, 15), RED)

    def test_a_window_that_is_about_to_go_is_hidden_too(self):
        self.draw("a", self.mark)
        self.ask("draw", layer="a", shapes=[shapes.box(70, 10, 20, 20, fill="#ff0000")])
        self.ask("hide")
        self.assertEqual((screen.colour(15, 15), screen.colour(75, 15), screen.shown()), (screen.GROUND, screen.GROUND, []))

    def test_drawings_come_back_when_nobody_asks_for_them(self):
        self.draw("a", self.mark)
        self.ask("hide")
        loop.pass_time(2.5)
        self.assertEqual(screen.shown(), [])
        loop.pass_time(1)
        self.assertEqual(screen.colour(15, 15), RED)
        self.ask("show")                            # too late, and harmless
        self.ask("hide")
        self.draw("b", self.mark)
        self.assertEqual(screen.shown(), [])


class Ring(Base):
    def middle(self):
        w, = screen.shown()
        return w.x + w.width / 2, w.y + w.height / 2

    def test_it_glides_to_the_press_and_goes(self):
        screen.pointer = 30, 60
        self.ask("mark", x=100, y=40)
        self.assertEqual(self.middle(), (30, 60))
        loop.pass_time(0.07)
        x, y = self.middle()
        self.assertTrue(30 < x < 100 and 40 < y < 60)
        loop.pass_time(0.2)
        self.assertEqual(self.middle(), (100, 40))
        self.assertIsNone(screen.click(100, 40))
        self.assertGreater(screen.colour(100, 40 + 11)[2], 200)             # the line of the ring, and its middle is free
        self.assertEqual(screen.colour(100, 40), screen.GROUND)
        self.ask("mark", x=50, y=50)                # the next press begins where the ring is
        self.assertEqual(self.middle(), (100, 40))
        loop.pass_time(1.2)
        self.assertEqual((screen.shown(), loop.timers), ([], {}))

    def test_it_is_not_in_a_picture(self):
        self.ask("mark", x=100, y=40)
        loop.pass_time(0.3)
        self.ask("hide")
        self.assertEqual((screen.shown(), screen.colour(100, 51)), ([], screen.GROUND))
        self.ask("mark", x=50, y=40)
        self.assertEqual(screen.shown(), [])
        self.ask("show")
        loop.pass_time(0.5)
        self.assertEqual(screen.shown(), [])


class Growing(Base):
    """Shapes that appear as if a hand made them."""

    def row(self, y, left=0, right=160, colour=RED):
        """The places in a row that have this colour."""
        return [x for x in range(left, right) if screen.colour(x, y, True) == colour]

    def test_a_line_is_drawn_along_its_length(self):
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), grow=2)
        reached = []
        for _ in range(4):
            loop.pass_time(0.5)
            reached.append(max(self.row(20), default=0))
        self.assertEqual(reached, sorted(set(reached)))
        self.assertAlmostEqual(reached[1], 60, delta=5)                 # half of the time, half of the way
        self.assertAlmostEqual(reached[-1], 111, delta=1)
        self.assertLess(max(w for _, _, w, _ in screen.areas[1:-1]), 20)            # only where the pen is
        loop.pass_time(0.1)
        painted = len(screen.areas)
        loop.pass_time(1)
        self.assertEqual((len(screen.areas), loop.timers), (painted, {}))           # and then it rests

    def test_another_time_for_what_grows_does_not_finish_it(self):
        line = shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4)
        self.draw("a", line, seconds=1, grow=2)
        loop.pass_time(1)
        half = max(self.row(20))
        self.ask("draw", layer="a", shapes=[line], seconds=5, stay=True)
        self.assertAlmostEqual(max(self.row(20)), half, delta=6)
        loop.pass_time(1.2)
        self.assertAlmostEqual(max(self.row(20)), 111, delta=1)
        self.ask("draw", layer="a", shapes=[line], seconds=2, stay=True)        # and once more when it is finished
        loop.pass_time(1.5)
        self.assertTrue(self.row(20))
        loop.pass_time(0.7)
        self.assertEqual((screen.shown(), loop.timers), ([], {}))

    def test_one_after_the_other_each_in_a_time_that_fits_its_length(self):
        self.draw("a", shapes.path([(10, 10), (40, 10)], line="#ff0000", width=2), shapes.box(60, 5, 20, 20, fill="#0000ff"),
                  shapes.path([(10, 40), (100, 40)], line="#ff0000", width=2), grow=4)
        loop.pass_time(0.9)
        self.assertEqual((bool(self.row(10)), screen.colour(70, 15, True), self.row(40)), (True, screen.GROUND, []))
        loop.pass_time(0.2)
        self.assertEqual((max(self.row(10)), screen.colour(70, 15, True)), (40, BLUE))        # a fill is there at once when its turn comes
        self.assertLess(max(self.row(40), default=0), 20)
        loop.pass_time(3)
        self.assertEqual(max(self.row(40)), 100)

    def test_the_outline_of_a_box_and_of_an_oval(self):
        for shape in (shapes.box(20, 20, 60, 40, fill="#0000ff", line="#ff0000", width=4),
                      shapes.box(20, 20, 60, 40, r=10, fill="#0000ff", line="#ff0000", width=4),
                      shapes.oval(20, 20, 60, 40, fill="#0000ff", line="#ff0000", width=4)):
            self.draw("a", shape, grow=1)
            loop.pass_time(0.5)
            self.assertEqual(screen.colour(50, 40, True), BLUE)
            half = sum(screen.colour(x, y, True) == RED for x in range(17, 84) for y in range(17, 64))
            loop.pass_time(0.6)
            whole = sum(screen.colour(x, y, True) == RED for x in range(17, 84) for y in range(17, 64))
            self.assertAlmostEqual(half / whole, 0.5, delta=0.1)
            grown = [screen.colour(x, y, True) for x in range(90) for y in range(70)]
            self.ask("wipe")
            self.draw("a", shape)
            self.assertEqual([screen.colour(x, y, True) for x in range(90) for y in range(70)], grown)
            self.ask("wipe")

    def test_a_text_comes_letter_by_letter_with_a_dot_behind_it(self):
        for align, x in (("left", 10), ("middle", 60), ("right", 110)):
            text = shapes.text(x, 20, "abcde fghi", size=20, color="#ff0000", align=align)         # each letter is 10 wide and inked for 8
            self.draw("a", text, grow=2)
            loop.pass_time(0.75)                                        # three letters
            self.assertEqual(self.row(28), [x for i in range(3) for x in range(10 + 10 * i, 18 + 10 * i)], align)       # above the dot
            dot = [x for x in self.row(35) if x >= 40]
            self.assertTrue(40 < min(dot) and 7 <= len(dot) <= 10, dot)
            self.assertEqual({y for y in range(20, 50) if screen.colour(dot[4], y, True) == RED}, set(range(30, 40)))       # as high as small ones
            loop.pass_time(1.4)
            self.assertEqual(self.row(35), self.row(28), "the dot is gone")
            self.assertEqual(len(self.row(28)), 72)
            self.ask("wipe")

    def test_no_letter_is_painted_when_none_has_come(self):
        self.draw("a", shapes.text(10, 20, "abc", size=20, color="#ff0000"), grow=30)
        loop.pass_time(1)
        painted = len(screen.areas)
        loop.pass_time(5)
        self.assertEqual(len(screen.areas), painted)

    def test_signs_that_belong_to_a_letter_come_with_it(self):
        self.assertEqual(draw.ends_of({"kind": "text", "text": "man\u0303a", "size": 20}), [10, 20, 40, 50])
        self.assertEqual(draw.ends_of({"kind": "text", "text": "", "size": 20}), [])

    def test_the_time_it_stays_counts_from_the_end(self):
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), seconds=1, grow=2)
        loop.pass_time(2.8)
        self.assertTrue(self.row(20))
        loop.pass_time(0.5)
        self.assertEqual((screen.shown(), loop.timers), ([], {}))

    def test_a_new_drawing_takes_its_place(self):
        line = shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4)
        self.draw("a", line, grow=20)
        loop.pass_time(1)
        self.draw("a", line)
        self.assertEqual((max(self.row(20)), loop.timers), (111, {}))
        self.draw("a", line, grow=2)                                    # and the same once more by hand
        self.assertEqual(self.row(20), [])
        self.ask("wipe")
        loop.pass_time(0.1)
        self.assertEqual((screen.shown(), loop.timers), ([], {}))

    def test_what_lies_above_and_below_stays(self):
        self.draw("below", shapes.box(0, 10, 120, 30, fill="#0000ff"))
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), grow=1)
        self.draw("above", shapes.box(50, 15, 10, 10, fill="#ffffff"))
        loop.pass_time(0.75)
        self.assertEqual([screen.colour(x, 20, True) for x in (30, 55, 70, 109)], [RED, WHITE, RED, BLUE])
        loop.pass_time(0.5)
        self.assertEqual([screen.colour(x, 20, True) for x in (30, 55, 70, 109)], [RED, WHITE, RED, RED])

    def test_without_animations_everything_is_there_at_once(self):
        with mock.patch.object(settings, "get_property", lambda name: {"gtk-enable-animations": False}[name]):
            self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), seconds=1, grow=5)
        self.assertEqual(max(self.row(20)), 111)
        loop.pass_time(1.1)
        self.assertEqual(screen.shown(), [])

    def test_only_fills_need_no_time(self):
        self.draw("a", shapes.box(10, 10, 20, 20, fill="#ff0000"), grow=5)
        self.assertEqual((screen.colour(15, 15, True), loop.timers), (RED, {}))

    def test_a_button_takes_clicks_when_its_turn_has_come(self):
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), shapes.oval(50, 40, 10, 10, fill="#0000ff", close=True),
                  shapes.path([(10, 70), (110, 70)], line="#ff0000", width=4), grow=2)
        loop.pass_time(0.5)
        self.assertIsNone(screen.click(55, 45))
        loop.pass_time(0.7)
        self.said.clear()
        self.assertIsNotNone(screen.click(55, 45))
        self.assertEqual(self.said, [{"event": "closed", "layer": "a"}])

    def test_pictures_of_the_screen_meanwhile(self):
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), seconds=1, grow=1)
        loop.pass_time(0.3)
        self.ask("hide")
        loop.pass_time(0.4)
        self.assertEqual((screen.shown(), self.row(20)), ([], []))
        self.ask("show")
        now = max(self.row(20))
        self.assertTrue(70 < now < 105, now)                            # it went on
        self.ask("hide")
        loop.pass_time(0.6)
        self.ask("show")
        self.assertEqual(max(self.row(20)), 111)
        loop.pass_time(1)
        self.assertEqual((screen.shown(), loop.timers), ([], {}))

    def test_an_error_shows_everything(self):
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), grow=5)
        with mock.patch.object(draw.Easel, "go", side_effect=ValueError("no")):
            loop.pass_time(0.1)
        self.assertEqual((max(self.row(20)), loop.timers), (111, {}))


class NoCompositor(Base):
    """Nothing can be see-through there, so a window has the form of what is drawn."""
    composited = False

    def test_only_what_is_drawn_covers_the_screen(self):
        self.draw("a", shapes.box(10, 10, 60, 40, line="#ff0000", width=4), shapes.box(80, 10, 20, 20, fill="#0b0f1a0d"))
        self.assertEqual([screen.colour(*at) for at in ((10, 30), (40, 30), (90, 20))], [RED, screen.GROUND, screen.GROUND])
        self.assertIsNone(screen.click(10, 30))

    def test_a_darkened_screen_can_still_be_read(self):
        around, hole = [(0, 0), (160, 0), (160, 100), (0, 100), (0, 0)], [(20, 20), (20, 60), (60, 60), (60, 20), (20, 20)]
        night = shapes.path([*around, *hole, (0, 0)], closed=True, fill="#0b0f1736")
        self.draw("a", night, night, night)
        dark = sum(screen.colour(100, y) != screen.GROUND for y in range(100))
        self.assertTrue(10 <= dark <= 30, dark)
        self.assertEqual({screen.colour(40, y) for y in range(22, 58)}, {screen.GROUND})

    def test_a_hand_draws_there_too(self):
        self.draw("a", shapes.path([(10, 20), (110, 20)], line="#ff0000", width=4), grow=1)
        loop.pass_time(0.5)
        self.assertEqual([screen.colour(x, 20, True) for x in (30, 100)], [RED, screen.GROUND])
        loop.pass_time(0.6)
        self.assertEqual(screen.colour(100, 20, True), RED)

    def test_a_compositor_that_comes_later_is_used(self):
        self.draw("a", shapes.box(10, 10, 20, 20, fill="#ff000080"))
        screen.composited = True
        screen.told["composited-changed"](screen)
        w, = screen.shown()
        self.assertEqual((w.form, screen.colour(15, 15, True)), (None, (248, 120, 120)))


class Process(unittest.TestCase):
    """draw.py as a program, with the stand-ins for GTK."""

    def start(self, code="pass", **more):
        program = (f"import sys; sys.path.insert(0, {str(Path(__file__).parent)!r}); import test_linux_draw as t; "
                   f"sys.modules.update(t.STAND_INS); t.screen = t.Screen([(0, 0, 160, 100)]); {code}; t.draw.main()")
        process = subprocess.Popen([sys.executable, "-c", program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   env={**os.environ, "XDG_SESSION_TYPE": "x11", **more})
        self.lines = lines = queue.Queue()
        listener = threading.Thread(target=lambda: [lines.put(json.loads(line)) for line in process.stdout])
        listener.start()

        def clean_up():
            if process.poll() is None:
                process.kill()
            process.wait()
            listener.join()
            for pipe in (process.stdin, process.stdout, process.stderr):
                pipe.close()
        self.addCleanup(clean_up)
        return process, lines.get(timeout=10)

    def ask(self, process, line):
        process.stdin.write(line if isinstance(line, bytes) else json.dumps(line).encode() + b"\n")
        process.stdin.flush()
        return self.lines.get(timeout=10)

    def end(self, process):
        start = time.monotonic()
        process.stdin.close()
        process.wait(5)
        return time.monotonic() - start

    def test_it_greets_answers_and_ends_with_its_input(self):
        process, ready = self.start()
        self.assertEqual(ready, {"event": "ready", "problem": ""})
        self.assertEqual(self.ask(process, {"n": 7, "do": "measure", "texts": [{"text": "año", "size": 10}]}),
                         {"n": 7, "ok": True, "sizes": [[15, 13]]})
        self.assertFalse(self.ask(process, b'{"n": 8, "do":\n')["ok"])
        self.assertEqual(self.ask(process, {"n": "hide 1", "do": "hide"}), {"n": "hide 1", "ok": True})
        self.assertTrue(self.ask(process, {"n": 9, "do": "draw", "layer": "a", "shapes": [shapes.box(1, 1, 9, 9, fill="#ff0000")]})["ok"])
        self.assertLess(self.end(process), 2)

    def test_it_ends_also_while_gtk_hangs(self):
        process, _ = self.start("t.loop.run = lambda: t.time.sleep(60)")
        self.assertLess(self.end(process), 2)

    def test_without_a_screen_it_still_measures_and_paints(self):
        window = 't.draw.phone = lambda board: {"call line": lambda q: {"shown": q["text"]}}'
        for code, session in (("t.screen = None", "x11"), (window, "wayland")):
            process, ready = self.start(code, XDG_SESSION_TYPE=session)
            self.assertIn("no X11 screen", ready["problem"])
            self.assertEqual(self.ask(process, {"n": 1, "do": "draw", "layer": "a", "shapes": []})["kind"], "unsupported")
            self.assertTrue(self.ask(process, {"n": 2, "do": "paint", "size": [4, 4], "shapes": []})["picture"])
            line = self.ask(process, {"n": 3, "do": "call line", "number": 1, "who": "you", "text": "Hello"})
            self.assertEqual(line.get("shown"), "Hello" if session == "wayland" else None, "XWayland shows the window of a call")
            self.assertEqual("no XWayland" in line.get("error", ""), session == "x11")
            self.end(process)

    def test_a_missing_package_is_named(self):
        with mock.patch.object(draw, "MISSING", "Something is missing."), mock.patch.object(draw, "say") as say, mock.patch.object(draw.os, "dup2"), \
                mock.patch.object(draw.os, "fdopen"), mock.patch.object(draw.os, "dup"), mock.patch.object(draw.base, "output", []):
            draw.main()
        say.assert_called_once_with({"event": "ready", "problem": "Something is missing."})

    def test_it_ends_when_the_helper_is_gone(self):
        with mock.patch.object(draw.os, "_exit") as end, mock.patch.object(draw.os, "getppid", lambda: 1):
            self.assertTrue(draw.outlive(1))
            end.assert_not_called()
            draw.outlive(4711)
        end.assert_called_once_with(0)


if __name__ == "__main__":
    unittest.main()

"""Writing and drawing over the screen while the model talks: a note beside what it means, a circle around it, or a whole explanation on a sheet.

The model says what stands where, in a few kinds of items; how that looks, and what can be read on which ground, is decided here. Nothing in here
knows a subject. The shapes are those of canvas/shapes.py, and the helper lets them grow as if a hand made them (Desktop.draw).

Each call is a layer of its own, so that what stands there already does not grow once more when something is added.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re
import threading
import time

from ..basics import Stopped
from ..canvas import shapes
from ..canvas.blocks import runs
from ..canvas.paper import WORD, Ruler, grown
from ..desktop.port import Refused
from .kinds import Answer
from .tools import Tool, Wrong

LAYER = "board"
YELLOW, LIME, GREEN, INK, WHITE = "#E2CF00", "#AEB421", "#648D50", "#1B1E1C", "#FFFFFF"
GLASS, CLEAR = "#FCFDF6", "F2"          # light glass, and how much of it is there
NAMES = {"yellow": YELLOW, "lime": LIME, "green": GREEN, "orange": "#F08A24", "red": "#DE4B43", "pink": "#E0669F", "purple": "#7E62D6",
         "blue": "#3B82DC", "teal": "#1F9C97", "brown": "#8C6239", "gray": "#7D827F", "grey": "#7D827F", "black": INK, "white": WHITE}
SIZES = {"small": 14, "normal": 17, "large": 24, "title": 32}           # letters, in pixels of a screen at 100 %
LEAST = 11                      # the smallest letters, when a text has to fit into its box
LEAD = 1.36                     # from one line to the next, by the size of the letters
WIDE = 310                      # a note is about so wide before its text wraps: some 38 letters
LINE, SHAPE, EDGE = 4, 3, 1     # the width of a line, of the outline of a shape with a text, and of the dark edge on both sides of it
ROOM = 6                        # between a shape and a line that ends at it
SPEED, QUICK, SLOW = 1500, 0.4, 5.0     # pixels a second of the pen: a sentence in a second and a half; a whole drawing takes at least and at most
READS = 12                      # letters a second that somebody reads who also listens
SHORT, LONG, MOST = 12, 90, 600         # seconds that a drawing stays when nobody says how long, and the longest that can be said
MANY, POINTS = 80, 400          # items of one call, places of one line
FAINT = 0.05                    # so much beyond the edge of the picture is taken for the edge

KINDS = {"note": "at", "text": "", "box": "region", "circle": "region", "line": "points", "arrow": "points", "path": "points",
         "highlight": "region"}

ABOUT = """Writes and draws over whatever is on the screen, in no program: nothing is changed or saved, and clicks go through it. To point at \
something, underline it, leave a note beside it, or explain with a drawing. The items appear in their order as if a hand made them, while you go on \
talking. Pictures of the screen do not show them, and no screenshot is needed to check: the answer tells what stands where.
Places are written as for `computer`. A region is two corners.
note {at, text}: a small box as large as its text; at is its upper left corner. Put it beside what it is about, not on it.
text {at or region, text}: words alone, or in the middle of a region.
box, circle {region}: a frame around what is there. With text (in its middle) or fill it is a shape of that size.
line, arrow {points}: from, to, or several; text stands at its middle. An end inside a shape with text or fill stops at its edge.
path {points, smooth, closed, fill}: drawn freely.
highlight {region}: see-through yellow.
Texts wrap and shrink to fit. An explanation: first a large box with fill white as its sheet, then a title, boxes with few words, and arrows between \
them, with room around each."""


class Board:
    """`box` is the Toolbox: its device has the picture that the places belong to, and its stop counts here, too."""

    def __init__(self, box):
        self.box, self.sheets, self.turn = box, [], threading.Lock()

    def tool(self):
        spot = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
        colour = {"type": "string"}
        item = {"kind": {"type": "string", "enum": list(KINDS)}, "at": spot,
                "region": {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4},
                "points": {"type": "array", "items": spot, "minItems": 2, "maxItems": POINTS}, "text": {"type": "string"},
                "color": {**colour, "description": f"{', '.join(name for name in NAMES if name != 'grey')}, also with light or dark before it, "
                                                   "or #rrggbb"},
                "fill": colour, "size": {"type": "string", "enum": list(SIZES)}, "smooth": {"type": "boolean"}, "closed": {"type": "boolean"}}
        return Tool("draw_on_screen", ABOUT, {"type": "object", "properties": {
            "items": {"type": "array", "maxItems": MANY, "items": {"type": "object", "properties": item, "required": ["kind"]}},
            "clear": {"type": "boolean", "description": "takes away what was drawn before; alone, nothing new comes"},
            "seconds": {"type": "number", "minimum": 1, "maximum": MOST, "description": "how long it stays; without it, long enough to read"}}},
            self.run)

    def run(self, given):
        box, items, clear = self.box, given.get("items") or [], given.get("clear")
        desk, era = box.device.desk, box.now[0]
        if not items and not clear:
            raise Wrong("there are no items to draw")
        if not items:
            self.wipe()
            return "What was drawn is gone."
        if "draw" not in desk.able:
            raise Wrong("nothing can be drawn over this screen")
        seen = box.device.shot
        if not (seen and seen.picture):
            before = dict(box.known)
            return Answer(["Nothing was drawn: there was no picture yet that the places could belong to. Here it is.",
                           *box._scene(box._look(), None, before)])
        scale = self._scale(seen.area)
        with self.turn:
            there = [] if clear else [one for one in self._there() if one.area == tuple(seen.area)]     # nothing of it lies on another monitor
        ruler = Ruler(desk.measure, scale)
        sketch = Sketch(ruler, tuple(v / scale for v in seen.area), [one for sheet in there for one in sheet.grounds],
                        [one for sheet in there for one in sheet.notes])
        sketch.take([self._read(number, one, seen, scale, sketch) for number, one in enumerate(items, 1)])
        grow = min(SLOW, max(QUICK, sum(pen(shape, ruler) for shape in sketch.shapes) / SPEED))
        letters = sum(len(one.get("text") or "") for one in items)
        seconds = given.get("seconds") or min(LONG, max(SHORT, 8 + letters / READS + 1.5 * len(items)))
        box._clear()
        with self.turn:
            if clear:
                self._wipe(self.sheets)
            self._show(Sheet(self._name(), grown(sketch.shapes, scale), sketch.grounds[sketch.old:], sketch.notes[sketch.earlier:],
                             time.monotonic() + grow + seconds, era, tuple(seen.area)), seconds, grow)
            if not box._mine(era):              # the stop came while it was handed over, so nobody else takes it away
                self._wipe([sheet for sheet in self.sheets if sheet.era == era])
                raise Stopped()
        return self._answer(sketch, seen, scale, seconds)

    # What stands there ------------------------------------------------------------------------------------------------------

    def _there(self):
        """The sheets that are still to be seen. The helper takes each away when its time is over."""
        now = time.monotonic()
        self.sheets = [sheet for sheet in self.sheets if sheet.until > now + 0.3]
        return self.sheets

    def _name(self):
        taken = [sheet.number for sheet in self._there()]
        return f"{LAYER} {max(taken) + 1}" if taken else LAYER

    def _show(self, sheet, seconds, grow):
        """What is there already stays as long as what is added to it: it belongs to the same explanation."""
        desk = self.box.device.desk
        for old in self._there():
            if old.until < sheet.until:
                old.until = sheet.until
                desk.draw(old.name, old.shapes, seconds=round(sheet.until - time.monotonic(), 2), stay=True)
        self.sheets.append(sheet)               # before it is drawn: when the helper does not answer in time, it may stand there all the same
        try:
            desk.draw(sheet.name, sheet.shapes, seconds=round(seconds, 2), grow=round(grow, 2))
        except Refused as refused:
            if refused.kind != "timeout":
                self.sheets.remove(sheet)
            raise

    def _wipe(self, sheets):
        desk, wrong = self.box.device.desk, None
        for sheet in list(sheets):
            self.sheets.remove(sheet)
            try:
                if desk:
                    desk.wipe(sheet.name)
            except Refused as refused:
                if refused.kind != "timeout":           # one that is late is still done, and the others must go all the same
                    wrong = refused
        if wrong:
            raise wrong

    def wipe(self, before=None):
        """Takes away everything, or what was drawn before this stop was counted."""
        with self.turn:
            self._wipe([sheet for sheet in self._there() if before is None or sheet.era < before])

    def leave(self):
        """The owner stopped everything, or the call is over. From any thread; whoever stops does not wait for the helper."""
        if not self.sheets:
            return
        before = self.box.era + 1 if self.box.open else self.box.era        # after a stop the next request may draw before this is done

        def go():
            try:
                self.wipe(before)
            except Exception as error:          # the helper may have ended, and its drawings with it
                self.box.log(f"board: {type(error).__name__}")
        threading.Thread(target=go, daemon=True, name="core board").start()

    # What the model wrote ---------------------------------------------------------------------------------------------------

    def _scale(self, area):
        """Of the monitor in the picture."""
        same = next((one for one in self.box.device.screens or self.box.device.desk.screens() if tuple(one["box"]) == tuple(area)), {})
        return float(same.get("scale") or 1)

    def _read(self, number, one, seen, scale, sketch):
        """An Item in pixels of a screen at 100 %."""
        kind = one["kind"]
        need = KINDS[kind]
        if kind in ("note", "text") and not (one.get("text") or "").strip():
            raise Wrong(f"item {number} ({kind}) has no text")
        if need == "at" and "at" not in one and "region" in one:
            one = {**one, "at": one["region"][:2]}
        if need and need not in one or not need and "at" not in one and "region" not in one:
            raise Wrong(f"item {number} ({kind}) needs {need or 'at or region'}")
        try:
            place = lambda pair: tuple(v / scale for v in seen.desktop(*self.box.profile.place(self._inside(pair, seen.size), seen.size)))
            at = place(one["at"]) if "at" in one else None
            region = None
            if "region" in one:
                (a, b), (c, d) = place(one["region"][:2]), place(one["region"][2:])
                region = min(a, c), min(b, d), max(4, abs(c - a)), max(4, abs(d - b))
            points = [place(pair) for pair in one.get("points") or ()]
        except ValueError as problem:
            raise Wrong(f"item {number} ({kind}): {problem}") from None
        words = re.sub(r"[\x00-\x09\x0b-\x1f\u200e\u200f\u202a-\u202e\u2066-\u2069]", " ", one.get("text") or "").strip()
        return Item(kind, at, region, points, words, sketch.colour(one.get("color")), sketch.colour(one.get("fill")), one.get("size", ""),
                    bool(one.get("smooth")), bool(one.get("closed")))

    def _inside(self, pair, size):
        """A place just beyond the edge of the picture is on the edge. One that is far away was counted in another way, and is told."""
        most = [1000, 1000] if self.box.profile.places == "thousand" else [size[0] - 1, size[1] - 1][::-1 if self.box.profile.y_first else 1]
        return [min(end, max(0, v)) if -FAINT * end <= v <= (1 + FAINT) * end else v for v, end in zip(pair, most)]

    def _answer(self, sketch, seen, scale, seconds):
        """One line: of notes and texts the model does not know the size, so it gets their places; the others are only counted."""
        placed, counted = [], {}
        for kind, box in sketch.told:
            where = box and len(placed) < 8 and self.box._box(tuple(round(v * scale) for v in box), seen)
            if where:
                placed.append(f"{kind} {where}")
            else:
                counted[kind] = counted.get(kind, 0) + 1
        parts = placed + [kind if many == 1 else f"{many} {kind}{'es' if kind[-1] == 'x' else 's'}" for kind, many in counted.items()]
        return " ".join([f"Drawn: {', '.join(parts)}. It stays for {round(seconds)} seconds.", *dict.fromkeys(sketch.remarks)])


@dataclass
class Sheet:
    """What one call has drawn, in pixels of the desktop. `grounds` and `notes` are for what is added later, in those of a screen at 100 %."""
    name: str
    shapes: list
    grounds: list
    notes: list
    until: float
    era: int            # of the Toolbox, which counts the stops
    area: tuple = ()    # the monitor it was drawn on

    @property
    def number(self):
        return int(self.name[len(LAYER):] or 1)


@dataclass
class Item:
    kind: str
    at: tuple | None = None
    region: tuple | None = None         # x, y, width, height
    points: list = field(default_factory=list)
    words: str = ""
    colour: str = ""
    fill: str = ""
    size: str = ""
    smooth: bool = False
    closed: bool = False

    @property
    def solid(self):
        """Whether it is a thing of its own, at which a line ends, and no frame around something else."""
        return self.kind == "note" or self.kind in ("box", "circle") and bool(self.words or self.fill)


class Sketch:
    """The items of one call as shapes, in pixels of a screen at 100 %. `area` is the monitor. `grounds`: [(box, colour)] of what is filled, the
    lowest first; `notes`: the boxes of the notes. Both begin with what stood there before."""

    def __init__(self, ruler, area, grounds=(), notes=()):
        self.ruler, self.area, self.grounds, self.notes = ruler, area, list(grounds), list(notes)
        self.old, self.earlier = len(self.grounds), len(self.notes)
        self.edge = max(1, round(EDGE * ruler.scale)) / ruler.scale         # whole pixels: straight lines stay sharp
        self.shapes, self.nodes, self.ways, self.told, self.remarks = [], [], [], [], []

    def take(self, items):
        laid = {}
        for number, item in enumerate(items):           # a line may be written before the shapes that it joins
            if item.kind == "note":
                laid[number] = item.region, *_ = self._note(item)
            if item.solid and not self._is_sheet(item):
                self.nodes.append(item)
        for number, item in enumerate(items):
            {"note": lambda one: self.note(one, *laid[number][1:]), "text": self.text, "box": self.shape, "circle": self.shape, "line": self.line,
             "arrow": self.line, "path": self.path, "highlight": self.highlight}[item.kind](item)

    @staticmethod
    def _is_sheet(item):
        """A large ground without words is what the others stand on, and no line ends at it."""
        return item.kind == "box" and not item.words and item.region[2] > 360 and item.region[3] > 220

    # Colours ----------------------------------------------------------------------------------------------------------------

    def colour(self, name):
        """“#rrggbb” from what the model wrote, or "" for none."""
        words = str(name or "").strip().lower()
        if words in ("", "none", "transparent"):
            return ""
        if found := re.fullmatch(r"#?([0-9a-f]{3}|[0-9a-f]{6})(?:[0-9a-f]{2})?", words):
            return "#" + (found[1] if len(found[1]) == 6 else "".join(2 * sign for sign in found[1])).upper()
        tone, _, rest = words.replace("-", " ").rpartition(" ")
        if rest in NAMES and tone in ("", "light", "pale", "dark"):
            return mixed(NAMES[rest], WHITE, 0.78) if tone in ("light", "pale") else mixed(NAMES[rest], INK, 0.45) if tone else NAMES[rest]
        self.remarks.append(f"There is no colour “{words[:30]}”, so the usual one was taken.")
        return ""

    def under(self, box):
        """(box, colour) of the ground that a thing lies on, or None: then there is a program behind it, of any colour."""
        x, y, w, h = box
        for ground, colour in reversed(self.grounds):
            left, top, wide, tall = ground
            if left - 1 <= x and top - 1 <= y and x + w <= left + wide + 1 and y + h <= top + tall + 1:
                return ground, colour
            if x < left + wide and left < x + w and y < top + tall and top < y + h:
                return None                 # half on this one, half beside it
        return None

    # Words ------------------------------------------------------------------------------------------------------------------

    def lines(self, words, width, size, bold=False):
        """The text in lines that fit. A line break of the model stays."""
        made = []
        for part in words.split("\n"):
            made += self.ruler.wrap([(text, strong or bold, False) for text, strong, _ in runs(part)], width, size) or [[]]
        return made

    def write(self, lines, x, y, width, size, colour, middle=False):
        lead = size * LEAD
        for number, line in enumerate(lines):
            left = x + (width - self.ruler.reach([line], size)) / 2 if middle and line else x
            self.shapes += self.ruler.write(line, left, y + lead * number + (lead - self.ruler.tall(size)) / 2, size, colour)

    def fitted(self, words, width, tall, size, bold, whole=0):
        """(lines, size): smaller letters rather than words that are cut in two, or that stand over the edge. What does not even fit into the `whole`
        height is left out, and told."""
        first = size
        while True:
            lines = self.lines(words, width, size, bold)
            longest = self.ruler.widest([one for one in WORD.findall(words.replace("*", " ")) if one.strip()], size, bold)
            if longest <= width and len(lines) * size * LEAD <= tall + 1:
                return lines, size
            if size <= LEAST:
                self.remarks.append("Not all of the text fits into its shape.")
                return lines[:max(1, int((max(tall, whole) + 1) // (size * LEAD)))], size
            size = max(LEAST, size - (1 if first < 24 else 2))

    def inside(self, item, box, ground, whole=0):
        """The words of a shape, in its middle. `whole`: its height with its edge."""
        x, y, w, h = box
        bold = item.size == "title"
        lines, size = self.fitted(item.words, max(20, w), max(12, h), SIZES[item.size or "normal"], bold, whole)
        self.write(lines, x, y + (h - len(lines) * size * LEAD) / 2, w, size, readable(INK, ground), middle=True)

    def _note(self, item):
        """((x, y, width, height), its lines, the size of its letters). It stays on the monitor and beside other notes."""
        left, top, wide, tall = self.area
        size, bold = SIZES[item.size or "normal"], item.size == "title"
        width = min(WIDE * max(1, size / 17), wide - 60)
        lines = self.lines(item.words, width, size, bold)
        if len(lines) > 9:                      # rather wide than high
            width = min(1.6 * width, wide - 60)
            lines = self.lines(item.words, width, size, bold)
        if len(lines) * size * LEAD > tall - 60:
            lines, size = self.fitted(item.words, width, tall - 60, size, bold)
        w, h = math.ceil(self.ruler.reach(lines, size) + 30), math.ceil(len(lines) * size * LEAD + 20)
        within = lambda x, y: (min(max(x, left + 8), left + wide - w - 8), min(max(y, top + 8), top + tall - h - 8))
        x, y = first = within(*item.at)
        near = [within(*at) for a, b, c, d in self.notes for at in ((x, b + d + 10), (x, b - h - 10), (a + c + 10, y), (a - w - 10, y))]
        free = [at for at in (first, *near) if not any(touch((*at, w, h), one) for one in self.notes)]
        x, y = min(free, key=lambda at: math.dist(at, first), default=first)
        self.notes.append((x, y, w, h))
        return (x, y, w, h), lines, size

    def note(self, item, lines, size):
        x, y, w, h = item.region
        self.shapes += [*shadow(x, y, w, h, 13), shapes.box(x, y, w, h, r=13, fill=GLASS + CLEAR)]
        self.shapes += rim(x, y, w, h, 13, 1.8, item.colour)
        self.write(lines, x + 15, y + 10, w, size, INK)
        self.grounds.append((item.region, GLASS))
        self.told.append(("note", item.region))

    def text(self, item):
        left, top, wide, tall = self.area
        size, bold = SIZES[item.size or "normal"], item.size == "title"
        if item.region:
            x, y, w, h = item.region
            lines, size = self.fitted(item.words, w, max(h, size * LEAD), size, bold)
            reach, high = self.ruler.reach(lines, size), len(lines) * size * LEAD
            box = x + (w - reach) / 2, y + (h - high) / 2, reach, high
        else:
            x, y = item.at
            sheet = self.under((x, y, 1, 1))
            width = sheet[0][0] + sheet[0][2] - x - 16 if sheet else 620
            lines = self.lines(item.words, max(120, min(width, left + wide - x - 14)), size, bold)
            reach, high = self.ruler.reach(lines, size), len(lines) * size * LEAD
            box = min(x, left + wide - reach - 14), max(top + 8, min(y, top + tall - high - 8)), reach, high
        self.words(item, box, lines, size)
        self.told.append(("text", box))

    def words(self, item, box, lines, size):
        """Words that stand alone. On a ground of ours they need nothing; over a program they get a little glass, or nobody could read them on some
        grounds. A line of ours that runs through them is taken away there."""
        x, y, w, h = box
        ground = self.under((x, y, w, h))
        if not ground:
            self.shapes.append(shapes.box(x - 8, y - 3, w + 16, h + 6, r=8, fill=GLASS + CLEAR))
            self.grounds.append(((x - 8, y - 3, w + 16, h + 6), GLASS))
        elif any(x - 4 < a < x + w + 4 and y - 2 < b < y + h + 2 for way in self.ways for a, b in way):
            self.shapes.append(shapes.box(x - 6, y - 2, w + 12, h + 4, r=5, fill=ground[1]))
        colour = readable(item.colour or INK, ground[1] if ground else GLASS, 3 if size >= 24 else 4.5)
        self.write(lines, x, y, w, size, colour, middle=bool(item.region or item.points))

    # Shapes and lines -------------------------------------------------------------------------------------------------------

    def shape(self, item):
        """A box or a circle: a frame around something on the screen, or a thing of its own."""
        round_, frame = item.kind == "circle", not item.solid
        x, y, w, h = item.region
        if frame:                               # around it, and not over its edge; a circle must not cut its corners off
            across, down = (0.1 * w + 9, 0.14 * h + 9) if round_ else (6, 6)
            left, top, wide, tall = self.area
            a, b = max(left + 4, x - across), max(top + 4, y - down)
            x, y, w, h = a, b, min(left + wide - 4, x + w + across) - a, min(top + tall - 4, y + h + down) - b
        sheet = self._is_sheet(item)
        r = 0 if round_ else min(20 if sheet else 12, w / 3, h / 3)
        way = oval(x, y, w, h) if round_ else rounded(x, y, w, h, r)
        below = self.under((x, y, w, h))
        fill = item.fill or (GLASS if item.words and not below else "")
        if fill:
            made = shapes.oval if round_ else shapes.box
            if not below:                       # it floats over the programs
                self.shapes += shadow(x, y, w, h, r, round_)
            self.shapes.append(made(x, y, w, h, fill=fill + (CLEAR if fill == GLASS else ""), **({} if round_ else {"r": r})))
            self.grounds.append(((x + 0.15 * w, y + 0.15 * h, 0.7 * w, 0.7 * h) if round_ else (x, y, w, h), fill))
        if item.fill and not item.colour:
            self.shapes += stroke(way, mixed(fill, INK, 0.24), 1.4, closed=True) if below or round_ else rim(x, y, w, h, r, 2.2)
        else:
            width, sharp = self.sharp(LINE if frame else SHAPE)
            a, b, c, d = map(sharp, (x, y, x + w, y + h))
            way = way if round_ else rounded(a, b, c - a, d - b, r)
            self.shapes += stroke(way, item.colour or YELLOW, width, self.edge, closed=True)
        if item.words:
            pad = (0.15 * w, 0.15 * h) if round_ else (10, 7)
            self.inside(item, (x + pad[0], y + pad[1], w - 2 * pad[0], h - 2 * pad[1]), fill or below[1], h)
        self.told.append((item.kind, None))

    def sharp(self, width):
        """(the width of a line in whole pixels of the monitor, what puts a place where such a line has no blurred sides)"""
        scale = self.ruler.scale
        many = max(1, round(width * scale))
        return many / scale, lambda v: (round(v * scale - many % 2 / 2) + many % 2 / 2) / scale

    def line(self, item):
        """A line or an arrow. Where it begins or ends inside of a shape, it stops at the edge of that."""
        way = curved(item.points) if item.smooth else fine(item.points)
        first, last = (next((node for node in reversed(self.nodes) if holds(node, end, ROOM - 0.1)), None) for end in (way[0], way[-1]))
        if first is not last:
            way = left_out(way, first)
            way = left_out(way[::-1], last)[::-1]
        colour, whole = item.colour or YELLOW, length(way)
        if item.kind == "arrow" and whole > 6:
            head = min(LINE * 3.4 + 6, 0.55 * whole)
            far = lengths(way)
            self.shapes += stroke(cut(way, far, 0, whole - 0.7 * head), colour, LINE, self.edge) + point(way, far, head, colour, self.edge)
        else:
            self.shapes += stroke(way, colour, LINE, self.edge)
        self.ways.append(way)
        if item.words:
            size = SIZES[item.size or "small"]
            lines = self.lines(item.words, 200, size)
            reach, high = self.ruler.reach(lines, size), len(lines) * size * LEAD
            (x, y), = cut(way, lengths(way), length(way) / 2, length(way) / 2)[:1]
            self.words(Item("text", points=item.points, colour=INK), (x - reach / 2, y - high / 2, reach, high), lines, size)
        self.told.append((item.kind, None))

    def path(self, item):
        closed = item.closed and len(item.points) > 2
        way = curved(item.points, closed) if item.smooth else fine([*item.points, *item.points[:closed]])
        if item.fill:
            self.shapes.append(shapes.path(way, closed=True, fill=item.fill))
        thin = item.fill and not item.colour
        self.shapes += stroke(way, mixed(item.fill, INK, 0.3) if thin else item.colour or YELLOW, 1.6 if thin else LINE,
                              0 if thin else self.edge, closed)
        self.ways.append(way)
        self.told.append(("path", None))

    def highlight(self, item):
        x, y, w, h = item.region
        colour = (item.colour or YELLOW) + "66"
        if h <= 64 and w > 1.5 * h:             # a line of text, as with a marker: it is drawn from its beginning to its end
            y, h = y - 1, h + 2
            self.shapes.append(shapes.path([(x + 0.3 * h, y + h / 2), (x + w - 0.3 * h, y + h / 2)], line=colour, width=h))
        else:
            self.shapes.append(shapes.box(x - 2, y - 2, w + 4, h + 4, r=8, fill=colour))
        self.told.append(("highlight", None))


# Colours --------------------------------------------------------------------------------------------------------------------

def parts(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def mixed(colour, other, part):
    """So much of the other colour in this one."""
    return "#" + "".join(f"{round(a + (b - a) * part):02X}" for a, b in zip(parts(colour), parts(other)))


def bright(colour):
    """How much light it gives, from 0 to 1, as the rules for readable pages count it."""
    return sum(part * (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
               for part, v in zip((0.2126, 0.7152, 0.0722), (one / 255 for one in parts(colour))))


def apart(colour, ground):
    """The contrast of two colours, from 1 to 21."""
    low, high = sorted((bright(colour), bright(ground)))
    return (high + 0.05) / (low + 0.05)


def readable(colour, ground, least=4.5):
    """The colour, or as much darker or lighter as it takes to be read on this ground."""
    end = max((INK, WHITE), key=lambda one: apart(one, ground))
    for tenth in range(11):
        if apart(made := mixed(colour, end, tenth / 10), ground) >= least:
            return made
    return end


# The pen --------------------------------------------------------------------------------------------------------------------

def pen(shape, ruler):
    """How far the pen goes for a shape. The helper shares the time by the same rule: writing is three times as long as the word."""
    if shape["kind"] == "text":
        return 3 * ruler.width(shape["text"], shape["size"], bool(shape.get("bold")))
    return length(shape["points"]) if shape.get("line") and "points" in shape else 0


def lengths(way):
    """How far each point is from the beginning."""
    far = [0.0]
    for a, b in zip(way, way[1:]):
        far.append(far[-1] + math.dist(a, b))
    return far


def length(way):
    return lengths(way)[-1]


def cut(way, far, start, end):
    """The part of a line from here to there, counted along it."""
    def there(at):
        i = next((i for i, one in enumerate(far) if one >= at), len(far) - 1)
        if i == 0:
            return tuple(way[0])
        part = min(1, (at - far[i - 1]) / ((far[i] - far[i - 1]) or 1))
        return tuple(a + (b - a) * part for a, b in zip(way[i - 1], way[i]))
    return [there(start), *(tuple(one) for one, at in zip(way, far) if start < at < end), there(end)]


def fine(points):
    """The same line without places that are there twice, and with a place at least every few pixels, for what is asked of it later."""
    way = [tuple(points[0])]
    for one in points[1:]:
        many = max(1, math.ceil(math.dist(way[-1], one) / 12))
        way += [tuple(a + (b - a) * i / many for a, b in zip(way[-1], one)) for i in range(1, many + 1) if math.dist(way[-1], one) > 0.01]
    return way if len(way) > 1 else [*way, (way[0][0] + 0.1, way[0][1])]


def curved(points, closed=False):
    """A soft line through all the points."""
    points = [one for i, one in enumerate(points) if not i or math.dist(one, points[i - 1]) > 0.01]
    if len(points) < 3:
        return fine(points)
    around = [points[-1], *points, *points[:2]] if closed else [points[0], *points, points[-1]]
    way = [tuple(points[0])]
    for a, b, c, d in zip(around, around[1:], around[2:], around[3:]):
        many = min(24, max(4, math.ceil(math.dist(b, c) / 6)))
        for i in range(1, many + 1):
            t = i / many
            way.append(tuple(0.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t + (3 * q - p - 3 * r + s) * t ** 3)
                             for p, q, r, s in zip(a, b, c, d)))
    return way


def rounded(x, y, w, h, r):
    """The way around a box with round corners, from its upper left one on."""
    way, steps = [], max(3, math.ceil(r / 2))
    for cx, cy, turn in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        way += [(cx + r * math.cos(math.radians(turn + 90 * i / steps)), cy + r * math.sin(math.radians(turn + 90 * i / steps)))
                for i in range(steps + 1)]
    return [(x + r, y), *way]


def oval(x, y, w, h):
    many = max(40, math.ceil((w + h) / 4))
    return [(x + w / 2 + w / 2 * math.cos(math.radians(-115 + 360 * i / many)), y + h / 2 + h / 2 * math.sin(math.radians(-115 + 360 * i / many)))
            for i in range(many + 1)]


def dark(colour):
    """The edge of a line. A dark line gets a light one, or it could not be seen on black."""
    return mixed(colour, INK, 0.72) if bright(colour) > 0.1 else mixed(colour, WHITE, 0.8)


def stroke(way, colour, width, edge=0.0, closed=False):
    """A line with a thin dark edge, so that it is seen on every ground. Edge and colour are drawn in turns, piece by piece: so both grow together."""
    far = lengths(way)
    whole, pieces = far[-1], []
    many = max(1, min(32, round(whole / 24))) if edge else 1
    over = width / 2 + edge + 0.6               # the round end of each piece of the edge lies on the piece before it
    for i in range(many):
        start, end = whole * i / many, whole * (i + 1) / many
        if edge:
            pieces.append(shapes.path(cut(way, far, start, end), line=dark(colour), width=width + 2 * edge))
        last = cut(way, far, 0, min(over, whole))[1:] if closed and i + 1 == many else []
        pieces.append(shapes.path(cut(way, far, max(0, start - over) if edge else start, end) + last, line=colour, width=width))
    return pieces


def point(way, far, size, colour, edge):
    """The head of an arrow, with its tip where the line ends."""
    (bx, by), whole = way[-1], far[-1]
    ax, ay = cut(way, far, max(0, whole - size), whole)[0]
    long = math.dist((ax, ay), (bx, by)) or 1
    dx, dy = (bx - ax) / long, (by - ay) / long
    at = lambda back, aside: (bx - dx * back - dy * aside, by - dy * back + dx * aside)
    head, neck = [at(1, 0), at(size, 0.5 * size), at(0.74 * size, 0), at(size, -0.5 * size)], [at(size + 3, 0), at(0.6 * size, 0)]
    return [shapes.path(head, closed=True, fill=dark(colour), line=dark(colour), width=2 + 2 * edge),
            shapes.path(head, closed=True, fill=colour, line=colour, width=2), shapes.path(neck, line=colour, width=LINE)]


def rim(x, y, w, h, r, width, colour=""):
    """A fine edge of yellow that turns green towards the lower right end. It is there at once, like the glass inside of it: only what the model has
    to say is worth the time of a pen."""
    way = rounded(x, y, w, h, r)
    far, pieces = lengths(way), []
    many = max(12, min(40, round(far[-1] / 22)))
    for i in range(many):
        piece = cut(way, far, far[-1] * i / many, min(far[-1], far[-1] * (i + 1) / many + 0.8))
        cx, cy = piece[len(piece) // 2]
        part = ((cx - x) / w + (cy - y) / h) / 2
        tone = mixed(YELLOW, LIME, 2 * part) if part < 0.5 else mixed(LIME, GREEN, 2 * part - 1)
        pieces.append(shapes.path(beside(piece, width / 2) + beside(piece, -width / 2)[::-1], closed=True, fill=colour or tone))
    return pieces


def beside(way, out):
    """The same line so far to its left."""
    made = []
    for i, (x, y) in enumerate(way):
        (ax, ay), (bx, by) = way[max(0, i - 1)], way[min(len(way) - 1, i + 1)]
        long = math.dist((ax, ay), (bx, by)) or 1
        made.append((x + out * (by - ay) / long, y - out * (bx - ax) / long))
    return made


def shadow(x, y, w, h, r, round_=False):
    """A soft one, a little below."""
    made, corner = (shapes.oval, lambda out: {}) if round_ else (shapes.box, lambda out: {"r": r + out})
    return [made(x - out, y - out + 3, w + 2 * out, h + 2 * out, fill=INK + faint, **corner(out))
            for out, faint in ((11, "06"), (8, "08"), (5, "0B"), (2, "10"))]


# Places ---------------------------------------------------------------------------------------------------------------------

def touch(a, b, room=4):
    return a[0] < b[0] + b[2] + room and b[0] < a[0] + a[2] + room and a[1] < b[1] + b[3] + room and b[1] < a[1] + a[3] + room


def holds(node, place, room=0.0):
    """Whether a place lies in a shape, or so near to it."""
    x, y, w, h = node.region
    if node.kind == "circle":
        return math.hypot((place[0] - x - w / 2) / (w / 2 + room), (place[1] - y - h / 2) / (h / 2 + room)) < 1
    return x - room < place[0] < x + w + room and y - room < place[1] < y + h + room


def left_out(way, node):
    """The line without its beginning inside of a shape, and with a little room between them."""
    if not node:
        return way
    far = lengths(way)
    first = next((i for i, one in enumerate(way) if not holds(node, one, ROOM)), None)
    if not first:
        return way                              # it never comes out, or does not begin there
    low, high = far[first - 1], far[first]
    for _ in range(12):
        middle = (low + high) / 2
        low, high = (middle, high) if holds(node, cut(way, far, middle, middle)[0], ROOM) else (low, middle)
    return cut(way, far, high, far[-1]) if far[-1] - high > 4 else way


__all__ = ["Board"]

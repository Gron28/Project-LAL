"""Charts as rows of shapes (see scene.py). A chart that cannot be read in the form that was asked for takes a better one: with long names it
becomes horizontal bars, and so does a pie of many parts.
"""
from __future__ import annotations

import math
import re

from ..basics import plain
from . import shapes
from .paper import FAINT, HAIR, INK, PAPER, SERIES, SOFT

NOTE = 12.5                             # size of the names and numbers around a chart
THICK = 24                              # of a bar at most: a wider one is only more colour
AXIS = "#8b9096"                        # the line at zero
CLOSE = ("%", "°", "°C", "°F", "$", "€", "£", "¥", "US$", "A$", "R$")       # units that stand beside each number; others are named once
ORDERED = re.compile(r"\D{0,12}\d[\d\s./:-]*\D{0,3}$")
CALENDAR = set("jan feb mar apr may jun jul aug sep oct nov dec ene abr ago dic set mon tue wed thu fri sat sun lun mie jue vie sab dom".split())


def rows(chart, ruler, width):
    kind, values = chart.kind, numbers(chart)
    if len(values) == 1 and kind != "dots":
        return figure(chart, ruler, width)
    if kind == "pie" and (len(chart.names) > 6 or len(chart.series) > 1 or min(values) < 0 or sum(values) == 0 or None in chart.series[0][1]):
        kind = "horizontal bar"
    if kind == "bar" and len(chart.series) > 1 and width / len(chart.names) < 3 * len(chart.series):
        kind = "line"
    if kind in ("bar", "line") and not Names(chart, ruler, width - 40).fits:
        kind = "horizontal bar"
    return {"bar": columns, "horizontal bar": across, "line": lines, "pie": pie, "dots": dots}[kind](chart, ruler, width)


def numbers(chart):
    return [value for _, values in chart.series for value in values if value is not None]


# Numbers and scales -------------------------------------------------------------------------------------------------------------------

def said(chart, value):
    """A number as it was given, with spaces between the thousands, which nobody can take for a decimal sign: 12 345.5. Decimals end where they
    are less than a ten-thousandth of what the chart shows."""
    if value is None:
        return "–"
    values = numbers(chart)
    span = max(map(abs, values)) or 1
    text = f"{abs(value):,.{min(15, max(0, 4 - math.floor(math.log10(span))))}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return dressed(text if span >= 10000 else text.replace(",", ""), value < 0, chart.unit)


def dressed(text, negative, unit):
    text = text.replace(",", "\u00a0")
    if unit in CLOSE:
        text = unit + text if unit[-1] in "$€£¥" else text + ("\u00a0" if len(unit) > 1 else "") + unit
    return "−" + text if negative else text


def ticks(low, high, wanted=5, whole=False):
    """Round numbers at equal distances that enclose low and high: about as many as wanted, with little empty space at the ends."""
    if low == high:
        low, high = min(0, low), max(0, high) or (1 if low == 0 else 0)
    size, found = 10.0 ** math.floor(math.log10(high - low)), []
    for step in [part * size / 10 for part in (1, 2, 2.5, 5, 10, 20, 25, 50)]:
        if whole and step % 1:
            continue
        first, last = math.floor(low / step + 1e-9), math.ceil(high / step - 1e-9)
        found.append((abs(last - first + 1 - wanted) + 2 * ((last - first) * step / (high - low) - 1), step, first, last))
    _, step, first, last = min(found or [(0, 1, math.floor(low), math.ceil(high))])
    return [i * step for i in range(first, last + 1)]


def scale_of(values):
    """In which part large numbers are written, and its letter. No B for billion, which means a thousand times more in Spanish."""
    biggest = max(map(abs, values))
    return (1e6, "M") if biggest >= 1e6 else (1e3, "k") if biggest >= 1e4 else (1, "")


def brief(chart, value):
    """A large number with the three digits that matter, for a place where all of them do not fit: 1439M. The whole ones stand in the words."""
    part, letter = scale_of(numbers(chart))
    if value is None or part == 1:
        return said(chart, value)
    size = abs(value) / part
    return dressed(f"{size:,.{0 if size >= 100 else 1 if size >= 10 else 2}f}".removesuffix(".0").removesuffix(".00") + letter, value < 0, chart.unit)


def axis_names(marks, unit=""):
    """The same style for every number of an axis: 0, 5k, 10k."""
    part, letter = scale_of(marks)
    biggest = max(map(abs, marks))
    digits = next((d for d in range(9) if all(abs(round(mark / part, d) - mark / part) < 1e-9 * max(1, biggest / part) for mark in marks)), 9)
    commas = "," if biggest / part >= 1e4 else ""
    return [dressed(f"{abs(mark) / part:{commas}.{digits}f}" + letter if mark else "0", mark < 0, unit) for mark in marks]


# Pieces -------------------------------------------------------------------------------------------------------------------------------

def bar(x, y, wide, tall, color, end):
    """A bar that is round only at its end: "up", "down", "left" or "right"."""
    r = min(4, (wide if end in ("up", "down") else tall) / 2, tall if end in ("up", "down") else wide)
    if r < 1.5:
        return shapes.box(x, y, max(wide, 1), max(tall, 1), fill=color)
    bend = [(r - r * math.cos(a), r - r * math.sin(a)) for a in (0, math.pi / 8, math.pi / 4, math.pi * 3 / 8, math.pi / 2)]
    if end in ("up", "down"):
        points = [(x, y + tall)] + [(x + a, y + b) for a, b in bend] + [(x + wide - a, y + b) for a, b in reversed(bend)] + [(x + wide, y + tall)]
        points = points if end == "up" else [(a, 2 * y + tall - b) for a, b in points]
    else:
        points = [(x, y)] + [(x + wide - b, y + a) for a, b in bend] + [(x + wide - b, y + tall - a) for a, b in reversed(bend)] + [(x, y + tall)]
        points = points if end == "right" else [(2 * x + wide - a, b) for a, b in points]
    return shapes.path(points, closed=True, fill=color)


def label(ruler, x, y, words, align="middle", color=SOFT, size=NOTE, bold=False):
    """Words around a height: y is their middle."""
    return shapes.text(x, y - ruler.tall(size) / 2, words, size=size, bold=bold, color=color, align=align)


def spot(x, y, color, form=0, size=4.5):
    """A point with a white rim. After three colours the form changes too, because more colours are hard to tell apart."""
    corners = {1: ((-1, -1), (1, -1), (1, 1), (-1, 1)), 2: ((0, -1.2), (1.2, 0.9), (-1.2, 0.9))}.get(form)
    if corners:
        return shapes.path([(x + a * size, y + b * size) for a, b in corners], closed=True, fill=color, line=PAPER, width=1.5)
    return shapes.oval(x - size, y - size, 2 * size, 2 * size, fill=color, line=PAPER, width=1.5)


def head(chart, ruler, width, named=False):
    """The unit, and the names of the series beside their colours. `named`: the names stand somewhere else."""
    drawing, x, y = [], 0, 0
    if chart.unit and chart.unit not in CLOSE:
        drawing.append(label(ruler, 0, 8, chart.unit, "left"))
        y = 24
    if len(chart.series) > 1 and not named:
        for i, (name, _) in enumerate(chart.series):
            wide = 16 + ruler.width(name, NOTE)
            if x and x + wide > width:
                x, y = 0, y + 21
            if chart.kind == "line":
                drawing.append(shapes.box(x, y + 7, 11, 3, r=1.5, fill=SERIES[i]))
            elif chart.kind == "dots":
                drawing.append(spot(x + 5, y + 8.5, SERIES[i % 3], i // 3))
            else:
                drawing.append(shapes.box(x, y + 3, 11, 11, r=3, fill=SERIES[i]))
            drawing.append(label(ruler, x + 16, y + 8.5, name, "left", INK))
            x += wide + 18
        y += 26
    return drawing, y


class Names:
    """The names below an axis: broken into lines, shortened months, or only some of them when they follow an order such as years."""

    def __init__(self, chart, ruler, width):
        self.ruler, names = ruler, [str(name) for name in chart.names]
        slot = width / len(names)
        months = all(plain(name)[:3] in CALENDAR for name in names)
        if months and ruler.widest(names, NOTE) > slot - 6:
            names = [name[:3] for name in names]
        self.every = 1
        self.lines = [[line[0][1] for line in ruler.wrap(name, max(slot - 8, 24), NOTE)] for name in names]
        longest = ruler.widest([word for name in names for word in name.split()], NOTE)
        self.fits = slot >= 18 and longest <= slot - 6 and max(map(len, self.lines)) <= 3
        if not self.fits and (months or all(ORDERED.match(name) for name in names)):
            wide = ruler.widest(names, NOTE) + 12
            self.every = next((step for step in (1, 2, 3, 4, 5, 6, 10, 12, 20, 25, 50, 100) if step * slot >= wide), 200)
            self.lines, self.fits = [[name] for name in names], True
        self.tall = 16 * max(map(len, self.lines[::self.every])) + 6

    def half(self, i):
        return self.ruler.widest(self.lines[i], NOTE) / 2

    def draw(self, places, y, width):
        """Each name below its place, in the middle, but never beyond the edges."""
        drawing = []
        for x, lines in list(zip(places, self.lines))[::self.every]:
            half = self.ruler.widest(lines, NOTE) / 2
            drawing += [label(self.ruler, min(width - half, max(half, x)), y + 14 + 16 * k, line) for k, line in enumerate(lines)]
        return drawing


def grid(ruler, marks, texts, place, left, right):
    """Thin lines across, with their numbers at the left."""
    drawing = []
    for mark, text in zip(marks, texts):
        y = place(mark)
        drawing += [shapes.box(left, round(y), right - left, 1, fill=AXIS if mark == 0 else HAIR), label(ruler, left - 8, y, text, "right")]
    return drawing


# The kinds ----------------------------------------------------------------------------------------------------------------------------

def figure(chart, ruler, width):
    """A single number has nothing to be compared with. It needs no axis, only its size."""
    value, name = next((value, str(name)) for _, row in chart.series for name, value in zip(chart.names, row) if value is not None)
    text, unit = said(chart, value), chart.unit if chart.unit not in CLOSE else ""
    drawing = [shapes.text(0, 0, text, size=40, bold=True, color=INK), shapes.text(0, ruler.tall(40) + 4, name, size=15, color=SOFT)]
    if unit:
        drawing.append(shapes.text(ruler.width(text, 40, True) + 8, ruler.tall(40) * 0.8 - ruler.tall(15) * 0.8, unit, size=15, color=SOFT))
    return [(0, width, ruler.tall(40) + ruler.tall(15) + 8, drawing)]


def columns(chart, ruler, width):
    drawing, top = head(chart, ruler, width)
    values, count, many = numbers(chart), len(chart.names), len(chart.series)
    tall = min(300, max(170, width * 0.42))
    low, high = min(0, *values), max(0, *values) or (0 if min(values) < 0 else 1)
    texts = [[said(chart, value) for value in row] for _, row in chart.series]
    slot = width / count
    thick = min(THICK, (slot * 0.74 - 2 * (many - 1)) / many)
    # Few bars carry their numbers. Many need an axis instead, or there would be more digits than bars.
    marks, left, room = [], 0, slot - 6 if many == 1 else thick + 1
    if ruler.widest([text for row in texts for text in row], NOTE) > room:
        texts = [[brief(chart, value) for value in row] for _, row in chart.series]
    if count * many > 14 or ruler.widest([text for row in texts for text in row], NOTE) > room:
        marks = ticks(low, high, whole=all(value == int(value) for value in values))
        names = axis_names(marks, chart.unit)
        low, high, left = marks[0], marks[-1], ruler.widest(names, NOTE) + 8
        slot = (width - left) / count
        thick = min(thick, (slot * 0.74 - 2 * (many - 1)) / many)
    top += 8 if marks else 20 if high > 0 else 0
    place = lambda value: top + tall * (high - value) / (high - low)
    foot = round(place(0))
    if marks:
        drawing += grid(ruler, marks, names, place, left, width)
    middles = [left + slot * (i + 0.5) for i in range(count)]
    if thick < 3:
        # So many bars are drawn as one shape: single ones would be blurred, each in another way.
        edge = [(left + slot * (i + side), place(value or 0)) for i, value in enumerate(chart.series[0][1]) for side in (0, 1)]
        drawing.append(shapes.path([(left, foot), *edge, (width, foot)], closed=True, fill=SERIES[0]))
    for i, (_, row) in enumerate(chart.series if thick >= 3 else ()):
        for middle, value, text in zip(middles, row, texts[i]):
            x = middle - (many * (thick + 2) - 2) / 2 + i * (thick + 2)
            if value:
                color = SERIES[7] if value < 0 and many == 1 else SERIES[i]
                drawing.append(bar(x, min(place(value), foot), thick, max(1, abs(place(value) - foot)), color, "up" if value > 0 else "down"))
            if value is None or not marks:
                y = place(value or 0) + (10 if (value or 0) < 0 else -10)
                drawing.append(label(ruler, x + thick / 2, y, text, color=SOFT if value is None else INK))
    if not marks:
        drawing.append(shapes.box(left, foot, width - left, 1, fill=AXIS))
    bottom, under = top + tall + (20 if low < 0 and not marks else 0), Names(chart, ruler, width - left)
    drawing += under.draw(middles, bottom, width)
    return [(0, width, bottom + under.tall + 2, drawing)]


def across(chart, ruler, width):
    """Horizontal bars: a row for each name, however long it is and however many there are."""
    first, y = head(chart, ruler, width)
    result = [(0, width, y, first)] if first else []
    values, many = numbers(chart), len(chart.series)
    names = [str(name) for name in chart.names]
    room = min(ruler.widest(names, NOTE) + 1, width * 0.42)
    texts = [[said(chart, value) for value in row] for _, row in chart.series]
    beside = [(value or 0, text) for (_, row), line in zip(chart.series, texts) for value, text in zip(row, line)]
    ends = {way: ruler.widest([text for value, text in beside if value * way >= 0], NOTE) + 8 for way in (1, -1)}
    low, high = min(0, *values), max(0, *values)
    left, right = room + 12 + (ends[-1] if low < 0 else 0), width - (ends[1] if high > 0 or low == 0 else 0)
    unit = (right - left) / ((high - low) or 1)
    zero, thick = left - low * unit, 18 if many == 1 else 13
    for i, name in enumerate(names):
        lines = ruler.wrap(name, room, NOTE)
        tall = max(many * (thick + 2) - 2, 16 * len(lines))
        drawing = [shapes.text(line[0][0], tall / 2 - 8 * len(lines) + 16 * k + (16 - ruler.tall(NOTE)) / 2, line[0][1], size=NOTE, color=INK)
                   for k, line in enumerate(lines)]
        for k, (_, row) in enumerate(chart.series):
            value, y = row[i], (tall - many * (thick + 2) + 2) / 2 + k * (thick + 2)
            wide = abs(value or 0) * unit
            if value:
                color = SERIES[7] if value < 0 and many == 1 else SERIES[k]
                drawing.append(bar(zero if value > 0 else zero - wide, y, max(1, wide), thick, color, "right" if value > 0 else "left"))
            x, side = (zero + wide + 6, "left") if (value or 0) >= 0 else (zero - wide - 6, "right")
            drawing.append(label(ruler, x, y + thick / 2, texts[k][i], side, INK if value is not None else SOFT))
        gap = 0 if not i else 10 if many == 1 else 14
        drawing.insert(0, shapes.box(round(zero) - 1, -gap / 2, 1, tall + gap, fill=FAINT))
        result.append((gap, width, tall, drawing))
    return result


def positions(chart):
    """Where each name stands along the axis, from 0 to 1. Numbers such as years keep their true distances."""
    try:
        at = [float(name) for name in chart.names]
        if len(at) > 1 and all(a < b for a, b in zip(at, at[1:])):
            return [(a - at[0]) / (at[-1] - at[0]) for a in at]
    except ValueError:
        pass
    return [i / max(1, len(chart.names) - 1) for i in range(len(chart.names))] if len(chart.names) > 1 else [0.5]


def lines(chart, ruler, width):
    values, count, many = numbers(chart), len(chart.names), len(chart.series)
    tall = min(320, max(180, width * 0.45))
    low, high = min(values), max(values)
    if 0 < low <= high - low:
        low = 0                         # zero is near enough to be shown
    if high < 0 and -high <= high - low:
        high = 0
    marks = ticks(low, high, whole=all(value == int(value) for value in values))
    names = axis_names(marks, chart.unit)
    low, high = marks[0], marks[-1]
    ends = [next(((i, row[i]) for i in reversed(range(count)) if row[i] is not None), None) for _, row in chart.series]
    y_of = lambda value: tall * (high - value) / (high - low)
    # Names stand at the ends of their lines when every line reaches the end and there is room for each; otherwise above the chart.
    room = ruler.widest([name for name, _ in chart.series], NOTE) + 14
    heights = sorted(y_of(end[1]) for end in ends if end)
    named = many > 1 and room <= width * 0.32 and all(end and end[0] == count - 1 for end in ends)
    named = named and all(b - a >= 16 for a, b in zip(heights, heights[1:]))
    drawing, top = head(chart, ruler, width, named)
    top += 8 if many > 1 else 16
    left = ruler.widest(names, NOTE) + 8
    last = said(chart, ends[0][1]) if many == 1 else ""
    right = width - max(room if named else 0, ruler.width(last, NOTE, True) + 12 if last and ends[0][0] == count - 1 else 0)
    # Half of the first and of the last name lies outside of the line.
    under = Names(chart, ruler, (right - left) * count / max(1, count - 1))
    left, right = max(left, under.half(0) - 6), min(right, width - under.half(-1) + 6)
    under = Names(chart, ruler, (right - left) * count / max(1, count - 1))
    xs = [left + 6 + (right - left - 12) * at for at in positions(chart)]
    place = lambda value: top + y_of(value)
    drawing += grid(ruler, marks, names, place, left, right) + under.draw(xs, top + tall, width)
    for i, (name, row) in enumerate(chart.series):
        points = [(x, place(value)) if value is not None else None for x, value in zip(xs, row)]
        pieces = [[]]
        for point in points:
            if point:
                pieces[-1].append(point)
            elif pieces[-1]:
                pieces.append([])
        drawing += [shapes.path(piece, line=SERIES[i], width=2.4) for piece in pieces if len(piece) > 1]
        alone = {piece[0] for piece in pieces if len(piece) == 1}
        drawing += [spot(*point, SERIES[i]) for k, point in enumerate(points) if point and (count <= 14 or point in alone or k == ends[i][0])]
        if named:
            drawing.append(label(ruler, right + 6, place(ends[i][1]), name, "left", INK))
    if many == 1:
        drawing += marked(chart, ruler, xs, place, ends[0][0], top + tall)
    return [(0, width, top + tall + under.tall + 2, drawing)]


def marked(chart, ruler, xs, place, last, bottom):
    """The numbers of a single line that people look for: the last, the highest and the lowest."""
    row = chart.series[0][1]
    known = [i for i, value in enumerate(row) if value is not None]
    drawing, taken = [label(ruler, xs[last] + 10, place(row[last]), said(chart, row[last]), "left", INK, bold=True)], [xs[last] + 20]
    for i, side in ((max(known, key=lambda i: row[i]), -14), (min(known, key=lambda i: row[i]), 14)):
        half, y = ruler.width(said(chart, row[i]), NOTE) / 2, place(row[i]) + side
        if row[i] != row[last] and y < bottom - 6 and all(abs(xs[i] - x) > half + 30 for x in taken):
            drawing.append(label(ruler, max(xs[i], xs[0] + half - 4), y, said(chart, row[i]), color=INK))
            taken.append(xs[i])
    return drawing


def short(ruler, text, width):
    """As much of a name as fits."""
    while len(text) > 2 and ruler.width(text, NOTE) > width:
        text = text.rstrip("…")[:-1].rstrip() + "…"
    return text


def pie(chart, ruler, width):
    values, whole = chart.series[0][1], sum(chart.series[0][1])
    drawing, top = head(chart, ruler, width)
    radius = min(92, width * 0.24)
    texts = [said(chart, value) for value in values]
    percent = chart.unit != "%" or abs(whole - 100) > 1
    shares = [f"{value / whole * 100:.{0 if value >= whole / 100 or value == 0 else 1}f}%" for value in values] if percent else texts
    middle, height = (radius + 2, top + radius + 2), max(2 * radius + 4, 27 * len(values))
    angle = 0
    for i, value in enumerate(values):
        if not value:
            continue
        until = angle + value / whole * 2 * math.pi
        steps = max(2, round((until - angle) * 24))
        turns = [angle + (until - angle) * k / steps for k in range(steps + 1)]
        rim = [(middle[0] + math.sin(turn) * radius, middle[1] - math.cos(turn) * radius) for turn in turns]
        drawing.append(shapes.path([middle, *rim] if value < whole else rim, closed=True, fill=SERIES[i], line=PAPER, width=2))
        if value / whole >= 0.07:
            half = (angle + until) / 2
            x, y = middle[0] + math.sin(half) * radius * 0.66, middle[1] - math.cos(half) * radius * 0.66
            drawing.append(label(ruler, x, y, shares[i], color="#0b0b0b" if i in (2, 3, 4) else PAPER, bold=True))
        angle = until
    left, y = 2 * radius + 28, top + (height - 27 * len(values)) / 2
    ends = ruler.widest(shares, NOTE) if percent else 0
    room = width - left - 30 - ends - ruler.widest(texts, NOTE)
    if room < 60 and percent:           # very long numbers: here the shares say enough
        texts, percent, room = shares, False, width - left - 30 - ends
    for i, name in enumerate(chart.names):
        drawing += [shapes.box(left, y + 27 * i + 8, 11, 11, r=3, fill=SERIES[i]),
                    label(ruler, left + 18, y + 27 * i + 13.5, short(ruler, str(name), room), "left", INK),
                    label(ruler, width - (ends + 12 if percent else 0), y + 27 * i + 13.5, texts[i], "right", INK)]
        if percent:
            drawing.append(label(ruler, width, y + 27 * i + 13.5, shares[i], "right"))
    return [(0, width, top + height, drawing)]


def dots(chart, ruler, width):
    values, along = numbers(chart), [float(x) for x in chart.names]
    drawing, top = head(chart, ruler, width)
    top += 8
    tall = min(380, max(200, width * 0.6))
    near = lambda low, high: 0 if 0 < low <= high - low else low
    marks = ticks(near(min(values), max(values)), max(values), whole=all(value == int(value) for value in values))
    across_marks = ticks(near(min(along), max(along)), max(along), 6, whole=all(value == int(value) for value in along))
    names, under = axis_names(marks, chart.unit), axis_names(across_marks)
    left = ruler.widest(names, NOTE) + 8
    right = width - max(6, ruler.width(under[-1], NOTE) / 2)
    place = lambda value: top + tall * (marks[-1] - value) / (marks[-1] - marks[0])
    x_of = lambda value: left + (right - left) * (value - across_marks[0]) / (across_marks[-1] - across_marks[0])
    drawing += [shapes.box(round(x_of(mark)), top, 1, tall, fill=AXIS if mark == 0 else HAIR) for mark in across_marks]
    drawing += grid(ruler, marks, names, place, left, right)
    drawing += [label(ruler, x_of(mark), top + tall + 14, text) for mark, text in zip(across_marks, under)]
    bottom = top + tall + 24
    if chart.along:
        drawing.append(label(ruler, right, bottom + 8, chart.along, "right"))
        bottom += 20
    places = [(x_of(x), place(value), i, tag) for i, (_, row) in enumerate(chart.series)
              for x, value, tag in zip(along, row, chart.tags or [""] * len(along)) if value is not None]
    drawing += [spot(x, y, SERIES[i % 3], i // 3) for x, y, i, _ in places]
    taken = [(x - 6, y - 6, 12, 12) for x, y, _, _ in places]
    for x, y, _, tag in places:
        wide = ruler.width(tag, NOTE)
        for a, b in ((x + 8, y - 8), (x - 8 - wide, y - 8), (x - wide / 2, y - 23), (x - wide / 2, y + 7)):
            free = not any(a < c + e and c < a + wide and b < d + f and d < b + 16 for c, d, e, f in taken)
            if tag and free and a >= left and a + wide <= width and b >= top - 8:
                drawing.append(label(ruler, a, b + 8, tag, "left", INK))
                taken.append((a, b, wide, 16))
                break
    return [(0, width, bottom, drawing)]

"""Puts blocks into a card or a picture: the pictures in documents, and the reminder at the top of the screen.

Everything returns shapes (see shapes.py). `measure(texts) -> [(width, height)]` comes from the desktop that will draw them, or from
svg.measure for a file. `screen` is a monitor as Desktop.screens() reports it: {"box": (x, y, width, height), "scale": 1.25}.
"""
from __future__ import annotations

from dataclasses import fields, is_dataclass
from itertools import groupby
import math
import re

from ..speech import language
from . import charts, diagrams, shapes, sketches
from .blocks import Chart, Diagram, Steps, Table, Text, Timeline, runs
from .paper import ACCENT, BODY, FAINT, GOLD, HAIR, HEAD, INK, PAPER, SMALL, SOFT, TINT, WASH, Ruler, grown
from .read import UNKNOWN, number

EDGE = 24                               # the least space between a card and the edge of the monitor
GAP = 16                                # between two blocks
READABLE = 620                          # longer lines are hard to read


# Rows ------------------------------------------------------------------------------------------------------------------------------
# A block becomes rows that are not divided any more: (space above, width, height, shapes), with shapes that begin at 0, 0.


def as_blocks(blocks):
    """The blocks in a list. A bare text is one too, and a table inside of a text becomes a real one."""
    result = []
    for block in [blocks] if isinstance(blocks, str) or is_dataclass(blocks) else blocks:
        if not isinstance(block, (str, Text)):
            result.append(block)
            continue
        text = block if isinstance(block, str) else block.text
        for piece in re.split(r"((?:^[ \t]*\|.*\|[ \t]*(?:\n|$)){2,})", text, flags=re.M):
            grid = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in piece.strip().split("\n")]
            grid = [cells for cells in grid if not all(re.fullmatch(r":?-+:?", cell) for cell in cells)]
            if piece.lstrip().startswith("|") and len(grid) > 1 and len({len(cells) for cells in grid}) == 1:
                result.append(Table(tuple(grid[0]), tuple(tuple(cells) for cells in grid[1:])))
            elif piece.strip():
                result.append(Text(piece.strip("\n")))
    return result


def words_in(lines, ruler, width, size, color=INK, pitch=1.45, bold=False, gap=0):
    """Rows of a text, one for each line on the paper."""
    rows, tall = [], round(size * pitch)
    for i, line in enumerate(ruler.wrap(lines, width, size, bold)):
        rows.append((0 if i else gap, ruler.reach([line], size), tall, ruler.write(line, 0, (tall - ruler.tall(size)) / 2, size, color)))
    return rows


def text_rows(block, ruler, width):
    rows, space, width, lines = [], 0, min(width, READABLE), block.lines()
    numbered = any(mark[:1].isdigit() for _, mark, _, _ in lines)
    for kind, group in groupby(lines, key=lambda line: line[0]):
        if kind == "gap":
            space = 10
            continue
        if kind == "code":
            new = code_rows([words for *_, words in group], ruler, width)
            rows += [(8 if rows else 0, *new[0][1:]), *new[1:]]
            space = 8
            continue
        for _, mark, depth, words in group:
            indent = {"item": (24 if numbered else 16) + 18 * depth, "quote": 14}.get(kind, 0)
            if kind == "heading":
                new, space = words_in([(w, True, mono) for w, _, mono in runs(words)], ruler, width, BODY + 1), 14
            else:
                new = words_in(runs(words), ruler, width - indent, BODY)
            for i, (_, wide, tall, inside) in enumerate(new):
                inside = shapes.moved(inside, indent, 0)
                if mark and not i:
                    inside.append(shapes.text(indent - (6 if mark != "•" else 14), (tall - ruler.tall()) / 2, mark, size=BODY, color=SOFT,
                                              align="left" if mark == "•" else "right"))
                if kind == "quote":
                    inside.insert(0, shapes.box(0, 0, 3, tall, fill=FAINT))
                rows.append((0 if i or not rows else space, wide + indent, tall, inside))
            space = 4 if kind in ("heading", "item") else 6
    return rows


def code_rows(lines, ruler, width):
    """Lines of a program on one grey ground."""
    lines = [part for words in lines for part in ruler.wrap([(words.replace(" ", "\u00a0") or "\u00a0", False, True)], width - 24, BODY - 1)]
    rows = []
    for i, line in enumerate(lines):
        first, last = i == 0, i == len(lines) - 1
        tall, top = 20 + 8 * first + 8 * last, 8 * first
        # Only the ends of the ground are round.
        ground = [shapes.box(0, 0, width, tall, r=6 * (first or last), fill=WASH)]
        ground += [] if first == last else [shapes.box(0, tall / 2 if first else 0, width, tall / 2, fill=WASH)]
        words = [shape for shape in ruler.write(line, 12, top + (20 - ruler.tall(BODY - 1)) / 2, BODY - 1) if shape["kind"] == "text"]
        rows.append((0, width, tall, ground + words))
    return rows


def step_rows(block, ruler, width):
    rows, size = [], 24
    for i, item in enumerate(block.items, 1):
        now, done = i == block.now, i < block.now
        lines = ruler.wrap([(w, bold or now, mono) for w, bold, mono in runs(item)], min(width, READABLE) - size - 12)
        plain_list = not block.now          # nothing to follow, only to read
        drawing = [shapes.oval(0, 0, size, size, fill=GOLD if now else TINT if done or plain_list else WASH)]
        if done:
            drawing.append(shapes.path([(7, 12.5), (10.5, 16), (17, 8.5)], line=ACCENT, width=2.2))
        else:
            color = INK if now else ACCENT if plain_list else SOFT
            drawing.append(shapes.text(size / 2, (size - ruler.tall(SMALL)) / 2, i, size=SMALL, bold=True, color=color, align="middle"))
        for k, line in enumerate(lines):
            drawing += ruler.write(line, size + 12, 22 * k + (size - ruler.tall()) / 2, color=SOFT if done else INK)
        rows.append((10 if rows else 0, size + 12 + ruler.reach(lines), max(size, 22 * len(lines) + 2), drawing))
    return rows


def timeline_rows(block, ruler, width):
    """A line down the card with a dot for each event: when it was at the left, what happened at the right."""
    room, rows = min(ruler.widest([when for when, _ in block.items], BODY, True), width * 0.3), []
    line = room + 18
    for i, (when, what) in enumerate(block.items):
        first, last = i == 0, i + 1 == len(block.items)
        dates, lines = ruler.wrap(when, room, BODY, True), ruler.wrap(runs(what), min(width, READABLE) - line - 18)
        tall = 21 * max(len(dates), len(lines)) + (0 if last else 14)
        drawing = [shapes.box(line - 1, 11 * first, 2, (11 if last else tall) - 11 * first, fill=FAINT),
                   shapes.oval(line - 5, 6, 10, 10, fill=ACCENT)]
        for k, words in enumerate(dates):
            drawing += ruler.write(words, room - ruler.reach([words]), 21 * k + (21 - ruler.tall()) / 2)
        for k, words in enumerate(lines):
            drawing += ruler.write(words, line + 18, 21 * k + (21 - ruler.tall()) / 2)
        rows.append((0, line + 18 + ruler.reach(lines), tall, drawing))
    return rows


# Tables ----------------------------------------------------------------------------------------------------------------------------

CELL, SPACE = 14, 24                    # size of the text in a table, and the space between two columns
TAIL = re.compile(r"(?:[.,]\d{1,2}|[.,]\d{4,})?\D*$")       # from the decimal sign to the end


def columns_of(table):
    """The cells of each column, and whether it holds numbers only: [(cells, True or False)]."""
    columns = [[re.sub(r"^[-–](?=[\d$€£])", "−", str(row[i]).strip()) for row in table.rows] for i in range(len(table.head))]
    known = [[cell for cell in column if not UNKNOWN.match(cell)] for column in columns]
    return [(column, bool(cells) and all(number(cell) is not None for cell in cells)) for column, cells in zip(columns, known)]


class Grid:
    """A table with the widths that its columns want."""

    def __init__(self, table, ruler):
        self.head, self.ruler = table.head, ruler
        columns, self.numeric = zip(*columns_of(table))
        self.lines = list(zip(*columns))
        known = [[cell for cell in column if not UNKNOWN.match(cell)] for column in columns]
        ruler.learn([(cell, CELL, False, False) for column in columns for cell in column] + [(name, SMALL, True, False) for name in table.head])
        self.tails = [ruler.widest([TAIL.search(cell).group() for cell in cells], CELL) if numbers else 0
                      for cells, numbers in zip(known, self.numeric)]
        self.wanted, self.least = [], []
        for name, cells, numbers, tail in zip(table.head, known, self.numeric, self.tails):
            title = ruler.width(str(name), SMALL, True)
            if numbers:
                whole = ruler.widest([cell[:TAIL.search(cell).start()] for cell in cells], CELL) + tail
                self.wanted.append(max(title, whole))
                self.least.append(max(whole, min(title, ruler.widest(str(name).split(), SMALL, True))))
            else:
                whole = max([title] + [ruler.reach(ruler.wrap(runs(cell), math.inf, CELL), CELL) for cell in cells])
                longest = max([ruler.widest(str(name).split(), SMALL, True)] + [ruler.widest(cell.split(), CELL) for cell in cells if cell])
                self.wanted.append(whole)
                self.least.append(min(whole, max(130, min(220, longest))))

    def widths(self, width):
        """The width of each column. Texts give way before numbers do, and the widest texts first."""
        room = width - SPACE * (len(self.wanted) - 1)
        if sum(self.wanted) <= room:
            wide = list(self.wanted)
            if len(wide) > 1 and not self.numeric[0] and all(self.numeric[1:]):
                wide[0] += room - sum(wide)
            return wide
        # The names of number columns break into lines before any text has to.
        fixed = sum(w for w, numbers in zip(self.least, self.numeric) if numbers)
        texts = sorted(w for w, numbers in zip(self.wanted, self.numeric) if not numbers)
        room, limit = max(room - fixed, 40 * len(texts)), 0
        for i, wide in enumerate(texts):
            limit = room / (len(texts) - i)
            if wide > limit:
                break
            room -= wide
        wide = [least if numbers else min(w, limit) for w, least, numbers in zip(self.wanted, self.least, self.numeric)]
        left = width - SPACE * (len(wide) - 1) - sum(wide)
        for i in (i for i, numbers in enumerate(self.numeric) if numbers and left > 0):
            more = min(left, self.wanted[i] - wide[i])
            wide[i], left = wide[i] + more, left - more
        return wide

    def rows(self, width):
        ruler, widths = self.ruler, self.widths(width)
        used = sum(widths) + SPACE * (len(widths) - 1)
        lefts = [sum(widths[:i]) + SPACE * i for i in range(len(widths))]
        names = [ruler.wrap(str(name), wide, SMALL, True) for name, wide in zip(self.head, widths)]
        tall, drawing = max(len(lines) for lines in names) * 17 + 8, []
        for lines, left, wide, numbers in zip(names, lefts, widths, self.numeric):
            for k, line in enumerate(lines):
                x = left + wide - ruler.reach([line], SMALL) if numbers else left
                drawing += ruler.write(line, x, tall - 8 - 17 * (len(lines) - k), SMALL, SOFT)
        rows = [(0, used, tall, [*drawing, shapes.box(0, tall - 1, used, 1, fill=FAINT)])]
        for row in self.lines:
            cells = [ruler.wrap(runs(cell) or "–", wide if not numbers else math.inf, CELL)
                     for cell, wide, numbers in zip(row, widths, self.numeric)]
            tall, drawing = max(len(lines) for lines in cells) * 20 + 11, []
            for lines, cell, left, wide, numbers, tail in zip(cells, row, lefts, widths, self.numeric, self.tails):
                for k, line in enumerate(lines):
                    x = left
                    if numbers:
                        # The decimal signs stand below each other, whatever follows them.
                        words = line[0][1]
                        whole = words[:TAIL.search(words).start()] if number(words) is not None else words
                        x += wide - ruler.width(whole, CELL) - (tail if whole is not words else 0)
                    drawing += ruler.write(line, x, 5 + 20 * k + (20 - ruler.tall(CELL)) / 2, CELL, SOFT if UNKNOWN.match(cell) else INK)
            rows.append((0, used, tall, [*drawing, shapes.box(0, tall - 1, used, 1, fill=HAIR)]))
        rows[-1][3].pop()
        return rows


# Everything together ------------------------------------------------------------------------------------------------------------------


def rows_of(block, ruler, width, title=True):
    """All rows of a block, with its title and its source."""
    if isinstance(block, Text):
        return text_rows(block, ruler, width)
    if isinstance(block, Steps):
        rows = step_rows(block, ruler, width)
    elif isinstance(block, Timeline):
        rows = timeline_rows(block, ruler, width)
    elif isinstance(block, Table):
        rows = Grid(block, ruler).rows(width)
    elif isinstance(block, Chart):
        rows = charts.rows(block, ruler, width)
    else:
        drawing, (wide, tall) = diagrams.draw(block, ruler, width) if isinstance(block, Diagram) else sketches.draw(block, ruler, width)
        rows = [(0, wide, tall, drawing)]
    source = source_of(block)
    if block.title and title:
        # Together with what follows: a title without its chart would be a puzzle.
        head = [*words_in(block.title, ruler, width, BODY + 1, bold=True), (10, *rows[0][1:])]
        drawing, tall, _ = stacked(head)
        rows = [(0, max(row[1] for row in head), tall, drawing), *rows[1:]]
    return rows + (words_in(source, ruler, width, SMALL, SOFT, gap=8) if source else [])


def source_of(block):
    """Where the numbers come from, or nothing."""
    source = getattr(block, "source", "")
    return source and in_words_of(block, "Source: ", "Fuente: ") + source


def in_words_of(blocks, english, spanish):
    """A fixed word in the language of what is written around it."""
    return spanish if language(all_words(blocks)) == "es" else english


def all_words(thing):
    """Every text in a block, except for where it comes from."""
    if is_dataclass(thing):
        thing = [getattr(thing, field.name) for field in fields(thing) if field.name not in ("kind", "source", "way", "color", "back")]
    return " ".join(map(all_words, thing)) if isinstance(thing, (list, tuple)) else thing if isinstance(thing, str) else ""


def stacked(rows, room=math.inf):
    """The rows below each other: shapes and height. What does not fit into the room is counted and said."""
    drawing, y, left = [], 0, len(rows)
    for i, (gap, wide, tall, inside) in enumerate(rows):
        rest = room - y - gap - (30 if i + 1 < len(rows) else 0)
        if tall > rest and tall > 150 and rest / tall >= 0.75:
            inside, tall = grown(inside, rest / tall), rest         # a picture may shrink a little before it is left out
        if tall > rest:
            break
        drawing += shapes.moved(inside, 0, y + gap)
        y, left = y + gap + tall, left - 1
    return drawing, y, left


def picture(blocks, measure, width=640):
    """Blocks below each other without a frame, for a file or a page: shapes and size."""
    ruler, rows = Ruler(measure), []
    for block in as_blocks(blocks):
        new = rows_of(block, ruler, width)
        rows += [(GAP if rows else 0, *new[0][1:]), *new[1:]] if new else []
    drawing, tall, _ = stacked(rows)
    return drawing, (width, math.ceil(tall))


AMBER, GLOW, HONEY = "#d97706", "#f59e0b", "#fff3d6"
BELL = ((23, 47), (27, 42), (28, 33), (30, 27), (36, 23), (42, 27), (44, 33), (45, 42), (49, 47))


def reminder(due, label, measure, screen, bright=False):
    """What nobody may miss: large letters in the upper middle of the monitor, and one large button that takes them away. `due`: [(the time, what)],
    of which the last three are shown. `bright`: the frame of every other moment, while it calls for its owner."""
    scale, (left, top, across, down) = screen.get("scale") or 1, screen["box"]
    ruler, wide, many = Ruler(measure, scale), min(700, across / scale - 2 * EDGE), len(due) > 1
    pad, icon, size, drawing = 32, 72, 26 if many else 36, []
    x, y = pad + icon + 24, pad
    for at, what in due[-3:]:
        drawing += ruler.write([(0, f"{label} · {at}", True, False)], x, y, HEAD, AMBER)
        y += round(HEAD * 1.6)
        lines = ruler.wrap(what, wide - x - pad, size, True)
        if len(lines) > 4:
            lines = [*lines[:3], [*lines[3][:-1], (lines[3][-1][0], lines[3][-1][1] + " …", *lines[3][-1][2:])]]
        for line in lines:
            drawing += ruler.write(line, x, y, size)
            y += round(size * 1.3)
        y += GAP
    y = max(y, pad + icon + GAP)
    broad, high, words = 180, 58, ruler.size("OK", 22, True)
    button = wide - pad - broad
    drawing += [shapes.box(button, y, broad, high, r=high / 2, fill=GOLD, close=True),
                shapes.text(button + (broad - words[0]) / 2, y + (high - words[1]) / 2, "OK", size=22, bold=True, color=INK)]
    tall = y + high + pad - 4
    back = [shapes.box(-12, -12, wide + 24, tall + 24, r=26, fill=f"{GLOW}{'66' if bright else '22'}"), *shadow(0, 0, wide, tall, 16),
            shapes.box(0, 0, wide, tall, r=16, fill=PAPER, line=GLOW, width=5),
            shapes.oval(pad, pad, icon, icon, fill=HONEY), shapes.path([(pad + a, pad + b) for a, b in BELL], closed=True, fill=AMBER),
            shapes.oval(pad + 34, pad + 18, 4, 6, fill=AMBER), shapes.oval(pad + 31, pad + 49, 10, 6, fill=AMBER)]
    return shapes.moved(grown(back + drawing, scale), round(left + (across - wide * scale) / 2), round(top + max(EDGE * scale, down * 0.14)))


def shadow(x, y, w, h, r):
    """A soft edge below a card, made of a few sheets that hardly show."""
    return [shapes.box(x - grow, y - grow + drop, w + 2 * grow, h + 2 * grow, r=r + grow, fill=f"#0b0f1a{alpha}")
            for grow, drop, alpha in ((7, 5, "08"), (4, 4, "0a"), (2, 2, "0d"))]

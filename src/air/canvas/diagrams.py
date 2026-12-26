"""Boxes and arrows, placed so that nothing overlaps.

The boxes stand in layers, and every arrow leads from one layer to the next. Between two layers of boxes lies a layer for the arrows: each one
has its own place there, as wide as its words, so arrows go around boxes and words never lie on each other. All of this is worked out for a
diagram that runs down. One that runs to the right is the same with width and height exchanged.
"""
from __future__ import annotations

import math

from . import shapes
from .paper import INK, PAPER, SMALL, SOFT, TINT, grown

FONT, LINE, WIDE = 14, 19, 150          # text in a box, its line height, and where it is broken
ASK, ASK_LINE = "#fff4db", "#c98a00"    # a box that asks something is a fork
EDGE, ARROW = "#c9bd3a", "#6b7280"


class Item:
    """A box, or the place where an arrow passes a layer."""

    def __init__(self, across, along, name="", words=()):
        self.across, self.along, self.name, self.words = across, along, name, words
        self.x = self.y = 0.0           # the middle, x across the layers and y along them
        self.back, self.ahead = [], []  # neighbours in the layers before and after: (item, weight)


def lettered(ruler, text, width, size, line):
    lines = ruler.wrap(text, width, size)
    return lines, ruler.reach(lines, size), line * len(lines)


class Plan:
    def __init__(self, diagram, ruler, way):
        self.ruler, self.right = ruler, way == "right"
        self.boxes, self.routes = {}, []
        for name in diagram.boxes:
            lines, wide, tall = lettered(ruler, name, WIDE, FONT, LINE)
            size = max(56, wide + 28), tall + 18
            self.boxes[name] = Item(*(size[::-1] if self.right else size), name, lines)
        ranks = layers(diagram)
        self.levels = [[] for _ in range(2 * max(ranks.values()) + 1)]
        for name in reading_order(diagram, ranks):
            self.levels[2 * ranks[name]].append(self.boxes[name])
        for start, end, words in diagram.links:
            if start == end:
                continue                # drawn as a small loop at its box
            top, bottom = (start, end) if ranks[start] < ranks[end] else (end, start)
            chain, middle = [self.boxes[top]], ranks[top] + ranks[bottom]
            for level in range(2 * ranks[top] + 1, 2 * ranks[bottom]):
                item = Item(6, 0)
                if words and level == middle - (middle + 1) % 2:
                    lines, wide, tall = lettered(ruler, words, 110, SMALL, 16)
                    item = Item(*((tall + 4, wide + 10) if self.right else (wide + 10, tall + 4)), "", lines)
                self.levels[level].append(item)
                chain.append(item)
            chain.append(self.boxes[bottom])
            for a, b in zip(chain, chain[1:]):
                weight = 1 + 3 * (not a.name) + 3 * (not b.name)
                a.ahead.append((b, weight))
                b.back.append((a, weight))
            self.routes.append((chain, start == top))
        self.loops = [(self.boxes[start], words) for start, end, words in diagram.links if start == end]
        self.sort()
        self.level = {id(item): i for i, level in enumerate(self.levels) for item in level}
        self.settle()
        self.size = self.measure()

    # Order and places -------------------------------------------------------------------------------------------------

    def sort(self):
        """Change the order in the layers until few arrows cross."""
        best, count = [list(level) for level in self.levels], self.crossings()
        for turn in range(12):
            if not count:
                break
            down = turn % 2 == 0
            for level in self.levels[1:] if down else self.levels[-2::-1]:
                seat = {id(item): i for other in self.levels for i, item in enumerate(other)}
                mean = {id(item): sum(seat[id(n)] for n, _ in near) / len(near) if (near := item.back if down else item.ahead) else seat[id(item)]
                        for item in level}
                level.sort(key=lambda item: mean[id(item)])
            now = self.crossings()
            if now < count:
                best, count = [list(level) for level in self.levels], now
        self.levels = best

    def crossings(self):
        total = 0
        for level, below in zip(self.levels, self.levels[1:]):
            seat = {id(item): i for i, item in enumerate(below)}
            ends = [seat[id(n)] for item in level for n in sorted((n for n, _ in item.ahead), key=lambda n: seat[id(n)])]
            total += sum(a > b for i, a in enumerate(ends) for b in ends[i + 1:])
        return total

    def settle(self):
        """Move every item as near to its neighbours as the others in its layer allow, again and again, until all of them rest."""
        for level in self.levels:
            x = 0
            for i, item in enumerate(level):
                x += self.apart(level[i - 1], item) if i else 0
                item.x = x
        for turn in range(60):
            for level in self.levels if turn % 2 == 0 else self.levels[::-1]:
                wanted = []
                for item in level:
                    near = item.back + item.ahead
                    weight = sum(w for _, w in near)
                    wanted.append((sum(n.x * w for n, w in near) / weight if near else item.x, weight or 0.1))
                for item, x in zip(level, spaced(wanted, [self.apart(a, b) for a, b in zip(level, level[1:])])):
                    item.x = x
        y = 0
        for i, level in enumerate(self.levels):
            deep = max((item.along for item in level), default=0)
            for item in level:
                item.y = y + deep / 2
                if item.name and (self.right or deep - item.along <= LINE):
                    item.along = deep   # boxes side by side look calmer with the same size
            lean = max((abs(item.x - n.x) for item in level for n, _ in item.ahead), default=0)
            y += deep + max(20 if self.right else 17, min(40, lean / 7))

    def apart(self, a, b):
        """The distance between the middles of two neighbours in a layer."""
        return (a.across + b.across) / 2 + (22 if a.name and b.name and not self.right else 14)

    def measure(self):
        """Move everything to begin at 0, 0, and return the width and height."""
        items = [item for level in self.levels for item in level]
        left = min(item.x - item.across / 2 for item in items) - 1
        for item in items:
            item.x -= left
        across = max(item.x + item.across / 2 for item in items) + 1 + (34 if self.loops else 0)
        along = max(item.y + item.along / 2 for item in items) + 1
        return (along, across) if self.right else (across, along)

    # Drawing ----------------------------------------------------------------------------------------------------------

    def draw(self):
        turn = (lambda x, y: (y, x)) if self.right else (lambda x, y: (x, y))
        arrows, notes, ports = [], [], self.ports()
        for number, (chain, forward) in enumerate(self.routes):
            first, last = chain[0], chain[-1]
            stops = [(ports[number, 0], first.y + first.along / 2, True)]
            for i, item in enumerate(chain[1:-1], 1):
                if item.words:
                    stops.append((item.x, item.y, False))
                    notes += note(self.ruler, item.words, *turn(item.x, item.y))
                elif i % 2 == 0:        # straight on between two boxes of this layer
                    half = max(other.along for other in self.levels[self.level[id(item)]]) / 2
                    stops += [(item.x, item.y - half, True), (item.x, item.y + half, True)]
            stops.append((ports[number, 1], last.y - last.along / 2, True))
            arrows += arrow([turn(*point) for point in curved(stops if forward else stops[::-1])])
        for box, words in self.loops:
            x, y = box.x + box.across / 2, box.y
            arrows += arrow([turn(x + 24 * abs(math.sin(math.pi * i / 16)) ** 0.7, y - 9 * math.cos(math.pi * i / 16)) for i in range(17)])
        boxes = []
        for item in self.boxes.values():
            boxes += box_with(self.ruler, item.words, *turn(item.x, item.y), *turn(item.across, item.along), item.name.endswith("?"))
        return arrows + boxes + notes, self.size

    def ports(self):
        """Where each arrow leaves and enters its boxes: side by side in the order of where they come from, so they do not cross at once."""
        result = {}
        for side in (0, 1):
            for box in self.boxes.values():
                here = [(chain[1 if side == 0 else -2].x, number) for number, (chain, _) in enumerate(self.routes) if chain[-side] is box]
                step = min(16, (box.across - 24) / max(1, len(here) - 1))
                for i, (_, number) in enumerate(sorted(here)):
                    result[number, side] = box.x + (i - (len(here) - 1) / 2) * step
        return result


# Pieces ----------------------------------------------------------------------------------------------------------------------------------


def written(ruler, lines, x, y, size, line, color):
    """Lines of text around a middle."""
    top = y - line * len(lines) / 2 + (line - ruler.tall(size)) / 2
    return [shapes.text(x, top + line * i, words[0][1], size=size, color=color, align="middle") for i, words in enumerate(lines)]


def box_with(ruler, lines, x, y, wide, tall, asks=False):
    return [shapes.box(x - wide / 2, y - tall / 2, wide, tall, r=8, fill=ASK if asks else TINT, line=ASK_LINE if asks else EDGE, width=1.2),
            *written(ruler, lines, x, y, FONT, LINE, INK)]


def note(ruler, lines, x, y):
    """Words on an arrow. They cover the line behind them."""
    wide, tall = ruler.reach(lines, SMALL), 16 * len(lines)
    return [shapes.box(x - wide / 2 - 4, y - tall / 2, wide + 8, tall, r=4, fill=PAPER), *written(ruler, lines, x, y, SMALL, 16, SOFT)]


def arrow(points):
    """A line along these points with a head at its end."""
    tip = points[-1]
    back = next((point for point in reversed(points) if math.dist(point, tip) >= 9), points[0])
    far = math.dist(back, tip) or 1
    dx, dy = (tip[0] - back[0]) / far * 10, (tip[1] - back[1]) / far * 10
    body = [point for point in points if math.dist(point, tip) > 9] or points[:1]
    foot = tip[0] - dx, tip[1] - dy
    head = [tip, (foot[0] - dy * 0.46, foot[1] + dx * 0.46), (foot[0] + dy * 0.46, foot[1] - dx * 0.46)]
    return [shapes.path([*body, (tip[0] - dx * 0.8, tip[1] - dy * 0.8)], line=ARROW, width=1.6), shapes.path(head, closed=True, fill=ARROW)]


def curved(stops):
    """A soft line through stops of (x, y, whether it passes there straight along the diagram; otherwise it leans towards where it goes)."""
    points, slopes = [stops[0][:2]], []
    for i, (x, y, straight) in enumerate(stops):
        (ax, ay, _), (bx, by, _) = stops[max(0, i - 1)], stops[min(len(stops) - 1, i + 1)]
        slopes.append(0 if straight else (bx - ax) / (by - ay))
    for (ax, ay, _), (bx, by, _), lean, lean_too in zip(stops, stops[1:], slopes, slopes[1:]):
        far = by - ay
        for i in range(1, 13):
            t = i / 12
            leave, arrive, there = t * (1 - t) ** 2 * 1.5, -t * t * (1 - t) * 1.5, t * t * (3 - 2 * t)
            points.append((ax + there * (bx - ax) + (leave * lean + arrive * lean_too) * far, ay + (there + leave + arrive) * far))
    return points


def spaced(wanted, gaps):
    """Places as near as possible to the wanted ones, [(place, weight)], that keep the order and the gaps. (Regression by joining neighbours.)"""
    groups, offset = [], 0              # [sum of weighted places, weight, count]
    for i, (place, weight) in enumerate(wanted):
        offset += gaps[i - 1] if i else 0
        groups.append([(place - offset) * weight, weight, 1])
        while len(groups) > 1 and groups[-2][0] / groups[-2][1] > groups[-1][0] / groups[-1][1]:
            total, weight, count = groups.pop()
            groups[-1] = [groups[-1][0] + total, groups[-1][1] + weight, groups[-1][2] + count]
    result, offset = [], 0
    for total, weight, count in groups:
        for _ in range(count):
            offset += gaps[len(result) - 1] if result else 0
            result.append(total / weight + offset)
    return result


# Layers ----------------------------------------------------------------------------------------------------------------------------------


def layers(diagram):
    """The layer of each box: below everything that leads to it. An arrow that would close a circle counts the other way round."""
    ahead = {name: [end for start, end, _ in diagram.links if start == name and end != name] for name in diagram.boxes}
    aims = {end for ends in ahead.values() for end in ends}
    done, order, open_now, kept = set(), [], set(), {name: [] for name in ahead}

    def visit(name):
        done.add(name)
        open_now.add(name)
        for end in ahead[name]:
            if end in open_now:
                kept[end].append(name)
                continue
            kept[name].append(end)
            if end not in done:
                visit(end)
        open_now.discard(name)
        order.append(name)

    for name in [name for name in ahead if name not in aims] + list(ahead):
        if name not in done:
            visit(name)
    ranks = dict.fromkeys(ahead, 0)
    for _ in order:                     # reversed arrows are not in the order of the visit, so it takes several rounds
        for name in reversed(order):
            for end in kept[name]:
                ranks[end] = max(ranks[end], ranks[name] + 1)
    for name in ahead:
        if name not in aims and kept[name]:
            ranks[name] = max(ranks[name], min(ranks[end] for end in kept[name]) - 1)      # a beginning stands close to where it leads
    lowest = min(ranks.values())
    return {name: rank - lowest for name, rank in ranks.items()}


def reading_order(diagram, ranks):
    """Boxes that belong together one after the other, from the first one on."""
    ahead = {name: [end for start, end, _ in diagram.links if start == name] for name in diagram.boxes}
    seen, order = set(), []
    for first in sorted(diagram.boxes, key=lambda name: ranks[name]):
        waiting = [first]
        while waiting:
            name = waiting.pop()
            if name not in seen:
                seen.add(name)
                order.append(name)
                waiting += reversed(ahead[name])
    return order


# Other forms ---------------------------------------------------------------------------------------------------------------------------


def circle_of(diagram):
    """The boxes in order when the whole diagram is one circle, or nothing."""
    after = {start: end for start, end, _ in diagram.links}
    boxes = diagram.boxes
    if not 3 <= len(boxes) <= 9 or len(diagram.links) != len(boxes) or set(after) != set(boxes) or set(after.values()) != set(boxes):
        return []
    order = [boxes[0]]
    while after[order[-1]] != order[0]:
        order.append(after[order[-1]])
    return order if len(order) == len(boxes) else []


class Ring:
    """A circle of boxes, clockwise from the top."""

    def __init__(self, diagram, ruler, order):
        self.ruler, self.order = ruler, order
        self.words = {start: words for start, _, words in diagram.links}
        self.notes = [lettered(ruler, self.words[name], 90, SMALL, 16) for name in order]
        self.boxes = [lettered(ruler, name, 120, FONT, LINE) for name in order]
        self.boxes = [(lines, max(56, wide + 28), tall + 18) for lines, wide, tall in self.boxes]
        self.turns = [2 * math.pi * i / len(order) for i in range(len(order))]
        a, b = 60.0, 60.0
        while not self.roomy(a, b):
            a, b = a + 6, b + 4
        self.a, self.b = a, b
        self.left = -min(math.sin(t) * a - w / 2 for t, (_, w, _) in zip(self.turns, self.boxes)) + 1
        self.top = -min(-math.cos(t) * b - h / 2 for t, (_, _, h) in zip(self.turns, self.boxes)) + 1
        self.size = (max(math.sin(t) * a + w / 2 for t, (_, w, _) in zip(self.turns, self.boxes)) + self.left + 1,
                     max(-math.cos(t) * b + h / 2 for t, (_, _, h) in zip(self.turns, self.boxes)) + self.top + 1)

    def spot(self, turn, a, b):
        return math.sin(turn) * a, -math.cos(turn) * b

    def arc(self, i, a, b):
        """The part of the circle between box i and the next one."""
        start, end = self.turns[i], self.turns[(i + 1) % len(self.turns)] or 2 * math.pi
        points = [self.spot(start + (end - start) * k / 60, a, b) for k in range(61)]
        for j in (i, (i + 1) % len(self.turns)):
            (x, y), (_, w, h) = self.spot(self.turns[j], a, b), self.boxes[j]
            points = [p for p in points if abs(p[0] - x) > w / 2 + 3 or abs(p[1] - y) > h / 2 + 3]
        return points

    def roomy(self, a, b):
        """Whether the boxes stand apart, and each arrow can be seen, also beside its words."""
        spots = [(*self.spot(turn, a, b), wide, tall) for turn, (_, wide, tall) in zip(self.turns, self.boxes)]
        if any(abs(x - u) < (w + p) / 2 + 16 and abs(y - v) < (h + q) / 2 + 16
               for i, (x, y, w, h) in enumerate(spots) for u, v, p, q in spots[i + 1:]):
            return False
        for i, (_, wide, tall) in enumerate(self.notes):
            arc = self.arc(i, a, b)
            far = math.dist(arc[0], arc[-1]) if len(arc) > 2 else 0
            if far < 34 or wide and far < 36 + (abs(arc[-1][0] - arc[0][0]) * wide + abs(arc[-1][1] - arc[0][1]) * tall) / far:
                return False
        return True

    def draw(self):
        arrows, boxes, notes = [], [], []
        for i, (lines, wide, tall) in enumerate(self.boxes):
            arc = [(x + self.left, y + self.top) for x, y in self.arc(i, self.a, self.b)]
            arrows += arrow(arc)
            if self.notes[i][0]:
                notes += note(self.ruler, self.notes[i][0], *arc[len(arc) // 2 - 1])
            x, y = self.spot(self.turns[i], self.a, self.b)
            boxes += box_with(self.ruler, lines, x + self.left, y + self.top, wide, tall)
        return arrows + boxes + notes, self.size


class Snake:
    """A long chain in rows: to the right, down, and back to the left."""

    def __init__(self, diagram, ruler, order, width):
        self.ruler, words = ruler, {start: words for start, _, words in diagram.links}
        self.notes = [lettered(ruler, words.get(name, ""), 90, SMALL, 16) for name in order]
        self.boxes = [lettered(ruler, name, 120, FONT, LINE)[0] for name in order]
        self.wide = max(ruler.reach(lines, FONT) for lines in self.boxes) + 28
        self.tall = LINE * max(len(lines) for lines in self.boxes) + 18
        across, down = max(34, 26 + max(wide for _, wide, _ in self.notes)), max(30, 26 + max(tall for _, _, tall in self.notes))
        self.columns = max(2, int((width + across) // (self.wide + across)))
        self.step = self.wide + across, self.tall + down
        rows = math.ceil(len(order) / self.columns)
        self.size = self.columns * self.step[0] - across + 2, rows * self.step[1] - down + 2

    def draw(self):
        arrows, boxes, notes = [], [], []
        places = []
        for i in range(len(self.boxes)):
            row, column = divmod(i, self.columns)
            column = self.columns - 1 - column if row % 2 else column
            places.append((1 + self.wide / 2 + column * self.step[0], 1 + self.tall / 2 + row * self.step[1]))
        for i, ((x, y), lines) in enumerate(zip(places, self.boxes)):
            boxes += box_with(self.ruler, lines, x, y, self.wide, self.tall)
            if i + 1 < len(places):
                (bx, by), side, end = places[i + 1], self.wide / 2, self.tall / 2
                way = 1 if bx > x else -1
                line = [(x, y + end), (x, by - end)] if bx == x else [(x + side * way, y), (bx - side * way, y)]
                arrows += arrow(line)
                if self.notes[i][0]:
                    notes += note(self.ruler, self.notes[i][0], (line[0][0] + line[1][0]) / 2, (line[0][1] + line[1][1]) / 2)
        return arrows + boxes + notes, self.size


def plans(diagram, ruler, width):
    """The forms this diagram can take."""
    order = circle_of(diagram) if not diagram.way else []
    if order:
        return [Ring(diagram, ruler, order)]
    result = [Plan(diagram, ruler, way) for way in ([diagram.way] if diagram.way else ["down", "right"])]
    if len(diagram.boxes) >= 8 and all(len(level) == 1 for level in result[0].levels):
        result.append(Snake(diagram, ruler, diagram.boxes, width))
    return result


def draw(diagram, ruler, width):
    """The shapes and the size, in the form that has to shrink least."""
    best = min(plans(diagram, ruler, width), key=lambda plan: (round(max(1.0, plan.size[0] / width), 2), plan.size[1]))
    drawing, (wide, tall) = best.draw()
    if wide > width:
        drawing, tall, wide = grown(drawing, width / wide), tall * width / wide, width
    return shapes.moved(drawing, max(0, (width - wide) / 2), 0), (width, tall)

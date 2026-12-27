"""What happens on one monitor while it is watched: copies of it are compared in squares. The same rules as in windows/stir.cs."""
from collections import deque
import math

from base import EMPTY, join, meet

SIDE, EXACT = 32, 300               # pixels; more squares than this are not looked at pixel by pixel
# Seconds: what changes in a third of the copies of so long never rests (many small pictures move only ten times a second); until it was still for so
# long; and when it has not moved for so long, it does not count as moving now.
LOOK, CALM, PAUSE = 1.0, 2.0, 0.5
LONG_AGO = -1000.0


class Squares:
    def __init__(self, area, scale=1.0):
        self.area, self.scale = area, scale
        self.across, self.down = -(-area[2] // SIDE), -(-area[3] // SIDE)
        count = self.across * self.down
        self.restless, self.still = set(), [0.0] * count
        self.copies, self.clock, self.since, self.gap = deque(), 0.0, 0.0, 0.0      # the clock counts only the time in which it was watched
        # When each last changed in a way that is waited for; what it was before; what changed of it.
        self.last, self.other, self.boxes = {}, {}, {}

    def square(self, i):
        x, y = i % self.across * SIDE, i // self.across * SIDE
        return x, y, min(SIDE, self.area[2] - x), min(SIDE, self.area[3] - y)

    def begin(self, gap):
        """A new watching, so many seconds after the last copy. How the squares behaved before is kept, unless that is long ago."""
        self.gap, self.last, self.other, self.boxes = gap, {}, {}, {}
        if gap > 3:
            self.copies.clear()
            self.since = self.clock

    def add(self, before, now, passed, step, part, blind=()):
        """One more copy, taken `passed` seconds after the watching began and `step` seconds after the one before; 0 for the first, which may be
        compared with a very old one. `part`: only there; `blind`: not there. Both are pixels of the desktop."""
        self.clock += step
        changed, counted = self.compare(before, now, part, blind), []
        exact = len(changed) <= EXACT
        for group in self.groups(changed):
            boxes = {i: self.differ(before, now, i) if exact else self.square(i) for i in group}
            if exact and self.is_caret(join(list(boxes.values()))):
                continue
            counted += group
            # What goes back to what it was a moment ago, such as a blinking block or a button that is let go, is nothing more to wait for.
            back = False
            if len(group) <= 4:
                back = all(self.other.get(i) == self.pixels(now, i) for i in group)
                self.other.update((i, self.pixels(before, i)) for i in group)
            film = 2 * sum(i in self.restless for i in group) >= len(group)         # a film moves in some of its squares only now and then
            for i in group:
                self.boxes[i], self.still[i] = join([self.boxes.get(i, EMPTY), boxes[i]]), 0.0
                self.last[i] = self.last.get(i, LONG_AGO) if back else passed
                if film:
                    self.restless.add(i)
        for i in range(len(self.still)):
            if i not in changed:
                self.still[i] += step
                # What looks the same after a break has not moved in it.
                if self.still[i] >= CALM or not step and self.gap > 0.3:
                    self.restless.discard(i)
        if step:
            self.copies.append((self.clock, counted))
        while len(self.copies) > 5 and self.copies[0][0] <= self.clock - LOOK:      # a slow computer needs longer for as many
            self.copies.popleft()
        if self.clock - self.since < LOOK or len(self.copies) < 5:
            return
        times = {}
        for _, squares in self.copies:
            for i in squares:
                times[i] = times.get(i, 0) + 1
        self.restless.update(i for i, count in times.items() if 3 * count >= len(self.copies))

    # What it says ------------------------------------------------------------------------------------------------------

    def moves(self, i):
        return i in self.restless and self.still[i] < PAUSE

    def box(self, moving):
        """Around what has changed, in pixels of the desktop; without, or only, what moves by itself. EMPTY when there is nothing."""
        x, y, w, h = join([box for i, box in self.boxes.items() if self.moves(i) == moving])
        return (x + self.area[0], y + self.area[1], w, h) if w else EMPTY

    def parts(self):
        """The same without what moves by itself, a box for each group of squares that touch each other. Of very many only the box around all."""
        around = [join([self.boxes[i] for i in group]) for group in self.groups(i for i in self.boxes if not self.moves(i))]
        found = [(x + self.area[0], y + self.area[1], w, h) for x, y, w, h in around if w]
        return found if len(found) <= 30 else [self.box(False)]

    def when(self):
        """When something last changed that is waited for, in seconds since the watching began."""
        return max((at for i, at in self.last.items() if not self.moves(i)), default=LONG_AGO)

    def is_small(self):
        """Whether all that has changed is a small part of the monitor."""
        return sum(box[2] * box[3] for i, box in self.boxes.items() if not self.moves(i)) < 0.02 * self.area[2] * self.area[3]

    def fills(self, window):
        """Whether most of a window moves by itself."""
        x, y, w, h = meet(window, self.area)
        inside = x - self.area[0], y - self.area[1], w, h
        moving = sum(math.prod(meet(self.square(i), inside)[2:]) for i in self.boxes if self.moves(i))
        return moving * 2 > w * h > 0

    def is_caret(self, box):
        """Only the line where text goes in is so thin. A letter that was typed moves this line as well, and is wider with it."""
        return 0 < box[2] <= math.ceil(3 * self.scale) and box[2] < box[3] <= 200 * self.scale

    # The pixels --------------------------------------------------------------------------------------------------------

    def compare(self, a, b, part, blind):
        """The numbers of the squares that are not the same in both."""
        changed, line = set(), 4 * self.area[2]
        if a == b:
            return changed
        for row in range(self.down):
            left = []
            for column in range(self.across):
                x, y, w, h = self.square(row * self.across + column)
                here = x + self.area[0], y + self.area[1], w, h
                if meet(here, part) != EMPTY and all(meet(here, box) == EMPTY for box in blind):
                    left.append(column)
            for y in range(row * SIDE, min((row + 1) * SIDE, self.area[3])):
                one, other = a[y * line:(y + 1) * line], b[y * line:(y + 1) * line]
                if one == other:
                    continue
                more = [column for column in left
                        if one[4 * SIDE * column:4 * SIDE * (column + 1)] != other[4 * SIDE * column:4 * SIDE * (column + 1)]]
                changed.update(row * self.across + column for column in more)
                left = [column for column in left if column not in more]
                if not left:
                    break
        return changed

    def lines(self, copy, i):
        x, y, w, h = self.square(i)
        return [bytes(copy[4 * (line * self.area[2] + x):4 * (line * self.area[2] + x + w)]) for line in range(y, y + h)]

    def pixels(self, copy, i):
        return b"".join(self.lines(copy, i))

    def differ(self, a, b, i):
        """Around the pixels of a square that are not the same in both."""
        x, y, found = *self.square(i)[:2], []
        for line, (one, other) in enumerate(zip(self.lines(a, i), self.lines(b, i))):
            if one != other:
                bits = int.from_bytes(one, "little") ^ int.from_bytes(other, "little")
                first, last = ((bits & -bits).bit_length() - 1) // 32, (bits.bit_length() - 1) // 32
                found.append((x + first, y + line, last - first + 1, 1))
        return join(found)

    def groups(self, changed):
        """Squares that touch each other belong together."""
        rest = set(changed)
        while rest:
            group = [rest.pop()]
            for i in group:
                x, y = i % self.across, i // self.across
                beside = {b * self.across + a for b in range(y - 1, y + 2) for a in range(max(0, x - 1), min(self.across, x + 2))} & rest
                rest -= beside
                group += beside
            yield group

"""A small screen that understands what terminals are sent, so that a test sees what an owner would see."""
import queue
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from air.console import Console  # noqa: E402
from air.prose import wide  # noqa: E402

SEQUENCE = re.compile(r"\x1b\[([?>]?)([\d;]*)([A-Za-z])|\x1b\](.*?)(?:\x07|\x1b\\)|\x1b[=>78cM]")


class Screen:
    """Rows of cells, with everything that has scrolled away above them."""

    def __init__(self, columns=60, height=16):
        self.columns, self.height = columns, height
        self.cells, self.gone, self.x, self.y = [[]], [], 0, 0
        self.bells, self.rest, self.hidden = 0, "", False

    def feed(self, text):
        text, self.rest = self.rest + text, ""
        i = 0
        while i < len(text):
            char = text[i]
            if char == "\x1b":
                found = SEQUENCE.match(text, i)
                if not found:
                    if len(text) - i < 200:
                        self.rest = text[i:]
                        return
                    raise ValueError(f"unknown sequence {text[i:i + 20]!r}")
                self.control(found)
                i = found.end()
                continue
            i += 1
            if char == "\n":
                self.down()
                self.x = 0          # a console and a Unix terminal both begin a new line at its left end
            elif char == "\r":
                self.x = 0
            elif char == "\a":
                self.bells += 1
            elif char == "\b":
                self.x = max(0, self.x - 1)
            elif char >= " ":
                self.put(char)

    def put(self, char):
        size = wide(char)
        if not size:
            row = self.cells[self.y]
            if self.x and self.x <= len(row):
                row[self.x - 1] += char
            return
        if self.x + size > self.columns:
            self.down()
            self.x = 0
        row = self.cells[self.y]
        row += [" "] * (self.x + size - len(row))
        row[self.x] = char
        if size == 2:
            row[self.x + 1] = ""
        self.x += size

    def down(self):
        self.y += 1
        if self.y == len(self.cells):
            self.cells.append([])
        if len(self.cells) > self.height:
            self.gone.append(self.cells.pop(0))
            self.y -= 1

    def control(self, found):
        mark, numbers, kind = found.group(1), found.group(2), found.group(3)
        if kind is None or mark and kind not in "hl":
            return
        count = [int(n or 0) for n in numbers.split(";")]
        n = max(1, count[0])
        if kind == "A":
            self.y = max(0, self.y - n)
        elif kind == "B":
            self.y = min(len(self.cells) - 1, self.y + n)
        elif kind == "C":
            self.x = min(self.columns - 1, self.x + n)
        elif kind == "D":
            self.x = max(0, self.x - n)
        elif kind == "G":
            self.x = n - 1
        elif kind in "Hf":
            row, column = (count + [1])[:2]
            while len(self.cells) < max(1, row):
                self.cells.append([])
            self.y, self.x = max(1, row) - 1, max(1, column) - 1
        elif kind == "J":
            if count[0] == 0:
                del self.cells[self.y][self.x:]
                del self.cells[self.y + 1:]
            elif count[0] == 2:
                self.cells = [[] for _ in self.cells]
            elif count[0] == 3:
                self.gone = []
        elif kind == "K":
            row = self.cells[self.y]
            if count[0] == 0:
                del row[self.x:]
            elif count[0] == 2:
                row.clear()
            else:
                row[:self.x] = [" "] * min(self.x, len(row))
        elif kind == "X":
            row = self.cells[self.y]
            for x in range(self.x, min(len(row), self.x + n)):
                row[x] = " "
        elif kind in "hl":
            if numbers == "25":
                self.hidden = kind == "l"
        elif kind not in "mtrnc":
            raise ValueError(f"unknown sequence {found.group()!r}")

    def resize(self, columns, height=None):
        """As terminals do it: rows that are too long now go on in the next one."""
        rows, cursor = [], (0, 0)
        for y, row in enumerate(self.cells):
            pieces = [row[i:i + columns] for i in range(0, max(1, len(row)), columns)]
            if y == self.y:
                cursor = (len(rows) + min(self.x // columns, len(pieces) - 1), self.x % columns)
            rows += pieces
        self.columns, self.height = columns, height or self.height
        self.cells, (self.y, self.x) = rows, cursor
        while len(self.cells) > self.height:
            self.gone.append(self.cells.pop(0))
            self.y -= 1

    def rows(self):
        return ["".join(row).rstrip() for row in self.gone + self.cells]

    def text(self):
        return "\n".join(self.rows())

    def line(self):
        """The row of the cursor, with the cursor shown in it."""
        row = "".join(self.cells[self.y]).rstrip()
        before = "".join(self.cells[self.y][:self.x])
        before += " " * (self.x - sum(map(wide, before)))
        return before + "|" + row[len(before):]


class PretendConsole(Console):
    """Keys that a test types, and a Screen in place of a terminal."""

    def __init__(self, columns=60, height=16):
        self.screen, self.typed = Screen(columns, height), queue.Queue()

    def write(self, text):
        self.screen.feed(text)

    def size(self):
        return self.screen.columns, self.screen.height

    def read(self):
        return self.typed.get()

    def type(self, *keys):
        for key in keys:
            self.typed.put(key)

"""What can be shown: only the content, without places, sizes or colours. scene.py turns it into shapes, svg.page() into a web page.

Each block checks itself when it is made and raises ValueError with one sentence. That sentence goes back to the model that wrote the block,
so it says how to do it right.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re

CHARTS = ("bar", "horizontal bar", "line", "pie", "dots")
MOST_SERIES, MOST_POINTS, MOST_BOXES = 8, 200, 30

LINE = re.compile(r"^( *)(?:(#{1,6}) +|([-*•‣▪–]) +|(\d{1,2}[.)]) +|(>) ?)?(.*)$")
LOOKS = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__|`([^`]+)`|(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])"
                   r"|\[([^\]]+)\]\(([^\s)]+)\)")


def runs(words):
    """A line in pieces of one look: [(words, bold, mono)], from **bold** and `code`. Other marks of Markdown are left out."""
    result, end = [], 0
    for found in LOOKS.finditer(words):
        strong, strong_too, code, slanted, link, _ = found.groups()
        inside = strong or strong_too or code or slanted or link
        result += [(words[end:found.start()], False, False), (inside, bool(strong or strong_too), bool(code))]
        end = found.end()
    return [run for run in [*result, (words[end:], False, False)] if run[0]]


@dataclass(frozen=True)
class Text:
    """Words as a model writes them: # headings, - bullets, 1. numbers, > quotations, **bold**, `code`; an empty line makes a new paragraph."""
    text: str

    def lines(self):
        """[(kind, mark, depth, words)]. The kind is heading, item, quote, text, code, or gap for an empty line; the mark is "•" or "1.". The depth
        of a heading is its number of #."""
        result, code = [], False
        for line in str(self.text).replace("\r", "").expandtabs(4).split("\n"):
            if line.strip().startswith("```"):
                code = not code
                continue
            indent, heading, bullet, number, quote, words = LINE.match(line).groups()
            kind = "code" if code else "heading" if heading else "item" if bullet or number else "quote" if quote else "text"
            if not line.strip() or not code and re.fullmatch(r"[-*_ ]{3,}", line):
                kind = "gap"
            result.append((kind, "•" if bullet else (number or "").replace(")", "."), len(heading) if kind == "heading" else min(3, len(indent) // 2),
                           line if code else words.strip()))
        return result


@dataclass(frozen=True)
class Steps:
    """What to do one after the other, and how far it is done."""
    items: tuple
    now: int = 1                # the step to do now, counted from 1; all are done when it lies behind the last one, and 0 is a list to read
    title: str = ""


@dataclass(frozen=True)
class Timeline:
    items: tuple                # ((when, what), ...), the oldest first
    title: str = ""
    source: str = ""

    def __post_init__(self):
        if not 2 <= len(self.items) <= MOST_BOXES:
            raise ValueError(f"A timeline has 2 to {MOST_BOXES} lines, not {len(self.items)}. Write each as: WHEN | WHAT HAPPENED")


@dataclass(frozen=True)
class Table:
    head: tuple                 # the names of the columns
    rows: tuple                 # texts, as many in each row as there are columns
    title: str = ""
    source: str = ""

    def __post_init__(self):
        if not self.head or not self.rows:
            raise ValueError("A table needs a line with the names of the columns, and at least one more line.")
        for row in self.rows:
            if len(row) != len(self.head):
                raise ValueError(f"The table has {len(self.head)} columns ({' | '.join(self.head)}), but the line “{' | '.join(row)}” has "
                                 f"{len(row)}. Write one cell for each column, and - where nothing is known.")


@dataclass(frozen=True)
class Chart:
    kind: str                   # one of CHARTS
    names: tuple                # what stands along the axis: texts, or for dots the numbers of the axis along the bottom
    series: tuple               # ((name, (number or None, one for each of the names)), ...)
    title: str = ""
    unit: str = ""              # what the numbers count: "%", "€", "million people"
    along: str = ""             # what the names are; needed for dots only
    source: str = ""
    tags: tuple = ()            # for dots: what each one is, or nothing

    def __post_init__(self):
        if self.kind not in CHARTS:
            raise ValueError(f"There is no chart “{self.kind}”. Use one of these: {', '.join(CHARTS)}.")
        numbers = [value for _, values in self.series for value in values if value is not None]
        if not numbers:
            raise ValueError("The chart has no numbers. Write one line for each bar or point: its name, then | and its number.")
        if len(self.names) > MOST_POINTS:
            raise ValueError(f"A chart holds at most {MOST_POINTS} lines of numbers, not {len(self.names)}. Combine some of them.")
        if len(self.series) > MOST_SERIES:
            raise ValueError(f"A chart holds at most {MOST_SERIES} numbers for each name, not {len(self.series)}. Write a table instead.")
        for name, values in self.series:
            if len(values) != len(self.names):
                raise ValueError(f"“{name}” has {len(values)} numbers for {len(self.names)} names. Write one number for each, and - where none "
                                 "is known.")
        if not all(math.isfinite(number) for number in numbers + (list(self.names) if self.kind == "dots" else [])):
            raise ValueError("Every number in a chart must be an ordinary one.")


@dataclass(frozen=True)
class Diagram:
    links: tuple                # ((from, to, words on the arrow), ...)
    title: str = ""
    way: str = ""               # "down" or "right"; empty for whichever fits better

    def __post_init__(self):
        if not self.links:
            raise ValueError("The diagram has no arrows. Write one line for each arrow: FROM -> TO")
        if len(self.boxes) > MOST_BOXES:
            raise ValueError(f"A diagram holds at most {MOST_BOXES} boxes, not {len(self.boxes)}. Keep the most important ones.")

    @property
    def boxes(self):
        """The names of all boxes, in the order in which they appear."""
        return tuple(dict.fromkeys(name for link in self.links for name in link[:2]))


@dataclass(frozen=True)
class Part:
    """One thing in a sketch, on a picture that is 100 wide and as high as sketches.SCENE."""
    kind: str                   # a name from sketches.PARTS
    at: tuple                   # x and y of its middle, width, height; for a text its middle and the size of the letters
    color: str = ""             # "#rrggbb"; empty for its usual colour
    words: str = ""             # what a text says; for a thing what it is called in the words below the drawing
    lines: tuple = ()           # of strokes.Line: a shape is drawn with a pen, and `color` is what fills it
    tints: tuple = ()           # other colours for some of its pieces: (("maroon", "blue"),) for a blue roof


@dataclass(frozen=True)
class Sketch:
    parts: tuple                # of Part; what is behind comes first
    title: str = ""
    back: str = ""              # "#rrggbb" of the background; empty for a light sky
    missing: tuple = ()         # what was wished for and cannot be drawn
    said: tuple = ()            # of strokes.Item: what it was made from, to draw it once more in another way

    def __post_init__(self):
        if not self.parts:
            raise ValueError("The picture is empty. Write lines such as: ground: tree, house, person")

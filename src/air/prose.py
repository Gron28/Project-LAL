"""Text as a terminal shows it: wrapped to its width, light Markdown, few colours that suit light and dark backgrounds, and readable without any."""
from __future__ import annotations

from pathlib import Path
import re
import unicodedata

from .basics import clean

CODES = {"bold": "1", "dim": "2", "italic": "3", "link": "4", "gone": "9", "bad": "31", "good": "32", "warn": "33", "code": "36"}
# Each sign with a stand-in of plain letters for terminals that cannot show it.
SIGNS = {"done": ("✓", "+"), "failed": ("✗", "x"), "partial": ("!", "!"), "stopped": ("■", "#"), "note": ("·", "-"), "busy": ("…", "..."),
         "prompt": ("›", ">"), "ask": ("?", "?"), "file": ("→", "->"), "bullet": ("•", "-"), "quote": ("│", "|"), "line": ("─", "-"),
         "more": ("…", "...")}
CLASSIC = {"✓": "√", "✗": "×"}      # what the fonts of the classic Windows console have instead

INLINE = re.compile(r"(?P<ticks>`+)(?P<code>.+?)(?P=ticks)|\*\*(?P<bold>(?=\S).+?)\*\*|(?<!\w)__(?P<bold2>(?=\S).+?)__(?!\w|\.\w)|"
                    r"(?<![\w*])\*(?P<italic>(?=\S)[^*]+?)(?<=\S)\*(?![\w*])|(?<!\w)_(?P<italic2>(?=\S)[^_]+?)(?<=\S)_(?!\w)|"
                    r"\[(?P<label>[^\]]+)\]\((?P<address>[^\s)]+)\)|~~(?P<gone>.+?)~~")
FENCE = re.compile(r"^\s*(?:```|~~~)")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*$")
ITEM = re.compile(r"^(\s*)(?:([-*+])|(\d{1,3})[.)])\s+(.*)$")
RULE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
DIVIDER = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")


def wide(char):
    """The columns that one character takes."""
    if unicodedata.category(char) in ("Mn", "Me", "Cf", "Cc"):
        return 0
    return 2 if unicodedata.east_asian_width(char) in "WF" else 1


def width(text):
    return len(text) if text.isascii() else sum(map(wide, text))


def cut(text, limit, more="…"):
    """On one row, and no wider than this."""
    text = " ".join(text.split())
    if width(text) <= limit:
        return text
    kept, used = "", width(more)
    for char in text:
        if used + wide(char) > limit:
            break
        kept, used = kept + char, used + wide(char)
    return kept.rstrip() + more


class Style:
    """How words are set off. Without colour they are only words.
    `signs`: True for all of them, "classic" for those that every Windows font has, False for plain letters."""

    def __init__(self, colour=True, signs=True):
        self.colour, self.signs = colour, signs

    def __call__(self, text, *kinds):
        codes = ";".join(CODES[kind] for kind in kinds)
        return f"\x1b[{codes}m{text}\x1b[0m" if self.colour and codes and text else text

    def sign(self, name):
        sign, letters = SIGNS[name]
        return letters if not self.signs else CLASSIC.get(sign, sign) if self.signs == "classic" else sign

    def file(self, path):
        """The full path; a click opens it in terminals that know links."""
        path, shown = Path(path), clean(path)
        return f"\x1b]8;;{path.as_uri()}\x1b\\{shown}\x1b]8;;\x1b\\" if self.colour and path.is_absolute() else shown


def inline(text, *kinds):
    """[(text, kinds)] for a line with **bold**, `code` and [links](address)."""
    text, runs, at = clean(text), [], 0
    for found in INLINE.finditer(text):
        runs.append((text[at:found.start()], kinds))
        at = found.end()
        part = found.groupdict()
        if part["code"]:
            runs.append((part["code"], (*kinds, "code")))
        elif part["label"]:
            runs += inline(part["label"], *kinds, "link")
            if part["address"] != part["label"]:
                runs.append((f" ({part['address']})", kinds))
        else:
            kind = "bold" if part["bold"] or part["bold2"] else "gone" if part["gone"] else "italic"
            runs += inline(part["bold"] or part["bold2"] or part["gone"] or part["italic"] or part["italic2"], *kinds, kind)
    runs.append((text[at:], kinds))
    return [run for run in runs if run[0]]


def wrap(runs, limit, style, first="", rest=""):
    """Rows no wider than the limit. A word that fits on a row is never broken, also when a part of it is bold."""
    words, word = [], []
    for text, kinds in runs:
        for char in text:
            if char.isspace():
                if word:
                    words.append(word)
                word = []
            else:
                word.append((char, kinds))
    if word:
        words.append(word)
    rows, row, used = [], [], width(first)
    for word in words:
        size = sum(wide(char) for char, _ in word)
        if row and used + 1 + size > limit:
            rows.append(row)
            row, used = [], width(rest)
        if row:
            row.append((" ", tuple(kind for kind in row[-1][1] if kind in word[0][1])))
            used += 1
        for char in word:
            if used + wide(char[0]) > limit and row:
                rows.append(row)
                row, used = [], width(rest)
            row.append(char)
            used += wide(char[0])
    rows.append(row)
    return [(rest if i else first) + _paint(row, style) for i, row in enumerate(rows)]


def _paint(row, style):
    text, i = "", 0
    while i < len(row):
        end = i
        while end < len(row) and row[end][1] == row[i][1]:
            end += 1
        text += style("".join(char for char, _ in row[i:end]), *row[i][1])
        i = end
    return text


def hard(text, limit):
    """Pieces of at most this width, wherever they end. For program text, where every space counts."""
    pieces, piece, used = [], "", 0
    for char in text.expandtabs(4):
        if used + wide(char) > limit:
            pieces.append(piece)
            piece, used = "", 0
        piece, used = piece + char, used + wide(char)
    return pieces + [piece]


class Prose:
    """Markdown that arrives in pieces. `push` returns the rows that are finished; `open_rows` shows the line that is still being written."""

    def __init__(self, style, limit, margin="  "):
        self.style, self.limit, self.margin = style, max(8, limit), margin
        self.open, self.table, self.code, self.blank = "", [], False, True

    def push(self, piece):
        *lines, self.open = (self.open + clean(piece)).split("\n")
        return self._no_gaps([row for line in lines for row in self._line(line)])

    def open_rows(self):
        rows = [self.margin + self.style(cut(line, self.limit - 4), "dim") for line in self.table[-3:]]
        if not self.open.strip():
            return rows
        if self.code or self.open.lstrip().startswith("|"):
            return rows + [self.margin + self.style(cut(self.open, self.limit - 4), "code" if self.code else "dim")]
        return rows + self._shape(self.open)

    def end(self):
        rows = self.push("\n") if self.open.strip() else []
        self.open = ""
        return rows + self._no_gaps(self._table())

    def _no_gaps(self, rows):
        """Never more than one empty row, and none at the beginning."""
        kept = []
        for row in rows:
            if row.strip() or not self.blank:
                kept.append(row)
            self.blank = not row.strip()
        return kept

    def _line(self, text):
        if self.code:
            if FENCE.match(text):
                self.code = False
                return [""]
            return [self.margin + "  " + self.style(piece, "code") for piece in hard(text, self.limit - 6)]
        if text.strip().startswith("|") and text.count("|") > 1:
            self.table.append(text)
            return []
        rows = self._table()
        if FENCE.match(text):
            self.code = True
            return rows + [""]
        return rows + self._shape(text)

    def _shape(self, text):
        margin, limit, style = self.margin, self.limit, self.style
        if not text.strip():
            return [""]
        if RULE.match(text):
            return [margin + style(style.sign("line") * min(40, limit - 4), "dim")]
        if found := HEADING.match(text):
            return ["", *wrap(inline(found.group(1).replace("**", ""), "bold"), limit, style, margin, margin)]
        if found := ITEM.match(text):
            indent, _, number, words = found.groups()
            sign = f"{number}." if number else style.sign("bullet")
            first = margin + " " * min(8, len(indent.expandtabs(4))) + sign + " "
            return wrap(inline(words), limit, style, first, " " * width(first))
        if text.lstrip().startswith(">"):
            bar = margin + style.sign("quote") + " "
            return wrap(inline(text.lstrip()[1:].strip(), "italic"), limit, style, bar, bar)
        return wrap(inline(text), limit, style, margin, margin)

    def _table(self):
        """Aligned columns. A cell that is too long goes on below."""
        lines, self.table = self.table, []
        if not lines:
            return []
        rows = [[cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", re.sub(r"^\s*\||\|\s*$", "", line))]
                for line in lines if not DIVIDER.match(line)]
        if not rows:
            return []
        across = max(map(len, rows))
        rows = [row + [""] * (across - len(row)) for row in rows]
        bare = [[sum(width(text) for text, _ in inline(cell)) for cell in row] for row in rows]
        sizes = [max(1, *(row[i] for row in bare)) for i in range(across)]
        room = self.limit - len(self.margin) - 2 * (across - 1)
        while sum(sizes) > room and max(sizes) > 6:
            sizes[sizes.index(max(sizes))] -= 1
        right = [len(rows) > 1 and all(re.fullmatch(r"[-+−]?[$€£]?\s?[\d.,\s]+\s?[%€$]?|[-–]?", row[i]) for row in rows[1:]) for i in range(across)]
        shown = []
        for k, row in enumerate(rows):
            cells = [wrap(inline(cell, *(("bold",) if k == 0 and len(rows) > 1 else ())), size, self.style) for cell, size in zip(row, sizes)]
            for i in range(max(map(len, cells))):
                line = []
                for cell, size, to_right in zip(cells, sizes, right):
                    text = cell[i] if i < len(cell) else ""
                    gap = " " * max(0, size - width(bald(text)))
                    line.append(gap + text if to_right else text + gap)
                shown.append(self.margin + "  ".join(line).rstrip())
            if k == 0 and len(rows) > 1:
                shown.append(self.margin + self.style("  ".join(self.style.sign("line") * size for size in sizes), "dim"))
        return ["", *shown, ""]


def bald(text):
    """Without colours and links."""
    return re.sub(r"\x1b\[[0-9;]*m|\x1b\]8;;.*?\x1b\\", "", text)


def rows_of(text, style, limit, margin="  "):
    """A whole text at once."""
    prose = Prose(style, limit, margin)
    return prose.push(text.strip("\n")) + prose.end()

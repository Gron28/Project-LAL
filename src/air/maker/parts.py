"""A document as a small model writes it, in Markdown, read into a title and the blocks of canvas.blocks.

Small models put a code fence around everything, begin with “Here is your letter:”, forget a cell of a table and indent lists by any number of
spaces. That is put right here. What cannot be read is told in one sentence for the model, which then usually repairs it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from ..canvas import read
from ..canvas.blocks import LOOKS, Chart, Diagram, Table, Text
from ..canvas.svg import as_table
from ..speech import language
from . import tables

READERS = {"chart": read.chart, "graph": read.chart, "bar": read.chart, "diagram": read.diagram, "mermaid": read.diagram, "flowchart": read.diagram,
           "sketch": read.sketch, "table": read.table, "timeline": read.timeline, "steps": read.steps}
FENCE = re.compile(r"\s*(?:```+|~~~+)\s*([\w-]*)")
RULE = re.compile(r"\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")
CHAT = re.compile(r"\W*(?:sure|certainly|of course|okay|ok|here(?:'s|’s| is| are)|below is|claro|por supuesto|aqu[ií]|ac[aá]|perfecto|desde luego)\b"
                  r".*[:!.]\**\s*$", re.I)
TAGS = re.compile(r"</?(?:b|i|u|em|strong|small|center|span|div|p|font|sup|sub)\b[^>]*>", re.I)
SLANTED = re.compile(r"(?<![\w_])_(?=[^\s_])([^_]+?)(?<=\S)_(?![\w_])")
ADDRESS = re.compile(r"(https?://[^\s<>\"“”]*[^\s<>\"“”.,;:!?)\]]|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)")
BOX = re.compile(r"\[([ xX✓]?)\]\s+")
PLACE = re.compile(r"\[(?=[^\[\]\n]*[^\W\d_]{2})([^\[\]\n]{2,60})\](?![(:])")          # [Name], which the owner has to fill in


@dataclass
class Paper:
    title: str = ""
    parts: list = field(default_factory=list)       # Text, Table, Chart, Diagram and Sketch, in their order, and Broken
    notes: list = field(default_factory=list)       # those of the tables that were worked out here, as in tables.Sheet

    @property
    def broken(self):
        return [part for part in self.parts if isinstance(part, Broken)]


@dataclass
class Broken:
    """A table or a drawing that could not be read."""
    kind: str                   # table, chart, diagram, sketch or sheet
    text: str
    problem: str                # why, in a sentence for the model that wrote it


@dataclass
class Line:
    """One paragraph of a text."""
    kind: str                   # heading, item, quote, code or text
    words: str                  # with line breaks where they matter
    level: int = 0              # of a heading from 1 on, of an item or its further text from 0 on
    mark: str = ""              # of an item: "•", a number such as "1.", "☐" or "☑"


def paper(text, comma=False, loose=False):
    """The document that a model wrote. `comma` is whether decimals follow a comma in it, `loose` as in tables.sheets."""
    lines, made = unwrapped(text), Paper()
    lang = language(" ".join(lines[:40]))

    def summed(text):
        """A table whose sums are worked out here."""
        sheets, _ = tables.sheets(text, comma, loose=loose)
        made.notes += [note for sheet in sheets for note in sheet.notes]
        return [tables.as_table(sheet, tables.Book(sheets), comma, lang, sheet.name) for sheet in sheets]

    def put(kind, reader, text):
        flush()
        try:
            made.parts += reader(text)
        except ValueError as problem:
            made.parts.append(Broken(kind, text, str(problem)))
    while lines and (not lines[0].strip() or CHAT.match(lines[0]) and lines[0].rstrip("* ").endswith(":")):
        lines.pop(0)
    head = re.match(r"#\s+(.+)|\**(?:title|t[ií]tulo)\**\s*:\**\s*(.+)", lines[0], re.I) if lines else None
    if head:
        made.title = bare(head[1] or head[2])
        lines.pop(0)
    words, i = [], 0

    def flush():
        if any(line.strip() for line in words):
            made.parts.append(Text("\n".join(words).strip("\n")))
        words.clear()

    while i < len(lines):
        line, fence = lines[i], FENCE.match(lines[i])
        if fence:
            inside, i = [], i + 1
            while i < len(lines) and not FENCE.match(lines[i]):
                inside.append(lines[i])
                i += 1
            i += 1
            begins = lambda kind: any(re.match(rf"\s*{kind}\s*:", each, re.I) for each in inside)
            kind = fence[1].lower() or next(filter(begins, ("chart", "sheet")), "")
            if kind == "sheet" or kind == "table" and _calculated(inside):
                put("sheet", summed, "\n".join(inside))
            elif kind in READERS:
                put(READERS[kind].__name__, lambda text, read=READERS[kind]: [read(text)], "\n".join(inside))
            else:
                words += ["```", *inside, "```"]
        elif "|" in line and i + 1 < len(lines) and "|" in lines[i + 1] and (RULE.match(lines[i + 1]) or line.lstrip().startswith("|")):
            rows = []
            while i < len(lines) and "|" in lines[i]:
                rows.append(lines[i])
                i += 1
            if _calculated(rows):
                put("sheet", summed, "\n".join(rows))
            else:
                put("table", lambda text: [table(text.split("\n"))], "\n".join(rows))
        else:
            words.append(line)
            i += 1
    flush()
    made.parts = levelled(made.parts)
    return made


def _calculated(rows):
    """Whether a column of these lines says how it is worked out, such as “Total = Price * Amount”."""
    return any(re.search(r"=\s*[^\W\d(]", cell) for cell in cells(rows[0])) if rows else False


def unwrapped(text):
    """The lines of the document alone: no fence around everything, and no words before it that were meant for the owner."""
    # A line to sign on is no rule and no bold text, which Markdown would make of it.
    lines = [re.sub(r"_{4,}", lambda found: "\u200b".join(found[0]), line) for line in str(text).replace("\r", "").strip().split("\n")]
    first = next((i for i, line in enumerate(lines) if re.match(r"#\s", line)), None)
    chat = lambda line: not line.strip() or CHAT.match(line) or re.fullmatch(r"```+\s*(?:markdown|md|text)?\s*|-{3,}", line)
    if first is not None and all(chat(line) for line in lines[:first]):
        lines = lines[first:]
    elif re.fullmatch(r"```+\s*(?:markdown|md|text)?\s*", lines[0]):
        lines = lines[1:]
    fences = [i for i, line in enumerate(lines) if FENCE.match(line)]
    if len(fences) % 2 and not FENCE.match(lines[fences[-1]])[1]:
        lines = lines[:fences[-1]]          # the end of the fence around everything, and what was said after it
    return lines


def cells(line):
    line = line.strip().removeprefix("|")
    return [cell.replace("\\|", "|").strip() for cell in re.split(r"(?<!\\)\|", line.removesuffix("|"))]


def table(lines):
    """A table from its lines. Rows that are too short or too long are made to fit: a forgotten | is no reason to lose the document."""
    rows = [cells(line) for line in lines if not RULE.match(line)]
    if rows and not any(rows[0]):
        rows.pop(0)
    if len(rows) < 2:
        raise ValueError("A table needs a line with the names of the columns, and at least one more line.")
    wide = len(rows[0])
    return Table(tuple(map(bare, rows[0])), tuple(tuple(row[:wide - 1] + [" ".join(filter(None, row[wide - 1:]))] if len(row) > wide
                                                         else row + [""] * (wide - len(row))) for row in rows[1:]))


def levelled(parts):
    """The headings below the title begin with ##, whatever the model used for the first level of them."""
    shift = 2 - min((depth for part in parts if isinstance(part, Text) for kind, _, depth, _ in part.lines() if kind == "heading"), default=2)
    if not shift:
        return parts
    result = []
    for part in parts:
        if isinstance(part, Text):
            rows, code = part.text.split("\n"), False
            for i, row in enumerate(rows):
                code ^= bool(FENCE.match(row))
                if not code and (found := re.match(r" *(#{1,6}) +", row)):
                    rows[i] = "#" * min(6, len(found[1]) + shift) + " " + row[found.end():]
            part = Text("\n".join(rows))
        result.append(part)
    return result


def lines(block):
    """The paragraphs of a text: [Line]. Lines that were only broken to fit a width are joined, and the levels of a list are counted from 0 on,
    however far it is indented."""
    result, gap = [], True
    for kind, mark, depth, words in block.lines():
        last, words = result[-1] if result else None, words if kind == "code" else words.removesuffix("\\")
        if kind == "gap":
            gap = True
            continue
        if kind == "code":
            if last and last.kind == "code" and not gap:
                last.words += "\n" + words
            else:
                result.append(Line("code", words))
        elif kind == "item":
            box = BOX.match(words)
            result.append(Line("item", words[box.end():] if box else words, depth, "☐☑"[bool(box[1].strip())] if box else mark))
        elif kind == "heading":
            result.append(Line("heading", re.sub(r"\s+#+$", "", words), max(1, depth - 1)))
        elif last and not gap and (last.kind == kind or last.kind == "item" and kind == "text"):
            last.words += (" " if len(last.words.rpartition("\n")[2]) > 70 else "\n") + words
        else:
            after_item = kind == "text" and depth and last and (last.kind == "item" or last.kind == "text" and last.level)
            result.append(Line(kind, words, depth if after_item else 0))
        gap = False
    i = 0
    while i < len(result):
        end = i
        while end < len(result) and (result[end].kind == "item" or result[end].kind == "text" and result[end].level):
            end += 1
        depths = {line.level for line in result[i:end] if line.kind == "item"}
        for line in result[i:end]:
            line.level = max(int(line.kind != "item"), sum(depth < line.level for depth in depths))
        i = max(end, i + 1)
    return result


def _marked(words):
    words = TAGS.sub("", re.sub(r"<br\s*/?>", "\n", words, flags=re.I)).replace("***", "**")
    words = re.sub(r"\\([!-/:-@\[-`{-~])", lambda found: chr(0xe100 + ord(found[1])), words)          # “\*” is a star and no mark
    words = re.sub("_(?:\u200b_)+", lambda found: "\ue000" * (len(found[0]) // 2 + 1), words)       # a line to write on
    return re.sub(r"~~(.+?)~~", r"\1", SLANTED.sub(r"*\1*", words))


def pieces(words):
    """A line in pieces of one look: [(words, bold, italic, code, address of a link)]."""
    # What stands between backticks stays as it is.
    words = "".join(part if i % 2 else _marked(part) for i, part in enumerate(re.split(r"(`[^`\n]+`)", words)))
    result, end = [], 0
    for found in LOOKS.finditer(words):
        strong, strong_too, code, slanted, name, address = found.groups()
        result.append((words[end:found.start()], False, False, False, ""))
        end = found.end()
        inside = strong or strong_too or slanted
        if inside:
            # A bold sentence may hold a link or a name in italics.
            heavy, leaning = bool(strong or strong_too), bool(slanted)
            result += [(each, bold or heavy, italic or leaning, code, link) for each, bold, italic, code, link in pieces(inside)]
        else:
            result.append((code or name, False, False, bool(code), address if name and re.match(r"https?://|mailto:", address) else ""))
    result.append((words[end:], False, False, False, ""))
    real = lambda text: re.sub("[\ue000-\ue17f]", lambda found: chr(ord(found[0]) - 0xe100) if found[0] > "\ue000" else "_", text)
    made = []
    for each, bold, italic, code, link in result:
        for i, part in enumerate(ADDRESS.split(real(each)) if not (code or link) else [real(each)]):
            address = link or (("" if "://" in part else "mailto:") + part if i % 2 else "")
            made += [(part, bold, italic, code, address)] if part else []
    return made


def as_text(title, parts):
    """The document without any marks, for a plain text file."""
    result = [title, "=" * len(title)] if title else []
    for part in parts:
        if isinstance(part, Chart):
            part = as_table(part)
        if isinstance(part, Table):
            rows = [[bare(cell) for cell in row] for row in (part.head, *part.rows)]
            wide = [max(len(row[i]) for row in rows) for i in range(len(part.head))]
            made = ["  ".join(cell.ljust(width) for cell, width in zip(row, wide)).rstrip() for row in rows]
            result.append("\n".join([*([part.title] if part.title else []), made[0], "-" * len(made[0]), *made[1:]]))
        elif isinstance(part, Diagram):
            links = [f"{a} → {b}" + f" ({words})" * bool(words) for a, b, words in part.links]
            result.append("\n".join([*([part.title] if part.title else []), *links]))
        elif isinstance(part, Text):
            last = ""
            for line in lines(part):
                words = line.words if line.kind == "code" else "\n".join(bare(row) for row in line.words.split("\n"))
                words = "  " * line.level + f"{line.mark} {words}" if line.kind == "item" else words
                if line.kind == last == "item":
                    result[-1] += "\n" + words
                else:
                    result.append(words)
                last = line.kind
    return "\n\n".join(result).replace("\n\n=", "\n=", 1) + "\n"


def marked(words):
    """[(words, whether they stand for something that is missing)]: what is left to fill in is made easy to find."""
    result, end = [], 0
    for found in PLACE.finditer(words):
        result += [(words[end:found.start()], False), (found[0], True)]
        end = found.end()
    return [pair for pair in [*result, (words[end:], False)] if pair[0]]


def bare(words):
    """The words alone, without any mark of Markdown."""
    return " ".join("".join(each for each, *_ in pieces(words)).split())

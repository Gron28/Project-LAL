"""Builds the files that Claude makes for the owner: documents, spreadsheets and presentations.

Claude writes plain text (core/abilities.py, MAKING). Code works out the sums, builds the file, and opens it again before it says that it is ready.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
import re

from ..basics import Trouble, words
from ..canvas import scene, svg
from ..canvas.blocks import Text
from ..canvas.paper import grown
from ..canvas.shapes import moved
from ..study.fetch import Failed
from ..study.page import open_file
from . import docx, drawing, export, page, parts, pptx, tables, xlsx
from .formula import core
from .region import region

RESERVED = re.compile(r"^(?:con|prn|aux|nul|com\d|lpt\d)$", re.I)


@dataclass
class Made:
    """What is being made, with the text it comes from."""
    kind: str                   # document, sheet or slides
    source: str                 # as Claude wrote it
    lang: str
    title: str = ""
    content: object = None      # the parts of a document, or the sheets of a spreadsheet
    files: dict = field(default_factory=dict)       # {form: (path, its bytes as they were written)}


class Maker:
    def __init__(self, stop, folder, paint=None):
        """`folder`: where a browser that sees no hidden folders may work. `paint`: draws shapes as a picture, when the helper of the screen can."""
        self.stop, self.folder, self.paint, self.region = stop, folder, paint, region()

    def built(self, made, form, say):
        """(the bytes, the form they really have, what the owner should know about it)."""
        letter, lang, comma = self.region.letter, made.lang, self.region.comma_in(made.lang)
        if made.kind == "sheet":
            if form == "xlsx":
                return xlsx.build(made.content, made.title, lang, letter, comma), form, ""
            sheet = made.content[0]
            note = say("no totals") if sheet.totals or sheet.results else ""
            return b"\xef\xbb\xbf" + xlsx.to_csv(sheet, tables.Book(made.content), comma).encode("utf-8"), form, note
        if form == "png":
            return self._pictured(made.content, say)
        content, title = made.content, made.title
        if form == "docx":
            return docx.build(content, title, lang, letter), form, ""
        if form == "md":
            return (made.source.strip() + "\n").encode("utf-8"), form, ""
        if form == "txt":
            return parts.as_text(title, content).encode("utf-8"), form, ""
        if form == "pptx":
            return pptx.build(title, pptx.deck(title, content), lang), form, ""
        html = page.document(content, title, lang, letter)
        if form == "html":
            return html.encode("utf-8"), form, ""
        try:
            return export.pdf(html, self.stop, self.folder), form, ""
        except Trouble as problem:
            why = say("no form", form=form.upper(), why=f"{problem} {problem.fix}".strip() if export.browser() else say("no browser"))
            return self.built(made, "docx", say)[0], "docx", why

    def _pictured(self, blocks, say):
        shapes, size = scene.picture(blocks, svg.measure, svg.WIDTH)
        around = 24
        shapes, size = moved(shapes, around, around), (size[0] + 2 * around, size[1] + 2 * around)
        try:
            if self.paint:
                return self.paint(grown(shapes, 2), [2 * math.ceil(side) for side in size], "#ffffff"), "png", ""
            return export.png(shapes, size, self.stop, self.folder), "png", ""
        except Trouble as problem:
            why = say("no png", why=f"{problem} {problem.fix}".strip() if export.browser() else say("no browser"))
        return svg.svg(shapes, size, title=drawing.said(blocks[0])).encode("utf-8"), "svg", why

    def opens(self, made):
        """Reads each file again, as another program would. A file that we cannot read ourselves is not called ready."""
        for form, (path, _) in made.files.items():
            if form == "xlsx":
                found, book = xlsx.read(path), tables.Book(made.content)
                for sheet, (_, rows, _) in zip(made.content, found):
                    for row, own in zip(book.rows(sheet), rows[1:]):
                        for a, b in zip(row, own):
                            if isinstance(a, float) and not (isinstance(b, (int, float)) and abs(a - b) <= 1e-9 * max(1, abs(a))):
                                raise Trouble(f"{path.name} holds {b} where {a} should stand.")
            elif form in ("docx", "pptx"):
                try:
                    known = set(words(open_file(path, self.stop).text if form == "docx" else " ".join(pptx.read(path))))
                except Failed as problem:
                    raise Trouble(f"{path.name} cannot be opened again: {problem}.") from problem
                # Word counts the steps of a list by itself, so their numbers stand in no text.
                texts = [line.words for part in made.content if isinstance(part, Text) for line in parts.lines(part)]
                lost = {word for text in texts for word in words(parts.bare(text))} - known
                if len(lost) > 3:
                    raise Trouble(f"{path.name} lacks a part of its text: {', '.join(sorted(lost)[:5])}.")
            elif form == "pdf" and not path.read_bytes().startswith(b"%PDF-"):
                raise Trouble(f"{path.name} is no PDF file.")

    def summary(self, made, path, say):
        """A spreadsheet in one sentence: how much is in it, and its results."""
        name = say.called(path)
        if not any(cell not in (None, "") for sheet in made.content for row in sheet.rows for cell in row):
            return say("columns only", name=name, names=say.names([name for sheet in made.content for name in sheet.names], 20))
        more = self._results(made) if path.suffix != ".csv" else ""
        rows = say.rows(sum(len(sheet.rows) for sheet in made.content))
        rows = say("sheets", count=len(made.content), rows=rows) if len(made.content) > 1 else rows
        return say("sheet", name=name, rows=rows, more=f"; {more}" if more else "")

    def _results(self, made):
        """The totals of a spreadsheet and the lines below its rows, in words."""
        book, results = tables.Book(made.content), []
        for sheet in made.content[:3]:
            for i in sheet.totals:
                results.append((f"Total {core(sheet.columns[i].name)}", book.whole("SUM", i, sheet), sheet.columns[i]))
            results += book.results(sheet)
        comma = self.region.comma_in(made.lang)
        return "; ".join(f"{title} {tables.show(value, column, comma, made.lang)}" for title, value, column in results[:4])


def tidy(name):
    """A name that every system accepts, short enough to be read in a list."""
    name = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", parts.bare(name)).split()).strip(" .") or "File"
    name = name[:61].rsplit(" ", 1)[0].rstrip(" ,;:.–-") if len(name) > 60 else name
    return f"{name} file" if RESERVED.match(name) else name

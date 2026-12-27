"""Presentations: one calm light design, letters as large as the amount of text allows, charts and drawings that can be changed.

deck() sorts a document into slides, gives each one a form and works out what fits. build() writes them for PowerPoint and LibreOffice. Every form is a
real layout with places for text, so that the owner can go on with it.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import product
import re
from xml.etree import ElementTree
import zipfile

from ..basics import plain, unpacked
from ..canvas import scene, svg
from ..canvas.blocks import Chart, Table, Text, runs
from ..canvas.paper import FAINT, HAIR, HAZE, INK, LINK, SERIES, SOFT, Ruler, grown
from ..canvas.shapes import bounds, moved
from ..canvas.svg import clean
from . import drawing
from .drawing import EMU, FONT, fill, line
from .pack import Pack
from .parts import Line, bare, lines, marked, pieces
from .tables import TOTAL

MAIN = "http://schemas.openxmlformats.org/presentationml/2006/main"
P = f'xmlns:p="{MAIN}" {drawing.A} {drawing.R}'
WIDE, TALL = 1280, 720                          # a slide, in pixels
LEFT, TOP, ROOM, DEEP = 72, 176, 1136, 464      # where its content stands: x, y, width, height
GAP = 48                                        # between a text and the chart beside it
SIZES = (28, 26, 24, 22, 20, 18)                # points of the text, the first one that fits
AIRS = (1.0, 0.8, 0.6, 0.45)                    # the space below a paragraph, in letters
STEP = 1.35                                     # how far a level of a list is indented, in letters
PANEL, INSIDE = 330, 28                         # how tall columns are, and the room around their text
CELL = 15                                       # the room at both sides of a cell
NOTES = re.compile(r"^\W*(?:speaker )?(?:notes?|notas?)(?: del orador)?\**\s*:\**\s*", re.I | re.M)
NUMBERED = re.compile(r"^(?:slide|diapositiva|page|p[aá]gina)\s*\d+\s*[:.–-]\s*", re.I)
ALONE = re.compile(r"^\**((?:slide|diapositiva)\s*\d+\s*[:.–-]\s*[^*\n]+?)\**\s*$", re.I | re.M)       # the title of a slide without its #
LEAD = re.compile(r"(?:\*\*(?P<bold>[^*\n]{2,60}?):?\*\*:?|(?P<name>[^:.!?\n]{2,34}):)\s*(?:[–—-]\s+)?(?P<about>\S.*)", re.S)


@dataclass
class Slide:
    title: str
    lines: list = field(default_factory=list)       # of parts.Line
    block: object = None                            # a table, a chart, a diagram or a drawing
    notes: str = ""
    size: int = SIZES[0]                            # points of its text
    air: float = AIRS[-1]                           # the space below each paragraph, in letters
    first: bool = False                             # the one with the name of the presentation

    @property
    def form(self):
        """The name of its layout."""
        points = columns(self)
        alone = len(self.lines) < 2 and all(each.kind != "code" and len(each.words.split()) <= 24 for each in self.lines)
        return ("Title" if self.first else "Text and picture" if self.lines and self.block and not isinstance(self.block, Table)
                else "Title only" if self.block else f"{len(points)} columns" if points else "Statement" if alone else "Text")


# What stands on which slide -------------------------------------------------------------------------------------------------------------


def deck(title, parts):
    """The slides of a document: one for each heading of the first level, or more where the text of one does not fit."""
    slides, texts = [Slide(title, first=True)] if title else [], [part for part in parts if isinstance(part, Text)]
    levels = [each.level for part in texts for each in lines(part) if each.kind == "heading"]
    begins = min(levels, default=1)     # some write “## ” before every slide
    for part in parts:
        if not isinstance(part, Text):
            if not slides or slides[-1].first or slides[-1].block:
                slides.append(Slide(part.title or (slides[-1].title if slides else "")))
            slides[-1].block = part
            continue
        # “Notes: …” right below a list is no part of its last point.
        text = ALONE.sub(lambda found: f"\n{'#' * (begins + 1)} {found[1]}\n", part.text)
        for each in lines(Text(NOTES.sub(lambda found: "\n\n" + found[0].strip("\n"), text))):
            if each.kind == "heading" and each.level == begins:
                slides.append(Slide(name := NUMBERED.sub("", bare(each.words))))
                if len(name) > 120:         # a paragraph with a # before it
                    slides[-1].title, slides[-1].lines = short(name, 70), [Line("text", name)]
            elif NOTES.match(each.words):
                if slides:
                    slides[-1].notes = f"{slides[-1].notes}\n{bare(NOTES.sub('', each.words))}".strip()
            else:
                slides = slides or [Slide("")]
                slides[-1].lines.append(each)
    result = []
    for slide in slides:
        if slide.first:
            below, slide.lines = slide.lines, []
            while below and (below[0].kind in ("text", "quote", "heading") or len(below) == 1 and below[0].kind == "item") and (
                    _height([*slide.lines, below[0]], 24, BELOW[2]) <= BELOW[3]):
                slide.lines.append(below.pop(0))
            result += [slide, *(_fitted(Slide(title, below)) if below else [])]     # what is more than a line or two has a slide of its own
        elif slide.lines or slide.block or slide.title and plain(slide.title) != plain(title):
            result += _fitted(slide)
    return result or [Slide(title or "", first=True)]


def cut(source, count, wanted):
    """The text of a presentation of `count` slides with only so many as were wanted: those after the title that say least go. None when it cannot
    be cut so, or when it would lose more than two."""
    slides = re.split(r"^(?=#{1,2} )", source, flags=re.M)
    head = slides.pop(0) if slides and not slides[0].startswith("#") else ""
    if len(slides) != count or not 1 < wanted < count <= wanted + 2:
        return None
    long = lambda i: len(NOTES.split(slides[i])[0].split())
    kept = sorted(sorted(range(1, count), key=lambda i: (-long(i), i))[:wanted - 1])
    return head + "".join(slides[i] for i in [0, *kept])


def read(path):
    """The words of each slide of a file, and after them those of the notes, to see that nothing is missing."""
    with zipfile.ZipFile(path) as file:
        parts = [name for kind in ("slides/slide", "notesSlides/notesSlide") for name in sorted(
            (name for name in file.namelist() if re.fullmatch(rf"ppt/{kind}\d+\.xml", name)), key=lambda name: int(re.sub(r"\D", "", name)))]
        return ["\n".join(_said(unpacked(file, name))) for name in parts]


def _said(data):
    """The paragraphs in the XML of a slide, with the numbers that a program puts before them."""
    tag, result = f"{{{drawing.MAIN}}}", []
    for paragraph in ElementTree.fromstring(data).iter(f"{tag}p"):
        number = paragraph.find(f"{tag}pPr/{tag}buAutoNum")
        result.append((f"{number.get('startAt')}. " if number is not None else "") + "".join(t.text or "" for t in paragraph.iter(f"{tag}t")))
    return result


def places(slide):
    """The room for the text and for what stands beside it, each as (x, y, width, height), or None."""
    whole = LEFT, TOP, ROOM, DEEP
    if not slide.lines or not slide.block:
        return (None, whole) if slide.block else (whole, None)
    if isinstance(slide.block, Table):
        tall = min(DEEP * 0.45, _height(slide.lines, 20, ROOM) + 16)
        return (LEFT, TOP, ROOM, round(tall)), (LEFT, TOP + round(tall) + 12, ROOM, DEEP - round(tall) - 12)
    wide = round(ROOM * 0.4)
    return (LEFT, TOP, wide, DEEP), (LEFT + wide + GAP, TOP, ROOM - wide - GAP, DEEP)


def columns(slide):
    """The points of a slide as [(number, name, text)], when they are two to four names with a sentence each: those stand well beside each other."""
    found = [LEAD.fullmatch(each.words) for each in slide.lines if each.kind == "item" and not each.level and each.mark not in "☐☑"]
    if slide.block or not 2 <= len(slide.lines) == len(found) <= 4 or not all(found):
        return []
    points = [(each.mark if each.mark[:1].isdigit() else "", one["bold"] or one["name"], one["about"][:1].upper() + one["about"][1:])
              for each, one in zip(slide.lines, found)]
    return points if column_size(points) else []


def column_places(count):
    """Where so many columns stand: [(x, y, width, height)]."""
    wide = (ROOM - 24 * (count - 1)) / count
    return [(LEFT + (wide + 24) * i, TOP, wide, PANEL) for i in range(count)]


def column_size(points):
    """The largest letters with which every text fits into its column, or 0."""
    room = column_places(len(points))[0][2] - 2 * INSIDE
    tall = lambda text, size, bold: len(RULER.wrap(bare(text), room, size * 4 / 3, bold)) * size * 4 / 3 * 1.22
    whole = lambda size, number, name, about: (size + 12) * 1.8 * bool(number) + tall(name, size + 4, True) + size * 0.8 + tall(about, size, False)
    return next((size for size in (26, 24, 22, 20, 18, 16) if all(whole(size, *point) <= PANEL - 2 * INSIDE for point in points)), 0)


def _fitted(slide):
    """The slide with the size of its text, and more slides for what has no room on it."""
    slide.lines = [each for one in slide.lines for each in _short(one)]
    room = places(slide)[0]
    if not room:
        return _rows(slide)
    for size, air in product(SIZES if room[2] > 600 and not slide.block else [size for size in SIZES if size <= 24], AIRS):
        if _height(slide.lines, size, room[2], air) <= room[3]:
            return _rows(replace(slide, size=size, air=air))
    if slide.block:
        return [*_fitted(replace(slide, block=None)), *_fitted(replace(slide, lines=[], notes="", title=slide.block.title or slide.title))]
    size, count = SIZES[-2], 2
    while any(_height(rows, size, room[2]) > room[3] for rows in _shared(slide.lines, count, size, room[2])):
        count += 1
    return [replace(slide, lines=rows, size=size, notes="" if i else slide.notes)
            for i, rows in enumerate(_shared(slide.lines, count, size, room[2]))]


def _shared(rows, count, size, width):
    """The lines in so many parts of about the same height."""
    result, whole = [[]], _height(rows, size, width)
    for each in rows:
        tall = _height([*result[-1], each], size, width) - _height([each], size, width) / 2
        if result[-1] and tall > whole / count and len(result) < count:
            heading = [result[-1].pop()] if result[-1][-1].kind == "heading" and len(result[-1]) > 1 else []
            result.append(heading)      # a heading does not stand alone at the end of a slide
        result[-1].append(each)
    return result


def _short(one):
    """A paragraph that would fill a slide alone, in parts."""
    if one.kind == "code" or len(one.words.split()) <= 90:
        return [one]
    sentences, made = re.split(r"(?<=[.!?])\s+", one.words), [""]
    for sentence in sentences:
        for piece in [sentence] if len(sentence.split()) <= 90 else re.findall(r"(?:\S+\s*){1,60}", sentence):
            if made[-1] and len(f"{made[-1]} {piece}".split()) > 60:
                made.append("")
            made[-1] = f"{made[-1]} {piece}".strip()
    return [replace(one, words=words) for words in made]


def _rows(slide):
    """A table that is too long goes on with the next slide, below its head."""
    if not isinstance(slide.block, Table):
        return [slide]
    room, table = places(slide)[1], slide.block
    size, _, heights = table_sizes(table, room)
    if sum(heights) <= room[3]:
        return [slide]
    count, tall = 0, heights[0]
    while count < len(table.rows) - 1 and tall + heights[count + 1] <= room[3]:
        tall += heights[count + 1]
        count += 1
    count = max(1, count)
    return [replace(slide, block=replace(table, rows=table.rows[:count], source="")),
            *_rows(replace(slide, lines=[], notes="", block=replace(table, rows=table.rows[count:])))]


RULER = Ruler(svg.measure)


def _height(rows, size, width, air=AIRS[-1]):
    """How tall lines of text are at this size. The letters are measured a little wider than they are, so there is always room left."""
    tall = 0.0
    for each in rows:
        inside = width - size * 4 / 3 * STEP * (each.level + (each.kind == "item"))
        letter = letters(each, size) * 4 / 3
        count = sum(max(1, len(RULER.wrap(runs(bare(row)) if each.kind != "code" else [(row, False, True)], inside, letter)))
                    for row in each.words.split("\n"))
        tall += count * letter * 1.22 + letter * air
    return tall


def letters(row, size):
    """What stands below a point is a little smaller."""
    return size - 4 * bool(row.level and row.kind != "heading")


def fitting(text, width, height, sizes):
    """The largest of these sizes with which bold words fit into a place."""
    return next((size for size in sizes if len(RULER.wrap(bare(text), width, size * 4 / 3, True)) * size * 4 / 3 * 1.22 <= height), sizes[-1])


def title_size(slide):
    if slide.first:
        return fitting(slide.title, *BEGIN[2:], (54, 48, 42, 36, 30, 24))
    return fitting(slide.title, *((*SAID[2:], (46, 42, 36, 30, 24)) if slide.form == "Statement" else (*HEAD[2:], (34, 30, 26, 22, 18))))


def table_sizes(table, room):
    """(points, widths of the columns, heights of the rows with the head) of a table: the largest letters that fit, from 20 points down to 12."""
    cells, grid = scene.columns_of(table), scene.Grid(table, RULER)
    rows = [table.head, *zip(*(each for each, _ in cells))]
    for size in (20, 18, 16, 14, 12):
        scale = size * 4 / 3 / 15                   # the grid measures with letters of 15 pixels
        widths = [(wide + 2 * CELL) * scale for wide in grid.wanted]
        if sum(widths) > room[2]:
            widths = [(wide + 2 * CELL) * scale for wide in grid.widths(room[2] / scale - 2 * CELL * len(cells))]
        whole = max(room[2] * 0.62, min(room[2], sum(widths) * 1.25))
        widths = [wide * whole / sum(widths) for wide in widths]
        count = lambda cell, wide, bold: len(RULER.wrap(bare(str(cell)) or "–", wide - 2 * CELL, size * 4 / 3, bold)) or 1
        heights = [max(count(cell, wide, not i) for cell, wide in zip(row, widths)) * size * 4 / 3 * 1.22 + 12 for i, row in enumerate(rows)]
        if sum(heights) <= room[3]:
            break
    spare = max(0, min(18, (room[3] - 30 - sum(heights)) / len(heights)))       # rows stand apart where there is room, and a source keeps its line
    return size, widths, [tall + spare for tall in heights]


def drawn(block, room):
    """A diagram or a drawing in the form that makes its words largest in this room: (shapes, (width, height), scale)."""
    best = None
    for width in (1000, 820, 680, 560, 460) if not isinstance(block, Chart) else (room[2] / 1.6,):
        shapes, _ = drawing.shapes_of(block, width)
        x, y, wide, tall = bounds(shapes, svg.measure)
        scale = min(room[2] / (wide + 8), room[3] / (tall + 8), 2.2)
        if not best or scale > best[2] * 1.05:
            best = moved(shapes, 4 - x, 4 - y), (wide + 8, tall + 8), scale
    return best


# For a browser ---------------------------------------------------------------------------------------------------------------------------

# The XML ---------------------------------------------------------------------------------------------------------------------------------


def px(value):
    return round(value * EMU)


def frame(box, tag="a"):
    x, y, wide, tall = box
    return f'<{tag}:xfrm><a:off x="{px(x)}" y="{px(y)}"/><a:ext cx="{px(wide)}" cy="{px(tall)}"/></{tag}:xfrm>'


def themed(name):
    """A colour of the design, which changes with it."""
    return f'<a:solidFill><a:schemeClr val="{name}"/></a:solidFill>'


def look_of(size, color="tx1", bold=False):
    """How words look where nothing else is said."""
    return (f'<a:defRPr sz="{round(size * 100)}" b="{int(bold)}">{themed(color)}<a:latin typeface="+mn-lt"/><a:ea typeface="+mn-ea"/>'
            '<a:cs typeface="+mn-cs"/></a:defRPr>')


RECT = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
EMPTY = '<a:p><a:endParaRPr lang="en-US"/></a:p>'


def holder(number, name, kind, box=None, text=EMPTY, body="<a:bodyPr/>", look=RECT, style=""):
    """A place for text, in a slide or in its pattern. Without a kind it is a text of its own."""
    locks, place = ('<a:spLocks noGrp="1"/>', f"<p:ph {kind}/>") if kind else ("", "")
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{number}" name="{name}"/><p:cNvSpPr>{locks}</p:cNvSpPr><p:nvPr>{place}</p:nvPr></p:nvSpPr>'
            + (f"<p:spPr>{frame(box)}{look}</p:spPr>" if box else "<p:spPr/>")
            + f"<p:txBody>{body}<a:lstStyle>{style}</a:lstStyle>{text}</p:txBody></p:sp>")


def tree(shapes, name="", back=""):
    return (f'<p:cSld{name}>{back}<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'
            f'{"".join(shapes)}</p:spTree></p:cSld>')


class _Writer:
    def __init__(self, pack, title, lang):
        self.pack, self.title, self.lang, self.number = pack, title, "es-ES" if lang == "es" else "en-US", 1

    def id(self):
        self.number += 1
        return self.number

    def runs(self, owner, text, size=0, bold=False, color=""):
        result = []
        for words, strong, slanted, code, link in pieces(text):
            look = f'lang="{self.lang}"' + (f' sz="{size * 100}"' if size else "") + ' b="1"' * (strong or bold) + ' i="1"' * slanted
            font = '<a:latin typeface="Consolas"/>' if code else ""
            click = f'<a:hlinkClick r:id="{self.pack.link(owner, "hyperlink", link, True)}"/>' if link else ""
            for each, missing in marked(words):
                mark = '<a:highlight><a:srgbClr val="FFF3A3"/></a:highlight>' if missing else ""
                made = f"<a:rPr {look}>{fill(color) if color and not link else ''}{mark}{font}{click}</a:rPr>"
                result.append("<a:br/>".join(f"<a:r>{made}<a:t>{clean(row)}</a:t></a:r>" for row in each.split("\n")))
        return "".join(result)

    def text(self, owner, rows, size, air):
        """The paragraphs of a slide."""
        result, letter = [], size * 4 / 3
        for each in rows:
            level = each.level + (each.kind == "item")
            indent = f' marL="{px(letter * STEP * level)}" indent="{-px(letter * STEP) if each.kind == "item" else 0}"'
            after = f'<a:spcBef><a:spcPts val="0"/></a:spcBef><a:spcAft><a:spcPts val="{round(letters(each, size) * air * 100)}"/></a:spcAft>'
            if each.kind != "item":
                mark = "<a:buNone/>"
            elif each.mark in "☐☑":
                mark = f'<a:buFont typeface="Segoe UI Symbol"/><a:buChar char="{each.mark}"/>'
            elif each.mark[:1].isdigit():
                mark = f'<a:buFont typeface="+mj-lt"/><a:buAutoNum type="arabicPeriod" startAt="{int(re.sub(r"[^0-9]", "", each.mark))}"/>'
            else:
                mark = '<a:buFont typeface="Arial"/><a:buChar char="•"/>'
            words = f"`{each.words}`" if each.kind == "code" and "`" not in each.words else each.words
            inside = self.runs(owner, words, letters(each, size), each.kind == "heading", SOFT if each.kind == "quote" else "")
            result.append(f"<a:p><a:pPr{indent}>{after}{mark}</a:pPr>{inside}</a:p>")
        return "".join(result)

    def slide(self, owner, slide, count):
        """The XML of one slide."""
        paragraph = lambda inside: f"<a:p>{inside}</a:p>"
        form, size = slide.form, title_size(slide)
        usual = {"Title": 54, "Statement": 46}.get(form, 34)
        head = paragraph(self.runs(owner, slide.title, 0 if size == usual else size))
        if slide.first:
            shapes = [holder(self.id(), "Title", 'type="ctrTitle"', text=head)]
            if slide.lines:
                text = "".join(paragraph(self.runs(owner, each.words)) for each in slide.lines)
                shapes.append(holder(self.id(), "Subtitle", 'type="subTitle" idx="1"', text=text))
        else:
            shapes = [holder(self.id(), "Title", 'type="title"', text=head)]
            text, beside = places(slide)
            if form == "Statement":
                said = "".join(paragraph(self.runs(owner, each.words)) for each in slide.lines) or EMPTY
                shapes.append(holder(self.id(), "Text", 'type="body" idx="1"', text=said))
            elif points := columns(slide):
                shapes += [holder(self.id(), f"Column {i}", f'type="body" idx="{i}"', text=self.column(owner, *point, column_size(points)))
                           for i, point in enumerate(points, 1)]
            elif slide.lines:
                kind = "" if form == "Title only" else 'idx="1"'     # a line or two above a table are a text of their own
                body = f"<a:bodyPr {FLUSH}><a:normAutofit/></a:bodyPr>"
                shapes.append(holder(self.id(), "Text", kind, text, self.text(owner, slide.lines, slide.size, slide.air), body, ""))
            if slide.block:
                shapes += self.block(owner, slide.block, beside, slide.title)
            if self.title and plain(self.title) != plain(slide.title):
                foot = paragraph(f'<a:r><a:rPr lang="{self.lang}"/><a:t>{clean(short(self.title))}</a:t></a:r>')
                shapes.append(holder(self.id(), "Footer", FOOTER, text=foot))
            shapes.append(holder(self.id(), "Number", NUMBER, text=counted(count)))
        return f"<p:sld {P}>{tree(shapes)}<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"

    def column(self, owner, number, name, about, size):
        """A name and its text. A number stands above them, large and in the colour of the design."""
        after = f'<a:spcAft><a:spcPts val="{size * 40}"/></a:spcAft>'
        look = f'<a:rPr lang="{self.lang}" sz="{(size + 12) * 100}" b="1">{themed("accent1")}</a:rPr>'
        above = f"<a:p><a:r>{look}<a:t>{clean(number.rstrip('.'))}</a:t></a:r></a:p>" if number else ""
        return (f"{above}<a:p><a:pPr>{after}</a:pPr>{self.runs(owner, name, size + 4, True)}</a:p>"
                f"<a:p>{self.runs(owner, about, size)}</a:p>")

    def block(self, owner, block, room, title):
        x, y, wide, tall = room
        name = f'id="{self.id()}" name="{clean(block.title or type(block).__name__)}" descr="{clean(drawing.said(block))}"'
        if isinstance(block, (Chart, Table)):
            if isinstance(block, Chart):
                block = replace(block, title="") if plain(block.title) == plain(title) else block
                inside = (f'<a:graphicData uri="{drawing.CHART}"><c:chart xmlns:c="{drawing.CHART}" '
                          f'r:id="{drawing.add_chart(self.pack, owner, block, 18 if wide > 900 else 16)}"/></a:graphicData>')
            else:
                size, widths, heights = table_sizes(block, room)
                wide, tall = sum(widths), sum(heights)
                inside = (f'<a:graphicData uri="{TABLE}">{self.table(owner, block, size, widths, heights)}</a:graphicData>')
            locks = '<p:cNvGraphicFramePr><a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr>'
            place = '<p:nvPr><p:ph idx="2"/></p:nvPr>' if isinstance(block, Chart) and room[2] < ROOM else "<p:nvPr/>"
            yield (f"<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr {name}/>{locks}{place}</p:nvGraphicFramePr>{frame((x, y, wide, tall), 'p')}"
                   f"<a:graphic>{inside}</a:graphic></p:graphicFrame>")
        else:
            shapes, size, scale = drawn(replace(block, title="") if plain(block.title) == plain(title) else block, room)
            w, h = size[0] * scale, size[1] * scale
            inside = f'<a:chOff x="0" y="0"/><a:chExt cx="{px(w)}" cy="{px(h)}"/></a:xfrm>'
            place = frame((x + (wide - w) / 2, y + (tall - h) / 2, w, h)).replace("</a:xfrm>", inside)
            yield (f"<p:grpSp><p:nvGrpSpPr><p:cNvPr {name}/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>{place}</p:grpSpPr>"
                   f'{"".join(map(self.shape, grown(shapes, scale)))}</p:grpSp>')
        if getattr(block, "source", "") and isinstance(block, (Chart, Table)):
            text = f"<a:p>{self.runs(owner, scene.source_of(block), 12, color=SOFT)}</a:p>"
            yield holder(self.id(), "Source", "", (x, y + tall + 4, room[2], 24), text, f"<a:bodyPr {FLUSH}/>")

    def shape(self, shape):
        """One shape of a diagram or a drawing."""
        x, y, wide, tall, look = drawing.geometry(shape)
        text = ""
        if shape["kind"] == "text":
            side = {"middle": "ctr", "center": "ctr", "right": "r"}.get(shape.get("align"), "l")
            font = f'<a:latin typeface="{"Consolas" if shape.get("mono") else FONT}"/>'
            style = f'sz="{round(shape.get("size", 14) * 75)}" b="{int(bool(shape.get("bold")))}"'
            text = (f'<p:txBody><a:bodyPr wrap="none" {FLUSH}/><a:lstStyle/><a:p><a:pPr algn="{side}"/><a:r><a:rPr lang="{self.lang}" {style}>'
                    f'{fill(shape.get("color", INK))}{font}</a:rPr><a:t>{clean(shape["text"])}</a:t></a:r></a:p></p:txBody>')
        return (f'<p:sp><p:nvSpPr><p:cNvPr id="{self.id()}" name="{shape["kind"]}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>'
                f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{wide}" cy="{tall}"/></a:xfrm>{look}</p:spPr>{text}</p:sp>')

    def table(self, owner, block, size, widths, heights):
        columns = scene.columns_of(block)
        rows = [block.head, *zip(*(cells for cells, _ in columns))]
        total = len(rows) > 2 and bool(TOTAL.match(plain(str(rows[-1][0]).strip("*"))))
        edge = lambda name, color="", width=0: f'<a:{name} w="{px(width)}">{fill(color)}</a:{name}>'
        around = " ".join(f'{side}="{px(room)}"' for side, room in (("marL", CELL), ("marR", CELL), ("marT", 5), ("marB", 5)))
        made = ['<a:tbl><a:tblPr firstRow="1"' + ' lastRow="1"' * total + "/><a:tblGrid>"
                + "".join(f'<a:gridCol w="{px(wide)}"/>' for wide in widths) + "</a:tblGrid>"]
        for i, (row, tall) in enumerate(zip(rows, heights)):
            last, cells = i == len(rows) - 1, []
            for cell, (_, numeric) in zip(row, columns):
                words = self.runs(owner, str(cell), size, not i or total and last)
                over = edge("lnT", FAINT, 1.5) if total and last else edge("lnT")
                under = edge("lnB", FAINT, 1.5) if not i else edge("lnB") if last else edge("lnB", HAIR, 1)
                look = f'<a:tcPr {around} anchor="{"ctr" if i else "b"}">{edge("lnL")}{edge("lnR")}{over}{under}<a:noFill/></a:tcPr>'
                words = words or f'<a:endParaRPr lang="{self.lang}" sz="{size * 100}"/>'
                side = f'<a:pPr algn="{"r" if numeric else "l"}"/>'
                cells.append(f"<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>{side}{words}</a:p></a:txBody>{look}</a:tc>")
            made.append(f'<a:tr h="{px(tall)}">{"".join(cells)}</a:tr>')
        return "".join(made) + "</a:tbl>"


def build(title, slides, lang="en"):
    """A presentation as bytes."""
    main, master, notes_master = "ppt/presentation.xml", "ppt/slideMasters/slideMaster1.xml", "ppt/notesMasters/notesMaster1.xml"
    pack = Pack(main, "presentationml.presentation.main+xml", title, "es-ES" if lang == "es" else "en-US")
    writer, named = _Writer(pack, bare(title), lang), []
    pack.put("ppt/theme/theme1.xml", _theme(), "theme+xml")
    pack.put(master, _master(), "presentationml.slideMaster+xml")
    layouts = {}
    for i, (name, (kind, shapes, back)) in enumerate(_layouts().items(), 1):
        part = layouts[name] = f"ppt/slideLayouts/slideLayout{i}.xml"
        pack.put(part, f'<p:sldLayout {P} type="{kind}" preserve="1">{tree(shapes, f""" name="{name}" """.rstrip(), back)}'
                       "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>", "presentationml.slideLayout+xml")
        pack.link(part, "slideMaster", master)
        pack.link(master, "slideLayout", part)          # rId1 and so on, as the master names them
    pack.link(master, "theme", "ppt/theme/theme1.xml")
    first = pack.link(main, "slideMaster", master)
    if any(slide.notes for slide in slides):
        pack.put("ppt/theme/theme2.xml", _theme(), "theme+xml")
        pack.put(notes_master, _notes_master(), "presentationml.notesMaster+xml")
        pack.link(notes_master, "theme", "ppt/theme/theme2.xml")
    for i, slide in enumerate(slides, 1):
        part = f"ppt/slides/slide{i}.xml"
        pack.link(part, "slideLayout", layouts[slide.form])
        pack.put(part, writer.slide(part, slide, i), "presentationml.slide+xml")
        named.append(f'<p:sldId id="{255 + i}" r:id="{pack.link(main, "slide", part)}"/>')
        if slide.notes:
            notes = f"ppt/notesSlides/notesSlide{i}.xml"
            text = "".join(f'<a:p><a:r><a:rPr lang="{writer.lang}"/><a:t>{clean(row)}</a:t></a:r></a:p>' for row in slide.notes.split("\n"))
            shapes = [_pictured("<p:spPr/>"), holder(3, "Notes", 'type="body" idx="1"', text=text)]
            pack.put(notes, f"<p:notes {P}>{tree(shapes)}<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>",
                     "presentationml.notesSlide+xml")
            pack.link(notes, "notesMaster", notes_master)
            pack.link(notes, "slide", part)
            pack.link(part, "notesSlide", notes)
    noted = (f'<p:notesMasterIdLst><p:notesMasterId r:id="{pack.link(main, "notesMaster", notes_master)}"/></p:notesMasterIdLst>'
             if notes_master in pack.parts else "")
    masters = f'<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="{first}"/></p:sldMasterIdLst>{noted}'
    pack.put(main, f'<p:presentation {P} saveSubsetFonts="1">{masters}<p:sldIdLst>{"".join(named)}</p:sldIdLst>'
                   f'<p:sldSz cx="{px(WIDE)}" cy="{px(TALL)}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    pack.link(main, "theme", "ppt/theme/theme1.xml")
    return pack.data()


def _theme():
    accents = {f"accent{i}": color for i, color in enumerate(SERIES[:6], 1)}
    colors = {"dk1": INK, "lt1": "#ffffff", "dk2": SOFT, "lt2": HAZE, **accents, "hlink": LINK, "folHlink": SERIES[6]}
    scheme = "".join(f'<a:{name}><a:srgbClr val="{color[1:].upper()}"/></a:{name}>' for name, color in colors.items())
    font = f'<a:latin typeface="{FONT}"/><a:ea typeface=""/><a:cs typeface=""/>'
    solid = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    edges = "".join(f'<a:ln w="{wide}">{solid}</a:ln>' for wide in (9525, 19050, 28575))
    effects = "<a:effectStyle><a:effectLst/></a:effectStyle>" * 3
    return (f'<a:theme {drawing.A} name="LAL Air"><a:themeElements><a:clrScheme name="LAL Air">{scheme}</a:clrScheme><a:fontScheme name="LAL Air">'
            f'<a:majorFont>{font}</a:majorFont><a:minorFont>{font}</a:minorFont></a:fontScheme><a:fmtScheme name="LAL Air">'
            f"<a:fillStyleLst>{solid * 3}</a:fillStyleLst><a:lnStyleLst>{edges}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst>"
            f"<a:bgFillStyleLst>{solid * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>")


TABLE = "http://schemas.openxmlformats.org/drawingml/2006/table"
FLUSH = 'lIns="0" tIns="0" rIns="0" bIns="0"'
SPACED = '<a:lnSpc><a:spcPct val="100000"/></a:lnSpc>'
SAME = " ".join(f'{name}="{name}"' for name in ("accent1", "accent2", "accent3", "accent4", "accent5", "accent6", "hlink", "folHlink"))
CLR_MAP = f'<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" {SAME}/>'
TIGHT = f'<a:bodyPr {FLUSH} anchor="{{}}"><a:normAutofit/></a:bodyPr>'
NUMBER, FOOTER = 'type="sldNum" sz="quarter" idx="12"', 'type="ftr" sz="quarter" idx="11"'
HEAD, MARK = (LEFT, 26, ROOM, 112), (0, 90, 20, 42)                         # the title of most slides, and the mark at the edge beside it
BEGIN, BELOW = (LEFT + 48, 130, 980, 290), (LEFT + 48, 444, 980, 140)       # that on the first slide, and the lines below it
SAID, ANSWER = (LEFT, 130, ROOM - 120, 250), (LEFT, 404, ROOM - 120, 200)   # the same for a slide that says one thing only


def short(text, most=90):
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0] + " …"


def counted(number="‹#›"):
    """The number of a slide, which a program keeps right by itself."""
    return (f'<a:p><a:fld id="{{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}}" type="slidenum"><a:rPr lang="en-US"/><a:t>{number}</a:t></a:fld></a:p>')


def _pictured(place):
    """Where a page of notes shows its slide."""
    return ('<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide"/><p:cNvSpPr><a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr>'
            f'<p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr>{place}</p:sp>')


def _bar(box, color="accent1", number=2):
    """A coloured ground or mark, which is all the decoration there is."""
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{number}" name="Ground {number}"/><p:cNvSpPr/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr>{frame(box)}{RECT}'
            f'{themed(color)}{line("")}</p:spPr></p:sp>')


def _master():
    prompt = lambda text: f'<a:p><a:r><a:rPr lang="en-US"/><a:t>{text}</a:t></a:r></a:p>'
    shapes = [holder(2, "Title", 'type="title"', HEAD, prompt("Title"), TIGHT.format("b")),
              holder(3, "Text", 'type="body" idx="1"', (LEFT, TOP, ROOM, DEEP), prompt("Text"), TIGHT.format("t")),
              holder(4, "Footer", 'type="ftr" sz="quarter" idx="3"', (LEFT, 664, ROOM - 160, 28), EMPTY, TIGHT.format("ctr")),
              holder(5, "Number", 'type="sldNum" sz="quarter" idx="4"', (LEFT + ROOM - 100, 664, 100, 28), EMPTY, TIGHT.format("ctr"))]
    step = px(SIZES[0] * 4 / 3 * STEP)
    dot = '<a:buClr><a:schemeClr val="accent1"/></a:buClr><a:buFont typeface="Arial"/><a:buChar char="•"/>'
    levels = "".join(f'<a:lvl{i}pPr marL="{step * i}" indent="{-step}" algn="l">{SPACED}<a:spcBef><a:spcPts val="600"/></a:spcBef>{dot}'
                     f"{look_of(SIZES[min(2 * i - 2, 5)])}</a:lvl{i}pPr>" for i in range(1, 6))
    ids = "".join(f'<p:sldLayoutId id="{2147483648 + i}" r:id="rId{i}"/>' for i in range(1, len(_layouts()) + 1))
    white = '<p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg>'
    title = f'<a:lvl1pPr algn="l">{SPACED}<a:buNone/>{look_of(34, "tx1", True)}</a:lvl1pPr>'
    return (f"<p:sldMaster {P}>{tree(shapes, back=white)}{CLR_MAP}<p:sldLayoutIdLst>{ids}</p:sldLayoutIdLst>"
            f"<p:txStyles><p:titleStyle>{title}</p:titleStyle><p:bodyStyle>{levels}</p:bodyStyle><p:otherStyle><a:lvl1pPr algn=\"l\">"
            f"{look_of(18)}</a:lvl1pPr></p:otherStyle></p:txStyles></p:sldMaster>")


def _layouts():
    """The patterns of slides: {name: (its kind, its shapes, its ground)}."""
    style = lambda size, color="tx1", bold=False, side="l": (f'<a:lvl1pPr marL="0" indent="0" algn="{side}"><a:buNone/>'
                                                            f"{look_of(size, color, bold)}</a:lvl1pPr>")
    tinted = f'<p:bg><p:bgPr>{themed("bg2")}<a:effectLst/></p:bgPr></p:bg>'
    body = lambda number, i, box, **more: holder(number, f"Text {i}", f'type="body" idx="{i}"', box, **more)
    foot = [holder(20, "Footer", FOOTER, style=style(12, "tx2")), holder(21, "Number", NUMBER, text=counted(), style=style(12, "tx2", side="r"))]
    begin = [_bar((0, 0, 40, TALL)), holder(3, "Title", 'type="ctrTitle"', BEGIN, body=TIGHT.format("b"), style=style(54, bold=True)),
             holder(4, "Subtitle", 'type="subTitle" idx="1"', BELOW, body=TIGHT.format("t"), style=style(24, "tx2"))]
    say = [_bar((0, 0, 14, TALL)), holder(3, "Title", 'type="title"', SAID, body=TIGHT.format("b"), style=style(46, bold=True)),
           body(4, 1, ANSWER, body=TIGHT.format("t"), style=style(26, "tx2")), *foot]
    top = [_bar(MARK), holder(3, "Title", 'type="title"')]
    wide = round(ROOM * 0.4)
    made = {"Title": ("title", begin, tinted), "Text": ("obj", [*top, holder(4, "Text", 'idx="1"'), *foot], ""),
            "Text and picture": ("twoObj", [*top, holder(4, "Text", 'sz="half" idx="1"', (LEFT, TOP, wide, DEEP)),
                                            holder(5, "Picture", 'sz="half" idx="2"', (LEFT + wide + GAP, TOP, ROOM - wide - GAP, DEEP)), *foot], "")}
    for count in (2, 3, 4):
        room = f'<a:bodyPr {" ".join(f"""{side}Ins="{px(INSIDE)}" """.strip() for side in "ltrb")} anchor="t"><a:normAutofit/></a:bodyPr>'
        grounds = [_bar((x, y, w, 5), number=10 + i) for i, (x, y, w, _) in enumerate(column_places(count))]
        texts = [holder(3 + i, f"Column {i}", f'type="body" sz="quarter" idx="{i}"', box, body=room, style=style(20), look=RECT + themed("bg2"))
                 for i, box in enumerate(column_places(count), 1)]
        made[f"{count} columns"] = ("cust", [*top, *texts, *grounds, *foot], "")
    return {**made, "Statement": ("secHead", say, tinted), "Title only": ("titleOnly", [*top, *foot], "")}


def _notes_master():
    shapes = [_pictured(f"<p:spPr>{frame((72, 120, 576, 324))}{RECT}<a:noFill/></p:spPr>"),
              holder(3, "Notes", 'type="body" sz="quarter" idx="3"', (72, 462, 576, 378))]
    return f"<p:notesMaster {P}>{tree(shapes)}{CLR_MAP}<p:notesStyle><a:lvl1pPr>{look_of(12)}</a:lvl1pPr></p:notesStyle></p:notesMaster>"

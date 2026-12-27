"""Documents for Word and LibreOffice: real styles, lists that number themselves, tables that repeat their head, charts that can be changed."""
from __future__ import annotations

from dataclasses import replace
import re

from ..basics import plain
from ..canvas import scene, svg
from ..canvas.blocks import Chart, Table, Text
from ..canvas.paper import FAINT, HAIR, INK, LINK, SOFT, WASH, Ruler
from ..canvas.svg import clean
from . import drawing
from .drawing import EMU
from .pack import Pack
from .parts import lines, marked, pieces
from .tables import TOTAL

OFFICE = "http://schemas.openxmlformats.org"
WORD = "http://schemas.microsoft.com/office/word"
SPACES = (f'xmlns:w="{OFFICE}/wordprocessingml/2006/main" {drawing.R} {drawing.A} xmlns:wp="{OFFICE}/drawingml/2006/wordprocessingDrawing" '
          f'xmlns:mc="{OFFICE}/markup-compatibility/2006" xmlns:w14="{WORD}/2010/wordml" xmlns:wps="{WORD}/2010/wordprocessingShape" '
          f'xmlns:wpg="{WORD}/2010/wordprocessingGroup" mc:Ignorable="w14"')
BODY = "word/document.xml"
INCH, STEP = 1440, 400                  # in twentieths of a point: an inch, and how far each level of a list is indented
PIXEL = 15                              # of these, at 96 to the inch


# Styles ----------------------------------------------------------------------------------------------------------------------------------


def color(value):
    return value[1:].upper()


def space(before, after, line=276):
    """The room around a paragraph, in points, and the height of its lines, of which 240 is the least."""
    return f'<w:spacing w:before="{before * 20}" w:after="{after * 20}" w:line="{line}" w:lineRule="auto"/>'


def size(points, look="", ink=INK):
    return f'{look}<w:color w:val="{color(ink)}"/><w:sz w:val="{round(points * 2)}"/><w:szCs w:val="{round(points * 2)}"/>'


def edge(side, ink, width=4, away=0):
    return f'<w:{side} w:val="single" w:sz="{width}" w:space="{away}" w:color="{color(ink)}"/>'


def style(name, title, kind="paragraph", based="Normal", then="", para="", run="", more="", own=False):
    """One style. `own` are those that Word does not know by itself."""
    return (f'<w:style w:type="{kind}" w:styleId="{name}"' + (' w:customStyle="1"' if own else "") + f'><w:name w:val="{title}"/>'
            + (f'<w:basedOn w:val="{based}"/>' if based else "") + (f'<w:next w:val="{then}"/>' if then else "") + "<w:qFormat/>"
            + (f"<w:pPr>{para}</w:pPr>" if para else "") + (f"<w:rPr>{run}</w:rPr>" if run else "") + more + "</w:style>")


def styles(lang):
    font = f'<w:rFonts w:ascii="{drawing.FONT}" w:hAnsi="{drawing.FONT}" w:eastAsia="{drawing.FONT}" w:cs="{drawing.FONT}"/>'
    code = '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas" w:cs="Consolas"/><w:noProof/>'
    grey = f'<w:shd w:val="clear" w:color="auto" w:fill="{color(WASH)}"/>'
    whole = "<w:keepNext/><w:keepLines/>"
    heading = lambda level, points, before, after: style(
        f"Heading{level}", f"heading {level}", then="Normal", run=size(points, "<w:b/>"),
        para=f'{whole}{space(before, after, 252)}<w:outlineLvl w:val="{level - 1}"/>')
    default = lambda kind, name, title, more: (f'<w:style w:type="{kind}" w:default="1" w:styleId="{name}"><w:name w:val="{title}"/>{more}'
                                               "</w:style>")
    side = lambda name, wide: f'<w:{name} w:w="{wide}" w:type="dxa"/>'
    language = f'<w:lang w:val="{"es-ES" if lang == "es" else "en-US"}" w:eastAsia="en-US" w:bidi="ar-SA"/>'
    row = lambda which, where: (f'<w:tblStylePr w:type="{which}"><w:rPr><w:b/></w:rPr><w:tcPr><w:tcBorders>{edge(where, FAINT, 8)}</w:tcBorders>'
                                "</w:tcPr></w:tblStylePr>")
    return "".join([
        f"<w:styles {SPACES}><w:docDefaults><w:rPrDefault><w:rPr>{font}{size(11)}{language}</w:rPr></w:rPrDefault>"
        f"<w:pPrDefault><w:pPr>{space(0, 8)}</w:pPr></w:pPrDefault></w:docDefaults>",
        default("paragraph", "Normal", "Normal", "<w:qFormat/><w:pPr><w:widowControl/></w:pPr>"),
        default("character", "DefaultParagraphFont", "Default Paragraph Font", "<w:semiHidden/>"),
        default("table", "TableNormal", "Normal Table", (
            f'<w:semiHidden/><w:tblPr>{side("tblInd", 0)}<w:tblCellMar>{side("top", 0)}{side("left", 108)}{side("bottom", 0)}{side("right", 108)}'
            "</w:tblCellMar></w:tblPr>")),
        default("numbering", "NoList", "No List", "<w:semiHidden/>"),
        style("Title", "Title", then="Normal", para=whole + space(0, 18, 240), run=size(24, "<w:b/>")),
        heading(1, 16, 20, 6), heading(2, 13, 16, 4), heading(3, 11.5, 12, 3),
        style("Quote", "Quote", para=f'<w:pBdr>{edge("left", FAINT, 18, 12)}</w:pBdr><w:ind w:left="360"/>',
              run=f'<w:color w:val="{color(SOFT)}"/>'),
        style("Code", "Code", para=f'{grey}{space(6, 10, 252)}<w:jc w:val="left"/>', run=f'{code}<w:sz w:val="19"/><w:szCs w:val="19"/>', own=True),
        style("ListParagraph", "List Paragraph", para=space(0, 4)),
        style("Cell", "Cell", para=space(3, 3, 252) + '<w:jc w:val="left"/>', run=size(10), own=True),
        style("Gap", "Gap", para='<w:spacing w:before="0" w:after="0" w:line="200" w:lineRule="exact"/>', run=size(4), own=True),
        style("Caption", "caption", then="Normal", para=f"<w:keepNext/>{space(14, 5)}", run="<w:b/>"),
        style("Source", "Source", para=space(4, 14), run=size(9, ink=SOFT), own=True),
        style("Footer", "footer", para=f'{space(0, 0)}<w:jc w:val="center"/>', run=size(9, ink=SOFT)),
        style("CodeWords", "Code Words", "character", "", run=f'{code}<w:sz w:val="20"/>{grey}', own=True),
        style("Hyperlink", "Hyperlink", "character", "", run=f'<w:color w:val="{color(LINK)}"/><w:u w:val="single"/>'),
        style("PlainRows", "Plain Rows", "table", "TableNormal", own=True, more=(
            f'<w:tblPr><w:tblBorders>{edge("top", FAINT)}{edge("bottom", FAINT)}{edge("insideH", HAIR)}</w:tblBorders></w:tblPr>'
            + row("firstRow", "bottom") + row("lastRow", "top"))),
        "</w:styles>"])


# The text --------------------------------------------------------------------------------------------------------------------------------


def para(name, inside, more=""):
    """One paragraph. `more` is what it has beyond its style, in the order of the schema."""
    look = (f'<w:pStyle w:val="{name}"/>' if name else "") + more
    return "<w:p>" + (f"<w:pPr>{look}</w:pPr>" if look else "") + inside + "</w:p>"


def run(words, look=""):
    parts = [f'<w:t xml:space="preserve">{clean(part)}</w:t>' for part in words.split("\n")]
    return "<w:r>" + (f"<w:rPr>{look}</w:rPr>" if look else "") + "<w:br/>".join(parts) + "</w:r>"


class _Writer:
    def __init__(self, pack, wide):
        self.pack, self.wide = pack, wide                           # `wide` is the width of the text
        self.nums, self.open, self.number = [], {}, 1               # lists: [(ordered, level, first number)], and what each level is counting

    def id(self):
        self.number += 1
        return self.number

    def words(self, text, bold=False):
        result = []
        for words, strong, slanted, code, link in pieces(text):
            look = '<w:rStyle w:val="Hyperlink"/>' if link else '<w:rStyle w:val="CodeWords"/>' if code else ""
            look += "<w:b/>" * (strong or bold) + "<w:i/>" * slanted
            made = "".join(run(each, look + '<w:highlight w:val="yellow"/>' * missing) for each, missing in marked(words))
            result.append(f'<w:hyperlink r:id="{self.pack.link(BODY, "hyperlink", link, True)}" w:history="1">{made}</w:hyperlink>' if link else made)
        return "".join(result)

    def text(self, block):
        rows = lines(block)
        for line, after in zip(rows, [*rows[1:], None]):
            if line.kind == "heading":
                yield para(f"Heading{min(3, line.level)}", self.words(line.words))
            elif line.kind == "code":
                yield para("Code", run(line.words.expandtabs(4)))
            elif line.kind == "quote":
                yield para("Quote", self.words(line.words))
            elif line.kind == "item":
                yield self.item(line, not after or after.kind != "item")
            elif line.level:
                yield para("ListParagraph", self.words(line.words), f'<w:ind w:left="{STEP * line.level}"/>')
            else:
                yield para("", self.words(line.words))

    def item(self, line, last):
        indent = f'<w:ind w:left="{STEP * (line.level + 1)}" w:hanging="{STEP}"/>'
        if line.mark in "☐☑":
            return para("ListParagraph", self.tick(line.mark) + "<w:r><w:tab/></w:r>" + self.words(line.words), indent)
        self.open = {level: known for level, known in self.open.items() if level <= line.level}
        number = int(re.sub(r"\D", "", line.mark) or 0) if line.mark[:1].isdigit() else None
        if number is None:
            self.open.pop(line.level, None)
            num = self.num((False, 0, 1))
        else:
            num, last = self.open.get(line.level, (0, 0))
            num = num if num and number == last + 1 else self.num((True, line.level, number), True)
            self.open[line.level] = num, number
        return para("ListParagraph", self.words(line.words), f'<w:numPr><w:ilvl w:val="{min(5, line.level)}"/><w:numId w:val="{num}"/></w:numPr>')

    def num(self, wanted, new=False):
        if new or wanted not in self.nums:
            self.nums.append(wanted)
            return len(self.nums)
        return self.nums.index(wanted) + 1

    def tick(self, mark):
        """A box that a click ticks."""
        look = '<w:rFonts w:ascii="MS Gothic" w:eastAsia="MS Gothic" w:hAnsi="MS Gothic" w:hint="eastAsia"/>'
        state = lambda name, code: f'<w14:{name} w14:val="{code}" w14:font="MS Gothic"/>'
        return (f'<w:sdt><w:sdtPr><w:id w:val="{self.id()}"/><w14:checkbox><w14:checked w14:val="{int(mark == "☑")}"/>{state("checkedState", "2611")}'
                f'{state("uncheckedState", "2610")}</w14:checkbox></w:sdtPr><w:sdtContent>{run(mark, look)}</w:sdtContent></w:sdt>')

    # Tables, charts and pictures -------------------------------------------------------------------------------------------------------

    def table(self, block):
        columns, grid = scene.columns_of(block), scene.Grid(block, Ruler(svg.measure))
        pixels, extra = self.wide / PIXEL, 16
        widths = [wide + extra for wide in grid.widths(pixels - extra)]
        natural = sum(widths) / pixels
        whole = self.wide * (1 if natural > 0.7 or len(widths) > 3 else max(0.55, natural))
        widths = [round(wide * whole / sum(widths)) for wide in widths]
        rows = list(zip(*(cells for cells, _ in columns)))
        total = len(rows) > 1 and bool(TOTAL.match(plain(rows[-1][0].strip("*"))))
        sides = ['<w:jc w:val="right"/>' if numeric else "" for _, numeric in columns]
        if block.title:
            yield para("Caption", self.words(block.title))
        yield (f'<w:tbl><w:tblPr><w:tblStyle w:val="PlainRows"/><w:tblW w:w="{sum(widths)}" w:type="dxa"/>'
               '<w:tblLayout w:type="fixed"/>'
               f'<w:tblLook w:val="{"0660" if total else "0620"}" w:firstRow="1" w:lastRow="{int(total)}" w:firstColumn="0" w:lastColumn="0" '
               'w:noHBand="1" w:noVBand="1"/></w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{wide}"/>' for wide in widths) + "</w:tblGrid>")
        for i, row in enumerate([block.head, *rows]):
            bold = not i or total and i == len(rows)
            cells = "".join(f'<w:tc><w:tcPr><w:tcW w:w="{wide}" w:type="dxa"/><w:vAlign w:val="{"top" if i else "bottom"}"/></w:tcPr>'
                            f'{para("Cell", self.words(str(cell), bold), side)}</w:tc>' for cell, wide, side in zip(row, widths, sides))
            yield f"<w:tr><w:trPr><w:cantSplit/>{'' if i else '<w:tblHeader/>'}</w:trPr>{cells}</w:tr>"
        yield "</w:tbl>"
        yield para("Source", self.words(scene.source_of(block))) if block.source else para("Gap", "")

    def picture(self, block):
        """A chart that Word can change, or a diagram as shapes that can be moved."""
        source, wide = scene.source_of(block), round(self.wide / PIXEL)
        if isinstance(block, Chart):
            tall = drawing.height_of(block, wide)
            chart = drawing.add_chart(self.pack, BODY, block)
            inside = f'<a:graphicData uri="{drawing.CHART}"><c:chart xmlns:c="{drawing.CHART}" r:id="{chart}"/></a:graphicData>'
        else:
            if block.title:
                yield para("Caption", self.words(block.title))
            shapes, (wide, tall) = drawing.shapes_of(replace(block, title="", **({"source": ""} if source else {})), wide)
            inside = self.group(shapes, wide, tall)
        what, name = clean(drawing.said(block)), clean(block.title or type(block).__name__)
        made = self.placed(inside, wide, tall, name, what, not isinstance(block, Chart))
        yield para("", made, space(8, 4 if source else 12, 240))
        if source:
            yield para("Source", self.words(source))

    def placed(self, inside, wide, tall, name, what="", newer=True):
        """A drawing in its line. A `newer` one consists of shapes, for which older programs get its words."""
        made = (f'<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{round(wide * EMU)}" cy="{round(tall * EMU)}"/>'
                f'<wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{self.id()}" name="{name}" descr="{what}"/>'
                f"<wp:cNvGraphicFramePr/><a:graphic>{inside}</a:graphic></wp:inline></w:drawing>")
        if newer:
            made = (f'<mc:AlternateContent><mc:Choice Requires="wpg">{made}</mc:Choice><mc:Fallback>'
                    f'<w:t xml:space="preserve">{f"[{what}]" if what else ""}</w:t>'
                    "</mc:Fallback></mc:AlternateContent>")
        return f"<w:r>{made}</w:r>"

    def group(self, shapes, wide, tall):
        room = f'<a:ext cx="{round(wide * EMU)}" cy="{round(tall * EMU)}"/>'
        parts = []
        for shape in shapes:
            x, y, w, h, look = drawing.geometry(shape)
            text, box = shape["kind"] == "text", ""
            if text:
                half, mono = round(shape.get("size", 14) * 1.5), shape.get("mono")
                look_of = ('<w:rStyle w:val="CodeWords"/>' if mono else "") + "<w:b/>" * bool(shape.get("bold"))
                side = {"middle": "center", "center": "center", "right": "right"}.get(shape.get("align"), "left")
                look_of += f'<w:color w:val="{color(shape.get("color", INK)[:7])}"/><w:sz w:val="{half}"/><w:szCs w:val="{half}"/>'
                line = para("", run(shape["text"], look_of), f'{space(0, 0, 240)}<w:jc w:val="{side}"/>')
                box = f"<wps:txbx><w:txbxContent>{line}</w:txbxContent></wps:txbx>"
            name = "Text" if text else "Shape"
            parts.append(f'<wps:wsp><wps:cNvPr id="{self.id()}" name="{name} {self.number}"/><wps:cNvSpPr' + (' txBox="1"/>' if text else "/>")
                         + f'<wps:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>{look}</wps:spPr>{box}'
                         '<wps:bodyPr wrap="none" lIns="0" tIns="0" rIns="0" bIns="0" anchor="t"><a:noAutofit/></wps:bodyPr></wps:wsp>')
        return (f'<a:graphicData uri="{WORD}/2010/wordprocessingGroup"><wpg:wgp><wpg:cNvGrpSpPr/><wpg:grpSpPr><a:xfrm><a:off x="0" y="0"/>{room}'
                f'<a:chOff x="0" y="0"/>{room.replace("a:ext", "a:chExt")}</a:xfrm></wpg:grpSpPr>{"".join(parts)}</wpg:wgp></a:graphicData>')

    def numbering(self):
        """The kinds of lists, and one entry for each list that begins its numbers anew."""
        level = lambda i, form, text: (f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{form}"/><w:lvlText w:val="{text}"/>'
                                       f'<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="{STEP * (i + 1)}" w:hanging="{STEP}"/></w:pPr></w:lvl>')
        kinds = ["".join(level(i, "bullet", "•–"[i % 2]) for i in range(6)),
                 "".join(level(i, ("decimal", "lowerLetter", "lowerRoman")[i % 3], f"%{i + 1}.") for i in range(6))]
        made = "".join(f'<w:abstractNum w:abstractNumId="{i}"><w:multiLevelType w:val="multilevel"/>{kind}</w:abstractNum>'
                       for i, kind in enumerate(kinds))
        for i, (ordered, at, first) in enumerate(self.nums, 1):
            begin = f'<w:lvlOverride w:ilvl="{min(5, at)}"><w:startOverride w:val="{first}"/></w:lvlOverride>' if ordered else ""
            made += f'<w:num w:numId="{i}"><w:abstractNumId w:val="{int(ordered)}"/>{begin}</w:num>'
        return f"<w:numbering {SPACES}>{made}</w:numbering>"


def build(parts, title="", lang="en", letter=False, look="paper"):
    """A document as bytes. `look` is "paper", or "letter" for one without its title above the text. `letter` is the paper of the region: Letter
    instead of A4."""
    pack = Pack(BODY, "wordprocessingml.document.main+xml", title, "es-ES" if lang == "es" else "en-US")
    wide, tall = (12240, 15840) if letter else (11906, 16838)
    writer = _Writer(pack, wide - 2 * INCH)
    body = [para("Title", writer.words(title))] if title and look != "letter" else []
    for part in parts:
        body += writer.text(part) if isinstance(part, Text) else writer.table(part) if isinstance(part, Table) else writer.picture(part)
    footer = para("Footer", f'<w:fldSimple w:instr=" PAGE ">{run("2")}</w:fldSimple>')
    pack.put("word/footer1.xml", f"<w:ftr {SPACES}>{footer}</w:ftr>", "wordprocessingml.footer+xml")
    section = (f'<w:sectPr><w:footerReference w:type="default" r:id="{pack.link(BODY, "footer", "word/footer1.xml")}"/>'
               f'<w:pgSz w:w="{wide}" w:h="{tall}"/>'
               f'<w:pgMar w:top="{INCH}" w:right="{INCH}" w:bottom="{INCH}" w:left="{INCH}" w:header="708" w:footer="708" w:gutter="0"/>'
               "<w:titlePg/></w:sectPr>")                                                            # the first page has no number
    pack.put(BODY, f'<w:document {SPACES}><w:body>{"".join(body)}{section}</w:body></w:document>')
    pack.put("word/styles.xml", styles(lang), "wordprocessingml.styles+xml")
    pack.put("word/numbering.xml", writer.numbering(), "wordprocessingml.numbering+xml")
    mode = f'<w:compatSetting w:name="compatibilityMode" w:uri="{WORD}" w:val="15"/>'
    pack.put("word/settings.xml", (
        f'<w:settings {SPACES}><w:zoom w:percent="100"/><w:defaultTabStop w:val="720"/><w:characterSpacingControl w:val="doNotCompress"/>'
        f"<w:compat>{mode}</w:compat></w:settings>"), "wordprocessingml.settings+xml")
    for kind in ("styles", "numbering", "settings"):
        pack.link(BODY, kind, f"word/{kind}.xml")
    return pack.data()

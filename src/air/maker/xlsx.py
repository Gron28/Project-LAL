"""Workbooks: written with real formulas, formats and charts, and read back into rows of values."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import date, datetime
import io
from pathlib import Path
import posixpath
import re
from xml.etree import ElementTree
import zipfile

from ..basics import Trouble, quoted, unpacked
from ..canvas import svg
from ..canvas.blocks import Chart
from ..canvas.paper import FAINT, INK, WASH
from ..canvas.svg import clean
from . import drawing, formula
from .formula import RESULT, Node, letters, serial, written
from .pack import Pack
from .tables import Book, Column, Fixed, Sheet, groups, show

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
CANVAS = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
BUILT_IN = {"General": 0, "0": 1, "0.00": 2, "#,##0": 3, "#,##0.00": 4, "0%": 9, "0.00%": 10, "day": 14, "h:mm": 20, "day and time": 22}
ESCAPED = re.compile("_(?=x[0-9a-fA-F]{4}_)")               # how spreadsheets write a sign that XML forbids
WIDEST = 55                             # characters in a column before its texts are broken into lines
LONG = 12                               # rows; a longer table gets buttons to filter it
LARGEST = 60 << 20                      # bytes of a file that is read
UNPACKED = 150 << 20                    # and of one of its parts, which is read piece by piece
CELLS = 20_000_000                      # one stray cell far away makes a sheet as large as a town
POINTS = 200                            # rows that a chart shows


# Writing ---------------------------------------------------------------------------------------------------------------------------------

class Styles:
    """The looks of cells. Each combination gets a number when it is first used."""

    def __init__(self):
        self.forms, self.looks = [], [("General", False, False, False, False, "")]

    def __call__(self, form="General", bold=False, head=False, line=False, wrap=False, align=""):
        look = (form, bold, head, line, wrap, align)
        if look not in self.looks:
            self.looks.append(look)
        if form not in BUILT_IN and form not in self.forms:
            self.forms.append(form)
        return self.looks.index(look)

    def xml(self):
        color = lambda value: f'<color rgb="FF{value[1:].upper()}"/>'
        number = lambda form: BUILT_IN[form] if form in BUILT_IN else 164 + self.forms.index(form)

        def font(bold):
            return f'<font>{"<b/>" if bold else ""}<sz val="11"/>{color(INK)}<name val="{drawing.FONT}"/><family val="2"/></font>'

        def border(where):
            sides = "".join(f'<{side} style="thin">{color(FAINT)}</{side}>' if side == where else f"<{side}/>" for side in ("top", "bottom"))
            return f"<border><left/><right/>{sides}<diagonal/></border>"

        cells = "".join(
            f'<xf numFmtId="{number(form)}" fontId="{int(bold)}" fillId="{2 if head else 0}" borderId="{2 if head else int(line)}" xfId="0" '
            f'applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="{align or "general"}" '
            f'vertical="{"center" if head else "top"}" wrapText="{int(wrap)}"/></xf>' for form, bold, head, line, wrap, align in self.looks)
        forms = "".join(f'<numFmt numFmtId="{number(form)}" formatCode="{clean(form)}"/>' for form in self.forms)
        return (f'<styleSheet xmlns="{MAIN}">' + (f'<numFmts count="{len(self.forms)}">{forms}</numFmts>' if forms else "")
                + f'<fonts count="2">{font(False)}{font(True)}</fonts>'
                '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
                f'<fill><patternFill patternType="solid"><fgColor rgb="FF{WASH[1:].upper()}"/><bgColor indexed="64"/></patternFill></fill></fills>'
                f'<borders count="3">{border("")}{border("top")}{border("bottom")}</borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                f'<cellXfs count="{len(self.looks)}">{cells}</cellXfs>'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')


def safe_names(sheets, lang):
    """Names that every spreadsheet program accepts: at most 31 characters, without some signs, each only once."""
    names = []
    for i, sheet in enumerate(sheets, 1):
        name = re.sub(r"[\[\]:*?/\\\x00-\x1f]+", " ", sheet.name).strip(" '")[:31].strip() or f"{'Hoja' if lang == 'es' else 'Sheet'}{i}"
        base, k = name, 2
        while name.lower() in [each.lower() for each in names]:
            name, k = f"{base[:28]} {k}", k + 1
        names.append(name)
    return names


def build(sheets, title="", lang="en", letter=False, comma=False):
    """A workbook as bytes. `letter` is the paper of the region, and `comma` whether decimals follow a comma there. That only helps to find the
    widths: every reader sees the numbers as their own program writes them."""
    pack = Pack("xl/workbook.xml", "spreadsheetml.sheet.main+xml", title, "es-ES" if lang == "es" else "en-US")
    sheets = _with_groups(sheets, lang)
    names, styles, texts, book = safe_names(sheets, lang), Styles(), {}, Book(sheets)
    listed, defined, writer = [], [], _Writer(pack, book, styles, texts, dict(zip((sheet.name for sheet in sheets), names)), lang, letter, comma)
    for i, (sheet, name) in enumerate(zip(sheets, names)):
        part = f"xl/worksheets/sheet{i + 1}.xml"
        pack.put(part, writer.sheet(part, sheet, name), "spreadsheetml.worksheet+xml")
        listed.append(f'<sheet name="{clean(name)}" sheetId="{i + 1}" r:id="{pack.link("xl/workbook.xml", "worksheet", part)}"/>')
        where = clean(place_of(name))
        if len(sheet.rows) > LONG:
            defined.append(f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">{where}$A$1:${letters(len(sheet.columns) - 1)}'
                           f"${len(sheet.rows) + 1}</definedName>")
        defined.append(f'<definedName name="_xlnm.Print_Titles" localSheetId="{i}">{where}$1:$1</definedName>')
    pack.put("xl/styles.xml", styles.xml(), "spreadsheetml.styles+xml")
    pack.link("xl/workbook.xml", "styles", "xl/styles.xml")
    keep = lambda text: ' xml:space="preserve"' if text != text.strip() else ""
    strings = "".join(f"<si><t{keep(text)}>{clean(ESCAPED.sub('_x005F_', text))}</t></si>" for text in texts)
    pack.put("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}" uniqueCount="{len(texts)}">{strings}</sst>', "spreadsheetml.sharedStrings+xml")
    pack.link("xl/workbook.xml", "sharedStrings", "xl/sharedStrings.xml")
    pack.put("xl/workbook.xml", f'<workbook xmlns="{MAIN}" {drawing.R}><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" '
                                f'windowHeight="12000"/></bookViews><sheets>{"".join(listed)}</sheets><definedNames>{"".join(defined)}</definedNames>'
                                '<calcPr calcId="191029"/></workbook>')
    return pack.data()


def place_of(name):
    """The name of a sheet in front of an address."""
    return "'" + name.replace("'", "''") + "'!"


def _with_groups(sheets, lang):
    """The sheets, and one more with the sums for a chart whose names repeat, such as the category of each expense."""
    result, book = [], Book(sheets)
    for sheet, name in zip(sheets, safe_names(sheets, lang)):
        result.append(sheet)
        if not sheet.chart:
            continue
        kind, names, numbers = sheet.chart
        count, found = len(sheet.rows), groups(sheet, book, names)
        if len(found) == count:
            continue
        column = lambda i, name=name, last=count + 1: f"{place_of(name)}${letters(i)}$2:${letters(i)}${last}"
        rows = []
        for row, (group, own) in enumerate(found, 2):
            sums = [sum(value for k in own if isinstance(value := book.cell(sheet, k, i), float)) for i in numbers]
            rows.append([group, *(Fixed(f"SUMIF({column(names)},A{row},{column(i)})", value) for i, value in zip(numbers, sums))])
        head = [sheet.columns[names], *(Column(sheet.columns[i].name, sheet.columns[i].kind, sheet.columns[i].form) for i in numbers)]
        places = list(range(1, len(numbers) + 1))
        by = ("Por " if lang == "es" else "By ") + formula.core(sheet.columns[names].name)
        result.append(Sheet(by, head, rows, places, chart=(kind, 0, places)))
        sheet.chart = ()
    return result


class _Writer:
    """Writes the sheets of one workbook."""

    def __init__(self, pack, book, styles, texts, safe, lang, letter, comma):
        self.pack, self.book, self.styles, self.texts, self.safe = pack, book, styles, texts, safe
        self.lang, self.letter, self.comma = lang, letter, comma

    def cell(self, sheet, row, i, value, style, node=None, text=""):
        """One cell. A formula carries its value, so that every program and every preview shows it."""
        at = f"{letters(i)}{row}"
        if node:
            text = written(node, row, lambda k, other: self.place(sheet, k, other))
            if (id(sheet), i) in self.book.empty:
                text = f'IFERROR({text},"")'
        made = f"<f>{clean(text)}</f>" if text else ""
        if value is None:
            return f'<c r="{at}" s="{style}">{made}</c>' if made else f'<c r="{at}" s="{style}"/>'
        if isinstance(value, bool):
            return f'<c r="{at}" s="{style}" t="b">{made}<v>{int(value)}</v></c>'
        if isinstance(value, (date, float, int)):
            value = serial(value) if isinstance(value, date) else value
            return f'<c r="{at}" s="{style}">{made}<v>{repr(float(value)).removesuffix(".0")}</v></c>'
        if made:
            return f'<c r="{at}" s="{style}" t="str">{made}<v>{clean(value)}</v></c>'
        return f'<c r="{at}" s="{style}" t="s"><v>{self.texts.setdefault(str(value)[:32767], len(self.texts))}</v></c>'

    def place(self, sheet, k, other):
        """Where a formula finds a whole column, or a result below the rows."""
        if other == RESULT:
            return f"${letters(sheet.last)}${len(sheet.rows) + 2 + bool(sheet.totals) + k}"
        return place_of(self.safe.get(other, other)) if other else "", 2, len(self.book.named(other, sheet).rows) + 1

    def sheet(self, part, sheet, name):
        columns, count, styles, book = sheet.columns, len(sheet.rows), self.styles, self.book
        words, widths = [column.kind == "text" for column in columns], self.widths(sheet)
        head = [self.cell(sheet, 1, i, column.name, styles(bold=True, head=True, wrap=True, align="left" if words[i] else "right"))
                for i, column in enumerate(columns)]
        lines = [head]
        looks = [styles(column.form, wrap=widths[i] >= WIDEST, align="left" if words[i] else "") for i, column in enumerate(columns)]
        for row, values in enumerate(book.rows(sheet)):
            own = sheet.rows[row]
            lines.append([self.cell(sheet, row + 2, i, value, looks[i], own[i] if isinstance(own[i], Node) else columns[i].formula,
                                    own[i].text if isinstance(own[i], Fixed) else "") for i, value in enumerate(values)])
        if sheet.totals:
            cells = []
            for i, column in enumerate(columns):
                total = i in sheet.totals
                value = book.whole("SUM", i, sheet) if total else "Total" if not i else None
                look = styles(column.form if total else "General", bold=True, line=True)
                cells.append(self.cell(sheet, len(lines) + 1, i, value, look, Node("whole", i, ("SUM",)) if total else None))
            lines.append(cells)
        for (text, value, column), (_, node) in zip(book.results(sheet), sheet.results):
            row, look = len(lines) + 1, styles(column.form, bold=True)
            lines.append([self.cell(sheet, row, 0, text, styles(bold=True)), self.cell(sheet, row, sheet.last, value, look, node)])
        chart = self.chart(part, sheet, name) if sheet.chart else ""
        rows = "".join(f'<row r="{i}">{"".join(cells)}</row>' for i, cells in enumerate(lines, 1))
        wide = "".join(f'<col min="{i}" max="{i}" width="{width:.2f}" customWidth="1"/>' for i, width in enumerate(widths, 1))
        end = letters(max(len(columns) - 1, sheet.last if sheet.results else 0))
        return (f'<worksheet xmlns="{MAIN}" {drawing.R}><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
                f'<dimension ref="A1:{end}{len(lines)}"/><sheetViews><sheetView workbookViewId="0">'
                '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/>'
                f'</sheetView></sheetViews><sheetFormatPr defaultRowHeight="15"/><cols>{wide}</cols><sheetData>{rows}</sheetData>'
                + (f'<autoFilter ref="A1:{letters(len(columns) - 1)}{count + 1}"/>' if count > LONG else "")
                + '<pageMargins left="0.6" right="0.6" top="0.7" bottom="0.7" header="0.3" footer="0.3"/>'
                f'<pageSetup paperSize="{1 if self.letter else 9}" fitToWidth="1" fitToHeight="0" '
                f'orientation="{"landscape" if sum(widths) > 95 else "portrait"}"/>'
                f"<headerFooter><oddFooter>&amp;C&amp;P / &amp;N</oddFooter></headerFooter>{chart}</worksheet>")

    def widths(self, sheet):
        """The width of each column in digits, so that everything in it can be read."""
        widths, rows = [], self.book.rows(sheet)
        for i, column in enumerate(sheet.columns):
            cells = [show(row[i], column, self.comma, self.lang) for row in rows[:5000]]
            cells += [show(self.book.whole("SUM", i, sheet), column, self.comma, self.lang) + "0"] if i in sheet.totals else []
            words = [{"text": cell, "size": 14.7} for cell in sorted(set(cells), key=len)[-40:]]
            name = max(column.name.split(), key=len, default="") if len(column.name) > 24 else column.name
            words += [{"text": text, "size": 14.7, "bold": True} for text in [name, *([text for text, _ in sheet.results] if not i else [])]]
            widths.append(min(WIDEST, max(8.5, max(width for width, _ in svg.measure(words)) / 7 + 2 + 2 * (len(rows) > LONG))))
        return widths

    def chart(self, part, sheet, name):
        """The chart beside the table. It reads its numbers from the cells."""
        kind, names, numbers = sheet.chart
        rows, last = self.book.rows(sheet)[:POINTS], min(len(sheet.rows), POINTS) + 1
        series = tuple((sheet.columns[i].name, tuple(row[i] if isinstance(row[i], float) else None for row in rows)) for i in numbers)
        if not any(value is not None for _, values in series for value in values):
            return ""
        core = lambda i: formula.core(sheet.columns[i].name)
        title = f"{core(numbers[0])} {'por' if self.lang == 'es' else 'by'} {core(names)}" if len(numbers) == 1 else sheet.name
        texts = tuple(show(row[names], sheet.columns[names], self.comma, self.lang) for row in rows)
        block = Chart("bar" if kind == "dots" else kind, texts, series, title)
        days = [serial(row[names]) for row in rows] if all(isinstance(row[names], date) for row in rows) else None
        column = lambda i: f"{place_of(name)}${letters(i)}$2:${letters(i)}${last}"
        xml = drawing.chart_part(block, column(names), [(f"{place_of(name)}${letters(i)}$1", column(i)) for i in numbers], days=days)
        number = sum(each.startswith("xl/charts/") for each in self.pack.parts) + 1
        chart, canvas = f"xl/charts/chart{number}.xml", f"xl/drawings/drawing{number}.xml"
        self.pack.put(chart, xml, "drawingml.chart+xml")
        left, tall = len(sheet.columns) + 1, max(16, round(drawing.height_of(block, 560) / 20))
        corner = lambda column, row: f"<xdr:col>{column}</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{row}</xdr:row><xdr:rowOff>0</xdr:rowOff>"
        self.pack.put(canvas, (
            f'<xdr:wsDr xmlns:xdr="{CANVAS}" {drawing.A}><xdr:twoCellAnchor><xdr:from>{corner(left, 0)}</xdr:from>'
            f'<xdr:to>{corner(left + 9, tall)}</xdr:to><xdr:graphicFrame macro=""><xdr:nvGraphicFramePr>'
            f'<xdr:cNvPr id="2" name="{clean(title)}" descr="{clean(drawing.said(block))}"/>'
            '<xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
            f'<a:graphic><a:graphicData uri="{drawing.CHART}"><c:chart xmlns:c="{drawing.CHART}" {drawing.R} '
            f'r:id="{self.pack.link(canvas, "chart", chart)}"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>'
            "</xdr:wsDr>"), "drawing+xml")
        return f'<drawing r:id="{self.pack.link(part, "drawing", canvas)}"/>'


def chart_book(chart):
    """The numbers of a chart as a workbook of its own, and where they stand in it: (bytes, names, [(name, numbers)])."""
    dots, last = chart.kind == "dots", len(chart.names) + 1
    rows = [[float(name) if dots else str(name), *(values[i] for _, values in chart.series)] for i, name in enumerate(chart.names)]
    columns = [Column(chart.along or " ", "number" if dots else "text"), *(Column(name or chart.title or " ", "number") for name, _ in chart.series)]
    place = lambda i: f"Sheet1!${letters(i)}$2:${letters(i)}${last}"
    return build([Sheet("Sheet1", columns, rows)]), place(0), [(f"Sheet1!${letters(i)}$1", place(i)) for i in range(1, len(columns))]


def to_csv(sheet, book, comma=False):
    """The sheet as plain lines. Where a comma stands before the decimals, a semicolon stands between the cells, as spreadsheets expect it there.
    Cells that come from a text file stand here as they stood there."""
    def plain(value, column):
        if isinstance(value, float):
            digits = column.form.partition(".")[2].count("0")
            exact = digits and column.kind != "percent" and abs(value - round(value, digits)) < 1e-9 * max(1, abs(value))
            # What was worked out in a money column has no more digits than money has.
            money = column.formula and column.kind == "money"
            text = f"{formula.rounded(value, digits):.{digits}f}" if exact or money else f"{value:.12g}"
            return text.replace(".", ",") if comma else text
        # A text that begins like a formula would become one when a spreadsheet opens the file.
        return "" if value is None else f"'{value}" if str(value)[:1] in ("=", "@") else str(value)
    file = io.StringIO()
    lines = csv.writer(file, delimiter=sheet.mark or (";" if comma else ","), lineterminator="\n")
    lines.writerow(sheet.names)
    for i, row in enumerate(book.rows(sheet)):
        own = sheet.raw[i] if sheet.raw else [None] * len(row)
        lines.writerow([plain(value, column) if text is None else text for value, column, text in zip(row, sheet.columns, own)])
    return file.getvalue()


# Reading ---------------------------------------------------------------------------------------------------------------------------------

def tag(name):
    return f"{{{MAIN}}}{name}"


def read(path):
    """The sheets of a workbook as [(name, rows of values, {column: the usual number format of its cells})]. Formulas give the values that were
    saved with them."""
    path = Path(path)
    try:
        if path.stat().st_size > LARGEST:
            raise Trouble(f"{quoted(path.name)} is too large to be read here.", f"The limit is {LARGEST >> 20} MB.")
        with zipfile.ZipFile(path) as archive:
            return _read(archive)
    except Trouble:
        raise
    except (OSError, KeyError, ValueError, StopIteration, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError) as error:
        raise Trouble(f"{quoted(path.name)} cannot be read as a workbook ({error}).",
                      "Open it in a spreadsheet program and save it as .xlsx or .csv.") from error


def _part(archive, name):
    """A part of a workbook, to be read piece by piece. A small file can hold gigabytes of nothing."""
    if archive.getinfo(name).file_size > UNPACKED:
        raise ValueError(f"{name} is too large")
    return archive.open(name)


def _read(archive):
    names = set(archive.namelist())
    parsed = lambda name: ElementTree.fromstring(unpacked(archive, name))
    main = "xl/workbook.xml"
    if main not in names:
        main = next(link.get("Target").lstrip("/") for link in parsed("_rels/.rels") if link.get("Type", "").endswith("/officeDocument"))
    folder = posixpath.dirname(main)
    links = {link.get("Id"): link.get("Target") for link in parsed(posixpath.join(folder, "_rels", posixpath.basename(main) + ".rels"))}
    inside = lambda target: target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
    book, texts, forms = parsed(main), [], ["General"]
    if (part := posixpath.join(folder, "sharedStrings.xml")) in names:
        with _part(archive, part) as file:
            for _, item in ElementTree.iterparse(file):
                if item.tag == tag("si"):
                    texts.append("".join(piece.text or "" for piece in _pieces(item)))
                    item.clear()
    if (part := posixpath.join(folder, "styles.xml")) in names:
        forms = _forms(parsed(part)) or forms
    about = book.find(tag("workbookPr"))
    shift = 1462 if about is not None and about.get("date1904") in ("1", "true") else 0
    result = []
    for sheet in book.iter(tag("sheet")):
        target = links.get(sheet.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"), "")
        if "worksheet" in target and sheet.get("state", "visible") == "visible":
            with _part(archive, inside(target)) as file:
                result.append((sheet.get("name", ""), *_grid(file, texts, forms, shift)))
    return result


def _forms(styles):
    """The number format of each look of a cell."""
    known = {str(number): form for form, number in BUILT_IN.items()}
    known |= {str(number): "day" for number in (*range(14, 18), *range(27, 37), *range(50, 59))}
    known |= {str(number): "h:mm" for number in (18, 19, 20, 21, 45, 46, 47)}
    known |= {"22": "day and time"} | {each.get("numFmtId"): each.get("formatCode", "") for each in styles.iter(tag("numFmt"))}
    looks = styles.find(tag("cellXfs"))
    return [known.get(each.get("numFmtId"), "General") for each in looks] if looks is not None else []


def _pieces(item):
    """The texts of a cell, without the reading aids of Japanese."""
    for part in item:
        if part.tag == tag("t"):
            yield part
        elif part.tag == tag("r"):
            yield from part.iter(tag("t"))


def _grid(file, texts, forms, shift):
    rows, used = {}, {}
    for _, row in ElementTree.iterparse(file):
        if row.tag != tag("row"):
            continue
        cells, number = {}, int(row.get("r") or max(rows, default=0) + 1)
        for cell in row.iter(tag("c")):
            at = re.match(r"([A-Z]+)", cell.get("r", ""))
            i = _index(at[1]) if at else max(cells, default=-1) + 1
            look = int(cell.get("s", 0))
            form = forms[look] if look < len(forms) else "General"
            value = _value(cell, texts, form, shift)
            if value not in (None, ""):
                cells[i] = value
                if isinstance(value, float):
                    used.setdefault(i, Counter())[form] += 1
        rows[number] = cells
        row.clear()
    wide = max((max(cells) + 1 for cells in rows.values() if cells), default=0)
    if wide * max(rows, default=0) > CELLS:
        raise ValueError("its cells lie too far apart")
    grid = [[rows.get(number, {}).get(i) for i in range(wide)] for number in range(1, max(rows, default=0) + 1)]
    return grid, {i: counts.most_common(1)[0][0] for i, counts in used.items()}


def _index(name):
    index = 0
    for char in name:
        index = index * 26 + ord(char) - 64
    return index - 1


def is_day(form):
    """Whether a number format shows a day: it has a year or a day outside of quotation marks."""
    return form in ("day", "day and time") or bool(re.search(r"[yd]", re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|General|Red|Standard', "", form), re.I))


def _value(cell, texts, form, shift):
    kind, value = cell.get("t", "n"), cell.findtext(tag("v"))
    if kind == "inlineStr":
        return "".join(piece.text or "" for each in cell.iter(tag("is")) for piece in _pieces(each))
    if value is None or kind == "e":
        return None
    if kind == "s":
        return re.sub(r"_x([0-9a-fA-F]{4})_", lambda found: chr(int(found[1], 16)), texts[int(value)])
    if kind == "str":
        return value
    if kind == "b":
        return value == "1"
    if kind == "d":
        return datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    number = float(value)
    return formula.from_serial(number + shift) if is_day(form) and 0 < number < 2958466 else number

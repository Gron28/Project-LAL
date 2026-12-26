"""Tables with typed columns: from the lines a model writes, and from the owner's files. All sums are done here, never by a model.

What a number or a day means is decided by the whole column: 3/4 is in April when another row says 25/4, and 1.234 is more than a thousand when
another cell says 12,50. Only without such evidence does the region of the computer decide.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
import difflib
import math
import re

from ..basics import plain, quoted
from ..canvas.blocks import Table
from ..canvas.read import UNKNOWN, kind_of, unquoted, value_of
from ..speech import language
from . import formula
from .formula import RESULT, NoValue, Node, serial, worked_out

SIGN = r"(?:[A-Z]{0,2}[$€£¥₹]|USD|EUR|GBP|ARS|MXN|CLP|COP|S/)"
CELL = re.compile(rf"(?P<neg>[-−–(]?)\s*(?P<before>{SIGN}?)\s*(?P<minus>[-−–]?)(?P<digits>\d[\d.,'’\u00a0\u202f ]*|\.\d+)\s*"
                  rf"(?P<after>%|{SIGN}|[^\W\d]{{1,8}}\.?|°C?)?\s*\)?")
DAY = re.compile(r"(\d{1,4})([-/.])(\d{1,2})\2(\d{2,4})(?:[T ,]+(\d{1,2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*([ap]\.?\s?m\.?|Z)?)?", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec ene feb mar abr may jun jul ago set oct nov dic"
MONTH = {name: i % 12 + 1 for i, name in enumerate(MONTHS.split())}
SPOKEN = (re.compile(r"(\d{1,2})(?:st|nd|rd|th)?\.?[\s-]+(?:de\s+|of\s+)?([^\W\d]{3,})\.?,?[\s-]+(?:de\s+|del\s+)?(\d{4}|\d{2})", re.I),
          re.compile(r"([^\W\d]{3,})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", re.I))
CLOCK = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?")
CODES = re.compile(r"\b(?:phone|tel|telefono|celular|mobile|movil|fax|zip|postal|cp|dni|cuit|cuil|iban|sku|isbn|ean|barcode|passport|pasaporte)\b")
CASH = re.compile(r"\b(?:incomes?|expenses?|prices?|costs?|amounts?|salar(?:y|ies)|ingresos?|gastos?|precios?|costos?|importes?|montos?|sueldos?)\b")
NO_SUM = re.compile(r"\b(?:year|ano|id|no|nr|n[º°]|code|codigo|phone|telefono|zip|room|order (?:no|number))\b")
TOTAL = re.compile(r"^(?:grand |sub ?)?total(?:es)?\b|^suma(?:toria)?\b|^sum$")


@dataclass
class Column:
    name: str
    kind: str = "text"                  # text, number, money, percent, day or time
    form: str = "General"               # how a spreadsheet shows it
    formula: Node | None = None         # of a column that is worked out


@dataclass(frozen=True)
class Fixed:
    """A cell whose formula was written by code, with its value."""
    text: str
    value: object


@dataclass
class Sheet:
    name: str
    columns: list                       # of Column
    rows: list                          # lists with a float, a text, a day or None for each column, or the Node of a single cell
    totals: list = field(default_factory=list)      # indexes of the columns that are added up below
    results: list = field(default_factory=list)     # [(words, Node)] below that
    chart: tuple = ()                   # (kind, index of the names, [indexes of the numbers])
    notes: list = field(default_factory=list)       # what was left out or could not be read: [(which sentence, its parts)]
    raw: list = field(default_factory=list)         # the cells as they stand in a text file, for a copy in which nothing else changes
    mark: str = ""                                  # what stands between the cells of that file

    @property
    def names(self):
        return [column.name for column in self.columns]

    @property
    def last(self):
        """The column in which the results stand."""
        return max(self.totals or [len(self.columns) - 1]) or 1


# What a column holds -------------------------------------------------------------------------------------------------------------------


def comma_in(cells):
    """Whether a comma is the decimal sign in these cells: True, False, or None when they do not show it."""
    votes = 0
    for cell in {cell for cell in cells if isinstance(cell, str)}:
        found = CELL.fullmatch(cell.strip())
        digits = re.sub(r"[ '’\u00a0\u202f]", "", found["digits"]) if found else ""
        if re.fullmatch(r"\d+,\d{1,2}|\d+,\d{4,}|0,\d+|\d{1,3}(?:\.\d{3})+,\d*|\d{1,3}(?:\.\d{3}){2,}", digits):
            votes += 1
        elif re.fullmatch(r"\d*\.\d{1,2}|\d*\.\d{4,}|0\.\d+|\d{1,3}(?:,\d{3})+\.\d*|\d{1,3}(?:,\d{3}){2,}", digits):
            votes -= 1
    return votes > 0 if votes else None


def day_first_in(cells):
    """Whether the day stands before the month: True, False, or None when these days do not show it."""
    for cell in cells:
        found = DAY.fullmatch(cell.strip()) if isinstance(cell, str) else None
        if found and len(found[1]) < 3 and (int(found[1]) > 12) != (int(found[3]) > 12):
            return int(found[1]) > 12
    return None


def day_of(text, day_first=True):
    """A day, with its time when there is one, or None."""
    found = DAY.fullmatch(text)
    if found:
        a, _, b, c, hour, minute, second, half = found.groups()
        year, month, day = (a, b, c) if len(a) == 4 else (c, b, a) if day_first else (c, a, b)
        if len(a) == 3 or len(a) == 4 and len(c) > 2 or len(year) == 3:
            return None
        hour = int(hour or 0) % 12 + 12 * (half[0].lower() == "p") if half and half != "Z" else int(hour or 0)
    else:
        spoken = next((form.fullmatch(text) for form in SPOKEN if form.fullmatch(text)), None)
        if not spoken:
            return None
        day, month, year = spoken.groups() if spoken[1].isdigit() else (spoken[2], spoken[1], spoken[3])
        month, minute = MONTH.get(plain(month)[:3], 0), None
        second = hour = 0
    try:
        moment = datetime(int(year) + (2000 if len(year) == 2 else 0), int(month), int(day), hour, int(minute or 0), int(second or 0))
    except ValueError:
        return None
    return moment if minute else moment.date()


def number_of(cell, comma):
    """(value, sign or unit) of a cell, or None: “1.204,50 €” is (1204.5, "€"), “(35)” is (-35, "")."""
    found = CELL.fullmatch(cell)
    value = value_of(found["digits"], comma) if found else None
    if value is None or found["neg"] == "(" and not cell.endswith(")"):
        return None
    if re.search(r"\d[ \u00a0\u202f]\d", found["digits"]) and not re.fullmatch(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?\s*", found["digits"]):
        return None                     # a telephone number
    return -value if found["neg"] or found["minus"] else value, found["before"] or found["after"] or ""


def typed(name, cells, comma=False, day_first=True, spanish=False):
    """What a column holds: (Column, values, how many cells are something else). One cell in twenty may be something else, such as “n/a”."""
    cells = [" ".join(cell.split()) if isinstance(cell, str) else cell for cell in cells]
    empty = {cell for cell in set(cells) if cell is None or isinstance(cell, str) and UNKNOWN.match(cell)}
    known = [cell for cell in cells if cell not in empty]
    texts = {cell for cell in known if isinstance(cell, str)}           # each once, because large tables say the same thing very often
    column, enough = Column(name), len(known) * 0.95
    if not known or texts and (CODES.search(plain(name)) or any(re.fullmatch(r"0\d+|\d{16,}", cell) for cell in texts)):
        return column, ["" if cell is None else cell for cell in cells], 0             # codes such as 0034 lose their zeros as numbers
    read = {cell: day_of(cell, day_first) for cell in texts}
    days = [cell if isinstance(cell, date) else read.get(cell) for cell in cells]
    if sum(day is not None for day in days) >= max(1, enough):
        column.kind, column.form = "day", "day and time" if any(isinstance(day, datetime) for day in days) else "day"
        return column, [day or (None if cell in empty else cell) for day, cell in zip(days, cells)], len(known) - sum(day is not None for day in days)
    if texts and all(CLOCK.fullmatch(cell) for cell in texts):
        clock = lambda cell: (int(cell.split(":")[0]) * 60 + int(cell.split(":")[1])) / 1440
        column.kind, column.form = "time", "h:mm"
        return column, [clock(cell) if cell in texts else None if cell in empty else cell for cell in cells], 0
    other = lambda cell: None if cell is None or isinstance(cell, (bool, date)) else (cell, "")
    read = {cell: number_of(cell, comma) for cell in texts}
    read = [read.get(cell) if isinstance(cell, str) else other(cell) for cell in cells]
    good = [pair for pair in read if pair]
    units = {unit for _, unit in good if unit}
    if len(good) < max(1, enough) or len(units) > 1 or units and sum(bool(unit) for _, unit in good) < len(good) * 0.5:
        return column, ["" if cell in empty else cell for cell in cells], 0
    values, unit = [pair[0] if pair else None for pair in read], next(iter(units), "")
    if unit == "%":
        values, column.kind = [value if value is None else round(value / 100, 10) for value in values], "percent"
    elif re.fullmatch(SIGN, unit) or re.search(rf"{SIGN}\W*$|\((?:{SIGN})\)", name):
        column.kind = "money"
    else:
        column.kind = "number"
    column.form = form_of(column, values, unit, spanish, max((_decimals(cell, comma) for cell in texts), default=0))
    return column, [value if value is not None or cell in empty else cell for value, cell in zip(values, cells)], len(known) - len(good)


def _decimals(cell, comma):
    """How many digits stand after the decimal sign of a cell as it is written: 2 in “12.50”."""
    found = CELL.fullmatch(cell)
    digits = found["digits"].strip() if found else ""
    value = value_of(digits, comma) if digits else None
    tail = re.search(r"[.,](\d+)$", digits)
    return len(tail[1]) if tail and value is not None and (value != int(value) or len(tail[1]) != 3) else 0


def form_of(column, values, unit="", spanish=False, least=0):
    """How a spreadsheet writes the numbers of a column: with the decimals that they need, and with their sign when the name does not say it."""
    numbers = [value for value in values if isinstance(value, (int, float))]
    needed = next((digits for digits in range(4) if all(abs(value - round(value, digits)) < 1e-7 * max(1, abs(value)) for value in numbers)), 4)
    if column.kind == "percent":
        digits = next((digits for digits in range(2) if all(abs(value * 100 - round(value * 100, digits)) < 1e-7 for value in numbers)), 1)
        return "0" + "." * bool(digits) + "0" * digits + "%"
    if column.kind == "money" or needed == 1 and CASH.search(plain(column.name)):
        needed = 2 if needed else 0                         # 1,200.50, not 1,200.5
    if NO_SUM.search(plain(column.name)) and not needed:
        return "0"
    needed = min(needed, 2) if column.formula else min(4, max(needed, least))
    form = "#,##0" + "." * bool(needed) + "0" * needed
    if not unit:
        return form
    if column.kind != "money":
        return f'{form}" {unit}"'
    return f'{form} "{unit}"' if len(unit) > 1 and unit.isalpha() or unit == "€" and spanish else f'"{unit}"{form}'


# From lines ---------------------------------------------------------------------------------------------------------------------------

HEADS = re.compile(r"(?:#+\s*|\**)(sheet|hoja|tab|table|tabla)?\**\s*(?:\d+\s*)?:?\**\s*(.*?)\**\s*:?$", re.I)
SUMS = re.compile(r"\**(?:totals?|totales|sum|suma)\**\s*:\**\s*(.*)$", re.I)
ASIDE = re.compile(r"\**(title|t[ií]tulo|chart|gr[aá]fico|note|nota)\**\s*:\**\s*(.*)$", re.I)


def sheets(text, comma=None, day_first=True, empty=False, loose=False):
    """The sheets that a model wrote: ([Sheet], title). Raises ValueError with a sentence for it. `empty`: a sheet may have no rows yet. `loose`: the
    model was asked again already, so what still cannot be worked out is left out and noted, and all rows are kept."""
    made, title, raw = [], "", None

    def begin(name):
        nonlocal raw
        raw = {"name": name, "lines": [], "sums": [], "results": [], "chart": ""}
        made.append(raw)

    for line in str(text).replace("\r", "").split("\n"):
        line = re.sub(r"^\s*[-*•]\s+(?=[^|\s])", "", line).strip()
        if not line or line.startswith("```") or re.fullmatch(r"[\s|:=*_-]+", line):
            continue
        head = HEADS.match(line) if "|" not in line else None
        aside, sums = ASIDE.match(line), SUMS.match(line)
        if head and (head[1] or line.startswith("#")) and head[2]:
            begin(unquoted(head[2]))
        elif aside and aside[1].lower()[0] == "t":
            title = unquoted(aside[2])
        elif raw is None and "|" not in line:
            continue                    # “Here is your budget:”
        else:
            if raw is None:
                begin("")
            if aside:
                raw["chart"] = aside[2] if aside[1].lower()[0] in "cg" else raw["chart"]
            elif sums and raw["lines"]:
                raw["sums"] += [unquoted(part) for part in re.split(r"[|;,]", sums[1]) if part.strip(" -")]
            elif "|" not in line and "=" in line and len(raw["lines"]) > 1:
                raw["results"].append(line)
            else:
                raw["lines"].append(line)
    made = [each for each in made if each["lines"]]
    if not made:
        raise ValueError("That is no spreadsheet. Write a line “sheet: NAME”, a line with the names of the columns with | between them, "
                         "and one line for each row.")
    good, lost = [], []
    for each in made:
        try:
            good.append(_sheet(each, comma, day_first, empty, loose))
        except ValueError:
            if not loose or each is made[-1] and not good:
                raise
            lost.append(("sheet left out", {"name": quoted(each["name"])}))
    good[0].notes += lost
    return linked(good, loose), title


def _sheet(raw, comma, day_first, empty, loose=False):
    """One sheet with its cells, and its formulas still as texts."""
    lines = [[unquoted(cell) for cell in line.strip().removeprefix("|").removesuffix("|").split("|")] for line in raw["lines"]]
    if any(len(line) > 1 for line in lines):
        while len(lines[0]) < 2:
            lines.pop(0)
    head, rows = lines[0], lines[1:]
    names, forms = zip(*[(name.strip(), form.strip()) for name, _, form in (cell.replace("==", "=").partition("=") for cell in head)])
    names = [name.rstrip("( ") if form else name for name, form in zip(names, forms)]
    forms = [form.rstrip(") ") if form.count(")") > form.count("(") else form for form in forms]
    if loose:
        rows = [row for row in rows if not repeats(row, names)]
        more = range(len(names) + 1, max(map(len, rows), default=0) + 1)
        names, forms = [*names, *(f"Column {i}" for i in more)], [*forms, *("" for _ in more)]
    given, wide = [i for i, form in enumerate(forms) if not form], len(names)
    grid, totals = [], []
    for row in rows:
        if len(row) != wide and len(given) < wide and len(row) <= len(given):
            row = spread(row, given, wide)
        elif len(row) < wide:
            row = row + [""] * (wide - len(row))
        elif len(row) > wide:
            if any(row[wide:]):
                raise ValueError(f"The line “{' | '.join(row)[:90]}” has {len(row)} cells, but the columns are {' | '.join(names)}. "
                                 "Write one cell for each column.")
            row = row[:wide]
        if TOTAL.match(plain(row[0])) and len(grid) > 1 and (not row[0].endswith(":") or any(row[1:])):
            # The model added a line of totals by itself. Its sums are worked out here instead.
            totals += [i for i, cell in enumerate(row[1:], 1) if cell and not UNKNOWN.match(cell) or forms[i]]
            continue
        grid.append(row)
    if not grid and not empty:
        raise ValueError(f"The sheet {quoted(raw['name'] or names[0])} has no rows. Write one line for each row below the names of the columns.")
    spanish = language(" ".join([*names, raw["name"]])) == "es"
    columns, values = [], []
    everything = [cell for row in grid for cell in row]
    comma = comma_in(everything) if comma_in(everything) is not None else bool(comma)
    order = day_first_in(everything)
    for i, name in enumerate(names):
        cells = [None if forms[i] else row[i] for row in grid]
        own = [cell if cell and cell.startswith("=") else None for cell in cells]
        plainly = [None if mine else cell for mine, cell in zip(own, cells)]
        column, found, _ = typed(name, plainly, comma, day_first if order is None else order, spanish)
        columns.append(column)
        values.append([mine or value for mine, value in zip(own, found)])
    return Sheet(raw["name"], columns, [list(row) for row in zip(*values)], totals, [forms, raw["sums"], raw["results"], raw["chart"], spanish])


def repeats(row, names):
    """Whether a row holds the names of the columns once more."""
    names = set(map(plain, names)) - {""}
    return sum(isinstance(cell, str) and plain(cell) in names for cell in row) > 1


def spread(row, given, wide):
    """The cells of a row that leaves out the columns which are worked out."""
    full = [""] * wide
    for i, cell in zip(given, row):
        full[i] = cell
    return full


def linked(made, loose=False):
    """Reads the formulas of all sheets, now that every name is known, and finds out what they give. `loose`: see `sheets`."""
    for i, sheet in enumerate(made):
        sheet.name = sheet.name or (f"Sheet {i + 1}" if len(made) > 1 else "")
    others = lambda sheet: {each.name: each.names for each in made if each is not sheet and each.name}
    waiting, gone, absent = [(sheet, *sheet.results) for sheet in made], set(), {id(sheet): [] for sheet in made}
    hit = lambda node, sheet: any((part.sheet or sheet.name, part.what) in gone for part in formula.every(node)
                                  if part.kind in ("cell", "previous", "whole"))

    def tried(sheet, name, work):
        """What this gives, or None when it cannot be worked out and nobody is asked again."""
        try:
            found = work()
            if not (isinstance(found, Node) and hit(found, sheet)):
                return found
        except ValueError:
            if not loose:
                raise
        absent[id(sheet)].append(name)
        return None

    def drop(sheet, i, fits=lambda node: True):
        """Without the formula of a column, or without those of its cells."""
        if sheet.columns[i].formula:
            sheet.columns[i].formula = None
            gone.add((sheet.name, i))
        for row in sheet.rows:
            row[i] = None if isinstance(row[i], Node) and fits(row[i]) else row[i]
        absent[id(sheet)].append(sheet.columns[i].name)

    for sheet, forms, *_ in waiting:
        read = lambda text, sheet=sheet, forms=forms: understood(text, sheet, forms, others(sheet))
        for i, (column, form) in enumerate(zip(sheet.columns, forms)):
            column.formula = tried(sheet, column.name, lambda form=form: read(form)) if form else None
            if form and not column.formula:
                gone.add((sheet.name, i))
        sheet.rows = [[tried(sheet, column.name, lambda cell=cell: read(cell)) if isinstance(cell, str) and cell.startswith("=") else cell
                       for column, cell in zip(sheet.columns, row)] for row in sheet.rows]
        sheet.results = []
    columns = [(sheet, i) for sheet in made for i in range(len(sheet.columns)) if loose]
    for sheet, i in columns:
        try:
            values = Book(made)
            for row in range(len(sheet.rows)):
                values.cell(sheet, row, i)
        except ValueError:              # worked out from itself
            drop(sheet, i)
    while found := next(((sheet, i) for sheet, i in columns if sheet.columns[i].formula and hit(sheet.columns[i].formula, sheet)), None):
        drop(*found)
    for sheet, i in columns:            # a cell of its own that needs what is gone now
        if any(isinstance(row[i], Node) and hit(row[i], sheet) for row in sheet.rows):
            drop(sheet, i, lambda node, sheet=sheet: hit(node, sheet))
    for sheet, forms, sums, results, chart, spanish in waiting:
        for words, _, form in (line.partition("=") for line in results):
            known, words = [name for name, _ in sheet.results], unquoted(words.strip())
            if node := tried(sheet, words, lambda: understood(form, sheet, forms, others(sheet), known)):
                sheet.results.append((words, node))
        _percents(sheet)
        summed = [tried(sheet, name, lambda name=name: total_of(name, sheet)) for name in sums]
        sheet.totals = sorted({*sheet.totals, *(i for i in summed if i is not None)})
        sheet.totals = [i for i in sheet.totals if (sheet.name, i) not in gone]
        if absent[id(sheet)]:
            sheet.notes.append(("not worked out", {"names": ", ".join(quoted(name) for name in dict.fromkeys(absent[id(sheet)]))}))
    book = Book(made)
    for sheet, *_, chart, spanish in waiting:
        for i, column in enumerate(sheet.columns):
            if column.formula or any(isinstance(row[i], Node) for row in sheet.rows):
                finish(sheet, i, column, book, spanish)
        sheet.totals = [i for i in sheet.totals if sheet.columns[i].kind in ("number", "money", "time")]
        sheet.chart = chart_of(chart, sheet) if chart else ()
        _even(sheet, book)
    return made


def _even(sheet, book):
    """Two decimals for all amounts when one of them, or a line below them, needs them: 19.32 in a column of whole numbers would be shown as 19."""
    amounts = [column for column in sheet.columns if column.kind == "money"]
    broken = lambda value, column: isinstance(value, float) and abs(value - round(value)) > 1e-7 and "%" not in column.form
    below = [column for _, value, column in book.results(sheet) if broken(value, column)]
    if below or any("." in column.form for column in amounts):
        for column in [*amounts, *below]:
            column.form = re.sub(r"#,##0(?!\.)", "#,##0.00", column.form)


def _percents(sheet):
    """“VAT (%)” with 21 in its cells means 21 %, unless the formulas divide by 100 themselves."""
    parts = [node for column in sheet.columns if column.formula for node in formula.every(column.formula)]
    if any(node.kind == "number" and node.what in (100, 0.01) for node in parts):
        return
    for i, column in enumerate(sheet.columns):
        cells, used = [abs(row[i]) for row in sheet.rows if isinstance(row[i], float)], any(node.kind == "cell" and node.what == i for node in parts)
        if used and "%" in column.name and column.kind == "number" and max(cells, default=0) > 1:
            for row in sheet.rows:
                row[i] = round(row[i] / 100, 10) if isinstance(row[i], float) else row[i]
            column.kind = "percent"
            column.form = form_of(column, [row[i] for row in sheet.rows])


def addressed(text, names):
    """=B2*C2 in words of the columns, for a model that writes addresses all the same."""
    def name(found):
        index = ord(found[1]) - 65
        if index >= len(names):
            raise ValueError(f"Do not write addresses such as {found[0]}. Write the names of the columns: {', '.join(names)}")
        return f"[{names[index]}]"
    return re.sub(r"(?<![\w\"])\$?([A-Z])\$?\d{1,4}(?::\$?\1\$?\d{1,4})?(?![\w\"(])", name, text)


def index_of(name, names):
    """The column with this name, however it is spelled."""
    wanted = plain(name)
    for form in (plain, lambda each: plain(formula.core(each))):
        for i, each in enumerate(names):
            if form(each) == form(name) or form(each) == wanted:
                return i
    near = [i for i, each in enumerate(names) if wanted and (wanted in plain(each) or plain(formula.core(each)) in wanted)]
    if len(near) == 1:
        return near[0]
    raise ValueError(f"There is no column {quoted(name)}. The columns are: {', '.join(names)}")


def understood(text, sheet, forms, others, known=()):
    """A formula as a Node. A name that is a little wrong is still the column that it can only mean: “Prize” is Price."""
    text, first = addressed(text, sheet.names), None
    for _ in range(len(sheet.names) + 1):
        try:
            node = formula.read(text, sheet.names, others, known)
        except formula.NoColumn as problem:
            first, whole = first or problem, formula.WORD.match(problem.word)
            word = problem.word[whole.end() if whole else 0:].strip()
            i = near(word, sheet, forms)
            if i is None:
                raise
            at = problem.text.index(word, problem.at)
            text = problem.text[:at] + sheet.names[i] + problem.text[at + len(word):]
            continue
        if first and any(part.kind == "sign" and part.what in "-/" and part.parts[0] == part.parts[1] for part in formula.every(node)):
            raise first                 # a column without itself: two things were meant, and the table has one of them
        return node
    raise first


def near(name, sheet, forms=(), total=False):
    """The index of the column of numbers that a wrong name can only mean, or None: one with this word in it, or one that is written nearly so. For a
    line “total: …”, which shows the name of its column, also one whose name is a part of this one, or the only one that can be added up."""
    said = plain(formula.core(name))
    able = {i: plain(formula.core(column.name)) for i, column in enumerate(sheet.columns)
            if column.formula or i < len(forms) and forms[i] or column.kind in ("number", "money", "percent", "time")}
    # “Expected cost” is not Cost, and “Unpaid” is not Paid: a longer name says more, and a slip is seldom in the first letter.
    for fits in (lambda own: said and (f" {said} " in f" {own} " or total and f" {own} " in f" {said} "),
                 lambda own: own[:1] == said[:1] and difflib.SequenceMatcher(None, own, said).ratio() >= 0.8):
        if len(found := [i for i, own in able.items() if fits(own) and re.findall(r"\d+", own) == re.findall(r"\d+", said)]) == 1:
            return found[0]
    summed = [i for i in able if sheet.columns[i].kind != "percent" and not NO_SUM.search(able[i])]
    worked = [i for i in summed if sheet.columns[i].formula]
    return next((found[0] for found in (summed, worked) if total and len(found) == 1), None)


def total_of(name, sheet):
    """The column that a line “total: …” adds up. When there is none of this name, or it holds no numbers, it is the one that can only be meant."""
    try:
        i = index_of(name, sheet.names)
        problem = None if sheet.columns[i].formula or sheet.columns[i].kind != "text" else ValueError(f"The column {quoted(name)} holds no numbers.")
    except ValueError as error:
        i, problem = None, error
    if problem and (other := near(name, sheet, total=True)) is not None:
        return other
    if problem and i is None:
        raise problem
    return i


def chart_of(words, sheet):
    """“pie of Amount by Category”: (kind, index of the names, [indexes of the numbers]). The first fitting columns when it names none."""
    low, named = plain(words), []
    for i, column in sorted(enumerate(sheet.columns), key=lambda pair: -len(pair[1].name)):
        for form in (plain(column.name), plain(formula.core(column.name))):
            if form and re.search(rf"(?<!\w){re.escape(form)}(?!\w)", low):
                named.append(i)
                low = low.replace(form, " ")
                break
    numbers = [i for i in sorted(named) if sheet.columns[i].kind in ("number", "money", "percent")]
    texts = [i for i in sorted(named) if i not in numbers]
    numbers = numbers or [i for i, column in enumerate(sheet.columns) if column.kind in ("money", "number", "percent")][-1:]
    names = (texts or [i for i, column in enumerate(sheet.columns) if column.kind in ("text", "day")] or [0])[0]
    return (kind_of(words) or "bar", names, [i for i in numbers if i != names]) if numbers else ()


def finish(sheet, i, column, book, spanish):
    """The kind and the form of a column that is worked out, from its formula and from its values."""
    values = [book.cell(sheet, row, i) for row in range(len(sheet.rows))]
    numbers = [value for value in values if isinstance(value, float)]
    nodes = [column.formula] if column.formula else [row[i] for row in sheet.rows if isinstance(row[i], Node)]
    parts = [node for each in nodes for node in formula.every(each)]
    used = [(book.named(node.sheet, sheet), node.what) for node in parts if node.kind in ("cell", "previous", "whole")]
    kinds = {other.columns[k].kind for other, k in used if (other, k) != (sheet, i)}
    if any(isinstance(value, date) for value in values):
        column.kind, column.form = "day", "day"
        return
    if not numbers or any(isinstance(value, str) and value for value in values):
        return
    share = kinds == {"money"} and all(node.kind == "sign" and node.what == "/" for node in nodes)
    scaled = any(node.kind == "number" and node.what == 100 and not node.parts for node in parts)
    said = re.search(r"%|percent|porcentaje|share|margin|margen|ratio|rate|tasa|parte", plain(column.name))
    if (said or share) and not scaled and any(node.what == "/" for node in parts) and all(abs(value) <= 5 for value in numbers):
        column.kind = "percent"
        column.form = form_of(column, values)
        return
    money = "money" in kinds or re.search(rf"\((?:{SIGN})\)", column.name)
    column.kind = "money" if money else "time" if kinds == {"time"} and not scaled else "number"
    form = next((each.form for each in sheet.columns if money and each.kind == "money" and not each.formula and '"' in each.form), "")
    sign = re.search(r'"\s?([^"]+)"', form) or re.search(rf"\(({SIGN})\)", " ".join(each.name for each in sheet.columns))
    unit = sign[1].strip() if sign and column.kind == "money" and not re.search(SIGN, column.name) else ""
    column.form = "[h]:mm" if column.kind == "time" else form_of(column, [round(value, 2) for value in numbers], unit, spanish)


# Working out ---------------------------------------------------------------------------------------------------------------------------


class Book:
    """The values of all cells of some sheets."""

    def __init__(self, sheets):
        self.sheets, self.known, self.open, self.empty = sheets, {}, set(), set()

    def named(self, name, sheet):
        return next((each for each in self.sheets if each.name == name), sheet) if name else sheet

    def cell(self, sheet, row, i):
        value, column = sheet.rows[row][i], sheet.columns[i]
        node = value if isinstance(value, Node) else column.formula
        if not node:
            return value.value if isinstance(value, Fixed) else value
        key = (id(sheet), row, i)
        if key not in self.known:
            if key in self.open:
                raise ValueError(f"The column {quoted(column.name)} is worked out from itself. For the row above, write: previous {column.name}")
            self.open.add(key)
            self.known[key] = self.value(node, sheet, row, i)
            self.open.discard(key)
        return self.known[key]

    def value(self, node, sheet, row=0, i=-1):
        """What a formula gives in a row, "" when it gives nothing, as after a division by zero."""
        try:
            value = worked_out(node, lambda k: self.cell(sheet, row, k), lambda k: self.cell(sheet, row - 1, k) if row else 0.0,
                               lambda what, k, name: self.result(sheet, k) if name == RESULT else self.whole(what, k, self.named(name, sheet)))
            if isinstance(value, float) and not math.isfinite(value):
                raise NoValue()
            return float(value) if isinstance(value, int) and not isinstance(value, bool) else value
        except (NoValue, OverflowError):
            self.empty.add((id(sheet), i))
            return ""

    def whole(self, what, i, sheet):
        cells = [self.cell(sheet, row, i) for row in range(len(sheet.rows))]
        numbers = [cell for cell in cells if isinstance(cell, (float, int, date)) and not isinstance(cell, bool)]
        return formula.over(what, [serial(cell) if isinstance(cell, date) else cell for cell in numbers])

    def result(self, sheet, k):
        """The value of a line below the rows."""
        return self.value(sheet.results[k][1], sheet)

    def results(self, sheet):
        """The lines below the rows: [(words, value, a column that says how it is shown)]."""
        for k, (words, node) in enumerate(sheet.results):
            value, share = self.result(sheet, k), node.kind == "sign" and node.what == "/"
            if share and isinstance(value, float) and abs(value) <= 5:
                yield words, value, Column(words, "percent", "0.0%")        # “Savings rate = Left over / total Income”
            else:
                yield words, value, sheet.columns[min(sheet.last, len(sheet.columns) - 1)]

    def rows(self, sheet):
        return [[self.cell(sheet, row, i) for i in range(len(sheet.columns))] for row in range(len(sheet.rows))]


# From files ----------------------------------------------------------------------------------------------------------------------------

# To read -------------------------------------------------------------------------------------------------------------------------------


def show(value, column=None, comma=False, lang="en"):
    """A value as people read it: 1,234.50 or 1.234,50 €."""
    if value is None or value == "":
        return "–"
    if isinstance(value, bool):
        return (("no", "yes"), ("no", "sí"))[lang == "es"][value]
    if isinstance(value, date):
        month = MONTHS.split()[value.month - 1].capitalize()
        text = f"{value.day}/{value.month}/{value.year}" if lang == "es" else f"{month} {value.day}, {value.year}"
        return text + (value.strftime(" %H:%M") if isinstance(value, datetime) else "")
    if not isinstance(value, (int, float)):
        return str(value)
    form = column.form if column else "General"
    if "h" in form.lower() and "mm" in form:
        return f"{int(value * 24 + 1e-9)}:{round(value * 1440) % 60:02}"
    percent = form.endswith("%")
    value = value * 100 if percent else value
    needed = next((digits for digits in range(4) if abs(value - round(value, digits)) < 1e-7 * max(1, abs(value))), 2)
    digits = needed if form == "General" else form.partition(".")[2].count("0") or min(needed, 2)       # also of an average of whole numbers
    text = f"{abs(formula.rounded(value, digits)):{'' if form == '0' else ','}.{digits}f}"
    if comma:
        text = text.translate({44: ".", 46: ","})
    sign = re.search(r'"([^"]+)"', form)
    if sign:
        text = f"{text} {sign[1].strip()}" if form.index('"') > 0 else sign[1] + text
    return ("−" if value < 0 and re.search(r"[1-9]", text) else "") + text + "%" * percent


def groups(sheet, book, names):
    """The rows that have the same name in a column: [(name, [rows])]."""
    found = {}
    for row in range(len(sheet.rows)):
        name = book.cell(sheet, row, names)
        if name not in (None, ""):
            found.setdefault(name, []).append(row)
    return list(found.items())


def as_table(sheet, book, comma=False, lang="en", title=""):
    """The sheet as a table of a document, with its totals."""
    write = lambda value, column: "" if value in (None, "") else show(value, column, comma, lang)
    rows = [tuple(write(value, column) for value, column in zip(row, sheet.columns)) for row in book.rows(sheet)]
    if sheet.totals:
        sums = {i: show(book.whole("SUM", i, sheet), sheet.columns[i], comma, lang) for i in sheet.totals}
        rows.append(tuple("Total" if not i and i not in sums else sums.get(i, "") for i in range(len(sheet.columns))))
    for words, value, column in book.results(sheet):
        rows.append(tuple(words if not i else show(value, column, comma, lang) if i == sheet.last else "" for i in range(len(sheet.columns))))
    return Table(tuple(sheet.names), tuple(rows), title)

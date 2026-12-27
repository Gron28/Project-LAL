"""Formulas in words of columns, as a small model can write them: Total = Price * Amount, Balance = previous Balance + Income - Expense.

A model never writes the address of a cell, because it gets those wrong. Code turns the words into the formula of the spreadsheet, and works out the
value as well, so that it stands in the file before any program has calculated it.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import math
import re
import unicodedata

from ..basics import plain, quoted

NUMBER = re.compile(r"[$€£]?\s*(\d+(?:[.,]\d+)*)(\s*%)?(?!\w)(?:\s*[€$£])?")
UNIT = re.compile(r"\([€$£%]\)")
SIGNS = re.compile(r"<=|>=|<>|!=|==|[-+*/^&()<>=,;]")
CALLS = {"if": "IF", "si": "IF", "round": "ROUND", "redondear": "ROUND", "min": "MIN", "max": "MAX", "abs": "ABS", "and": "AND", "or": "OR",
         "not": "NOT", "no": "NOT", "sum": "SUM", "suma": "SUM", "total": "SUM", "average": "AVERAGE", "avg": "AVERAGE", "mean": "AVERAGE",
         "promedio": "AVERAGE", "count": "COUNT", "contar": "COUNT"}
WHOLE = ("SUM", "AVERAGE", "COUNT", "MIN", "MAX")       # over a whole column, when one column is all they get
WORD = re.compile(r"(?:previous|prev|anterior|total(?: of| de)?|sum of|suma de|average(?: of)?|promedio(?: de)?)\b(?!\s*\()", re.I)
ORDER = {"or": 1, "and": 2, "=": 3, "<>": 3, "<": 3, ">": 3, "<=": 3, ">=": 3, "&": 4, "+": 5, "-": 5, "*": 6, "/": 6, "^": 8}


def folded(text):
    """Small letters without accents, as many as there were."""
    return "".join(unicodedata.normalize("NFD", char)[0].lower()[:1] or char for char in text)


def core(name):
    """The name of a column without its unit: “Price (€)” is Price."""
    return re.sub(r"\s*\([^()]*\)\s*$|\s*[€$£%]\s*$", "", name).strip() or name


@dataclass(frozen=True)
class Node:
    kind: str                   # number, text, cell, previous, whole, result, sign, minus or call
    what: object = None         # the number or text, the index of a column or a result, a sign, or the name of a function
    parts: tuple = ()
    sheet: str = ""             # for a whole column that stands on another sheet


RESULT = "="                    # stands where a place names a sheet, for a line such as “To pay” below the rows


class NoColumn(ValueError):
    """A name that no column has: `word`, which stands at `at` in the formula `text`."""

    def __init__(self, word, at, text, known):
        super().__init__(f"There is no column {quoted(word)} for the formula “{text}”. The columns are: {known}")
        self.word, self.at, self.text = word, at, text


class Reader:
    """Reads one formula. `names` are the columns of its own sheet, `others` those of the other sheets: {sheet: [names]}, and `results` the names
    of the lines below the rows that were worked out before."""

    def __init__(self, text, names, others=None, results=()):
        self.text = " ".join(text.strip().lstrip("=").replace("×", "*").replace("÷", "/").replace("−", "-").replace("·", "*").split())
        self.low, self.at, self.depth, self.others = folded(self.text), 0, 0, others or {}
        self.names, self.places = list(names), self.listed(names)
        for sheet, columns in self.others.items():
            for name, index, _ in self.listed(columns):
                self.places += [(folded(sheet) + mark + name, index, sheet) for mark in (".", "!", ": ")]
                self.places += [(f"{name} {word} {folded(sheet)}", index, sheet) for word in ("in", "of", "from", "en", "de")]
        self.places += [(name, index, RESULT) for name, index, _ in self.listed(results)]
        self.places.sort(key=lambda place: -len(place[0]))

    @staticmethod
    def listed(names):
        # A column may be named with or without its unit. The whole name counts more.
        names = [" ".join(name.split()) for name in names]
        return [(folded(form), index, "") for index, name in enumerate(names) for form in dict.fromkeys([name, core(name)]) if form]

    def read(self):
        node = self.level(0)
        if self.at < len(self.text):
            self.fail()
        return node

    def fail(self):
        rest = self.text[self.at:].strip()
        known = ", ".join([*self.names, *(f"{sheet}.{name}" for sheet, names in self.others.items() for name in names)][:24])
        word = re.match(r"[^-+*/^&()<>=,;]+", rest)
        if word and word[0].strip():
            raise NoColumn(word[0], self.text.index(rest, self.at), self.text, known)
        where = f" from {quoted(rest)} on" if rest else ": something is missing at its end"
        raise ValueError(f"The formula “{self.text}” cannot be read{where}. Write it with names of columns, numbers and + - * /, "
                         "such as: Total = Price * Amount")

    def space(self):
        while self.text[self.at:self.at + 1] == " ":
            self.at += 1

    def take(self, form):
        found = form.match(self.text, self.at)
        if found:
            self.at = found.end()
            self.space()
        return found

    def level(self, least):
        """What binds stronger than `least`."""
        left = self.single()
        while True:
            found = re.compile(r"(and|or|y|o)\b", re.I).match(self.text, self.at) or SIGNS.match(self.text, self.at)
            sign = {"y": "and", "o": "or", "==": "=", "!=": "<>"}.get(found[0].lower(), found[0].lower()) if found else ""
            if ORDER.get(sign, 0) <= least:
                return left
            self.at = found.end()
            self.space()
            right = self.level(ORDER[sign])
            left = Node("call", sign.upper(), (left, right)) if sign in ("and", "or") else Node("sign", sign, (left, right))

    def single(self):
        self.space()
        if self.take(re.compile(r"-")):
            return Node("minus", None, (self.level(7),))
        if self.take(re.compile(r"\(")):
            node = self.level(0)
            if not self.take(re.compile(r"\)")):
                self.fail()
            return node
        if found := self.take(re.compile(r"[\"“”«]([^\"“”»]*)[\"“”»]|'([^']*)'|`([^`]*)`|\[([^\]]*)\]")):
            inside = next(group for group in found.groups() if group is not None)
            place = next((place for place in self.places if place[0] == folded(inside)), None)
            if found[4] is not None and not place:
                self.at = found.start()
                self.fail()
            return self.column(place) if place else Node("text", inside)
        start = self.at
        if found := self.take(WORD):
            word = "previous" if re.match(r"prev|anterior", found[0], re.I) else "AVERAGE" if re.match(r"average|promedio", found[0], re.I) else "SUM"
            self.take(re.compile(r"(?:of|de|del|la|el|the)\s", re.I))
            if node := self.name():
                if node.kind == "result":
                    return node
                return Node("previous", node.what) if word == "previous" else Node("whole", node.what, (word,), node.sheet)
            self.at = start             # a column that is called “Total”
        if node := self.name():
            return node
        if (found := re.compile(r"([a-zA-Z]+)\s*\(").match(self.text, self.at)) and found[1].lower() in CALLS:
            self.at = found.end()
            return self.call(CALLS[found[1].lower()])
        if found := self.number():
            return found
        return self.fail()

    def number(self):
        found = NUMBER.match(self.text, self.at)
        if not found:
            return None
        digits, end, percent = found[1], found.end(), bool(found[2])
        if "," in digits and self.depth and not digits.startswith("0,"):
            digits = digits.partition(",")[0]           # in MAX(10,5) the comma stands between two numbers
            end, percent = found.start(1) + len(digits), False
        elif re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d{0,2}(?:\.\d{3})*\.000", digits):
            digits = re.sub(r"[.,]", "", digits)
        self.at = end
        self.space()
        return Node("number", float(digits.replace(",", ".")) / (100 if percent else 1), ("%",) if percent else ())

    def name(self):
        """A column that begins here: the longest name that fits."""
        for place in self.places:
            end = self.at + len(place[0])
            if self.low.startswith(place[0], self.at) and not re.match(r"\w", self.low[end:end + 1] if re.search(r"\w$", place[0]) else ""):
                self.at = end
                self.space()
                self.take(UNIT)
                return self.column(place)
        return None

    @staticmethod
    def column(place):
        return Node("result", place[1]) if place[2] == RESULT else Node("cell", place[1], (), place[2])

    def call(self, name):
        self.depth += 1
        parts = []
        self.space()
        while not self.take(re.compile(r"\)")):
            parts.append(self.level(0))
            if not self.take(re.compile(r"[,;]")) and self.text[self.at:self.at + 1] != ")":
                self.fail()
        self.depth -= 1
        if name in WHOLE and len(parts) == 1 and parts[0].kind == "cell":
            return Node("whole", parts[0].what, (name,), parts[0].sheet)
        if not parts or name == "IF" and len(parts) not in (2, 3):
            raise ValueError(f"The formula “{self.text}” needs IF(condition, value if it holds, value if not).")
        return Node("call", name, tuple(parts))


def read(text, names, others=None, results=()):
    """The formula as a Node. Raises ValueError with a sentence for the model."""
    return Reader(text, names, others, results).read()


def every(node):
    """The node and all below it."""
    yield node
    for part in node.parts:
        if isinstance(part, Node):
            yield from every(part)


# Values --------------------------------------------------------------------------------------------------------------------------------

class NoValue(ArithmeticError):
    """A division by zero, or a sum with words."""


def worked_out(node, cell, previous, whole):
    """The value of a formula. `cell(column)`, `previous(column)` and `whole(function, column, sheet)` give the values it is made from."""
    value = lambda part: worked_out(part, cell, previous, whole)
    kind, what, parts = node.kind, node.what, node.parts
    if kind in ("number", "text"):
        return what
    if kind == "cell":
        return cell(what) if not node.sheet else whole("SUM", what, node.sheet)
    if kind == "previous":
        return previous(what)
    if kind in ("whole", "result"):
        return whole(parts[0] if parts else "", what, node.sheet if parts else RESULT)
    if kind == "minus":
        return -amount(value(parts[0]))
    if kind == "sign":
        return joined(what, value(parts[0]), value(parts[1]))
    if what == "IF":
        return value(parts[1]) if value(parts[0]) else value(parts[2]) if len(parts) > 2 else False
    if what in ("AND", "OR", "NOT"):
        held = [bool(value(part)) for part in parts]
        return not held[0] if what == "NOT" else all(held) if what == "AND" else any(held)
    numbers = [amount(value(part)) for part in parts]
    if what == "ROUND":
        return rounded(numbers[0], int(numbers[1]) if len(numbers) > 1 else 0)
    if what == "ABS":
        return abs(numbers[0])
    return over(what, numbers)


def over(what, numbers):
    if what == "SUM":
        return math.fsum(numbers)
    if what == "COUNT":
        return float(len(numbers))
    if not numbers:
        raise NoValue()
    return {"MIN": min, "MAX": max}[what](numbers) if what != "AVERAGE" else math.fsum(numbers) / len(numbers)


def rounded(value, digits):
    """Half away from zero, as a spreadsheet does it and Python does not."""
    scale = 10.0 ** digits
    return math.copysign(math.floor(abs(value) * scale + 0.5 + 1e-9), value) / scale


def amount(value):
    """A value as a number. An empty cell counts nothing."""
    if value is None or value == "":
        return 0.0
    if isinstance(value, (bool, int, float)):
        return float(value)
    if isinstance(value, (datetime, date)):
        return serial(value)
    raise NoValue()


def joined(sign, left, right):
    if sign == "&":
        return shown(left) + shown(right)
    if sign in ("=", "<>", "<", ">", "<=", ">="):
        if isinstance(left, str) or isinstance(right, str):
            left, right = plain(left if left is not None else ""), plain(right if right is not None else "")
        else:
            left, right = amount(left), amount(right)
        return {"=": left == right, "<>": left != right, "<": left < right, ">": left > right, "<=": left <= right, ">=": left >= right}[sign]
    day = isinstance(left, (date, datetime)) and not isinstance(right, (date, datetime)) and sign in "+-"
    a, b = amount(left), amount(right)
    if sign == "/" and not b:
        raise NoValue()
    try:
        result = a + b if sign == "+" else a - b if sign == "-" else a * b if sign == "*" else a / b if sign == "/" else a ** b
    except (OverflowError, ZeroDivisionError) as error:
        raise NoValue() from error
    if isinstance(result, complex):
        raise NoValue()
    return from_serial(result) if day else result


def shown(value):
    return "" if value is None else f"{value:.12g}" if isinstance(value, float) else str(value)


def serial(day):
    """A day as spreadsheets count them."""
    whole = (datetime(day.year, day.month, day.day) - datetime(1899, 12, 30)).days
    return whole + ((day.hour * 3600 + day.minute * 60 + day.second) / 86400 if isinstance(day, datetime) else 0.0)


def from_serial(value):
    moment = datetime(1899, 12, 30) + timedelta(seconds=round(value * 86400))
    return moment if moment.time() != datetime.min.time() else moment.date()


# Formulas of the spreadsheet ---------------------------------------------------------------------------------------------------------------

def letters(index):
    """The name of a column in a spreadsheet, counted from 0: A … Z, AA …"""
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def written(node, row, place, outer=0):
    """The formula for one row, in the language of spreadsheet files. `place(column, sheet)` gives the name of another sheet as it stands before an
    address, and the first and last row of the numbers there. For a result it gives the address."""
    write = lambda part, level=0: written(part, row, place, level)
    kind, what, parts = node.kind, node.what, node.parts
    if kind == "number":
        return f"{what * 100 if parts else what:.12g}" + ("%" if parts else "")
    if kind == "text":
        return '"' + str(what).replace('"', '""') + '"'
    if kind == "cell" and not node.sheet:
        return f"{letters(what)}{row}"
    if kind == "previous":
        return f"N({letters(what)}{row - 1})"               # above the first row stands the name of the column, which N() counts as 0
    if kind == "result":
        return place(what, RESULT)
    if kind in ("cell", "whole"):
        sheet, first, last = place(what, node.sheet)
        return f"{parts[0] if parts else 'SUM'}({sheet}{letters(what)}${first}:{letters(what)}${last})"
    if kind == "minus":
        return "-" + write(parts[0], 8)
    if kind == "sign":
        level = ORDER[what]
        text = f"{write(parts[0], level - 1)}{what}{write(parts[1], level)}"
        return f"({text})" if level <= outer else text
    return f"{what}({','.join(write(part) for part in parts)})"

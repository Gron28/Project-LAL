"""Reads the lines that a model writes for a table, a chart, a diagram, a timeline, a sketch or a list of steps.

It forgives what models get wrong, where it is clear what was meant. Anything else raises ValueError with one sentence for the model, which then
usually repairs its own lines. No number is ever guessed.
"""
from __future__ import annotations

import csv
import re

from ..basics import plain
from .blocks import CHARTS, Chart, Diagram, Sketch, Steps, Table, Timeline
from .sketches import COLORS, HIGH, PARTS, Thing, arrange, tone

# Lines ----------------------------------------------------------------------------------------------------------------------------


def lines_of(text):
    """The lines without code fences, bullets, numbering and stars."""
    fenced = re.search(r"```[^\n]*\n(.*?)(?:```|$)", text, re.S)
    result = []
    for line in (fenced.group(1) if fenced else text).replace("\r", "").split("\n"):
        line = re.sub(r"\*\*|__|`", "", line).strip()
        line = re.sub(r"^(?:[-*•‣>]\s+|\d{1,2}[.)]\s+(?=\D))", "", line).strip()
        if line:
            result.append(line)
    return result


def unquoted(text):
    text = " ".join(text.split())
    while len(text) > 1 and text[0] in "\"'“‘«`" and text[-1] in "\"'”’»`":
        text = text[1:-1].strip()
    return text


ABOUT = {"chart": "chart", "kind": "chart", "type": "chart", "chart type": "chart", "grafico": "chart", "tipo": "chart",
         "title": "title", "titulo": "title", "table": "title", "tabla": "title", "diagram": "title", "diagrama": "title", "sketch": "title",
         "picture": "title", "drawing": "title", "dibujo": "title", "unit": "unit", "units": "unit", "unidad": "unit", "unidades": "unit",
         "y axis": "unit", "y": "unit", "x axis": "along", "x": "along", "source": "source", "fuente": "source",
         "direction": "way", "way": "way", "direccion": "way", "background": "back", "fondo": "back"}


def parted(text):
    """The lines that say something about the whole, such as “title: …”, and the others."""
    about, rest = {}, []
    for line in lines_of(text):
        found = re.match(r"([^|:=]{1,12}?)\s*[:=]\s*(.*)$", line)
        key = ABOUT.get(plain(found.group(1))) if found else None
        if key == "unit" and "|" in line:       # “unit: hours | points” names both sides of a chart
            along, line = found.group(2).split("|", 1)
            about.setdefault("along", unquoted(along))
            about.setdefault("unit", unquoted(line))
        elif key and "|" not in line and "->" not in line and not DIGITS.fullmatch(found.group(2)):
            if found.group(2).strip() and key not in about:
                about[key] = unquoted(found.group(2))
        else:
            rest.append(line)
    return about, rest


# Numbers --------------------------------------------------------------------------------------------------------------------------

UNKNOWN = re.compile(r"(?:|[-–—?.…]+|n\.?/?a\.?|none|null|nan|unknown|not known|no data|sin datos|s/d|desconocido)$", re.I)
DIGITS = re.compile(r"[-+−–]?\s*\d(?:[\d.,'’]|[ \u00a0\u202f](?=\d{3}(?!\d)))*(?:e[-+]?\d+)?", re.I)
ROUGHLY = re.compile(r"^(?:about|around|approx\.?|approximately|circa|ca\.|unos|unas|aprox\.?|[~≈<>(])\s*", re.I)
TIMES = ((1e9, r"mil millones|billions?|bn"), (1e3, r"thousands?|mil|miles"), (1e6, r"millions?|millon(?:es)?|mn"), (1e12, r"trillions?"))
LETTERS = {"k": 1e3, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}           # only right behind the digits: “5 m” are metres


def value_of(digits, comma=False):
    """“1,234.5” as a number. `comma`: in this text a comma is the decimal sign, as in Spanish."""
    digits = re.sub(r"[ \u00a0\u202f'’]", "", digits).replace("−", "-").replace("–", "-").rstrip(".,")
    points, commas = digits.count("."), digits.count(",")
    if points and commas:
        comma = digits.rfind(",") > digits.rfind(".")
    elif commas:
        comma = commas == 1 and (comma or not re.fullmatch(r"[-+]?[1-9]\d{0,2},\d{3}", digits))
    elif points:
        comma = points > 1 or comma and bool(re.fullmatch(r"[-+]?[1-9]\d{0,2}\.\d{3}", digits))
    digits = digits.replace(".", "").replace(",", ".") if comma else digits.replace(",", "")
    try:
        return float(digits)
    except ValueError:
        return None


def times_in(words):
    """By how much a word such as “million” multiplies a number, and how it is written. (0, "") when there is none."""
    for times, form in TIMES:
        found = re.search(rf"\b(?:{form})\b", plain(words))
        if found:
            return times, found.group()
    return 0, ""


def number_in(text, comma=False, unit=""):
    """The one number in a cell and the words around it: “$3.5 million” is (3500000.0, "$"). None when it is no number, or more than one."""
    found = list(DIGITS.finditer(text))
    before = re.fullmatch(r"([-−–]?)\s*((?:[A-Z]{0,3}[$€£¥₹]|[A-Z]{3})?)\s*", ROUGHLY.sub("", text[:found[0].start()] if found else ""))
    value = value_of(found[0].group(), comma) if len(found) == 1 and before else None
    if value is None:
        return None, text
    after = text[found[0].end():]
    times, word = (LETTERS[after[0]], after[0]) if re.match(r"[kKMBT](?!\w)", after) else times_in(after)
    if times:
        # In a chart that counts millions, “37.4 million” is 37.4.
        value = round(value * times / (times_in(unit)[0] or 1), 6)
        after = (after if len(word) == 1 else plain(after)).replace(word, "", 1)
    return -value if before.group(1) else value, f"{before.group(2)} {after.strip('()., ')}".strip()


def number(text):
    """The number in a cell of a table, or None when it is something else."""
    value, around = number_in(str(text))
    return value if len(around.split()) <= 2 and len(around) <= 12 else None


def comma_style(cells):
    """Whether a comma is the decimal sign in these numbers. Raises when one cannot know whether 1.234 is more than a thousand."""
    digits = [d.strip(" -+−–") for cell in cells for d in DIGITS.findall(cell)]
    if any(re.fullmatch(r"\d+,\d{1,2}|\d+,\d{4,}|0,\d+|\d{1,3}(?:\.\d{3})+,\d+|\d{1,3}(?:\.\d{3}){2,}", d) for d in digits):
        return True
    points = [d for d in digits if "." in d]
    if points and all(re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", d) for d in points):
        whole = points[0].replace(".", "")
        raise ValueError(f"It is not clear whether {points[0]} is {whole} or a number with decimals. Write {whole} without a point if it is a large "
                         "number, or with fewer decimals if it is a small one.")
    return False


# Tables ----------------------------------------------------------------------------------------------------------------------------


def cells_of(line, many=0):
    """The cells of a line. A | at its end closes the line, or has an empty cell beside it where there are fewer than `many` without that."""
    ways = [line.strip().removeprefix("|").removesuffix("|"), line.strip().removesuffix("|"), line.strip().removeprefix("|")]
    cells = [[unquoted(cell) for cell in way.split("|")] for way in ways]
    return next((found for found in cells if len(found) == many), cells[0])


def grid_of(lines):
    """Rows of cells, whatever stands between them."""
    if any("|" in line for line in lines):
        while "|" not in lines[0]:
            lines = lines[1:]                   # “Here is the table:”
        rows = [cells_of(line, len(cells_of(lines[0]))) for line in lines if "|" in line]
        lost = [line for line in lines if "|" not in line and re.search(r"\d", line) and len(line.split()) < 8]
        if lost:
            raise ValueError(f"The line “{lost[0][:60]}” has no |. Write every line with | between its cells.")
    else:
        mark = next((mark for mark in "\t;," if sum(mark in line for line in lines) > len(lines) / 2), "")
        whole = [line for line in lines if mark and mark in line]
        rows = [[unquoted(cell) for cell in row] for row in csv.reader(whole, delimiter=mark or ",", skipinitialspace=True)]
    return [row for row in rows if not all(re.fullmatch(r":?-{2,}:?|:-:?|-:", cell) for cell in row)]


def table(text):
    about, lines = parted(text)
    rows = grid_of(lines)
    if len(rows) < 2:
        raise ValueError("That is no table. Write one line with the names of the columns and one line for each row, with | between the cells.")
    if len({len(row) for row in rows}) > 1 and not rows[0][-1] and all(len(row) == len(rows[0]) - 1 for row in rows[1:]):
        rows[0].pop()
    return Table(tuple(rows[0]), tuple(tuple(row) for row in rows[1:]), about.get("title", ""), about.get("source", ""))


# Charts ----------------------------------------------------------------------------------------------------------------------------

KINDS = (("horizontal bar", r"horizontal|hbar|barh|barras horizontales"), ("pie", r"pie|donut|doughnut|torta|circular|pastel"),
         ("dots", r"dot|scatter|point|bubble|puntos|dispersion"), ("line", r"line|curve|area|linea"), ("bar", r"bar|column|histogram|barra"))


def kind_of(words):
    return next((kind for kind, form in KINDS if re.search(rf"\b(?:{form})", plain(words))), "")


TOTAL = re.compile(r"(?:grand |the )?(?:total|sum|suma|all|todo)(?: general)?")
MEASURES = set("mg g kg t lb oz mm cm m km mi ft l ml s min h kb mb gb tb w kw mw gw wh kwh mwh gwh twh".split())


def is_head(row, others):
    """Whether a line names the columns. Years are names too when they stand above numbers of another kind."""
    cells = [cell for cell in row[1:] if not UNKNOWN.match(cell)]
    year = lambda cell: bool(re.match(r"(?:19|20)\d\d(?![\d.,])", cell))
    if not cells or not all(year(cell) or number_in(cell)[0] is None and re.match(r"\D*[^\W\d]", cell) for cell in cells):
        return False
    if not all(map(year, cells)):
        return True
    if all(year(cell) for other in others for cell in other[1:]):
        return False
    if len(cells) == 1:
        raise ValueError(f"It is not clear whether {cells[0]} in the first line names the column or is a number. Name the column with words, "
                         f"such as: {row[0]} | Sales in {cells[0]}")
    return True


def chart_rows(lines):
    """The cells of each line. Without any | also “Tokyo: 37.4” is clear."""
    rows = grid_of(lines) if any(mark in line for line in lines for mark in "|\t;") else []
    if rows:
        return rows
    form = re.compile(rf"(.*\S)\s*[:=]\s*(.*)$|(.*?[^\s\d,-])[\s,–-]+(\D{{0,3}}{DIGITS.pattern}\s*\D*)$", re.I)
    pairs = [[unquoted(cell) for cell in found.groups() if cell is not None] for found in map(form.match, lines) if found]
    while pairs and not pairs[0][1]:
        pairs.pop(0)                            # “Here is the chart:”
    if not pairs or any(len(DIGITS.findall(cell)) > 1 for _, cell in pairs):
        raise ValueError("Write | between the name and its number, one line for each: Tokyo | 37.4")
    return pairs


def chart(text):
    about, lines = parted(text)
    said = about.get("chart", "")
    if not said and lines and "|" not in lines[0] and kind_of(lines[0]) and not re.search(r"\d", lines[0]):
        said = lines.pop(0)
    kind = kind_of(said) or ("" if said else "bar")
    if not kind:
        raise ValueError(f"There is no chart “{said[:40]}”. Use one of these: {', '.join(CHARTS)}.")
    rows = chart_rows(lines)
    head = rows.pop(0) if len(rows) > 1 and is_head(rows[0], rows[1:]) else [""] * len(rows[0])
    if len(head) > 2 and all(len(row) == 2 for row in rows) and {plain(name) for name in head[1:]} == {plain(row[0]) for row in rows}:
        head = [head[0], ""]        # the names of the rows, listed above them once more
    if len(head) < 2 or len(head) > 2 and not head[1]:
        raise ValueError("Begin with a line that names the columns, such as: Month | 2023 | 2024")
    for row in rows:
        if len(row) != len(head):
            raise ValueError(f"The line “{' | '.join(row)[:80]}” has {len(row) - 1} numbers, but the columns are {' | '.join(head)}. "
                             "Write one number for each column, and - where none is known.")
    names, tags, along, unit = [row[0] for row in rows], (), about.get("along", "") or head[0], about.get("unit", "")
    if kind == "dots" and not all(number_in(name)[0] is not None for name in names):
        if len(head) != 3:
            raise ValueError("Dots need two numbers in each line. Write: NAME | X | Y")
        tags, along, head, rows = tuple(names), about.get("along", "") or head[1], head[1:], [row[1:] for row in rows]
    if kind == "pie" and len(rows) > 2 and TOTAL.fullmatch(plain(names[-1]).strip(" :=")):
        rows, names = rows[:-1], names[:-1]     # the whole is no slice of itself
    first = 0 if kind == "dots" else 1          # the names of dots are numbers too
    comma, grid, words = comma_style([cell for row in rows for cell in row[first:]]), [], set()
    for row in rows:
        grid.append(list(row[:first]))
        for i, cell in enumerate(row[first:], first):
            value, around = number_in(cell, comma, unit if i else along)
            if value is None and not (i and UNKNOWN.match(cell)):
                raise ValueError(f"“{cell[:40]}” in the line “{' | '.join(row)[:80]}” is not one number. Write digits only, such as 1250000 or "
                                 "3.5.")
            grid[-1].append(value)
            words.add(around if i and value is not None else "")
    known = [[i for i in range(1, len(row)) if row[i] is not None] for row in grid]
    if kind != "dots" and len(head) > 3 and len(grid) == len(head) - 1:
        # Every name was given a column of its own: with one number in each line, or with the same names above as at the left.
        own = [i for i, *more in known if not more]
        same = [next((i for i, name in enumerate(head[1:], 1) if plain(name).startswith(plain(row[0]))), 0) for row in grid]
        own = own if len(own) == len(grid) else same
        if sorted(own) == list(range(1, len(head))):
            grid, head = [[row[0], row[i]] for row, i in zip(grid, own)], [head[0], ""]
    words.discard("")
    units = {plain(word) for word in words if len(word) <= 5} | ({plain(unit)} & MEASURES)
    if len(units) > 1:
        raise ValueError(f"The numbers have different units ({', '.join(sorted(units))}). Write all of them in the same unit, and name it in the "
                         "line that begins with unit:")
    unit = unit or (words.pop() if len(words) == 1 else head[1] if kind == "dots" and len(head) == 2 else "")
    series = tuple((name, tuple(row[i] for row in grid)) for i, name in enumerate(head[1:], 1))
    return Chart(kind, tuple(row[0] for row in grid), series, about.get("title", ""), unit, along, about.get("source", ""), tags)


# One part of a list in a request: “rent 950”, “May: 12 mm”, “$3.5”, and the other way round “40% rent”.
ONE = r"[-−]?\s?[$€£]?\s?(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
NAMED = re.compile(rf"(?:(?P<name>.*?[^\W\d].*?|(?:19|20)\d\d)(?:\s*[:=]\s*|\s+)(?:(?:is|are|es|son|with|con)\s+)?)?"
                   rf"(?P<cell>{ONE}\s?(?P<unit>[%€$£]|°?[^\W\d]{{1,12}})?)")
COUNTED = re.compile(rf"(?P<cell>{ONE}\s?(?P<unit>[%€$£]?))\s+(?:(?:of|de)\s+)?(?P<name>[^\W\d].*)")


def pairs(text, comma=False):
    """What a request lists itself, “rent 950, food 420 and other 180 euros”: (names, numbers, unit). None when it is anything else."""
    parts = [part.strip() for part in re.split(r"[;\n]|,(?!\d)|\b(?:and|y|e)\b", text) if part.strip()]
    for form in (NAMED, COUNTED):
        found = [form.fullmatch(part) for part in parts]
        if len(parts) < 2 or not all(found):
            continue
        names, units, cells = zip(*((match["name"] or "", match["unit"] or "", match["cell"]) for match in found))
        same = len(set(units)) == 1 or not any(units[:-1]) and not times_in(units[-1])[0] and units[-1] not in LETTERS
        numbers = [number_in(cell, comma) for cell in cells]
        if not same or any(value is None for value, _ in numbers) or not comma and any(re.search(r"\d,\d\d?(?!\d)", cell) for cell in cells):
            continue
        if not any(names) and not all(re.fullmatch(r"(?:19|20)\d\d", cell) for cell in cells):
            names = [str(i) for i in range(1, len(names) + 1)]
        # A name that ends in a number was cut at the wrong place, as in “rent 1 200”.
        if len({plain(name) for name in names}) == len(names) and all(name and len(name) <= 40 and not re.search(r"\s\d+$", name) for name in names):
            return tuple(names), tuple(value for value, _ in numbers), numbers[-1][1]
    return None


# Diagrams --------------------------------------------------------------------------------------------------------------------------

# “-- words -->”, or an arrow of any kind with |words| behind it.
ARROW = re.compile(r"\s*(?:-{2,}\s*([^->|]+?)\s*-{1,2}>|(?:<\s*)?[-=–—]+>+(?:\s*\|([^|]*)\|)?|[→⟶➔➜⇒](?:\s*\|([^|]*)\|)?)\s*")
SHORT = re.compile(r"(?:yes|no|s[ií]|true|false|ok|else|otherwise)$", re.I)
YES_NO = re.compile(r"yes|no|si")


def diagram(text):
    about, lines = parted(text)
    way = plain(about.get("way", ""))
    way = "right" if re.search(r"right|horizontal|lr|derecha", way) else "down" if re.search(r"down|vertical|t[bd]|abajo", way) else ""
    known, raw, odd = {}, [], []                # the first writing of each name; [parts of a line, words at its end]
    # “Tea(hot)” may be meant as it stands, but not after a line that says it is Mermaid.
    shape = r"\[+|\{+|\(+" if re.search(r"^\s*(?:graph|flowchart)\b", text, re.M | re.I) else r"\[+|\{+|\(\("
    for line in lines:
        found = re.match(r"(?:graph|flowchart)\s+(LR|RL|TD|TB|BT)\b", line, re.I)
        if found:
            way = "right" if found.group(1).upper() in ("LR", "RL") else "down"
            continue
        parts = ARROW.split(line.rstrip(";"))
        if len(parts) < 4:
            odd.append(line)
            continue
        names, words = parts[::4], [next((w for w in parts[i:i + 3] if w), "") for i in range(1, len(parts), 4)]
        if "|" in names[-1]:
            names[-1], words[-1] = (piece.strip() for piece in names[-1].split("|", 1))
            if YES_NO.fullmatch(plain(names[-1])) and len(words[-1]) > 3:       # “Is it heavy? -> yes | Go by car”
                names[-1], words[-1] = words[-1], names[-1]
        raw.append((names, words))
    boxes = {}                                  # Mermaid: A[Start] names a box once, and A means it from then on

    def box(name):
        found = re.match(rf"([\w-]{{1,12}})(?:{shape})[\s\"(/]*(.*?)[\s\")/]*(?:\]+|\}}+|\)+)$", name.strip())
        if found:
            boxes[found.group(1)] = found.group(2)
        name = unquoted(boxes.get(found.group(1) if found else name.strip(), name).replace("<br>", " ").replace("<br/>", " ")).rstrip(".;, ")
        name = unquoted(re.sub(r"^\[(.*)\]$|^\((.*)\)$", lambda m: m.group(1) or m.group(2) or "", name))
        # “The vapour rises” and “Vapour rises” are one box.
        return known.setdefault(re.sub(r"\b(?:the|an?|el|la|los|las|una?)\b\s*|[^\w\s]", "", plain(name)).strip() or plain(name), name)

    for line in odd:
        box(line)
    known.clear()
    starts = {plain(name) for names, _ in raw for name in names}
    links = []
    for names, words in raw:
        # “Ask -> Go in: yes” or “Ask -> Go in (yes)”: words on the arrow when the rest is a box of its own, or when they are yes or no.
        found = re.match(r"(.+?)\s*(?::\s*(.+)|\(([^()]+)\))$", names[-1])
        if found and not words[-1] and (plain(found.group(1)) in starts or SHORT.match(found.group(2) or found.group(3))):
            names[-1], words[-1] = found.group(1), found.group(2) or found.group(3)
        names = [box(name) for name in names]
        if not all(names):
            raise ValueError(f"An arrow leads to nothing in a line with “{next(filter(None, names), '->')}”. Write each line as: FROM -> TO")
        links += [(a, b, unquoted(w)) for a, b, w in zip(names, names[1:], words)]
    # “Yes” and “no” belong to a question. On the way from one step to the next they were copied from the example.
    leaving = [a for a, _, _ in links]
    links = [(a, b, "" if YES_NO.fullmatch(plain(w)) and not a.endswith("?") and leaving.count(a) < 2 else w) for a, b, w in links]
    lost = [line for line in odd if len(line.split()) <= 6 and not line.endswith(":") and plain(line) not in known
            and not re.match(r"(?:style|class|classDef|subgraph|end|linkStyle|%%|[\w-]+\s*[\[{(])", line)]
    if links and lost:
        raise ValueError(f"The line “{lost[0]}” has no arrow. Write every line as: FROM -> TO")
    return Diagram(tuple(dict.fromkeys(links)), about.get("title", ""), way)


# Timelines -------------------------------------------------------------------------------------------------------------------------

WHEN = re.compile(r"(?:when|years?|dates?|times?|periods?|cuando|anos?|fechas?|horas?|momentos?|periodos?|epocas?|[-: ]*)")    # the head of a table
DATED = re.compile(r"((?:[^\W\d]+\.? ){0,3}\d[^|:]{0,24}?)\s*(?:[:–—]|-+>|\s-\s)\s*([^\d\s].*)$")


def timeline(text):
    """“1903 | The Wright brothers fly”; also with a colon or a dash between them."""
    about, lines = parted(text)
    items = []
    for line in lines:
        when, told, what = line.strip("| ").partition("|")
        if found := DATED.match(when):
            when, what = found.group(1), found.group(2) + "|" + what
        what = ". ".join(cell.strip() for cell in what.split("|") if cell.strip())
        if what and (re.search(r"\d", when) or told and len(when.split()) < 5 and not WHEN.fullmatch(plain(when).strip())):     # “Today | …”
            items.append((unquoted(when), unquoted(what)))
        elif items and re.search(r"\d", line):
            raise ValueError(f"The line “{line[:60]}” does not say when it was. Write each line as: WHEN | WHAT HAPPENED")
    return Timeline(tuple(items), about.get("title", ""), about.get("source", ""))


# Steps and lessons -----------------------------------------------------------------------------------------------------------------


def steps(text):
    about, lines = parted(text)
    lines = [re.sub(r"^(?:step|paso)\s*\d+\s*[:.)–-]\s*", "", line, flags=re.I).strip() for line in lines if not line.endswith(":")]
    if not lines or len(lines) > 12:
        raise ValueError(f"Write between two and nine steps, one line for each, not {len(lines)}.")
    long = next((line for line in lines if len(line) > 160), "")
    if long:
        raise ValueError(f"The step “{long[:50]} …” is too long. Write one short sentence for each step.")
    return Steps(tuple(map(unquoted, lines)), 0, about.get("title", ""))


# Sketches --------------------------------------------------------------------------------------------------------------------------


def listed(text):
    """“a b: x | c: y z” as {"a": ["x"], "b": ["x"], "c": ["y", "z"]}."""
    return {word: goal.split() for part in text.split("|") for words, goal in [part.split(":")] for word in words.split()}


# Other words for a thing. Those for a part of something are a plain form in a colour that suits them.
THINGS = {**{name: [name] for name in PARTS}, **listed("""
    rectangle rect square rectangulo cuadrado caja: box | ellipse ovalo: oval | disc disk point circulo: circle | triangulo: triangle |
    estrella: star | corazon: heart | orbit anillo orbita: ring | football basketball pelota balon: ball | luna: moon | sol: sun | nube: cloud |
    raindrops lluvia: rain | raindrop gota: drop | fire fuego campfire fogata llama: flame | arbol bush arbusto: tree | fir pino: pine |
    flor rose rosa tulip: flower | hill montana colina cerro: mountain | casa barn hut cabin school farm home hogar escuela granja: house |
    man woman boy girl child people human kid baby farmer teacher student king queen persona hombre mujer nino nina gente maestro rey reina: person |
    mom mum mother dad father grandma grandpa mama papa abuelo abuela nene nena senor senora bebe: person | doggy doggie: dog | kitty: cat | birdie: bird |
    kitten gato gatito: cat | puppy perro perrito: dog | pajaro ave seagull gaviota: bird | pez: fish | auto coche carro taxi: car |
    ship sailboat barco velero bote: boat | cohete spaceship nave: rocket | globo: balloon | saturn saturno planeta: planet |
    monitor laptop screen computadora ordenador: computer | telefono celular smartphone: phone | tierra globe mundo planisferio: earth |
    smiley smile emoji cara sonrisa carita: face | mariposa: butterfly | bunny hare conejo: rabbit | elefante: elephant |
    cerdo chancho piglet: pig | leon: lion | oso teddy: bear | pato duckling patito: duck | tortuga: turtle | ballena: whale | manzana: apple |
    platano: banana | torta pastel: cake | mug coffee tea taza cafe te: cup | libro: book | lightbulb bombilla foco lampara lamp idea: bulb |
    reloj watch: clock | castillo tower torre: castle | paraguas parasol sombrilla: umbrella | hongo seta: mushroom | present regalo: gift |
    guitarra: guitar | bike bicicleta bici: bicycle | colectivo autobus omnibus van: bus | tren locomotive: train |
    plane avion jet aeroplane: airplane | munecodenieve: snowman | mesa desk escritorio: table | silla: chair | pony caballo yegua: horse |
    bull vaca toro: cow | lamb oveja cordero: sheep | hen rooster gallina gallo pollo: chicken | pinguino: penguin | buho lechuza: owl |
    toad rana sapo: frog | mice: mouse | serpiente vibora: snake | abeja: bee | arana: spider | pulpo: octopus | cangrejo: crab | tiburon: shark |
    dino dinosaurio: dinosaur | ape mono: monkey | rat raton rata: mouse | zorro: fox | jirafa: giraffe | lorry camion camioneta: truck |
    helicoptero: helicopter | ovni: ufo | skyscraper edificio rascacielos hospital hotel: building | carpa: tent | faro: lighthouse |
    volcan: volcano | palmera: palm | couch sillon: sofa | cama: bed | television televisor tele: tv | camara: camera | corona: crown |
    sombrero gorro gorra galera cap: hat | bandera: flag | arcoiris: rainbow | ojo: eye | lapiz crayon: pencil | espada: sword | botella: bottle |
    envelope mail carta: letter | helado: icecream | hamburger hamburguesa: burger | calabaza zapallo: pumpkin | fantasma: ghost | vela: candle |
    navidad: christmas | trunk door tronco puerta: box brown | wall pared: box cream | window ventana: box sky | roof techo: triangle maroon |
    chimney chimenea: box tan | wheel rueda: circle black | leaf leaves hoja: oval green""")}
TWO_WORDS = (("ice cream", "icecream"), ("christmas tree", "christmas"), ("arbol de navidad", "navidad"), ("arboles de navidad", "navidad"),
             ("teddy bear", "teddy"), ("muneco de nieve", "munecodenieve"), ("munecos de nieve", "munecodenieve"), ("sad face", "sadface"),
             ("cara triste", "sadface"), ("carita triste", "sadface"), ("arco iris", "arcoiris"), ("bandera argentina", "argentineflag"),
             ("banderas argentinas", "argentineflag"), ("bandera de argentina", "argentineflag"),
             ("bandera de la argentina", "argentineflag"), ("argentine flag", "argentineflag"), ("argentinian flag", "argentineflag"),
             ("flag of argentina", "argentineflag"))
# What the things of a scene stand on. The names of the rows are those of sketches.ROWS; “night” is a sky with a dark background.
PLACES = {word: goal[0] for word, goal in listed("""
    sky air above top cielo aire arriba: sky | night space noche espacio: night |
    back behind far horizon hills distance background fondo atras detras horizonte: back | middle center centre main medio centro: middle |
    ground grass field meadow lawn garden park yard land front foreground bottom below soil
    suelo pasto cesped jardin campo parque frente adelante abajo: ground |
    road street path calle ruta camino: road | beach sand desert shore playa arena desierto orilla: sand | snow ice nieve hielo: snow |
    floor room indoors piso: floor | water sea ocean lake river pond underwater agua mar oceano lago rio: water""").items()}
# The planets: what they are drawn as, their colour ("-" for the usual one) and how large. They always get their names.
PLANETS = {word: (kind, color, float(size)) for word, (kind, color, size) in listed("""
    mercury mercurio: circle grey 0.5 | venus: circle gold 0.8 | earth tierra: earth - 0.7 | mars marte: circle red 0.6 | jupiter: circle tan 1.7 |
    saturn saturno: planet - 1.2 | uranus urano: circle turquoise 1.1 | neptune neptuno: circle blue 1.1""").items()}
NIGHT, WINTER = "#1c2747", "#bcd7f0"      # snow and white clouds can be seen on the sky of a winter day
COUNTS = {word: number for number, both in enumerate(("two dos", "three tres", "four cuatro", "five cinco", "six seis"), 2) for word in both.split()}
SMALLER = re.compile(r"\b(?:small|tiny|little|pequen[oa]s?|chic[oa]s?|chiquit[oa]s?)\b")
LARGER = re.compile(r"\b(?:large|big|huge|giant|tall|grandes?|gran|enormes?|alt[oa]s?|gigantes?)\b")
SHADES = {word: goal[0] for word, goal in listed("""
    gray gris: grey | darkblue: navy | skyblue lightblue celeste: sky | lightgreen: lime | golden bronze dorado: gold | burgundy darkred: maroon |
    wood marron cafe: brown | peach: skin | ivory: cream | indigo lavender violeta: violet | scarlet crimson rojo: red | aqua: cyan |
    coral naranja anaranjado: orange | khaki: sand | charcoal negro: black | amarillo: yellow | verde: green | azul: blue | morado: purple |
    rosa rosado: pink | blanco: white | turquesa: turquoise""").items()}


def color_in(words):
    """The colour among some words as "#rrggbb", or nothing: light blue, #ff8800, gris."""
    found = re.search(r"#(?:[0-9a-f]{6}|[0-9a-f]{3})\b", words, re.I)
    if found:
        digits = found.group()[1:].lower()
        return "#" + (digits if len(digits) == 6 else "".join(digit * 2 for digit in digits))
    words = re.sub(r"\b([a-z]+) (?:(clar)|oscur)(?:[oa]s?)\b", lambda found: ("light" if found[2] else "dark") + found[1], plain(words))
    for word in re.findall(r"[a-z]+", re.sub(r"\b(light|dark|sky)[ -]+(?=[a-z])", r"\1", words)):
        base = re.sub(r"^(?:light|dark)", "", word)
        if name := shade(word):
            return COLORS[name]
        if name := shade(base):
            return tone(COLORS[name], 0.45 if word.startswith("light") else -0.35)
    return ""


def shade(word):
    """What COLORS calls a colour, also when it goes with its thing as in “flor roja” and “globos azules”. Nothing for other words."""
    forms = [form for each in singular(word) for form in (each, re.sub("a$", "o", each))]
    return next((SHADES.get(form, form) for form in forms if SHADES.get(form, form) in COLORS), "")


LITTLE = re.compile("(?<=[a-z]{2})it[oa]s?$")


def singular(word):
    """The word itself, and what it may be the plural or the little form of: trees, butterflies, snowmen, árboles, peces, casitas, florcita, barquito."""
    forms = [word, word.removesuffix("s"), word.removesuffix("es"), re.sub("ces$", "z", word), re.sub("ies$", "y", word), re.sub("men$", "man", word)]
    if little := LITTLE.search(word):
        for stem in dict.fromkeys((word[:little.start()], re.sub("e?c$", "", word[:little.start()]))):
            stem = re.sub("gu$", "g", re.sub("qu$", "c", stem))
            forms += [stem + end for end in ("o", "a", "", "e")] + [re.sub("c$", "z", stem)]
    return dict.fromkeys(forms)


def one_word(text):
    """The plain text, where “ice cream” is one name."""
    text = plain(text)
    for both, one in TWO_WORDS:
        text = text.replace(both, one)
    return text


def item_in(text):
    """What one piece of a row draws, as (place it belongs to by nature, [Thing]) – or the word that nobody can draw."""
    quoted = re.search(r"[\"“«](.*?)[\"”»]|(?<!\w)'(.*?)'(?!\w)", text)
    words = " ".join((quoted.group(1) or quoted.group(2) or "").split())[:40] if quoted else ""
    rest = one_word(text[:quoted.start()] + " " + text[quoted.end():] if quoted else text)
    rest = re.split(r"\b(?:with|on|in|at|near|under|over|holding|con|sobre|en|cerca|bajo)\b", rest)[0]
    names = re.findall(r"[a-z]+", rest)
    size = 0.65 if SMALLER.search(rest) else 1.5 if LARGER.search(rest) else 1.0
    count = next((int(digits) for digits in re.findall(r"\b(\d)\b", rest)), 0) or next((COUNTS[name] for name in names if name in COUNTS), 0)
    known = [(name, word) for name in names for word in singular(name) if word in THINGS or word in PLANETS]
    # “A yellow school bus” is a bus: the last word that is a ready thing counts, or else the last plain form.
    ready = [(name, word) for name, word in known if word in PLANETS or PARTS.get(THINGS[word][0], " ")[-1]]
    if not known:
        place = next((PLACES[name] for name in names if name in PLACES), "")
        if place or not names:
            return place, [Thing("text", color_in(rest), words)] if words else []
        plain_ones = [name for name in names if name not in {*SHADES, *COLORS} and not SMALLER.search(name) and not LARGER.search(name)]
        name = (plain_ones or names)[-1]
        return next((word for word in re.findall(r"\w+", text) if plain(word) == name), name), None       # with its accents
    name, word = (ready or known)[-1]
    written = next((each for each in re.findall(r"\w+", text) if plain(each) == name), name)          # with its accents
    if word in PLANETS:
        kind, color, own = PLANETS[word]
        return "sky", [Thing(kind, color_in(rest) or COLORS.get(color, ""), words or written.capitalize(), size * own)]
    kind, *color = THINGS[word]
    count = min(9, count or (1 if name == word else 9 if kind == "star" else 3))
    thing = Thing(kind, color_in(re.sub(rf"\b{name}\b", " ", rest)) or (COLORS[color[0]] if color else ""), words, size)
    return "sky" if kind in HIGH else "ground", [thing, *[Thing(kind, thing.color, "", size)] * (count - 1)]


def scene_in(lines, back):
    """A picture that is written as rows, “ground: tree, house”: (parts, background, what cannot be drawn)."""
    rows, missing = [], []
    for line in lines:
        found = re.match(r"([^:\d\"“]{2,30}?)\s*:\s*(.*)$", line)
        words = re.findall(r"[a-z]+", plain(found.group(1))) if found else []
        place = next((PLACES[word] for word in words if word in PLACES), "")
        if place == "night" or "night" in words or "noche" in words:
            place, back = "sky", back or NIGHT
        rows.append((place, []))
        for piece in re.split(r"(?:[,;]|\b(?:and|y)\b)(?=(?:[^\"]*\"[^\"]*\")*[^\"]*$)", found.group(2) if place else line):    # not in quotes
            nature, things = item_in(piece)
            if things is None:
                missing.append(nature)
            elif not things:
                if place == "ground" and nature in ("snow", "sand", "floor"):
                    place = nature                      # “ground: snow, snowman”: the snow is the ground
                    rows[-1] = (place, rows[-1][1])
                elif nature and nature not in ("night", "sky") and nature != place:
                    rows.append((nature, []))           # “ground: tree, road”: the road is a place of its own
                back = back or (NIGHT if nature == "night" else "")
            # The sun does not stand on the ground, and a house does not hang in the sky.
            elif nature == "sky" and (not place or place not in ("sky", "middle") and things[0].kind in ("sun", "moon", "cloud", "rain", "star")):
                rows.append(("sky", things))
            elif nature == "ground" and place == "sky" or not place:
                rows.append(("ground", things))
            else:
                next(things_here for name, things_here in rows[::-1] if name == place).extend(things)
    joined = {}
    for name, things in rows:
        if name and (things or name not in ("sky", "middle", "back")):
            joined.setdefault(name, []).extend(things)
    high = {thing.kind for thing in joined.get("sky", ())}
    planets = sum(plain(thing.words) in PLANETS for things in joined.values() for thing in things)
    night = planets > 1 or high & {"moon", "star"} and "sun" not in high
    back = back or (NIGHT if night else WINTER if "snow" in joined else "")
    order = ["sky", "back", *[name for name in joined if name not in ("sky", "back")]]
    return arrange([(name, joined[name][:12]) for name in order if name in joined], back) if any(joined.values()) else (), back, missing


class Unknown(ValueError):
    """Nothing that was wished for is among the ready things. A second try would only draw something else."""

    def __init__(self, names):
        super().__init__(f"There is no ready “{names[0]}”. Use the names from the list.")
        self.names = names


def sketch(text):
    about, lines = parted(text)
    said = about.get("back", "")
    things = [thing for piece in re.split("[,;]", said) for thing in item_in(piece)[1] or () if PARTS.get(thing.kind, " ")[-1]]
    back = "" if things else color_in(said)
    behind = [f"back: {said}"] if said and not back else []         # “background: mountains”
    parts, back, missing = scene_in(behind + [line for line in lines if ":" in line or len(line.split()) < 9], back)
    missing = tuple(dict.fromkeys(missing))
    if missing and not parts:
        raise Unknown(missing)
    return Sketch(parts, about.get("title", ""), back, missing)


# What is missing -------------------------------------------------------------------------------------------------------------------

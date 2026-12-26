"""Shapes as a picture that any browser, word processor or printer can show, and whole pages around them.

A file has no screen to ask how wide its text will be, so the widths of a common font are built in. Each text also carries its width, and
a viewer with another font squeezes or stretches it by that little: nothing ever runs into its neighbour.
"""
from __future__ import annotations

from dataclasses import replace
from html import escape
import re
import unicodedata

from . import scene
from .blocks import LOOKS, Chart, Steps, Table
from .paper import FAINT, HAIR, INK, LINK, SOFT, WASH

SANS = "'Segoe UI', system-ui, -apple-system, 'Noto Sans', 'Liberation Sans', Arial, sans-serif"
MONO = "Consolas, 'Cascadia Mono', 'DejaVu Sans Mono', 'Liberation Mono', monospace"

# Segoe UI, in thousandths of the size: every character from the space to the tilde, then others that are common.
PLAIN = (274, 284, 392, 591, 539, 818, 800, 230, 302, 302, 417, 684, 217, 400, 217, 390, 539, 539, 539, 539, 539, 539, 539, 539, 539, 539, 217, 217,
         684, 684, 684, 448, 955, 645, 573, 619, 701, 506, 488, 686, 710, 266, 357, 580, 471, 898, 748, 754, 560, 754, 598, 531, 524, 687, 621, 934,
         590, 553, 570, 302, 379, 302, 684, 415, 268, 509, 588, 462, 589, 523, 313, 589, 566, 242, 242, 497, 242, 861, 566, 586, 588, 589, 348, 424,
         339, 566, 479, 723, 459, 484, 452, 302, 239, 302, 684)
BOLD = (276, 327, 493, 592, 575, 867, 850, 293, 369, 369, 455, 707, 271, 404, 271, 443, 575, 575, 575, 575, 575, 575, 575, 575, 575, 575, 271, 271,
        707, 707, 707, 438, 954, 703, 641, 624, 737, 532, 520, 711, 766, 317, 445, 649, 511, 957, 790, 758, 614, 758, 653, 561, 586, 723, 667, 1005,
        655, 607, 607, 369, 436, 369, 707, 415, 314, 538, 620, 480, 619, 541, 383, 619, 602, 284, 284, 559, 284, 916, 605, 611, 620, 619, 398, 440,
        389, 605, 542, 797, 552, 538, 479, 369, 326, 369, 707)
OTHERS = {"–": (500, 500), "—": (1000, 1000), "‘": (229, 290), "’": (229, 290), "“": (377, 493), "”": (377, 493), "„": (377, 493), "…": (733, 912),
          "•": (406, 422), "·": (217, 271), "°": (377, 380), "€": (539, 575), "£": (539, 575), "¥": (539, 575), "§": (448, 485), "©": (890, 874),
          "®": (890, 874), "™": (773, 771), "«": (506, 581), "»": (506, 581), "¿": (448, 438), "¡": (284, 327), "×": (684, 707), "÷": (684, 707),
          "±": (684, 707), "−": (684, 707), "→": (863, 863), "←": (863, 863), "↑": (472, 472), "↓": (472, 472), "↔": (862, 862), "≈": (685, 708),
          "≠": (685, 708), "≤": (685, 708), "≥": (685, 708), "²": (366, 404), "³": (366, 404), "µ": (577, 613), "ß": (544, 628), "æ": (832, 828),
          "ø": (586, 611), "œ": (928, 924), "ł": (274, 314), "ı": (242, 284), "ª": (392, 410), "º": (431, 456), "½": (931, 965), "¼": (906, 952),
          "\u00a0": (274, 276), "\u2009": (200, 200)}
RISE, LINE = 1.079, 1.33                # how far the baseline lies under the top of a line, and the height of a line
MONO_WIDE, MONO_RISE, MONO_LINE = 0.55, 0.92, 1.171
# Characters outside of the table by the average of their script: where it begins, and the width.
SCRIPTS = ((0, 0.56), (0x370, 0.52), (0x400, 0.56), (0x590, 0.5), (0x600, 0.43), (0x900, 0.5), (0xe00, 0.66), (0xe80, 0.56), (0x2190, 0.86),
           (0x2600, 1.37), (0x27c0, 0.86), (0x2e80, 1.0), (0xa4d0, 0.56), (0xac00, 1.0), (0xd7b0, 0.56), (0xf900, 1.0), (0xfb00, 0.56), (0xfe30, 1.0),
           (0xfe70, 0.56), (0xff01, 1.0), (0xff61, 0.56), (0x1f000, 1.37), (0x20000, 1.0))


def advance(char, bold=False):
    """The width of one character at size 1, and whether it is known or only estimated."""
    code = ord(char)
    if 32 <= code < 127:
        return (BOLD if bold else PLAIN)[code - 32] / 1000, True
    if char in OTHERS:
        return OTHERS[char][bold] / 1000, True
    if unicodedata.category(char) in ("Mn", "Me", "Cf"):
        return 0.0, True
    base = unicodedata.normalize("NFD", char)[0]
    if base != char:
        return advance(base, bold)
    return next(width for start, width in reversed(SCRIPTS) if code >= start) * (1.07 if bold and code < 0x2190 else 1), False


def measure(texts):
    """The width and height of each text: [{"text", "size", "bold", "mono"}] -> [(width, height)]."""
    sizes = []
    for item in texts:
        size = item.get("size", 14)
        if item.get("mono"):
            sizes.append((sum(advance(c)[0] if ord(c) >= 0x2600 else MONO_WIDE for c in item["text"]) * size, MONO_LINE * size))
        else:
            sizes.append((sum(advance(c, bool(item.get("bold")))[0] for c in item["text"]) * size, LINE * size))
    return sizes


def number(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


def clean(text):
    """Escaped, and without the control characters that no XML file may contain."""
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", str(text)))


def paint(shape):
    """The attributes for the colours and the line of a shape."""
    parts = []
    for name, value in (("fill", shape.get("fill")), ("stroke", shape.get("line"))):
        if value:
            # A color with transparency in it is newer than many programs that open SVG files.
            parts.append(f'{name}="{clean(value[:7])}"' + (f' {name}-opacity="{int(value[7:9], 16) / 255:.3g}"' if len(value) == 9 else ""))
        elif name == "fill":
            parts.append('fill="none"')
    if shape.get("line"):
        parts.append(f'stroke-width="{number(shape.get("width", 1))}" stroke-linejoin="round"')
        # Dashes with round ends would touch each other.
        parts.append(f'stroke-dasharray="{number(shape["dash"])}"' if shape.get("dash") else 'stroke-linecap="round"')
    return " ".join(parts)


def track(points, closed=False, smooth=False):
    """The path through all points. A smooth one is the curve that GDI+ and most drawing programs make (Catmull-Rom)."""
    place = lambda x, y: f"{number(x)} {number(y)}"
    if not smooth or len(points) < 3:
        return "M" + "L".join(place(x, y) for x, y in points) + ("Z" if closed else "")
    count = len(points)
    at = (lambda i: points[i % count]) if closed else (lambda i: points[min(count - 1, max(0, i))])
    curves = []
    for i in range(count if closed else count - 1):
        (ax, ay), (bx, by), (cx, cy), (dx, dy) = at(i - 1), at(i), at(i + 1), at(i + 2)
        curves.append(f"C{place(bx + (cx - ax) / 6, by + (cy - ay) / 6)} {place(cx - (dx - bx) / 6, cy - (dy - by) / 6)} {place(cx, cy)}")
    return f"M{place(*points[0])}" + "".join(curves) + ("Z" if closed else "")


def tag(shape):
    kind = shape["kind"]
    if kind == "path":
        return f'<path d="{track(shape["points"], shape.get("closed"), shape.get("smooth"))}" {paint(shape)}/>'
    x, y = shape["x"], shape["y"]
    if kind == "text":
        words, mono, size = shape["text"], shape.get("mono"), shape.get("size", 14)
        (width, _), = measure([shape])
        exact = words.strip() and (mono or all(advance(c)[1] for c in words))
        return (f'<text x="{number(x)}" y="{number(y + (MONO_RISE if mono else RISE) * size)}" font-size="{number(size)}"'
                + (' font-weight="700"' if shape.get("bold") else "") + (f' font-family="{MONO}"' if mono else "")
                + {"middle": ' text-anchor="middle"', "center": ' text-anchor="middle"', "right": ' text-anchor="end"'}.get(shape.get("align"), "")
                + (f' textLength="{number(width)}" lengthAdjust="spacingAndGlyphs"' if exact else "")
                + (' xml:space="preserve"' if "  " in words or words != words.strip() else "")
                + f' fill="{clean(shape.get("color", "#191919")[:7])}">{clean(words)}</text>')
    w, h = shape["w"], shape["h"]
    if kind == "oval":
        return f'<ellipse cx="{number(x + w / 2)}" cy="{number(y + h / 2)}" rx="{number(w / 2)}" ry="{number(h / 2)}" {paint(shape)}/>'
    place = f'x="{number(x)}" y="{number(y)}" width="{number(w)}" height="{number(h)}"'
    if kind == "image":
        return f'<image {place} href="data:image/png;base64,{clean(shape["data"])}"/>'
    radius = min(shape.get("r", 0), w / 2, h / 2)
    return f'<rect {place}{f""" rx="{number(radius)}" """.rstrip() if radius else ""} {paint(shape)}/>'


def svg(shapes, size, back="#ffffff", title=""):
    """The shapes as an SVG file. `back` is the colour behind them, or empty for none; `title` is for those who cannot see it."""
    wide, tall = (number(v) for v in size)
    ground = f'<rect width="{wide}" height="{tall}" fill="{clean(back)}"/>\n' if back else ""
    name = f"<title>{clean(title)}</title>\n" if title else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{wide}" height="{tall}" viewBox="0 0 {wide} {tall}" role="img" font-family="{SANS}">\n'
            + name + ground + "\n".join(tag(shape) for shape in shapes) + "\n</svg>\n")


# Pages -----------------------------------------------------------------------------------------------------------------------------

WIDTH = 680                             # of the text and the pictures on a page
STYLE = f"""
:root {{ color-scheme: light }}
body {{ margin: 0; background: #fff; color: {INK}; font: 17px/1.6 {SANS} }}
main {{ max-width: {WIDTH}px; margin: 0 auto; padding: 48px 24px 72px; overflow-wrap: break-word }}
h1 {{ font-size: 32px; line-height: 1.2; margin: 0 0 24px }}
h2 {{ font-size: 23px; line-height: 1.3; margin: 40px 0 10px }}
h3 {{ font-size: 18px; margin: 28px 0 6px }}
p, ul, ol, blockquote, pre {{ margin: 0 0 16px }}
ul, ol {{ padding-left: 26px }}
li {{ margin: 4px 0 }}
li.d1 {{ margin-left: 24px }} li.d2 {{ margin-left: 48px }} li.d3 {{ margin-left: 72px }}
blockquote {{ padding-left: 16px; border-left: 3px solid {FAINT}; color: {SOFT} }}
code, pre {{ font-family: {MONO}; font-size: 0.88em; background: {WASH}; border-radius: 5px }}
code {{ padding: 1px 5px }}
pre {{ padding: 14px 16px; white-space: pre-wrap }}
a {{ color: {LINK} }}
figure {{ margin: 32px 0 }}
figcaption, caption {{ font-weight: 700; text-align: left; padding-bottom: 12px }}
figure svg {{ display: block; max-width: 100%; height: auto }}
.wide {{ overflow-x: auto }}
table {{ border-collapse: collapse; width: 100%; font-size: 15px; line-height: 1.45 }}
th, td {{ text-align: left; vertical-align: top; padding: 8px 20px 8px 0; border-bottom: 1px solid {HAIR} }}
th {{ color: {SOFT}; font-size: 13px; border-bottom-color: {FAINT}; vertical-align: bottom }}
th:last-child, td:last-child {{ padding-right: 0 }}
.n {{ text-align: right; font-variant-numeric: tabular-nums }}
td.n {{ white-space: nowrap }}
.source {{ color: {SOFT}; font-size: 13px; margin: 10px 0 0 }}
details {{ margin-top: 10px; font-size: 13px }}
summary {{ color: {SOFT}; cursor: pointer }}
@media print {{
  @page {{ margin: 18mm 16mm }}
  body {{ font-size: 11pt }}
  main {{ padding: 0; max-width: none }}
  h1, h2, h3, figcaption, caption {{ break-after: avoid }}
  figure, tr, li, blockquote {{ break-inside: avoid }}
  details {{ display: none }}
}}
"""


def linked(words):
    """Plain words. An address among them can be followed."""
    parts = re.split(r"(https?://[^\s<>\"“”]*[^\s<>\"“”.,;:!?)\]])", words)
    return "".join(f'<a href="{clean(part)}">{clean(part)}</a>' if i % 2 else clean(part) for i, part in enumerate(parts))


def inline(words):
    """A line with its **bold** and `code` words and its links."""
    result, end = [], 0
    for found in LOOKS.finditer(words):
        strong, strong_too, code, slanted, name, address = found.groups()
        result.append(linked(words[end:found.start()]))
        end = found.end()
        if name and re.match(r"https?://", address):
            result.append(f'<a href="{clean(address)}">{clean(name)}</a>')
        else:
            tag = "strong" if strong or strong_too else "code" if code else "em" if slanted else ""
            inside = clean(code or name) if code or name else linked(strong or strong_too or slanted)
            result.append(f"<{tag}>{inside}</{tag}>" if tag else inside)
    return "".join(result) + linked(words[end:])


def grid(table):
    columns = scene.columns_of(table)
    kinds = [' class="n"' if numbers else "" for _, numbers in columns]
    head = "".join(f'<th scope="col"{kind}>{inline(str(name))}</th>' for kind, name in zip(kinds, table.head))
    rows = ["".join(f"<td{kind}>{inline(cell) or '–'}</td>" for kind, cell in zip(kinds, row)) for row in zip(*(cells for cells, _ in columns))]
    body = "\n".join(f"<tr>{row}</tr>" for row in rows)
    caption = f"<caption>{clean(table.title)}</caption>" if table.title else ""
    return f'<div class="wide"><table>{caption}<thead><tr>{head}</tr></thead>\n<tbody>\n{body}\n</tbody></table></div>'


def figure(block):
    """A table, a list of steps, or a picture with its title, its source and the numbers behind it."""
    title, source = clean(block.title), scene.source_of(block)
    if isinstance(block, Steps):
        return (f"<h2>{title}</h2>\n" if title else "") + "<ol>\n" + "\n".join(f"<li>{inline(item)}</li>" for item in block.items) + "\n</ol>"
    if isinstance(block, Table):
        inside = grid(block)
    else:
        drawing, size = scene.picture([replace(block, title="", **({"source": ""} if source else {}))], measure, WIDTH)
        inside = (f"<figcaption>{title}</figcaption>\n" if title else "") + svg(drawing, size, back="", title=block.title)
    if isinstance(block, Chart):
        inside += f"<details><summary>{scene.in_words_of(block, 'Numbers', 'Números')}</summary>\n{grid(as_table(block))}</details>"
    return f"<figure>\n{inside}\n" + (f'<p class="source">{linked(source)}</p>\n' if source else "") + "</figure>"


def as_table(chart):
    """The numbers of a chart, for those who want them exactly or cannot see the picture."""
    unit = f" ({chart.unit})" if chart.unit else ""
    columns = [chart.names, *(values for _, values in chart.series)]
    cells = [["" if cell is None else str(cell) if isinstance(cell, str) else f"{cell:.12g}" for cell in column] for column in columns]
    head = [chart.along, *(name + unit for name, _ in chart.series)]
    return Table(("", *head) if chart.tags else tuple(head), tuple(zip(*([chart.tags] if chart.tags else []), *cells)))

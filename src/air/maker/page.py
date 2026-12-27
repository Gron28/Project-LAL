"""A document as a web page, to read or to print: one file, with nothing from outside."""
from __future__ import annotations

import re

from ..canvas import svg
from ..canvas.blocks import Text
from ..canvas.paper import LINK, SOFT
from ..canvas.svg import SANS, clean
from .parts import bare, lines, marked, pieces

SHEET = {True: "letter", False: "A4"}
DASH = re.compile(r'(<td(?: class="n")?>)–(?=</td>)')       # the canvas marks an empty cell so, but beside a total nothing is missing
STYLE = svg.STYLE + f"""
ul.ticks {{ list-style: none; padding-left: 2px }}
ul.ticks input {{ width: 15px; height: 15px; margin: 0 10px 0 0; vertical-align: -2px; accent-color: {LINK} }}
li p {{ margin: 4px 0 }}
mark {{ background: #fff3a3; color: inherit; border-radius: 3px; padding: 0 2px }}
@media print {{
  @page {{ size: SHEET; margin: 24mm 22mm; @bottom-center {{ content: counter(page); font: 9pt {SANS}; color: {SOFT} }} }}
  @page :first {{ @bottom-center {{ content: "" }} }}
  table {{ font-size: 10pt }}
}}
"""


def shell(title, lang, style, body, about=""):
    """The whole file around a page. It may fetch nothing, whatever a model wrote into it."""
    about = f'\n<meta name="description" content="{clean(bare(about))}">' if about else ""
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>{clean(title)}</title>{about}
<style>{style}</style>
</head>
<body>
{body}
</body>
</html>
"""


def document(parts, title="", lang="en", letter=False, look="paper"):
    """A document as a page that prints well. `look` and `letter` mean the same as for docx.build."""
    head = f"<h1>{clean(title)}</h1>\n" if title and look != "letter" else ""
    body = "\n".join(prose(part) if isinstance(part, Text) else DASH.sub(r"\1", svg.figure(part)) for part in parts)
    return shell(title, lang, STYLE.replace("SHEET", SHEET[letter]), f"<main>\n{head}{body}\n</main>")


def inline(words):
    """A line with its looks and its links."""
    result = []
    for text, bold, italic, code, link in pieces(words):
        made = "".join(f"<mark>{clean(each)}</mark>" if missing else clean(each) for each, missing in marked(text)).replace("\n", "<br>\n")
        for tag, on in (("code", code), ("em", italic), ("strong", bold)):
            made = f"<{tag}>{made}</{tag}>" if on else made
        result.append(f'<a href="{clean(link)}">{made}</a>' if link else made)
    return "".join(result)


def prose(block):
    """A text with its headings and lists."""
    return listed(lines(block))


def listed(rows):
    """The same from its lines."""
    result, open_ = [], []              # the lists that are open, the outer one first

    def close(level):
        while len(open_) > level:
            result.append(f"</li></{open_.pop()[:2]}>")

    for line in rows:
        if line.kind == "item":
            kind = 'ul class="ticks"' if line.mark in "☐☑" else "ol" if line.mark[:1].isdigit() else "ul"
            close(line.level + 1)
            if len(open_) == line.level + 1:
                if open_[-1] == kind:
                    result.append("</li>")
                else:
                    close(line.level)
            while len(open_) < line.level + 1:
                first = re.sub(r"\D", "", line.mark)
                result.append(f"<{kind}" + (f' start="{first}"' if kind == "ol" and first != "1" else "") + ">")
                open_.append(kind)
            box = f'<input type="checkbox"{" checked" if line.mark == "☑" else ""}>'
            result.append("<li>" + (f"<label>{box}{inline(line.words)}</label>" if "ticks" in kind else inline(line.words)))
        elif line.kind == "text" and line.level and open_:
            result.append(f"<p>{inline(line.words)}</p>")
        else:
            close(0)
            tag = {"heading": f"h{min(3, line.level) + 1}", "quote": "blockquote", "code": "pre"}.get(line.kind, "p")
            result.append(f"<{tag}>{clean(line.words) if tag == 'pre' else inline(line.words)}</{tag}>")
    close(0)
    return "\n".join(result)

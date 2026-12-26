"""The text of a page or a document, in one simple written form: # headings, - list items, a | b for table rows, ``` around code, and a form feed
between the pages of a PDF.

HTML is read into a tree the way browsers do it, so that a forgotten end tag never swallows the rest of a page. Menus, adverts and footers are left
out by what they are and by how much of them is links. When too little remains, everything visible is taken: a lost article is worse than a kept menu.
"""
from __future__ import annotations

import codecs
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from xml.etree import ElementTree
import zipfile

from ..basics import Stopped, unpacked, which
from ..scans import PICTURES
from .fetch import Failed


@dataclass
class Page:
    title: str = ""
    text: str = ""
    published: str = ""     # days such as 2026-12-10, as far as the page says them
    modified: str = ""
    status: str = "ok"      # see fetch.py
    detail: str = ""
    cut: bool = False       # only the beginning was read, because the file is very long

    @property
    def date(self):
        return self.modified or self.published


# HTML into a tree -----------------------------------------------------------------------------------------------------------------

def _set(text):
    return frozenset(text.split())


VOID = _set("area base br col embed hr img input link meta param source track wbr")
UNSEEN = _set("script style noscript template svg iframe object canvas video audio map head title button select option input textarea label dialog "
              "datalist")
BLOCKS = _set("html address article aside blockquote caption center dd details div dl dt fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 "
              "header hgroup hr legend li main menu nav ol p pre search section summary table tbody td tfoot th thead tr ul")
CELLS = _set("td th tr tbody thead tfoot caption")
# An element that ends others which are still open, as far up as the second set: a new list item ends the one before it.
ENDS = {"li": (_set("li"), _set("ul ol menu")), "dt": (_set("dt dd"), _set("dl")), "dd": (_set("dt dd"), _set("dl")),
        "td": (_set("td th"), _set("tr table")), "th": (_set("td th"), _set("tr table")), "tr": (_set("tr td th caption"), _set("table")),
        **dict.fromkeys(("tbody", "thead", "tfoot"), (CELLS, _set("table")))}
PARAGRAPH = (_set("p"), _set("td th table caption"))


class Node:
    __slots__ = ("tag", "attrs", "parent", "depth", "parts", "size", "links", "mass", "out")

    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.parts = tag, {key: value or "" for key, value in attrs}, parent, []
        self.depth = parent.depth + 1 if parent else 0
        self.size = self.links = self.mass = 0
        self.out = False        # judged to be no part of the text

    def inner(self):
        return [part for part in self.parts if not isinstance(part, str)]

    def walk(self):
        """This node and all below it, in the order of the page."""
        waiting = [self]
        while waiting:
            node = waiting.pop()
            yield node
            waiting.extend(reversed(node.inner()))

    def words(self):
        return "".join(part if isinstance(part, str) else "\n" if part.tag == "br" else part.words() for part in self.parts)

    def inside(self, *tags):
        node = self.parent
        while node and node.tag not in tags:
            node = node.parent
        return bool(node)


class Tree(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = self.now = Node("html")
        try:
            self.feed(text)
            self.close()
        except AssertionError:
            pass        # a malformed “<![” ends the parser of Python; what came before it stays

    def handle_starttag(self, tag, attrs):
        if tag in ("html", "body"):
            self.root.attrs.update((key, value or "") for key, value in attrs)
            self.now = self.root if self.now.tag == "head" else self.now
            return
        ended, until = ENDS.get(tag) or (PARAGRAPH if tag in BLOCKS else ((), ()))
        node = self.now
        while ended and node.parent and node.tag not in until:
            if node.tag in ended:
                self.now = node.parent
            node = node.parent
        node = Node(tag, attrs, self.now)
        self.now.parts.append(node)
        # Pages with thousands of open elements exist. Below this depth their text belongs to the last one.
        if tag not in VOID and node.depth < 150:
            self.now = node

    def handle_endtag(self, tag):
        until = ("table",) if tag in CELLS else () if tag == "table" else ("td", "th")
        node = self.now
        while node.parent and node.tag != tag:
            if node.tag in until:
                return
            node = node.parent
        self.now = node.parent or self.now

    def handle_data(self, data):
        self.now.parts.append(data)


# The part that matters ------------------------------------------------------------------------------------------------------------

STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)
ROLES = _set("navigation banner contentinfo search complementary dialog alertdialog menu menubar toolbar tablist")
# Names that sites give to what is not their text. The first are always left out, the second when much of them is links.
PLEAS = re.compile(r"(?:^|[\s_-])(?:cookies?|consent|gdpr|newsletter|subscribe|signup|popup|modal|paywall|linenos?|gutter|hatnote|reflist)"
                   r"(?:$|[\s_-])", re.I)
SIDES = re.compile(r"(?:^|[\s_-])(?:nav|navbar|navigation|navbox|menu|sidebar|breadcrumbs?|social|shar(?:e|ing)|related|recommend\w*|promo\w*|"
                   r"adverts?|ads?|sponsor\w*|pagination|pager|toolbar|masthead|toc|widget|catlinks|editsection|skip)(?:$|[\s_-])", re.I)


def hidden(node):
    return node.tag in UNSEEN or "hidden" in node.attrs or node.attrs.get("aria-hidden") == "true" or bool(STYLE.search(node.attrs.get("style", "")))


def weigh(node, skip):
    """Counts the letters of a node: `size` all that can be seen, `links` those in links, `mass` those in running text. Returns the letters that
    stand directly in it, and how many of these are links."""
    own = linked = node.size = node.links = node.mass = 0
    for part in node.parts:
        if isinstance(part, str):
            letters = len(" ".join(part.split()))
            own, node.size = own + letters, node.size + letters
        elif not skip(part):
            letters, links = weigh(part, skip)
            node.size, node.links, node.mass = node.size + part.size, node.links + part.links, node.mass + part.mass
            if part.tag not in BLOCKS:
                own, linked = own + letters, linked + links
    if node.tag == "a" and node.attrs.get("href"):
        linked, node.links = own, node.size
    if node.tag in BLOCKS and own >= 60 and linked * 2 < own:
        node.mass += own
    return own, linked


def aside(node, whole):
    """Menus, adverts and the like. What holds half of the page is none of these, whatever its name says."""
    if hidden(node):
        return True
    if node.size * 2 > whole:
        return False
    apart = node.tag in ("header", "footer", "aside")
    if node.tag == "nav" or node.attrs.get("role") in ROLES or apart and not node.inside("main", "article"):
        return True
    name = f"{node.attrs.get('class', '')} {node.attrs.get('id', '')}"
    return bool(PLEAS.search(name)) or (apart or bool(SIDES.search(name))) and node.links * 3 > node.size


def main_part(root):
    """The smallest part that holds nearly all of the running text, looked for from <main> when there is one."""
    mains = [node for node in root.walk() if node.tag == "main" or node.attrs.get("role") == "main"]
    node = max(mains, key=lambda each: each.mass, default=root)
    node = node if node.mass * 4 > root.mass else root
    while True:
        inner = max(node.inner(), key=lambda each: each.mass, default=None)
        if not inner or inner.mass < node.mass * 0.8 or not any(part.tag in BLOCKS and part.mass for part in inner.inner()):
            return node
        node = inner


# A tree into text -----------------------------------------------------------------------------------------------------------------

# “Skip to content”, and the little mark beside a heading that links to itself.
JUMP = re.compile(r"\W{0,2}$|(?:skip|jump|saltar|ir) (?:to|al|a) ", re.I)


class Writer:
    def __init__(self, skip):
        self.skip, self.lines, self.now, self.mark, self.term = skip, [], [], "", False

    def end(self):
        line, self.now, self.term = " ".join("".join(self.now).split()), [], False
        if line and line not in self.lines[-1:]:
            self.lines.append(self.mark + line)
            self.mark = ""

    def put(self, node):
        tag = node.tag
        if self.skip(node):
            return
        if tag == "br" or tag == "hr":
            return self.end()
        if tag == "pre":
            return self.code(node)
        if tag == "math":
            notes = [each.words() for each in node.walk() if each.tag == "annotation"]
            return self.now.append(f" {node.attrs.get('alttext') or (notes or [node.words()])[0]} ")
        if tag == "sup" and self.raised(node):
            return None
        if tag == "code" and 0 < len(node.words()) < 80 and "`" not in node.words():
            return self.now.append(f"`{node.words().strip()}`")
        if tag == "a" and "#" in node.attrs.get("href", "") and JUMP.match(node.words().strip()):
            return None
        if tag == "table" and self.table(node):
            return None
        block = tag in BLOCKS
        if block and (tag == "dt" or not self.term):
            self.end()
        if re.fullmatch("h[1-6]", tag):
            self.mark = "#" * int(tag[1]) + " "
        elif tag == "li":
            self.mark = "- "
        for part in node.parts:
            if isinstance(part, str):
                self.now.append(part)
                self.term = self.term and not part.strip()
            else:
                self.put(part)
        if tag == "dt" and node.words().strip():
            # A term and the beginning of its explanation make one line: “Elevation: 8,849 m”.
            self.now.append(" " if node.words().rstrip().endswith(":") else ": ")
            self.term = True
        elif block and not self.term:
            self.end()
            self.mark = ""
        return None

    def code(self, node):
        self.end()
        lines = [line.rstrip() for line in node.words().strip("\n").split("\n")]
        if any(lines):
            self.lines += ["```", *lines, "```"]

    def raised(self, node):
        """10⁶ must not become 106, and the number of a footnote is not part of a sentence."""
        text = node.words().strip()
        if "reference" in node.attrs.get("class", "") or any(each.attrs.get("href", "").startswith("#") for each in node.walk()):
            return True
        if re.fullmatch(r"[-+−–]?\d+", text):
            self.now.append("^" + text)
            return True
        return False

    def table(self, node):
        """Rows as text. A table that only arranges the page is left to the ordinary way."""
        rows = [each for each in node.walk() if each.tag == "tr"]
        cells = [[each for each in row.inner() if each.tag in ("td", "th")] for row in rows]
        if any(each.tag in ("table", "pre") for each in node.walk() if each is not node) or max(map(len, cells), default=0) < 2 or any(
                cell.size > 600 for row in cells for cell in row):
            return False
        self.end()
        grid, below = [], {}
        for row in cells:
            line, waiting = [], list(row)
            while waiting or below.get(len(line), (0,))[0] > 0:
                count, text = below.get(len(line), (0, ""))
                if count > 0:
                    below[len(line)] = (count - 1, text)
                    line.append(text)
                    continue
                cell = waiting.pop(0)
                text, wide = self.apart(cell), _count(cell, "colspan")
                for place in range(len(line), len(line) + wide):
                    below[place] = (_count(cell, "rowspan") - 1, text)
                line += [text] + [""] * (wide - 1)
            grid.append((line, all(cell.tag == "th" for cell in row)))
        for caption in (each for each in node.inner() if each.tag == "caption"):
            self.lines.append(self.apart(caption))
        head = grid[0][0] if len(grid) > 1 and grid[0][1] and not grid[1][1] and all(0 < len(name) <= 40 for name in grid[0][0]) else []
        for line, _ in grid[1:] if head else grid:
            # Far below its head, a row of bare numbers says nothing. With the names of the columns, each row stands for itself.
            if head and len(line) == len(head) <= 8:
                text = " | ".join(f"{name}: {cell}" for name, cell in zip(head, line) if cell)
            else:
                text = f"{line[0].rstrip(':')}: {line[1]}" if len(line) == 2 and all(line) and not head else " | ".join(filter(None, line))
            if text.strip(" |:"):
                self.lines.append(text)
        return True

    def apart(self, node):
        writer = Writer(self.skip)
        for part in node.parts:
            writer.now.append(part) if isinstance(part, str) else writer.put(part)
        writer.end()
        return " ".join(writer.lines)


def _count(cell, name):
    value = cell.attrs.get(name, "")
    return min(50, max(1, int(value))) if value.isdigit() else 1


# HTML ------------------------------------------------------------------------------------------------------------------------------

PUBLISHED = ("article:published_time", "datepublished", "citation_publication_date", "citation_online_date", "citation_date", "dcterms.issued",
             "dc.date.issued", "dcterms.created", "dc.date", "pubdate", "publish-date", "date")
MODIFIED = ("article:modified_time", "datemodified", "dcterms.modified", "og:updated_time", "last-modified", "revised")
# What a site says instead of its page, with a friendly status 200.
WALL = re.compile(r"just a moment|attention required|access denied|are you (?:a |not a )?(?:robot|human)|verify (?:that )?you(?:'re| are) (?:a )?"
                  r"human|unusual traffic|captcha|queries from bots|security check|request blocked|pardon our interruption|enable cookies", re.I)
LOST = re.compile(r"^\W*(?:error )?404\b|\bpage (?:was )?not found\b|^not found\b|\bp[aá]gina no encontrada\b", re.I | re.M)


def html(text, sent=""):
    """The text of an HTML page. `sent` is the date the server gave with it."""
    root = Tree(text).root
    weigh(root, hidden)
    whole, loose = root.size, root.size - root.links

    def judge(node):
        node.out = aside(node, whole)
        return node.out

    weigh(root, judge)
    lines = _lines(main_part(root), lambda node: node.out)
    if sum(map(len, lines)) < max(250, loose / 4):
        lines = _lines(root, lambda node: hidden(node) or node.parent and node.tag in BLOCKS and not node.mass and node.links * 2 > node.size)
    meta, times, titles, heads = {}, [], [], []
    for node in root.walk():
        if node.tag == "meta":
            key = node.attrs.get("property") or node.attrs.get("name") or node.attrs.get("itemprop") or node.attrs.get("http-equiv") or ""
            meta.setdefault(key.lower(), node.attrs.get("content", ""))
        elif node.tag == "time":
            times.append(node.attrs.get("datetime") or node.words())
        elif node.tag == "title" and not node.inside("svg"):
            titles.append(" ".join(node.words().split()))
        elif node.tag == "h1":
            heads.append(" ".join(node.words().split()))
        elif node.tag == "script" and "ld+json" in node.attrs.get("type", ""):
            _linked(node.words(), meta)
    title, brief = next(filter(None, titles), ""), " ".join(meta.get("og:title", "").split())
    page = Page(brief if brief and brief in title else title or brief or next(filter(None, heads), ""), "\n".join(lines))
    # The first <time> of a page belongs to its text more often than to a comment, but it is the weakest sign of a day.
    page.published = next(filter(None, (day(meta.get(key, "")) for key in PUBLISHED)), "") or next(filter(None, map(day, times[:1])), "")
    page.modified = next(filter(None, (day(meta.get(key, "")) for key in MODIFIED)), "")
    # Many servers send the present moment as the date of every page.
    if not page.modified and day(sent) < time.strftime("%Y-%m-%d"):
        page.modified = day(sent)
    if len(page.text) < 250 and len(meta.get("articlebody", "")) > 250:
        page.text = meta["articlebody"]
    if WALL.search(page.title) or whole < 1500 and WALL.search(page.text):
        page.status, page.detail = "blocked", "it shows a check for robots instead of its page"
    elif whole < 3000 and LOST.search(page.title) or whole < 200 and LOST.search(page.text):
        page.status, page.detail = "not_found", "it has no such page"
    elif len(page.text) < 250 and any(node.tag == "script" for node in root.walk()):
        page.status, page.detail = "needs_javascript", "its text appears only in a browser"
    elif not page.text.strip():
        page.status, page.detail = "empty", "the page has no text"
    return page


def fragment(text):
    """The text of a piece of HTML that is known to matter, such as one answer from a forum."""
    return "\n".join(_lines(Tree(text).root, hidden))


def _lines(node, skip):
    writer = Writer(skip)
    writer.put(node)
    writer.end()
    return writer.lines


def _linked(text, meta):
    """Dates and text from the description that many pages carry for search engines (JSON-LD). What comes first counts."""
    try:
        waiting = [json.loads(text)]
    except (ValueError, RecursionError):
        return
    while waiting:
        value = waiting.pop(0)
        if isinstance(value, dict):
            for key in ("datePublished", "dateModified", "articleBody"):
                if isinstance(value.get(key), str):
                    meta.setdefault(key.lower(), value[key])
            waiting += value.values()
        elif isinstance(value, list):
            waiting += value


def day(text):
    """“2026-12-10T18:31:34Z”, “20261210” or “Thu, 10 Dec 2026 18:31:34 GMT” as 2026-12-10. Nothing for a day that has not come yet."""
    found = re.search(r"(?<!\d)(19[5-9]\d|20\d\d)([-/]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?!\d)", text)
    if found:
        result = f"{found[1]}-{found[3]}-{found[4]}"
    else:
        try:
            result = parsedate_to_datetime(text).strftime("%Y-%m-%d")
        except (TypeError, ValueError, IndexError):
            return ""
    return result if result <= time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400)) else ""


# Letters --------------------------------------------------------------------------------------------------------------------------

# What the names of character sets mean on the web, which is not always what they mean in Python.
SETS = {"iso-8859-1": "cp1252", "latin-1": "cp1252", "latin1": "cp1252", "us-ascii": "cp1252", "ascii": "cp1252", "gb2312": "gb18030",
        "gbk": "gb18030", "shift_jis": "cp932", "shift-jis": "cp932", "euc-kr": "cp949", "ks_c_5601-1987": "cp949", "iso-8859-9": "cp1254",
        "tis-620": "cp874"}


def decode(body, kind="", cut=False):
    """Bytes as text, and the share of the letters that cannot be read."""
    for mark, name in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")):
        if body.startswith(mark):
            return body.decode(name, "replace"), 0.0
    try:
        # Text in another set is hardly ever valid UTF-8 by chance, so this test is worth more than what a server claims.
        return codecs.getincrementaldecoder("utf-8")().decode(body, not cut), 0.0
    except UnicodeDecodeError:
        pass
    inside = re.search(rb"(?:charset|encoding)\s*=\s*[\"']?([\w.:-]+)", body[:2048])
    for name in (*re.findall(r"charset=[\"']?([\w.:-]+)", kind), *([inside[1].decode("ascii", "replace")] if inside else ()), "cp1252"):
        try:
            text = body.decode(SETS.get(name.lower(), name), "replace")
        except LookupError:
            continue
        return text, text.count("\ufffd") / max(1, len(text))
    return "", 1.0


# Plain text -----------------------------------------------------------------------------------------------------------------------

OWN_LINE = re.compile(r"\s*(?:[-*+•▪◦–] |\d{1,3}[.)] |#|\||>|```|\S+ {3,}\S)")


def flow(text):
    """Joins lines that were only broken to fit a width, and marks headings. Lists, tables and code keep their lines."""
    raw = [line.rstrip() for line in text.expandtabs(4).split("\n")]
    lengths = sorted(len(line) for line in raw if line.strip())
    wide = max(40, lengths[len(lengths) * 8 // 10] * 0.7) if lengths else 40
    # Each line is kept as its pieces until the end: a file without blank lines is one paragraph of many thousand lines.
    lines, last, code = [], "", False
    for i, line in enumerate(raw):
        words, pieces = line.strip(), lines[-1] if lines else [""]
        level = lambda each: len(each) - len(each.lstrip())
        if words.startswith("```"):
            code = not code
        elif code:
            words = line
        elif re.search(r"(?:\. ?){8,}", words):
            continue            # a line of a table of contents: a title, many dots, a number
        elif re.fullmatch(r"([=\-*~^\"#])\1{2,}", words) and 2 < len(last.strip()) < 90 and pieces == [last.strip()]:
            lines[-1], last = ["# " + pieces[0]], ""
            continue
        elif re.fullmatch(r"[\W_]{4,}", words):
            words = ""
        elif re.fullmatch(r"[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 ,&/()-]{3,60}", words) and not last.strip() and not "".join(raw[i + 1:i + 2]).isupper():
            words = "# " + words
        elif (words and len(last) >= wide and not OWN_LINE.match(line) and (level(line) == level(last) or OWN_LINE.match(last))
              and pieces[0][:2] != "# "):
            split = pieces[-1].endswith("-") and pieces[-1][-2:-1].isalpha() and words[:1].islower()
            pieces[-1:] = [pieces[-1][:-1], words] if split else [pieces[-1], " " + words]
            last = line
            continue
        lines.append([words])
        last = line
    return re.sub(r"\n{3,}", "\n\n", "\n".join(map("".join, lines)))


# Documents ------------------------------------------------------------------------------------------------------------------------

def run(command, stop, seconds, give=None):
    """What a small helper program prints. It is ended when the owner stops, and when it takes too long."""
    process = subprocess.Popen([str(part) for part in command], stdin=subprocess.PIPE if give else subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, creationflags=0x08000000 if sys.platform == "win32" else 0)
    end = time.monotonic() + seconds
    try:
        while True:
            try:
                out, errors = process.communicate(give, timeout=0.1)
                return process.returncode, out, errors.decode("utf-8", "replace").strip()
            except subprocess.TimeoutExpired:
                give = None
                if stop.is_set():
                    raise Stopped() from None
                if time.monotonic() > end:
                    raise Failed("timeout", f"it takes longer than {seconds} seconds") from None
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate()


PYPDF = """import sys, pypdf
pages = pypdf.PdfReader(sys.argv[1]).pages
sys.stdout.buffer.write("\\f".join(page.extract_text() or "" for page in pages[:300]).encode("utf-8", "replace"))"""


def pdftotext():
    """The program from Poppler or Xpdf. Git for Windows brings it along, outside the usual path."""
    git = which("git")
    beside = [folder / "mingw64" / "bin" / "pdftotext.exe" for folder in list(Path(git).resolve().parents)[:3]] if git else []
    return which("pdftotext") or next((str(place) for place in beside if place.is_file()), "")


def pdf(path, stop, seconds=40, times=1):
    """A PDF may come from anywhere, so another process reads it: a broken or enormous one takes nothing down with it. `times`: how often its pages are
    read when they are pictures."""
    tool = pdftotext()
    if tool:
        command = [tool, "-q", "-enc", "UTF-8", "-l", "300", path, "-"]
    elif importlib.util.find_spec("pypdf"):
        command = [sys.executable, "-P", "-c", PYPDF, path]
    else:
        raise Failed("unsupported", "PDF files cannot be read yet; install a reader with: pip install pypdf")
    code, out, errors = run(command, stop, seconds)
    text = out.decode("utf-8", "replace").replace("\r", "")
    if len(re.findall(r"\w", text)) < 20:
        if code:
            raise Failed("parse_failed", "the PDF is damaged or has a password" + (f" ({errors.splitlines()[-1][:100]})" if errors else ""))
        return shown(path, stop, times)
    return Page(text="\f".join(flow(part) for part in text.rstrip("\f").split("\f")))


def shown(path, stop, times):
    """The text of a picture, or of a PDF whose pages are pictures."""
    from ..scans import pictured
    text, more = pictured(path, stop, times)
    return Page(text="\f".join(flow(part) for part in text.split("\f")), cut=more)


WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def docx(path):
    try:
        with zipfile.ZipFile(path) as archive:
            root = ElementTree.fromstring(unpacked(archive, "word/document.xml"))
            about = unpacked(archive, "docProps/core.xml").decode("utf-8", "replace") if "docProps/core.xml" in archive.namelist() else ""
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, ElementTree.ParseError, RuntimeError) as error:
        raise Failed("parse_failed", f"the document cannot be read ({error})") from error

    def said(node):
        return "".join({WORD + "tab": " ", WORD + "br": " "}.get(each.tag, each.text or "" if each.tag == WORD + "t" else "") for each in node.iter())

    lines = []

    def put(node):
        for part in node:
            if part.tag == WORD + "p":
                style = part.find(f"{WORD}pPr/{WORD}pStyle")
                level = re.fullmatch(r"(?:heading|t[ií]tulo|title)\s?(\d?)", style.get(WORD + "val", "") if style is not None else "", re.I)
                listed = part.find(f"{WORD}pPr/{WORD}numPr") is not None
                lines.append(("#" * int(level[1] or 1) + " " if level else "- " if listed else "") + said(part))
            elif part.tag == WORD + "tbl":
                for row in part.iter(WORD + "tr"):
                    lines.append(" | ".join(filter(None, (" ".join(said(cell).split()) for cell in row.iter(WORD + "tc")))))
            else:
                put(part)

    put(root)
    title, changed = re.search(r"<dc:title>([^<]+)</dc:title>", about), re.search(r"<dcterms:modified[^>]*>([^<]+)<", about)
    text = "\n".join(line for line in lines if line.strip(" #-"))
    return Page(title[1].strip() if title else "", text, modified=day(changed[1]) if changed else "")


# One door for everything -----------------------------------------------------------------------------------------------------------

KINDS = {".txt": "text/plain", ".md": "text/markdown", ".markdown": "text/markdown", ".html": "text/html", ".htm": "text/html",
         ".pdf": "application/pdf", ".docx": "docx"}


def read(fetched, stop):
    """What a fetched page says. When it cannot be used, the status is another one than ok, and `detail` says why."""
    page = Page(status=fetched.status, detail=fetched.detail)
    if fetched.status == "ok":
        try:
            page = _read(fetched.body, fetched.kind, stop, fetched.modified, fetched.cut)
        except Failed as error:
            page = Page(status=error.status, detail=str(error))
        if page.detail:
            page.detail = f"{fetched.host}: {page.detail}."
    page.title = page.title or fetched.final or fetched.url
    return page


def _read(body, kind, stop, sent="", cut=False):
    start = body[:1024].lstrip()
    if "pdf" in kind or start.startswith(b"%PDF"):
        with tempfile.TemporaryDirectory(prefix="lal-air-") as folder:
            path = Path(folder) / "page.pdf"
            path.write_bytes(body)
            page = pdf(path, stop)
            page.modified = day(sent)
            return page
    if b"\0" in start and not start.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise Failed("unsupported", f"it is no text but {kind or 'something unknown'}")
    text, broken = decode(body, kind, cut)
    if broken > 0.02:
        raise Failed("parse_failed", "its letters cannot be read")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if "html" in kind or re.match(r"\s*(?:<\?xml[^>]*>\s*)?(?:<!--.*?-->\s*)*<(?:!doctype html|html|head|body)\b", text[:2000], re.I | re.S):
        return html(text, sent)
    if "json" in kind:
        try:
            return Page(text=json.dumps(json.loads(text), indent=1, ensure_ascii=False))
        except ValueError as error:
            raise Failed("parse_failed", "it sends broken data") from error
    if kind and not kind.startswith("text/"):
        raise Failed("unsupported", f"it is no text but {kind.partition(';')[0]}")
    page = Page(text=text if "markdown" in kind else flow(text), modified=day(sent))
    page.title = next((line.lstrip("# ") for line in page.text.split("\n") if line.startswith("# ")), "")
    page.status, page.detail = ("ok", "") if page.text.strip() else ("empty", "it has no text")
    return page


def open_file(path, stop, most=3_000_000, times=1):
    """A document of the owner; of a text at most so many bytes. `times`: how often a picture is read. Raises Failed."""
    kind = KINDS.get(path.suffix.lower(), "")
    try:
        if path.suffix.lower() in PICTURES:
            page = shown(path, stop, times)
        elif "pdf" in kind or kind == "docx":
            page = pdf(path, stop, times=times) if "pdf" in kind else docx(path)
        else:
            with open(path, "rb") as file:
                body = file.read(most + 1)
            page = _read(body[:most], kind, stop, cut=len(body) > most)
            page.cut = len(body) > most
    except OSError as error:
        raise Failed("blocked", f"the file cannot be opened ({error.strerror or error})") from error
    if page.status != "ok" and not page.text.strip():
        raise Failed(page.status, page.detail)
    page.status, page.detail, page.title = "ok", "", page.title or path.stem
    page.modified = page.modified or time.strftime("%Y-%m-%d", time.localtime(path.stat().st_mtime))
    return page

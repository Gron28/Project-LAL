"""Reading: one plain list of controls out of the very different trees that programs offer. Nothing here asks a program anything; bus.py does."""
from dataclasses import dataclass, field, replace
from functools import lru_cache
import re

from base import EMPTY, clean, figure, flat, inside, join, meet, middle, short

# The numbers that programs send for the kind and the states of a control, as names in their order.
KINDS = """invalid, accelerator label, alert, animation, arrow, calendar, canvas, check box, check menu item, color chooser, column header, combo box,
date editor, desktop icon, desktop frame, dial, dialog, directory pane, drawing area, file chooser, filler, focus traversable, font chooser, frame,
glass pane, html container, icon, image, internal frame, label, layered pane, list, list item, menu, menu bar, menu item, option pane, page tab,
page tab list, panel, password text, popup menu, progress bar, push button, radio button, radio menu item, root pane, row header, scroll bar,
scroll pane, separator, slider, spin button, split pane, status bar, table, table cell, table column header, table row header, tearoff menu item,
terminal, text, toggle button, tool bar, tool tip, tree, tree table, unknown, viewport, window, extended, header, footer, paragraph, ruler,
application, autocomplete, editbar, embedded, entry, chart, caption, document frame, heading, page, section, redundant object, form, link,
input method window, table row, tree item, document spreadsheet, document presentation, document text, document web, document email, comment,
list box, grouping, image map, notification, info bar, level bar, title bar, block quote, audio, video, definition, article, landmark, log, marquee,
math, rating, timer, static, math fraction, math root, subscript, superscript, description list, description term, description value, footnote,
content deletion, content insertion, mark, suggestion, push button menu, switch""".replace("\n", " ").split(", ")
STATES = """invalid, active, armed, busy, checked, collapsed, defunct, editable, enabled, expandable, expanded, focusable, focused, has tooltip,
horizontal, iconified, modal, multi line, multiselectable, opaque, pressed, resizable, selectable, selected, sensitive, showing, single line, stale,
transient, vertical, visible, manages descendants, indeterminate, required, truncated, animated, invalid entry, supports autocompletion,
selectable text, is default, visited, checkable, has popup, read only""".replace("\n", " ").split(", ")

SAME = {"check box": "check box", "switch": "check box", "radio button": "radio button", "push button": "button", "push button menu": "button",
        "link": "link", "image": "image", "desktop icon": "list item", "slider": "slider", "dial": "slider", "rating": "slider",
        "spin button": "number", "page tab": "tab", "tree item": "tree item", "progress bar": "text", "level bar": "text",
        "password text": "password", "terminal": "terminal", "table cell": "cell", "table row header": "cell", "row header": "cell",
        "menu item": "menu item", "check menu item": "menu item", "radio menu item": "menu item", "label": "text", "static": "text",
        "heading": "text", "paragraph": "text", "caption": "text", "document text": "document"}
SKIPPED = {"scroll bar", "separator", "tool tip", "tearoff menu item", "ruler", "accelerator label", "input method window"}
ENTRIES = {"entry", "text", "editbar", "autocomplete"}
WRITING = ("field", "text area", "document", "password", "terminal", "number")
BARS = {"progress bar", "level bar"}
MENUS = {"menu", "menu bar", "popup menu"}
MENU_ITEMS = {"menu item", "check menu item", "radio menu item"}
TABLES = {"table", "tree table", "tree", "list", "list box", "document spreadsheet"}
HEADS = {"table column header", "column header"}
CELLS = {"table cell", "tree item", "icon", "image"}
WEB = {"document web", "document frame", "document email", "html container"}
PAGES = WEB | {"document text", "document presentation"}
WINDOWS = {"application", "frame", "window", "dialog", "alert", "internal frame", "desktop frame", "invalid"}
CLIPS = TABLES | PAGES | {"viewport", "scroll pane"}
# Whose kids say nothing that they do not say themselves.
LEAVES = SKIPPED | BARS | {"slider", "dial", "terminal", "password text", "image", "check box", "radio button", "switch"}
INLINE = {"link", "static", "label", "image", "subscript", "superscript", "mark", "content deletion", "content insertion", "push button", "text",
          "math"}
HOLDERS = {"panel", "filler", "section", "grouping", "unknown", "table cell", "list item", "form", "table row", "extended", "redundant object",
           "tree item", "viewport"}
# Places that a program paints itself. The first ones say so; the others can also be a ground, a picture or empty room.
SHEETS = {"drawing area", "canvas", "document presentation"}
PAINTED = {"image", "panel", "filler", "unknown", "extended", "embedded", "layered pane", "viewport", "scroll pane"}
SMALLEST = 150, 100             # pixels of a canvas
ANYWHERE = (-100000, -100000, 200000, 200000)
MODIFIER = r"(?:(?:Ctrl|Alt|Shift|Super|May[uú]s|Strg|Umschalt|Maj)\+)+"
SHORTCUT = re.compile(rf"(?:\t.*|\s*\({MODIFIER}[^()\s]+\)|\s{{2,}}{MODIFIER}\S+)$", re.I)


@lru_cache(None)
def kind(number):
    return KINDS[number] if 0 <= number < len(KINDS) else "unknown"


@lru_cache(4096)
def states(low, high):
    bits = low | high << 32
    return frozenset(name for i, name in enumerate(STATES) if bits >> i & 1)


class Node:
    """A control as its program describes it."""

    def __init__(self, bus="", path="", kind="unknown", name="", box=EMPTY, states=(), kids=()):
        self.bus, self.path, self.kind, self.name, self.box, self.states = bus, path, kind, name, box, frozenset(states)
        self.parent, self.count, self.index, self.web = None, len(kids), 0, False
        self.kids = []          # those that can be seen
        self.raw = []           # all of them, in the order of the program
        self.text = None        # what is written in it
        self.number = None      # (value, least, most) of a slider or a bar
        self.chosen = ""        # the chosen entry of a list that opens
        self.label = ""         # what the program says that its label is
        self.about = ""         # a description, only asked when there is no name
        self.shift = 0, 0       # how far its program is mistaken about where it is
        self.add(kids)

    def add(self, kids):
        """What has no size is not seen itself, but things inside it can be. Only in a list that opens it means that the list is closed: Qt goes on
        telling of its entries."""
        for kid in kids:
            kid.parent = self
            self.raw.append(kid)
            if shows(kid):
                self.kids += [kid] if kid.box[2] > 2 and kid.box[3] > 2 else kid.kids if self.kind != "combo box" else []

    @property
    def key(self):
        return self.bus + self.path

    def top(self):
        return self.parent.top() if self.parent else self

    def every(self):
        for kid in self.kids:
            yield kid
            yield from kid.every()


@dataclass
class Thing:
    """What is told about a control, and what is needed to use it later."""
    key: str
    role: str
    box: tuple
    node: Node
    name: str = ""
    value: str = ""
    states: list = field(default_factory=list)
    place: str = ""
    edit: Node = None       # the text box inside a list that opens or a number
    window: int = 0         # the window that it lies in
    clip: tuple = ANYWHERE  # the part of the screen where it can be seen: a row may be wider than the list that shows it
    given: bool = False     # the name comes from a label, a heading or a whole sentence, not from the control itself

    def told(self):
        return {"key": self.key, "role": self.role, "name": self.name, "value": self.value, "states": self.states, "box": list(self.box),
                "place": self.place}


@dataclass
class Scope:
    into: list
    clip: tuple                 # the part that can be seen
    place: str = ""             # the nearest named group, toolbar, dialog or row
    column: str = ""            # the heading above a cell
    web: bool = False
    quiet: bool = False         # inside a control, where texts are only its caption
    listed: bool = False        # inside a list that opens
    columns: tuple = ()


def caption(name):
    """The words on a control, without its shortcut."""
    return clean(SHORTCUT.sub("", (name or "").rstrip()))


def bare(name):
    return name.rstrip(":* ")


def words(text):
    return any(c.isalnum() for c in text)


# What to ask -----------------------------------------------------------------------------------------------------------------

def shows(node):
    """Whether a control can be seen, as far as it says so itself."""
    return "showing" in node.states and "defunct" not in node.states


def writes(node):
    """Whether its text has to be asked. A password is never asked for."""
    if node.kind in ENTRIES or node.kind in ("terminal", "spin button") or node.kind == "icon" and not node.name:
        return True
    if node.kind == "table cell":
        return node.web or not node.name or "editable" in node.states
    return node.web and (node.kind not in SAME or SAME[node.kind] == "text") or SAME.get(node.kind) == "text" and not node.name


def counts(node):
    """Whether it stands for a number."""
    return node.kind in BARS or node.kind in ("slider", "dial", "spin button", "rating")


def is_labelled(node):
    """Whether the program is asked what its label is. Most controls carry their own words."""
    return node.kind in ENTRIES | {"combo box"} or not node.name and node.kind in MENU_ITEMS | {
        "spin button", "slider", "dial", "password text", "check box", "toggle button", "switch"}


def is_nameless(node):
    """Whether its description has to serve as a name, such as that of a button with only a picture."""
    return not node.name and (SAME.get(node.kind, "text") not in ("text", "cell", "document")
                              or node.kind in ENTRIES | SHEETS | {"toggle button", "combo box", "icon", "list item"})


def piece(count, caret, node):
    """Which part of a long text is told: around the caret where the keyboard is, the end in a terminal, elsewhere the beginning."""
    most = 1000 if node.kind not in ENTRIES | {"terminal", "spin button", "table cell"} else 400
    if count <= most:
        return 0, count
    if node.kind == "terminal":
        return count - most + 1, count
    start = max(0, min(caret - 300, count - most)) if "focused" in node.states else 0
    return start, start + most - 1 - (start > 0)


def is_long(node):
    """Whether it has more entries than can be asked one by one. Big tables make an object for each cell that is asked for."""
    return node.kind in TABLES and (node.count > 300 or node.count < 0)


# What a control is -------------------------------------------------------------------------------------------------------------

def opens(node):
    """A button that opens a menu says so in one of these ways. Without them it is one that stays pressed."""
    return (bool(node.states & {"expandable", "has popup"}) or any(kid.kind in MENUS | MENU_ITEMS for kid in node.raw)
            or node.count > 0 and not node.kids)


def is_face(node):
    """In GTK 4 a button that opens a menu is made of two: one that has the menu, and inside it this one, which is what is seen of it."""
    return node.kind == "toggle button" and node.parent is not None and node.parent.kind == "push button"


def edit_in(node):
    """The box to type into inside a list that opens or a number."""
    return next((kid for kid in node.every() if kid.kind in ENTRIES), None)


def lists_in(node):
    return [kid for kid in node.kids if kid.kind not in ENTRIES and kid.kind not in ("push button", "toggle button", "label", "separator")]


def fill(t):
    """Name, value and states, from the control itself."""
    n, name = t.node, caption(t.node.name)
    if t.role in ("field", "number", "choice") and n.kind not in ENTRIES:
        t.edit = edit_in(n)
    if t.role in WRITING or t.role in ("slider", "choice"):
        written = (t.edit or n).text
        if t.role == "slider" or t.role == "number" and not written:
            t.value = figure(n.number[0]) if n.number else ""
        elif t.role == "document" and n.kind == "document text":
            t.value = short("⏎".join(flat(kid.text or "") for kid in n.kids if kid.text is not None), 400)
        elif t.role != "password":
            t.value = short(flat(written or ""), 400)
        if n.kind == "combo box":
            # Some call it after its label, others after the entry that is chosen.
            t.value = t.value or n.chosen or (name if n.label else "") or " ".join(captions(n))
            name = "" if name == t.value else name
        name = bare(caption(n.label) or name)
    else:
        inner = captions(n) if n.kind not in LEAVES and t.role != "canvas" else []
        face = next(filter(is_face, n.kids), None)
        if face:                # while the menu is open, the words in it are in the name of the button as well
            name = " ".join(captions(face)) or name
        if t.role in ("list item", "tree item"):
            name = name or next(iter(inner), "")
            t.value = short(", ".join(dict.fromkeys(word for word in inner if word not in name)), 400)
        name = name or caption(n.label) or " ".join(inner)
        if (t.role == "text" or n.kind == "icon") and not name:
            name = clean(n.text or "")
        name = name or caption(n.about)
        if n.kind in BARS:
            name = name or "Progress"
            t.value = share(n.number)
    t.name, t.states = short(name, 1000 if t.role == "text" else 200), states_of(t)
    return t


def share(number):
    """How far a bar has come. Some count to 1, others to 100."""
    value, least, most = number or (0, 0, 0)
    return figure(round(100 * (value - least) / (most - least))) + " %" if most > least else ""


def captions(node):
    """The texts that belong to a control, without those of other controls in it."""
    found = []
    for kid in node.kids:
        if kid.kind in ("label", "static", "heading", "paragraph", "caption", "image", "icon") or kid.kind in ENTRIES:
            text = flat(kid.text or "") if kid.kind in ENTRIES and kid.text else caption(kid.name) or clean(kid.text or "")
            found += [text] if text else []
        elif kid.kind in HOLDERS:
            found += [clean(kid.name)] if kid.kind == "table cell" and kid.name else captions(kid)
    return found


def states_of(t):
    now = t.node.states
    found = []
    if "focused" in now or t.edit and "focused" in t.edit.states:
        found.append("focused")
    if t.role in ("check box", "radio button", "menu item", "list item", "tree item", "cell") and now & {"checked", "pressed"}:
        found.append("checked")
    if "selected" in now and t.role in ("list item", "tree item", "tab", "cell", "image"):
        found.append("selected")
    drops = t.role == "button" and (t.node.kind == "toggle button" or bool(now & {"expandable", "has popup"}))        # a menu below a button
    if ("expanded" in now or t.node.kind == "combo box" and lists_in(t.node) or t.role == "menu" and t.node.kids
            or drops and now & {"checked", "pressed"}):
        found.append("expanded")
    elif drops:
        found.append("collapsed")
    if t.role not in ("text", "group", "image", "document") and not now & {"enabled", "sensitive"}:
        found.append("disabled")
    if t.role in ("field", "text area", "document", "number") and is_fixed(t.edit or t.node):
        found.append("readonly")
    return found


def is_fixed(node):
    """Whether its text can only be read."""
    if node.kind == "document text":
        return not any("editable" in kid.states for kid in node.kids)
    return "read only" in node.states or node.kind in ENTRIES and "editable" not in node.states


class Reader:
    """Makes the list for one window and for what belongs to it."""

    def __init__(self, scale=1.0):
        self.scale, self.open, self.rest, self.seen, self.places = scale, [], [], set(), {}
        self.window, self.title, self.size, self.sheets = 0, "", EMPTY, {}

    def things(self):
        """Open menus and lists come first."""
        openers = [t for t in self.rest if t.role in ("choice", "field", "menu") and "expanded" in t.states]
        for t in self.open if len(openers) == 1 else ():
            t.place = t.place or openers[0].name
            if t.role == "menu item" and openers[0].role != "menu":         # for GTK 3 a list that opens is a menu
                t.role = "list item"
                t.states = states_of(t)
        return self.open + self.rest

    def read(self, root, window, box, title="", place="", popup=False, hidden=EMPTY, plain=lambda box: False):
        """`box` is where the window is. `popup` is an open menu or list. `hidden` is covered by the window before this one. `plain` tells of a part
        of the window whether it is only empty room."""
        self.window, self.title, self.size = window, title, box
        found, sheets = [], [] if popup else canvases(root, box, box, plain)
        self.sheets = dict(sorted(sheets, key=lambda one: -area(meet(one[0].box, one[1])))[:3])
        self.within(root, Scope(found, ANYWHERE if popup else box, place, web=root.kind in WEB))
        places = [i for i, t in enumerate(found) if t.role == "canvas"]
        for i, t in zip(places, sorted((found[i] for i in places), key=lambda t: -area(t.box))):
            found[i] = t        # of several canvases the largest one comes first
        found = [t for t in found if not inside(middle(t.box), hidden)]
        self.label(found)
        (self.open if popup else self.rest).extend(found)

    def one(self, node, window, box):
        """One control alone, or None when it is only a part of the frame."""
        self.window, self.size = window, box
        s = Scope([], box, web=node.web)
        role = self.role(node, s)
        return self.make(node, role, s) if role not in ("", "group") else None

    # From the tree to the list -------------------------------------------------------------------------------------------------

    def walk(self, n, s):
        if n.kind in SKIPPED or is_face(n):
            return
        if n in self.sheets:
            t = self.make(n, "canvas", replace(s, clip=self.sheets[n]))
            if t:
                self.add(t, s)
            self.within(n, s)           # what is written on it
            return
        role = self.role(n, s)
        if s.web and role in ("", "text", "group") and n.kind not in HEADS and words((n.text or "").replace("\ufffc", "")):
            self.sentence(n, s)
            return
        if role == "cell" and not s.quiet:
            self.cell(n, s)
            return
        if role in ("", "cell"):
            self.container(n, s)
            return
        t = self.make(n, role, s)
        if not t:
            return
        still = role in ("text", "group") or role == "image" and "focusable" not in n.states
        idle = (still and (s.quiet or t.name in ("", s.place) or t.name == self.title and not s.web)
                or s.quiet and role == "button" and t.name in ("", s.place))      # the arrow of a button that opens a list
        if not idle:
            self.add(t, s)
        if role in WRITING and not (role == "field" and n.kind == "combo box") or role == "slider":
            return
        its = replace(s, place=t.name if t.name and not still else s.place, quiet=role != "tab")
        if role == "list item" and not t.name:
            inner = []
            self.within(n, replace(its, into=inner, quiet=False))
            if inner:           # it only holds other controls
                s.into.remove(t)
                s.into.extend(inner)
            return
        if n.kind == "combo box":
            for kid in lists_in(n) if "expanded" in t.states else ():
                self.walk(kid, replace(its, into=self.open, clip=ANYWHERE, quiet=False, listed=True))
            return
        if n.kind in MENUS | MENU_ITEMS or opens(n):
            its = replace(its, into=self.open, clip=ANYWHERE, quiet=False)     # what it has opened lies before the window
        self.within(n, its)

    def container(self, n, s):
        name = caption(n.name)
        its = replace(s, web=s.web or n.kind in WEB)
        if n.kind == "status bar":
            its.place = "status bar"
        elif name and n.kind not in PAGES and name != self.title:
            its.place = short(name, 80)
        if n.kind in CLIPS and n.box != EMPTY:
            its.clip = meet(s.clip, n.box)
        if n.kind in TABLES:
            its.columns = tuple(kid for kid in n.every() if kid.kind in HEADS and kid.name)
            if any(kid.kind == "table cell" for kid in n.kids):
                self.table(n, its)
                return
        known = next((kid for kid in n.kids if kid.kind in ("table cell", "table row header") and content(kid)), None)
        if known:
            its.place = short(content(known), 80)       # a row is known by its first cell
        self.within(n, its)

    def within(self, n, s):
        """What is inside, in reading order. Web pages are in order already."""
        for kid in n.kids if s.web else in_rows(n.kids):
            self.walk(kid, s)

    def sentence(self, n, s):
        """A text of a web page together with the links in it, as one sentence. The links follow it."""
        parts = iter([kid for kid in n.raw if kid.kind != "static"])
        text = clean("".join(" " + short(caption(getattr(next(parts, None), "name", "")), 80) + " " if c == "\ufffc" else c for c in n.text))
        text = re.sub(r" (?=[.,;:!?)])", "", text)
        t = self.make(n, "text", s)
        if t and not s.quiet and text not in (s.place, ""):
            t.name, t.given = short(text, 1000), True
            self.add(t, s)
        for kid in n.kids:
            if kid.kind != "static" and not (kid.kind == "image" and "focusable" not in kid.states):
                self.walk(kid, s)

    def table(self, n, s):
        """A table whose cells are all listed one after the other. With one column or without headings it is a list, unless it can be filled."""
        for head in s.columns:
            self.walk(head, s)
        for row in rows([kid for kid in n.kids if kid.kind in CELLS]):
            told = [cell for cell in row if content(cell)]
            name = short(content(told[0]), 80) if told else ""
            ticks = [cell for cell in row if is_tick(cell)]
            if len(s.columns) > 1 or any("editable" in cell.states for cell in row):
                for cell in row:
                    self.walk(cell, replace(s, place=name))
            elif len(ticks) == 1 and told:
                t = self.make(ticks[0], "check box", s)
                if t:
                    t.name, t.given = short(" ".join(map(content, told)), 200), True
                    self.add(t, s)
            elif told:
                t = self.make(told[0], "tree item" if n.kind in ("tree table", "tree") else "list item", s)
                if t:
                    t.name, t.value = short(content(told[0]), 200), short(", ".join(map(content, told[1:])), 400)
                    self.add(t, s)

    def cell(self, n, s):
        x, _ = middle(n.box)
        s = replace(s, column=next((caption(h.name) for h in s.columns if h.box[0] <= x < h.box[0] + h.box[2]), ""))
        t = self.make(n, "check box" if is_tick(n) else "cell", s)
        if not t:
            return
        text = content(n)
        if is_filled_in(n):
            t.name, t.value = s.column or caption(n.name) or t.name, short(text, 400)
            t.place = "" if s.place == text else s.place
        else:
            t.name = short(text, 1000) or (s.column if t.role == "check box" else "")
            t.place = ", ".join(part for part in (s.place, s.column) if part and part not in (text, t.name))
        t.given = True
        inner = []
        self.within(n, replace(s, into=inner, quiet=True))
        # One that only holds a button or a box to tick is not worth a line of its own.
        if t.name and (not inner or text and all(i.name != text for i in inner)):
            self.add(t, s)
        s.into.extend(inner)

    def add(self, t, s):
        """Each thing once. Some programs list the same control twice, a few pixels apart."""
        spots = self.places.setdefault((t.role, t.name), [])
        if t.key in self.seen or t.name and any(abs(x - t.box[0]) < 14 and abs(y - t.box[1]) < 6 for x, y in spots):
            return
        self.seen.add(t.key)
        spots.append(t.box[:2])
        s.into.append(t)

    def make(self, n, role, s):
        box = meet(n.box, s.clip)
        if box[2] < 3 or box[3] < 3:
            return None
        t = fill(Thing(n.key, role, box, n, place=s.place, window=self.window, clip=s.clip))
        if not t.name and s.column:
            t.name, t.given = s.column, True
        return t

    def role(self, n, s):
        """One of basics.ROLES, or "" for what only holds other controls."""
        if n.kind in ENTRIES:
            return self.writing(n)
        if n.kind == "combo box":
            return "field" if (edit := edit_in(n)) and "editable" in edit.states or "editable" in n.states else "choice"
        if n.kind == "toggle button":
            return "button" if opens(n) else "check box"
        if n.kind == "menu":
            # What opens a menu is called the same as the menu itself.
            above = n.parent.kind if n.parent else "invalid"
            return "menu" if above == "menu bar" else "menu item" if n.name and (above in MENUS or above == "toggle button") else ""
        if n.kind in MENU_ITEMS:
            return "list item" if s.listed else "menu" if n.parent and n.parent.kind == "menu bar" else "menu item"
        if n.kind in HEADS:
            return "text" if s.web else "button"
        if n.kind == "list item":
            return "" if s.web and not n.states & {"selectable", "focusable"} else "list item"
        if n.kind == "option pane":
            return "list item" if "selectable" in n.states or n.parent and n.parent.kind in TABLES else ""      # GTK 4 calls the entries of a list so
        if n.kind == "icon":
            return "list item" if "selectable" in n.states else "image"
        if n.kind == "table row":
            return "list item" if n.states & {"selectable", "focusable"} and not any(kid.kind == "table cell" for kid in n.kids) else ""
        if n.kind in ("drawing area", "canvas", "panel", "chart", "embedded", "unknown"):
            return "group" if not n.kids and n.name else ""
        return SAME.get(n.kind, "")

    def writing(self, n):
        """The kind of a text box: one line, many lines, or the page that the whole window is about."""
        if "multi line" not in n.states and ("single line" in n.states or n.box[3] <= 42 * self.scale):
            return "field"
        return "document" if n.box[2] * n.box[3] >= 0.4 * self.size[2] * self.size[3] else "text area"

    # Labels ----------------------------------------------------------------------------------------------------------------------

    def label(self, things):
        """A box without a name is called what is written beside or above it. A label that says nothing new is left out."""
        used = set()
        for t in [t for t in things if t.role in ("choice", "slider", "check box", "radio button") or t.role in WRITING]:
            near = [(self.far(t, x), i) for i, x in enumerate(things) if x.role == "text" and len(x.name) <= 80 and not x.value and i not in used]
            near = [(far, i) for far, i in near if far < 300 * self.scale and not any(
                o is not t and o.role != "text" and is_between(things[i].box, o.box, t.box) for o in things)]
            name = bare(things[min(near)[1]].name) if near else ""
            if not t.name and name:
                t.name, t.given = name, True
            if name and t.name == name:
                used.add(min(near)[1])
            t.name = t.name or short(clean(t.node.about), 200)
        things[:] = [t for i, t in enumerate(things) if i not in used]

    def far(self, t, text):
        """How far a text is from a box when it can be its label; a large number when it cannot."""
        (x, y, w, h), (left, top, wide, high) = t.box, text.box
        if y < top + high // 2 < y + h:
            if left >= x + w - 2 and t.role in ("check box", "radio button"):
                return left - x - w
            if left + wide <= x + 4:
                return max(0, x - left - wide)
        above = top + high <= y + 4 and y - top - high < 24 * self.scale and abs(left - x) < 24 * self.scale
        return max(0, y - top - high) if above else 1e9


def area(box):
    return box[2] * box[3]


def canvases(node, clip, window, plain):
    """The places in which a person draws, places or moves things: [(node, the part of the window in which it can be seen)]. The innermost one counts,
    because around the sheet of a paint program there is often a ground. A place with controls in it is none, and what does not say that it is a
    drawing has to be a good part of the window and to show something."""
    found = []
    for kid in node.kids:
        seen = clip if kid.kind == "page tab" else meet(kid.box, clip)      # for GTK 3 a page lies in its tab, which is much smaller
        if seen[2] < SMALLEST[0] or seen[3] < SMALLEST[1] or kid.kind in LEAVES - {"image"} | TABLES | ENTRIES:
            continue
        inner = canvases(kid, seen, window, plain)
        if not inner and kid.kind in SHEETS | PAINTED and (kid.kind == "document presentation" or is_bare(kid)):
            if kid.kind in SHEETS or not kid.web and not kid.text and area(seen) >= area(window) / 5 and not plain(seen):
                inner = [(kid, clip)]
        found += inner
    return found


def is_bare(node):
    """Whether no control and no text is in it. A list without entries often has no size."""
    return (all(kid.kind in SHEETS | PAINTED | SKIPPED and is_bare(kid) for kid in node.kids)
            and not any(kid.kind in TABLES and shows(kid) for kid in node.raw))


def uncover(node, title, drawn):
    """GTK 4 goes on telling of pages that others have replaced, at the place where they were. Of several that lie on one another only one stays:
    the one with the keyboard, the one whose tab gives the window its title, or the one of whose texts most are really there: `drawn` tells that."""
    left = [kid for kid in node.kids if kid.kids]
    tabs = sorted((one for one in node.top().every() if one.kind == "page tab"), key=lambda tab: tab.box) if len(left) > 1 else []
    while left:
        pile = [left[0], *(kid for kid in left[1:] if lies_on(kid.box, left[0].box))]
        if len(pile) > 1:
            named = [tab.name != "" and tab.name in title for tab in tabs]
            best = next((page for page in pile if any("focused" in one.states for one in page.every())), None)
            if not best and len(named) == len(pile) and sum(named) == 1:
                best = pile[named.index(True)]
            best = best or max(reversed(pile), key=drawn)
            node.kids = [kid for kid in node.kids if kid is best or kid not in pile]
        left = [kid for kid in left if kid not in pile]
    for kid in node.kids:
        uncover(kid, title, drawn)


def lies_on(a, b):
    """Whether two boxes begin at the same corner and are about as large."""
    return abs(a[0] - b[0]) < 4 and abs(a[1] - b[1]) < 4 and all(min(a[i], b[i]) > 0.6 * max(a[i], b[i]) for i in (2, 3))


def content(cell):
    """What a cell says. One of a spreadsheet is called B2, and that is not what it says."""
    text = clean(flat(cell.text or ""))
    return text if cell.text is not None and "editable" in cell.states else text or caption(cell.name) or " ".join(captions(cell))


def is_filled_in(cell):
    """A cell of a spreadsheet is like a field: the heading or its own name, such as B2, is what it is called, and what is in it is its value.
    Other cells are called after what is in them."""
    return "editable" in cell.states and not cell.web


def is_tick(cell):
    """A cell that is a box to tick. It says so only by what it does not say: every cell with a text calls itself a line."""
    return cell.kind == "table cell" and not cell.web and not cell.kids and not content(cell) and not cell.states & {"single line", "editable"}


def prose(node):
    """A whole page as text. Where a text has a gap, one of the things in it belongs."""
    own, kids = node.text or "", node.raw
    if words(own.replace("\ufffc", "")):
        kids = [kid for kid in kids if kid.kind != "static"]        # some also list the pieces of their text
        if "\ufffc" not in own:
            return own
    if "\ufffc" not in own:
        return "\n".join(filter(None, map(prose, kids))) or own or node.name
    parts, told = iter(kids), []
    for piece_ in re.split("(\ufffc)", own):
        kid = next(parts, None) if piece_ == "\ufffc" else None
        text = prose(kid) if kid else piece_.replace("\ufffc", "")
        told.append(text if not kid or kid.kind in INLINE else f"\n{text}\n")
    return re.sub(r"\s*\n\s*\n\s*", "\n\n", "".join(told)).strip("\n")


def is_between(a, other, b):
    place = middle(other)
    return inside(place, join([a, b])) and not inside(place, a) and not inside(place, b)


def comes_before(a, b):
    """Whether the eye reaches the first box before the second: it goes by rows."""
    together = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return a[0] < b[0] if together > min(a[3], b[3]) / 2 else a[1] < b[1]


def in_rows(nodes):
    """Programs list their controls in the order in which they were made."""
    if len(nodes) > 200:
        return nodes
    placed = []
    for n in nodes:
        at = len(placed)
        while at and comes_before(n.box, placed[at - 1].box):
            at -= 1
        placed.insert(at, n)
    return placed


def rows(cells):
    """The cells of a table line by line, each from left to right."""
    lines = []
    for cell in sorted(cells, key=lambda cell: cell.box[1]):
        if lines and cell.box[1] - lines[-1][0].box[1] < max(2, lines[-1][0].box[3] / 2):
            lines[-1].append(cell)
        else:
            lines.append([cell])
    return [sorted(line, key=lambda cell: cell.box[0]) for line in lines]

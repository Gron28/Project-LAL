"""A browser window shows two things: the page, and the browser around it. People speak of the page.

Which window is a browser, which of its controls belong to the page, and what the page is called without what the browser adds to its title:
everybody else asks here. No web site is known here by name.
"""
from __future__ import annotations

from dataclasses import replace
import re

from .basics import PRESSABLE, plain

# Windows tells the file name of a program, Linux the name that its owner sees: “Firefox Web Browser”, “Navegador web Firefox”, and “Web” in GNOME.
BROWSERS = re.compile(r"(?<!\w)(?:chrome|chromium\S*|google-chrome\S*|msedge|edge|microsoft-edge\S*|firefox\S*|brave\S*|opera|vivaldi\S*|safari|"
                      r"epiphany|librewolf|zen|arc|iexplore|waterfox|falkon|floorp|qutebrowser|tor browser|navegador tor)(?!\w)")
# The field for addresses, which also hands words to a search engine.
BAR = re.compile(r"(?<![\w'])(?:address(?: and search)? bar|(?:search|enter|type)\b.*\baddress|barra de direcciones.*|"
                 r"(?:buscar|introduc\w+)\b.*\bdireccion|adress\w*leiste|adress- und suchleiste|adresszeile|barre d'adresse.*|"
                 r"barra (?:de endereco|degli indirizzi).*)(?!\w)")
# What a browser writes behind the title of a page: how many more are open, the profile, its own name.
NAME = re.compile(r"\s*[-–—:]\s*(?:microsoft\W*edge|google chrome|chromium|mozilla firefox|firefox|brave|opera|vivaldi|safari)\b[^-–—:]*$", re.I)
MORE = re.compile(r"\s(?:and|y) (?:\d+ )?(?:more (?:pages?|tabs?)|(?:páginas?|pestañas?) más|más)$", re.I)


def browser(window):
    app = plain(window.app).removesuffix(".exe") if window else ""
    return bool(BROWSERS.search(app) or app == "web")


def title(window):
    """What the owner calls a window: for a browser the title of its page."""
    whole = window.title or window.app
    if not browser(window) or not (end := NAME.search(whole)):
        return whole
    rest = whole[:end.start()]
    if "edge" in end[0].lower() and (profile := list(re.finditer(r"\s[-–—]\s", rest))):
        rest = rest[:profile[-1].start()]
    return MORE.sub("", rest).strip() or whole


def bar(view):
    """The field for the address, or None: in a window without one, all of it is the page."""
    return next((e for e in view.elements if e.role == "field" and "web" not in e.states and BAR.search(plain(e.name))), None)


def frame(view):
    """The keys of what the browser shows in every page: its tabs, its bars and the buttons of the window."""
    field = bar(view)
    under = field.box[1] + field.box[3] if field else None
    tabs = {e.name for e in view.elements if e.role == "tab" and "web" not in e.states} if field else ()
    return {e.key for e in view.elements if "web" not in e.states and (
        e.place == "title bar" or field and (e.box[1] < under or e.role == "tab" or e.place in tabs))}


def on(view):
    """The controls of the page itself, without the bookmarks, the notices and the panes of the browser. In any other program, all controls."""
    if not browser(view.front):
        return view.elements
    around = frame(view)
    opened = {e.name for e in view.elements if "web" in e.states and "expanded" in e.states}       # the list of a page opens in a window of its own
    told = opened or any("web" in e.states for e in view.elements)
    return [e for e in view.elements if ("web" in e.states or e.place in opened if told else e.key not in around)]


def tidy(view):
    """The same view, in which nothing stands in “Shop - Microsoft Edge” any more, and in which of ten buttons “Add to basket” each stands in the
    thing it belongs to: “Blue lamp”."""
    if not browser(view.front):
        return view
    whole, names, inside = title(view.front), {}, {e.key for e in on(view)}
    places = lambda e: "" if e.key in inside and (NAME.search(e.place) or whole and e.place.startswith(whole)) else e.place
    for n, e in enumerate(view.elements):
        if e.key in inside and e.name and not places(e):
            names.setdefault((e.role, e.name), []).append(n)
    owners = {}
    for (role, _), there in names.items():
        if role in PRESSABLE and 1 < len(there):
            owners.update(_owners(view.elements, there, names, inside))
    return replace(view, elements=[replace(e, place=owners.get(n, places(e))) for n, e in enumerate(view.elements)])


def _owners(elements, there, names, inside):
    """For equal controls, the first text or link between one and the next, which is what a card, a row or a comment begins with. It stands before its
    button or behind it: on the side that is nearer."""
    title = lambda n: elements[n].role in ("link", "text", "cell") and elements[n].key in inside and re.search(r"[^\W\d_]{2}|\d", elements[n].name) \
        and len(names.get((elements[n].role, elements[n].name), ())) < len(there)
    between = [next((n for n in range(a + 1, b) if title(n)), None) for a, b in zip(there, there[1:])]
    if None in between:
        return {}
    gap = lambda a, b: sum(max(0, max(a[i], b[i]) - min(a[i] + a[i + 2], b[i] + b[i + 2])) for i in (0, 1))
    before = sum(gap(elements[n].box, elements[b].box) < gap(elements[n].box, elements[a].box) for n, a, b in zip(between, there, there[1:]))
    if 2 * before > len(between):
        far = there[1] - between[0]             # the first one stands as far behind its text as the second one
        role = elements[between[0]].role
        first = next((n for n in (there[0] - far, *range(there[0] - 1, -1, -1)) if n >= 0 and title(n) and elements[n].role == role), None)
        own = zip(there, [first, *between])
    else:
        last = next((n for n in range(there[-1] + 1, len(elements)) if title(n)), None)
        own = zip(there, [*between, last])
    return {n: elements[text].name for n, text in own if text is not None}

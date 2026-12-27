"""What programs tell about their windows, over the accessibility bus.

Each question is a message to the program, and it answers when it has time. So hundreds are on their way at once, and all of them end at one
point in time: a program that hangs costs no more than that. The questions are the ones that at-spi2-core describes in its xml folder.
"""
from collections import deque
from functools import lru_cache
import re
import threading
import time

from gi.repository import Gio, GLib

from base import EMPTY, Refused, clean, log
import read
from read import Node

A11Y = "org.a11y.atspi."
MOST = 300                      # questions on their way at the same time
SCREEN, WINDOW = 0, 1           # what places are counted from
PLAIN = Gio.DBusCallFlags.NONE
ROOT, NOWHERE = "/org/a11y/atspi/accessible/root", "/org/a11y/atspi/null"
# These do what they are asked to before they answer. When that opens a dialog, they answer nobody until it is closed.
HOLD_ON = re.compile(r"gtk [23]|gail|vcl|j2se", re.I)
KNOWS = re.compile(r"gtk [23]|gail|qt|vcl|j2se", re.I)         # these know where they are on the screen
opening, connections = threading.Lock(), {}
processes, kits = {}, {}        # which process a name on the bus belongs to; what its program is made with, such as “gtk 3.24.41”


# The two buses ---------------------------------------------------------------------------------------------------------------

def session():
    """The bus of the desktop, where the accessibility service can be found and switched on."""
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def connection():
    """The bus on which programs describe themselves."""
    with opening:
        if "bus" not in connections or connections["bus"].is_closed():
            address = session().call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress", None, None, PLAIN, 5000, None).unpack()[0]
            flags = Gio.DBusConnectionFlags
            wanted = flags.AUTHENTICATION_CLIENT | flags.MESSAGE_BUS_CONNECTION
            connections["bus"] = Gio.DBusConnection.new_for_address_sync(address, wanted, None, None)
        return connections["bus"]


def switched_on(on=None):
    """Whether programs are asked to describe themselves; `on` changes it. Many look at this while they run, others only when they start."""
    place = "org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties"
    name = "org.a11y.Status", "IsEnabled"
    if on is not None:
        session().call_sync(*place, "Set", GLib.Variant("(ssv)", (*name, GLib.Variant("b", on))), None, PLAIN, 5000, None)
        return on
    return bool(session().call_sync(*place, "Get", GLib.Variant("(ss)", name), None, PLAIN, 5000, None).unpack()[0])


# Questions -------------------------------------------------------------------------------------------------------------------

@lru_cache(None)
def _property(face, name):
    return GLib.Variant("(ss)", (A11Y + face, name))


@lru_cache(256)
def _values(form, *values):
    return GLib.Variant(form, values)


def tells(node, face, name):
    """The question for a property."""
    return node.bus, node.path, "org.freedesktop.DBus.Properties", "Get", _property(face, name)


def asks(node, face, method, form="", *values):
    return node.bus, node.path, A11Y + face, method, _values(form, *values) if form else None


class Talk:
    """Questions that are on their way at the same time. It belongs to the thread that made it."""

    def __init__(self, seconds):
        self.until, self.late = time.monotonic() + seconds, False
        self.bus, self.context = connection(), GLib.MainContext.new()
        self.ready, self.waiting, self.open = deque(), deque(), 0

    def begin(self, work):
        """A piece of work: a generator that gives lists of questions and gets lists of answers, None where there was none."""
        self.ready.append((work, None))

    def run(self):
        """Until all work is done, or the time is up."""
        self.context.push_thread_default()
        try:
            while self.ready or self.waiting or self.open:
                while self.ready:
                    self._go_on(*self.ready.popleft())
                while self.waiting and self.open < MOST:
                    self._send(*self.waiting.popleft())
                if self.open and not self.ready:
                    self.context.iteration(True)
        finally:
            self.context.pop_thread_default()

    def _go_on(self, work, answers):
        try:
            questions = work.send(answers)
        except StopIteration:
            return
        round_ = [work, [None] * len(questions), sum(map(bool, questions))]
        if not round_[2]:
            self.ready.append((work, round_[1]))
        self.waiting.extend((question, round_, i) for i, question in enumerate(questions) if question)

    def _send(self, question, round_, i):
        left = int(1000 * (self.until - time.monotonic()))
        self.open += 1
        if left <= 0 or not question[0]:        # GTK 4 names some controls without an address, and GLib never calls back for these
            self.late |= left <= 0
            self._note(None, round_, i)
        else:
            self.bus.call(*question, None, Gio.DBusCallFlags.NO_AUTO_START, left, None, self._got, (round_, i))

    def _got(self, bus, result, about):
        answer = None
        try:
            answer = bus.call_finish(result).unpack()
            answer = answer[0] if len(answer) == 1 else answer
        except GLib.Error as error:         # it is gone, it does not offer this, or it did not answer in time
            self.late |= error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT)
        finally:
            self._note(answer, *about)

    def _note(self, answer, round_, i):
        self.open -= 1
        round_[1][i] = answer
        round_[2] -= 1
        if not round_[2]:
            self.ready.append((round_[0], round_[1]))


def ask(*questions, seconds=1.0):
    """The answers to a few questions, None where there was none in time."""
    return answers(list(questions), seconds)[0]


def answers(questions, seconds):
    """The answers, and whether all came in time."""
    found, talk = [], Talk(seconds)

    def work():
        found.extend((yield questions))
    talk.begin(work())
    talk.run()
    return found, not talk.late


def do(node, face, method, form="", *values, seconds=1.5):
    """Lets the program do something. True, False, or None when it is still busy with it: a press that opens a dialog is sometimes only
    answered when the dialog is closed again."""
    (done,), timely = answers([asks(node, face, method, form, *values)], seconds)
    if done is None:
        return False if timely else None
    return bool(done)


def put(node, face, name, form, value, seconds=1.5):
    """Sets a property. False when the program does not take it."""
    question = node.bus, node.path, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (A11Y + face, name, GLib.Variant(form, value)))
    try:
        connection().call_sync(*question, None, PLAIN, int(seconds * 1000), None)
        return True
    except GLib.Error as error:
        return error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT)


# Programs and their windows --------------------------------------------------------------------------------------------------

def programs():
    """Every program on the bus."""
    root = Node("org.a11y.atspi.Registry", ROOT)
    (found,), _ = answers([asks(root, "Accessible", "GetChildren")], 2)
    found = [Node(*ref) for ref in found or ()]
    fresh = list({program.bus for program in found} - set(processes))
    for name, number in zip(fresh, ask(*[("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID",
                                          _values("(s)", name)) for name in fresh]) if fresh else ()):
        processes[name] = number or 0
    return found


def kit(node):
    """What its program is made with, such as “gtk 3.24.41”."""
    if node.bus not in kits:
        told = ask(*[tells(Node(node.bus, ROOT), "Application", name) for name in ("ToolkitName", "Version")])
        kits[node.bus] = " ".join(str(part or "") for part in told)
    return kits[node.bus]


def holds_on(node):
    """Whether its program could be deaf for as long as a dialog is open, when it is asked to do something that opens one."""
    return bool(HOLD_ON.match(kit(node)))


def replies(pid, seconds):
    """Whether a program answers within this time. One that does not describe itself cannot be asked, and counts as well."""
    mine = [program for program in programs() if processes.get(program.bus) == pid] if pid else []
    return not mine or any(answers([asks(program, "Accessible", "GetRole")], seconds)[1] for program in mine)


class Places:
    """How the places that a program tells become places on the screen."""

    def __init__(self, kind=SCREEN, factor=1.0, left=0, top=0):
        self.kind, self.factor, self.left, self.top = kind, factor, left, top

    def box(self, told, shift=(0, 0)):
        if not told or told[0] < -2 ** 30 or told[1] < -2 ** 30:       # it is not on the screen
            return EMPTY
        x, y, w, h = (value * self.factor for value in told)
        return round(x + self.left + shift[0]), round(y + self.top + shift[1]), round(w), round(h)

    def told(self, x, y):
        """A place on the screen as the program counts it."""
        return round((x - self.left) / self.factor), round((y - self.top) / self.factor)


def fit(told_screen, told_window, client, seen, frame, knows=False):
    """The Places of a window, found out by comparing what its program says about it with what the X server says. Some programs do not know where
    their window is, and with big text some count in larger units. `knows`: this one is made with something that knows its place."""
    near = lambda a, b, most: all(abs(x - y) <= most for x, y in zip(a, b))
    ways = [(told_screen, SCREEN), (told_window, WINDOW)]
    # GTK 4 says of everything that it is at 0, 0. In a window that really is there, that looks right only for the window itself. The others count
    # from the corner of the menu for what is in a menu, so for them the place on the screen is better.
    for told, kind in ways[::-1] if told_screen and tuple(told_screen[:2]) == (0, 0) and not knows else ways:
        if not told or told[2] <= 0 or told[0] < -2 ** 30:
            continue
        for real in (seen, client, frame):
            for factor in dict.fromkeys((1.0, round(4 * real[2] / told[2]) / 4 or 1.0)):
                if not near([told[2] * factor, told[3] * factor], real[2:], 3 * factor):
                    continue
                if kind == WINDOW:
                    return Places(kind, factor, round(real[0] - told[0] * factor), round(real[1] - told[1] * factor))
                if near([told[0] * factor, told[1] * factor], real, 3 * factor):
                    return Places(kind, factor)
    return Places(WINDOW, 1.0, seen[0] - told_window[0], seen[1] - told_window[1]) if told_window and told_window[0] > -2 ** 30 else Places()


class Frame:
    """The window of a program as it describes it itself."""

    def __init__(self, node, places):
        self.node, self.places = node, places


def frames_of(pid):
    """The windows that a program tells about: (node, place on the screen, place in the window). When no program has this process, those of all:
    some run in a box of their own and do not know their number outside."""
    found, everyone = [], programs()
    talk = Talk(1.0)

    def visit(program):
        for ref in (yield [asks(program, "Accessible", "GetChildren")])[0] or ():
            talk.begin(look(Node(*ref)))

    def look(node):
        kind, states, node.name, screen, window = yield [
            asks(node, "Accessible", "GetRole"), asks(node, "Accessible", "GetState"), tells(node, "Accessible", "Name"),
            asks(node, "Component", "GetExtents", "(u)", SCREEN), asks(node, "Component", "GetExtents", "(u)", WINDOW)]
        if kind is not None and states:
            node.kind, node.states, node.name = read.kind(kind), read.states(*states), clean(node.name)
            found.append((node, screen, window))
    for program in [one for one in everyone if pid and processes.get(one.bus) == pid] or everyone:
        talk.begin(visit(program))
    talk.run()
    return found


def frame_of(window, title, pid, client, seen, frame, is_active):
    """The Frame that describes a window of the X server, or None when its program does not describe itself."""
    best, most = None, 2
    for node, screen, inner in frames_of(pid):
        if "defunct" in node.states or node.kind in ("tool tip", "notification"):
            continue
        places = fit(screen, inner, client, seen, frame, KNOWS.match(kit(node)))
        size = places.box(screen or inner)[2:]
        fits = any(abs(size[0] - box[2]) <= 4 and abs(size[1] - box[3]) <= 4 for box in (client, seen, frame))
        score = 4 * (node.name == title and title != "") + 3 * fits + ("showing" in node.states) + (is_active and "active" in node.states)
        if score > most:
            best, most = Frame(node, places), score
    return best


def menus_of(pid, boxes):
    """The open menus of a program that are windows of their own: [(node, Places)]. `boxes` is where the X server shows some."""
    found = []
    for node, screen, inner in frames_of(pid):
        if node.kind not in ("window", "menu", "popup menu", "combo box", "list", "list box", "dialog", "frame") or not read.shows(node):
            continue
        for box in boxes:
            places = fit(screen, inner, box, box, box, KNOWS.match(kit(node)))
            told = places.box(screen if places.kind == SCREEN else inner)
            if all(abs(a - b) <= 4 for a, b in zip(told, box)):
                found.append((node, places))
                break
    return found


# Reading a window --------------------------------------------------------------------------------------------------------------

class Visit:
    """Reads what can be seen in a window, as a tree of Nodes. `late` says that the time was not enough for all of it. `menus` is where the X server
    shows open menus, for programs that do not know it themselves."""

    def __init__(self, places, seconds, menus=()):
        self.places, self.talk, self.menus, self.found = places, Talk(seconds), menus, {}

    @property
    def late(self):
        return self.talk.late

    def read(self, *nodes):
        """Fills these nodes and what is inside them."""
        for node in nodes:
            self.talk.begin(self.look(node, node.shift, True))
        self.talk.run()
        for node in nodes:
            self.join(node)
        return nodes[0] if nodes else None

    def join(self, node):
        """Kids are added when all are there, because places are needed to tell what has no size."""
        for kid in node.raw:
            self.join(kid)
        kids, node.raw, node.kids = node.raw, [], []
        node.add(kids)

    def look(self, node, shift, wanted=False):
        number, states = yield [asks(node, "Accessible", "GetRole"), asks(node, "Accessible", "GetState")]
        if number is None or not states:
            return
        node.kind, node.states, node.shift = read.kind(number), read.states(*states), shift
        node.web = node.kind in read.WEB or bool(node.parent and node.parent.web)
        self.found[node.key] = node
        if not (read.shows(node) or wanted):
            return
        node.name, node.count, box = yield [tells(node, "Accessible", "Name"), tells(node, "Accessible", "ChildCount"),
                                            asks(node, "Component", "GetExtents", "(u)", self.places.kind)]
        node.name, node.count, node.box = node.name or "", node.count or 0, self.places.box(box, shift)
        if node.kind == "link" and not box and node.parent:
            yield from self.link(node, shift)
        over = node.parent.box if node.parent else EMPTY
        real = node.box
        if node.kind == "root pane" and node.box[2:] == over[2:]:
            real = over         # LibreOffice forgets how high the menu bar is
        elif self.menus:        # GTK 4 counts from the wrong corner in them
            real = next((box for box in self.menus if abs(box[2] - node.box[2]) < 3 and abs(box[3] - node.box[3]) < 3), node.box)
        shift, node.box = (shift[0] + real[0] - node.box[0], shift[1] + real[1] - node.box[1]), real
        self.talk.begin(self.details(node))
        if (node.count or node.kind == "table") and node.kind not in read.LEAVES:       # some sheets have more cells than can be counted
            refs = yield from self.kids(node, shift)
            for index, ref in refs:
                kid = Node(*ref)
                kid.parent, kid.index = node, index
                node.raw.append(kid)
                self.talk.begin(self.look(kid, shift))

    def link(self, node, shift):
        """In a label of GTK 3 it only knows from which letter to which it goes."""
        start, end = yield [tells(node, "Hyperlink", "StartIndex"), tells(node, "Hyperlink", "EndIndex")]
        name, box = yield [asks(node.parent, "Text", "GetText", "(ii)", start, end) if end else None,
                           asks(node.parent, "Text", "GetRangeExtents", "(iiu)", start, end, self.places.kind) if end else None]
        node.name, node.box = node.name or name or "", self.places.box(box, shift)

    def details(self, node):
        """What only some kinds of controls have."""
        if read.writes(node):
            count, caret = yield [tells(node, "Text", "CharacterCount"), tells(node, "Text", "CaretOffset")]
            if count is not None:
                start, end = read.piece(count, caret or 0, node)
                text = (yield [asks(node, "Text", "GetText", "(ii)", start, end)])[0] if count else ""
                node.text = ("…" if start else "") + (text or "") + ("…" if end < count else "")
        if read.counts(node):
            number = yield [tells(node, "Value", name) for name in ("CurrentValue", "MinimumValue", "MaximumValue")]
            node.number = tuple(number) if None not in number else None
        if read.is_labelled(node):
            relations = (yield [asks(node, "Accessible", "GetRelationSet")])[0] or ()
            labels = [Node(*ref) for sort, refs in relations if sort == 2 for ref in refs]
            names = yield [tells(label, "Accessible", "Name") for label in labels]
            if labels and not any(names):       # that of an entry in a menu of GTK 4 only has a text
                names = yield [asks(label, "Text", "GetText", "(ii)", 0, -1) for label in labels]
            node.label = " ".join(filter(None, names))
        if node.kind == "combo box":
            chosen = (yield [asks(node, "Selection", "GetSelectedChild", "(i)", 0)])[0]
            if chosen and chosen[1] != NOWHERE:
                node.chosen = clean((yield [tells(Node(*chosen), "Accessible", "Name")])[0])
        if read.is_nameless(node):
            node.about = (yield [tells(node, "Accessible", "Description")])[0] or ""

    def kids(self, node, shift):
        """[(position, reference)]"""
        if node.kind == "table":
            down, across = yield [tells(node, "Table", "NRows"), tells(node, "Table", "NColumns")]
            if (down or 0) * (across or 0) > 100000 and "manages descendants" in node.states:
                return (yield from self.sheet(node, shift, down, across))
        if not read.is_long(node):
            refs = (yield [asks(node, "Accessible", "GetChildren")])[0] or ()
            return list(enumerate(refs))
        return (yield from self.part(node, shift))

    def part(self, node, shift):
        """The entries of a long list that can be seen."""
        columns = max(1, (yield [tells(node, "Table", "NColumns")])[0] or 1) if node.kind in ("table", "tree table", "tree") else 0
        first, last = (yield from self.ends(node, shift)) or (yield from self.halves(node, shift, columns))
        rest = max(0, columns - 1)              # the other cells of these rows
        wanted = [*range(columns), *range(max(columns, first - rest), min(node.count, last + rest + 1))]
        refs = yield [asks(node, "Accessible", "GetChildAtIndex", "(i)", i) for i in wanted]
        return [(i, ref) for i, ref in zip(wanted, refs) if ref]

    def ends(self, node, shift):
        """The positions of the first and the last entry in view, or None. Programs with GTK 3 do not say where an entry is that is out of view, but
        they say which one lies at a place."""
        x, y, w, h = node.box
        far = [step for step in (3, 14, 25, 36, 47, 58) if step < h]
        places = [self.places.told(x + min(8, w // 2) - shift[0], down - shift[1]) for step in far for down in (y + step, y + h - step)]
        refs = yield [asks(node, "Component", "GetAccessibleAtPoint", "(iiu)", *place, self.places.kind) for place in places]
        refs = {tuple(ref) for ref in refs if ref and ref[0] and ref[1] not in (NOWHERE, node.path)}
        told = [i for i in (yield [asks(Node(*ref), "Accessible", "GetIndexInParent") for ref in refs]) if i is not None and 0 <= i < node.count]
        return (min(told), max(told)) if len(told) > 1 and max(told) - min(told) < 4000 else None

    def halves(self, node, shift, columns):
        """The same for programs that say where every entry is. They come in order, so halving finds the ends."""
        top, bottom = node.box[1], node.box[1] + node.box[3]

        def edge(low, high, passed):
            while low < high:
                middle = (low + high) // 2
                ref = (yield [asks(node, "Accessible", "GetChildAtIndex", "(i)", middle)])[0]
                told = (yield [asks(Node(*ref), "Component", "GetExtents", "(u)", self.places.kind)])[0] if ref else None
                box = self.places.box(told, shift)
                if passed(box):
                    high = middle
                else:
                    low = middle + 1
            return low
        first = yield from edge(columns, node.count, lambda box: box[3] and box[1] + box[3] > top)
        return first, (yield from edge(first, min(node.count, first + 4000), lambda box: box[3] and box[1] >= bottom)) - 1

    def sheet(self, node, shift, down, across):
        """Of a spreadsheet with its millions of cells: those in view that hold something, the empty ones beside and below them, and the one with
        the keyboard."""
        x, y = self.places.told(node.box[0] - shift[0] + 4, node.box[1] - shift[1] + 4)
        corner = (yield [asks(node, "Component", "GetAccessibleAtPoint", "(iiu)", x, y, self.places.kind)])[0]
        index = (yield [asks(Node(*corner), "Accessible", "GetIndexInParent")])[0] if corner and corner[1] != NOWHERE else 0
        top, left = yield [asks(node, "Table", name, "(i)", index or 0) for name in ("GetRowAtIndex", "GetColumnAtIndex")]
        top, left = max(0, top or 0), max(0, left or 0)
        cell = lambda row, column: asks(node, "Table", "GetAccessibleAt", "(ii)", top + row, left + column)

        def in_view(refs):
            """How many of these cells can be seen, up to the first that cannot."""
            states = yield [asks(Node(*ref), "Accessible", "GetState") for ref in refs if ref]
            return next((i for i, one in enumerate(states) if not one or "showing" not in read.states(*one)), len(states))
        columns = yield from in_view((yield [cell(0, i) for i in range(min(40, across - left))]))
        rows = yield from in_view((yield [cell(i, 0) for i in range(min(80, down - top))]))
        places = [(row, column) for row in range(rows) for column in range(columns)]
        refs = dict(zip(places, (yield [cell(*place) for place in places])))
        told = yield [question for ref in refs.values() for question in
                      ((tells(Node(*ref), "Text", "CharacterCount"), asks(Node(*ref), "Accessible", "GetState")) if ref else (None, None))]
        filled = {place for place, count in zip(places, told[::2]) if count}
        focused = {place for place, one in zip(places, told[1::2]) if one and "focused" in read.states(*one)}
        beside = {(row + a, column + b) for row, column in filled for a, b in ((0, 1), (1, 0))}
        wanted = [place for place in places if place in filled | beside | focused | {(0, 0)} and refs[place]]
        return [((top + row) * across + left + column, refs[row, column]) for row, column in wanted]


def twin(node, bus, path):
    """A Node for the same control, to ask it anew."""
    fresh = Node(bus, path)
    fresh.parent, fresh.index, fresh.shift = node.parent, node.index, node.shift
    return fresh


def again(node, places, seconds=1.2):
    """The same control as it is right now, with everything inside it, or None when it is gone. The cells of a table are made anew from time to
    time; one with the same name at the same position is the same."""
    fresh = twin(node, node.bus, node.path)
    visit = Visit(places, seconds)
    visit.read(fresh)
    if fresh.key not in visit.found and not visit.late and node.parent and node.kind in read.CELLS:
        ref, = ask(asks(node.parent, "Accessible", "GetChildAtIndex", "(i)", node.index))
        fresh = twin(node, *ref) if ref else fresh
        visit = Visit(places, seconds)
        visit.read(fresh)
        if fresh.name != node.name:
            return None
    if visit.late and not fresh.states:
        raise Refused("timeout", "The program does not answer.")
    return fresh if fresh.key in visit.found and "defunct" not in fresh.states else None


# A whole text ------------------------------------------------------------------------------------------------------------------

def whole(node, most, seconds=8.0):
    """The whole text of a control, also what is out of view; at most this many letters, in a terminal the last ones."""
    if node.kind in read.PAGES:
        talk, pages = Talk(seconds), [0]

        def visit(one):
            number, count, kids = yield [asks(one, "Accessible", "GetRole"), tells(one, "Text", "CharacterCount"),
                                         asks(one, "Accessible", "GetChildren")]
            one.kind = read.kind(number) if number is not None else "invalid"
            if one.kind == "password text":
                return
            if count:
                one.text = (yield [asks(one, "Text", "GetText", "(ii)", 0, min(count, most))])[0]
            elif not kids:
                one.name = (yield [tells(one, "Accessible", "Name")])[0] or ""
            for ref in kids or ():
                pages[0] += 1
                if pages[0] < 20000:
                    kid = Node(*ref)
                    one.raw.append(kid)
                    talk.begin(visit(kid))
        fresh = Node(node.bus, node.path)
        talk.begin(visit(fresh))
        talk.run()
        return read.prose(fresh)[:most]
    count, = ask(tells(node, "Text", "CharacterCount"))
    if not count:
        return node.name if count is None and node.kind not in read.ENTRIES else ""
    start = max(0, count - most) if node.kind == "terminal" else 0
    text, = ask(asks(node, "Text", "GetText", "(ii)", start, min(count, start + most)), seconds=seconds)
    if text is None:
        log("a text did not come in time")
    return text or ""

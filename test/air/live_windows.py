"""Tries the screen helper of Windows for real, on windows of its own. Every other program is on its list of things to leave alone.

    python test/air/live_windows.py                 every part
    python test/air/live_windows.py forms lists     only these parts
    python test/air/live_windows.py unseen          at any time: “paint”, “boards” and “mspaint” on a desktop that nobody sees

Small windows appear for a moment. It starts only when nobody has used the computer for a while, and ends as soon as somebody does. It
judges by what really happened to the practice window, not by what the helper says.
"""
import ctypes
from ctypes import wintypes
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from unittest import mock
import zlib

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[2] / "src")]
import practice  # noqa: E402
from practice import unseen  # noqa: E402
from air.basics import Window  # noqa: E402
from air.brain import Stopped  # noqa: E402
from air.desktop import windows  # noqa: E402
from air.desktop.link import Link  # noqa: E402
from air.desktop.port import Refused  # noqa: E402

FOLDER = Path(os.environ.get("AIR_LIVE") or Path(tempfile.gettempdir()) / "lal-air-live")
user, kernel, gdi = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.gdi32
for function in (user.GetAncestor, user.WindowFromPoint, user.GetDC, gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap):
    function.restype = ctypes.c_void_p
user.GetAncestor.argtypes = [ctypes.c_void_p, wintypes.UINT]
results = []
ours = {}       # the time of an input that this test made itself -> the time of the owner's last one before it


class Last(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


def last_input():
    last = Last(8, 0)
    user.GetLastInputInfo(ctypes.byref(last))
    return last.time


def idle():
    """Seconds since the owner's last input. What this test itself did in between does not count."""
    last = last_input()
    return ((kernel.GetTickCount() - ours.get(last, last)) & 0xFFFFFFFF) / 1000


def quiet(seconds=20, most=60):
    """Waits until the owner is away. Nothing is started while they work."""
    end = time.monotonic() + most
    while idle() < seconds:
        if time.monotonic() > end:
            print(f"The computer is in use (last input {idle():.0f} s ago), so nothing was started.")
            sys.exit(3)
        time.sleep(1)


def program(pid):
    handle = kernel.OpenProcess(0x1000, False, pid)
    path, size = ctypes.create_unicode_buffer(600), wintypes.DWORD(600)
    good = handle and kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
    kernel.CloseHandle(handle)
    return Path(path.value).stem.lower() if good else ""


def owner_of(window):
    """The number of the process that a window belongs to."""
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(wintypes.HWND(int(window or 0)), ctypes.byref(pid))
    return pid.value


def others(mine, allowed=()):
    """What the helper must leave alone: every other program that has a window, or that window when its program is one of ours."""
    found, own = set(), {program(pid) for pid in mine} | set(allowed)

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def each(window, _):
        pid = owner_of(window)
        if user.IsWindowVisible(window) and user.GetWindowTextLengthW(window) and pid not in mine:
            title = ctypes.create_unicode_buffer(300)
            user.GetWindowTextW(window, title, 300)
            name = program(pid)
            found.add(name if name and name not in own and name != "applicationframehost" else title.value)
        return True

    user.EnumWindows(each, 0)
    return sorted(found - {""})


class Bench:
    """A practice window with the helper on it. `polite`: the first input of the owner ends it, before anything else is pressed or typed."""

    def __init__(self, kind="forms", show=False, allowed=(), polite=True, filmed=False, **options):
        if not unseen.here():
            quiet()
        self.events, self.stop, self.polite = [], threading.Event(), polite
        self.before = ours.get(last_input(), last_input())
        self.process = practice.start(kind, **options) if kind else None
        self.id = str(practice.window(self.process)) if kind else ""
        FOLDER.mkdir(parents=True, exist_ok=True)
        self.log = FOLDER / "desk.log"
        self.log.unlink(missing_ok=True)
        program = film() if filmed else unseen.build(FOLDER) if unseen.here() else windows.build(FOLDER)
        self.link = Link([program, FOLDER], self.stop, avoid=others({self.process.pid} if kind else set(), allowed), show=show, log=self.log)
        self.link.start(self.heard)

    def heard(self, what):
        self.events.append(what)
        if self.polite:
            self.stop.set()

    def __enter__(self):
        if self.id:
            expect("comes to the front", self.link.bring(Window(self.id, "")), True)
        return self

    def __exit__(self, kind, *_):
        if kind:
            print(f"  in front was {program(owner_of(user.GetForegroundWindow()))}; the owner did {self.events[-6:]}")
        if not self.events:
            ours[last_input()] = self.before
        self.link.close()
        if self.process:
            practice.stop(self.process)
        written = self.log.read_text(encoding="utf-8", errors="replace") if self.log.exists() else ""
        expect("nothing unexpected in the log", written.strip()[:900], "")

    def look(self, **options):
        """What is in front, as long as it is ours. Nothing of another window is ever used or printed."""
        view = self.link.look(**options)
        if self.process and owner_of(view.front and view.front.id) != self.process.pid:
            raise LookupError("another window came to the front: " + (program(owner_of(view.front.id)) if view.front else "none"))
        return view

    def find(self, name, role="", place=""):
        view = self.look()
        found = [e for e in view.elements if e.name == name and role in ("", e.role) and place in ("", e.place)]
        if not found:
            raise LookupError(f"{role} {name} is not among: " + ", ".join(f"{e.role} {e.name}" for e in view.elements)[:1500])
        return found[0]

    def value(self, name, wanted, seconds=1.5):
        """What the window itself says, as soon as it is as expected."""
        return until(lambda: practice.state(self.process)["values"].get(name), wanted, seconds)

    def done(self, wanted, seconds=1.5):
        """The last line of its record."""
        return until(lambda: (practice.state(self.process)["log"] or [""])[-1], wanted, seconds)


def until(what, wanted, seconds):
    end = time.monotonic() + seconds
    while (got := what()) != wanted and time.monotonic() < end:
        time.sleep(0.02)
    return got


def expect(what, got, wanted=True):
    good = wanted(got) if callable(wanted) else got == wanted
    results.append((what, good))
    problem = "" if good else f": {str(got)[:700]!r}" + ("" if callable(wanted) else f" instead of {wanted!r}")
    print(("  ok     " if good else "  WRONG  ") + what + problem, flush=True)
    return good


def refusal(action):
    try:
        action()
    except Refused as error:
        return error.kind
    return "done"


# The parts ----------------------------------------------------------------------------------------------------------------------------


def forms():
    with Bench() as b:
        link, find = b.link, b.find
        began = time.perf_counter()
        view = b.look()
        expect("a first look takes less than two seconds", round(time.perf_counter() - began, 2), lambda s: s < 2)
        times = []
        for _ in range(5):
            began = time.perf_counter()
            b.look()
            times.append(time.perf_counter() - began)
        expect("later ones less than 0.3 seconds", round(min(times), 3), lambda s: s < 0.3)
        names = {(e.role, e.name) for e in view.elements}
        wanted = {("menu", "File"), ("tab", "General"), ("field", "Name"), ("field", "City"), ("password", "Password"), ("text area", "Notes"),
                  ("choice", "Size"), ("field", "Country"), ("number", "Amount"), ("slider", "Volume"), ("check box", "Newsletter"),
                  ("radio button", "Red"), ("button", "Save"), ("button", "Preferences"), ("link", "Help page")}
        expect("every control has its name and role", sorted(wanted - names), [])
        expect("the values are right", {e.name: e.value for e in view.elements if e.name in ("Size", "Amount", "Volume", "Order number")},
               {"Size": "Medium", "Amount": "3", "Volume": "40", "Order number": "A-1042"})
        states = ["disabled" in find("Delete").states, "checked" in find("Red").states, "readonly" in find("Order number").states]
        expect("states are known", states, [True, True, True])

        # The older toolkit of .NET answers a press only when all is over that it has started, so its buttons get a message.
        expect("a button is pressed", (link.press(find("Send")), b.done("pressed Send")), ("message", "pressed Send"))
        link.press(find("Save", place="Delivery"))
        expect("the right one of two buttons", b.done("pressed Save in Delivery"), "pressed Save in Delivery")
        link.press(find("Newsletter"))
        expect("a box is ticked", b.value("Newsletter", True), True)
        link.press(find("Green"))
        expect("a radio button is chosen", b.value("Colour", "Green"), "Green")
        expect("a disabled button is refused", refusal(lambda: link.press(find("Delete"))), "failed")
        link.press(find("Help page"))
        expect("a link is followed", b.done("pressed Help page"), "pressed Help page")

        link.put(find("Name"), "Ana Pérez")
        expect("a field is filled", b.value("Name", "Ana Pérez"), "Ana Pérez")
        expect("and read again", link.reread(find("Name")).value, "Ana Pérez")
        link.put(find("Notes"), "one\ntwo")
        expect("a text area with two lines", b.value("Notes", "one\ntwo"), "one\ntwo")
        expect("its text as a whole", link.text(find("Notes")), "one\ntwo")
        link.put(find("Amount"), "7")
        expect("a number is set", b.value("Amount", 7), 7)
        link.put(find("Volume"), "65")
        expect("a slider is set", b.value("Volume", 65), 65)
        expect("a number out of range is refused", refusal(lambda: link.put(find("Volume"), "300")), "failed")
        expect("a read-only field is refused", refusal(lambda: link.put(find("Order number"), "x")), "failed")
        link.press(find("Password"))
        link.type("geheim 1!")
        expect("a password is typed", b.value("Password", "geheim 1!"), "geheim 1!")
        expect("and never read", (link.reread(find("Password")).value, link.text(find("Password"))), ("", ""))

        link.press(find("City"))
        link.type("Córdoba – 😀 “x” [a] {b} \\ @ €")
        expect("letters of every kind are typed", b.value("City", "Córdoba – 😀 “x” [a] {b} \\ @ €"), "Córdoba – 😀 “x” [a] {b} \\ @ €")
        link.keys("ctrl+a")
        link.type("Lima")
        expect("a shortcut works", b.value("City", "Lima"), "Lima")
        link.keys("ctrl+s")
        expect("the shortcut of a menu", b.done("menu Save"), "menu Save")
        link.press(find("City"))
        link.keys("end")
        link.keys("backspace", times=2)
        expect("a key pressed twice", b.value("City", "Li"), "Li")

        link.press(find("Size"))
        link.settle()
        options = [e.name for e in b.look().elements if e.role == "list item"]
        expect("an opened list shows its choices", options, ["Small", "Medium", "Large", "Extra large"])
        link.press(find("Large", "list item"))
        expect("one is chosen", b.value("Size", "Large"), "Large")
        link.press(find("File"))
        link.settle()
        entries = [e.name for e in b.look().elements if e.role == "menu item"]
        expect("an open menu shows its entries", entries, ["New", "Open…", "Save", "Save as…", "Exit"])
        link.press(find("New", "menu item"))
        expect("an entry is pressed", b.done("menu New"), "menu New")
        for name, role in (("View", "menu"), ("Zoom", "menu item"), ("Large", "menu item")):
            link.press(find(name, role))
            link.settle()
        expect("an entry in a menu of a menu", b.done("menu Large"), "menu Large")

        view = b.look(picture=900)
        expect("a picture of the window", (view.picture[:2], max(view.size) <= 900, len(view.looks)), (b"\xff\xd8", True, 64 * 40))
        (FOLDER / "forms.jpg").write_bytes(view.picture)
        box = find("Cancel").box
        near = (box[0] - 100, box[1] - 100, box[2] + 200, box[3] + 200)
        part = b.look(picture=900, part=near)
        inside = lambda at, size, low, long: min(at + size, low + long) - max(at, low)
        shown = tuple(inside(near[i], near[i + 2], view.area[i], view.area[i + 2]) for i in (0, 1))
        expect("a picture of only a part of it", (part.picture[:2], tuple(part.size), part.area), (b"\xff\xd8", shown, view.area))
        (FOLDER / "part.jpg").write_bytes(part.picture)
        far = b.look(picture=900, part=(-9000, -9000, 100, 100))
        expect("a part that is not there gives the whole window", far.size, view.size)
        x, y, w, h = find("Cancel").box
        expect("the control under a place", (lambda e: e and (e.role, e.name))(link.under(x + w // 2, y + h // 2)), ("button", "Cancel"))
        link.press_at(x + w // 2, y + h // 2)
        expect("a place is pressed", b.done("pressed Cancel"), "pressed Cancel")


def lists():
    with Bench() as b:
        link, find = b.link, b.find
        link.press(find("Lists", "tab"))
        expect("another tab", b.value("Tab", "Lists"), "Lists")
        link.settle()
        view = b.look()
        cities = [e.name for e in view.elements if e.place == "Cities"]
        expect("only the visible part of a long list", cities[:3] == ["City 1", "City 2", "City 3"] and len(cities) < 20, True)
        expect("more than a name in a row", [e.value for e in view.elements if e.name == "budget.xlsx"], ["Spreadsheet, 31 KB"])
        link.press(find("City 4"))
        expect("an entry is chosen", b.value("Cities", "City 4"), "City 4")
        expect("a list moves down", link.scroll("down", 5, find("City 4")), True)
        link.settle()
        now = [e.name for e in b.look().elements if e.place == "Cities"]
        expect("and shows other entries", bool(now) and now[0] != "City 1", True)
        while link.scroll("up", 50, [e for e in b.look().elements if e.place == "Cities"][0]):
            pass
        expect("until its beginning", [e.name for e in b.look().elements if e.place == "Cities"][0], "City 1")
        link.press(find("report.txt"), times=2)
        expect("a double press opens", b.done("opened report.txt"), "opened report.txt")
        link.press(find("Work", "tree item"))
        expect("a folder of a tree is chosen", b.value("Folders", "Work"), "Work")
        link.keys("right")
        expect("and opened with a key", b.value("Work open", True), True)
        link.settle()
        expect("then its children are there", "Work letters" in [e.name for e in b.look().elements], True)
        link.press(find("Pictures", "check box"))
        expect("a box in a list is ticked", b.value("Options", ["Pictures"]), ["Pictures"])
        expect("a progress bar says how far", [e.value for e in b.look().elements if e.name == "Copying"], ["45 %"])


def table():
    with Bench() as b:
        link, find = b.link, b.find
        link.press(find("Table", "tab"))
        link.settle()
        cells = [(e.place, e.name, e.value) for e in b.look().elements if e.role == "cell"]
        expect("cells are known by row and heading", ("Pear", "Price", "2.40") in cells, True)
        price = next(e for e in b.look().elements if e.role == "cell" and e.place == "Pear" and e.name == "Price")
        try:
            how = link.put(price, "3.10")
        except Refused as error:
            how = error.kind
            link.press(price)
            link.type("3.10")
        link.keys("enter")
        changed = ["Apple|1.20|10", "Pear|3.10|3", "Plum|0.90|55"]
        expect(f"a cell is changed ({how})", b.value("Prices", changed), changed)


def drawing():
    with Bench() as b:
        link, find = b.link, b.find
        link.press(find("Drawing", "tab"))
        link.settle()
        x, y, w, h = b.look().front.box
        middle = (x + w // 2, y + h // 2)
        link.press_at(*middle)
        expect("a place without a control is pressed", b.done("", 0.5), lambda text: text.startswith("left "))
        link.drag(middle, (middle[0] + 150, middle[1] + 80))
        drawn = b.done("", 0.5).split()
        expect("a line is drawn with the pointer", drawn, lambda words: words[0] == "drawn" and int(words[3]) - int(words[1]) in range(147, 154))
        link.press_at(*middle, times=2)
        expect("a double press", b.done("", 0.5), lambda text: text.startswith(("double", "left")))
        link.press_at(*middle, button="right")
        link.settle()
        expect("the right button opens a menu", [e.name for e in b.look().elements if e.role == "menu item"], ["Clear drawing", "Copy drawing"])
        link.press(find("Copy drawing"))
        expect("and its entry works", b.done("menu Copy drawing"), "menu Copy drawing")
        home = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(home))
        link.press_at(*middle)
        after = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(after))
        expect("the pointer goes back to where it was", abs(home.x - after.x) + abs(home.y - after.y) < 4, True)


def circle(x, y, radius, points=72):
    """Around a place, back to where it began."""
    turns = [2 * math.pi * i / points for i in range(points + 1)]
    return [(round(x + radius * math.cos(turn)), round(y + radius * math.sin(turn))) for turn in turns]


def paint():
    """A small paint program: its sheet, its tools, and what the pointer really draws there."""
    with Bench("paint") as b:
        link, find = b.link, b.find

        def told(name):
            return practice.state(b.process)["values"][name]

        def lines(count):
            """What the program was told, as soon as that many lines are drawn."""
            until(lambda: len(told("Lines")), count, 2)
            return told("Lines")

        def near(got, wanted, by=3):
            return bool(got) and all(abs(p - q) <= by for p, q in zip(got, wanted))

        found = [e for e in b.look().elements if e.role == "canvas"]
        expect("the sheet is the only canvas, with the name that the program gives it", [e.name for e in found], ["Using Pencil tool on Canvas"])
        sheet = found[0]
        expect("and at its place", list(sheet.box), told("Sheet"))
        x, y, w, h = sheet.box
        middle = (x + w // 2, y + h // 2)

        times = []
        for _ in range(4):
            began = time.perf_counter()
            before = link.snap(sheet.box)
            times.append(time.perf_counter() - began)
        expect("an empty sheet is plain and white", (set(before.busy), set(before.mean), len(before.busy)), ({0}, {255}, 48 * 32))
        expect(f"looking at {w} x {h} pixels took {[round(t * 1000) for t in times]} ms", min(times), lambda t: t < 0.1)
        expect("nothing has changed yet", (lambda c: (c.box, c.share, c.points))(link.differ(before, [middle])), (None, 0, (False,)))

        ring = circle(*middle, 159)
        began = time.perf_counter()
        expect("a circle is drawn with the pencil", link.stroke([ring]), 1)
        took = time.perf_counter() - began
        line = lines(1)[0]
        places = [tuple(p[:2]) for p in line["places"]]
        expect("it begins and ends where it should", (places[0], places[-1]), (ring[0], ring[-1]))
        astray = max(abs(math.dist(place, middle) - 159) for place in places)
        expect("the program saw its places, all of them on the circle", (len(places) > 60, astray < 2.5), (True, True))
        if unseen.here():
            expect("in steps of 8 pixels at most", max(math.dist(p, q) for p, q in zip(places, places[1:])), lambda far: far <= 8)
        expect(f"1000 pixels took {took:.2f} s", took, lambda s: 0.5 < s < 1.5)
        change = link.differ(before, [*ring, middle, (x + 5, y + 5)])
        expect("what changed is what the sheet shows", near(change.box, told("Ink")), True)
        expect("there is a line at every place of the circle, and none in its middle", change.points, (True,) * len(ring) + (False, False))
        expect("little of the sheet changed", 0.001 < change.share < 0.05, True)
        after = link.snap(sheet.box)
        both = [bool(c) == bool(m) for c, m in zip(change.cells, after.busy)]
        expect("the cells of the circle, and no others", (both.count(False) < 4, 40 < sum(map(bool, change.cells)) < 400), (True, True))

        link.press(find("Shapes"))
        link.settle()
        link.press(find("Oval", "menu item"))
        link.settle()
        now = next(e for e in b.look().elements if e.role == "canvas")
        expect("another tool, the same sheet", (now.name, now.key), ("Using Oval tool on Canvas", sheet.key))
        before = link.snap(sheet.box)
        expect("a round one with the key that keeps it round", link.stroke([[(x + 40, y + 40), (x + 200, y + 150)]], hold="shift"), 1)
        line = lines(2)[-1]
        expect("the program knew of the key", (line["tool"], line["shift"]), ("Oval", True))
        box = link.differ(before).box
        expect("it is as wide as it is high", bool(box) and abs(box[2] - box[3]) <= 2 and 105 <= box[2] <= 118, True)

        link.press(find("Line"))
        until(lambda: told("Tool"), "Line", 1)
        rays = [[middle, (middle[0] + 120, middle[1] + 90)], [middle, (middle[0] - 120, middle[1] + 90)], [middle]]
        expect("lines from the same place are no double click", (link.stroke(rays), len(lines(5))), (3, 5))

        before = link.snap(sheet.box)
        link.press(find("Faint"))
        b.done("pressed Faint")
        expect("a shade that nobody would notice is no change", link.differ(before).box, None)
        kept = [link.snap((x, y, 40, 30)) for _ in range(8)]
        expect("eight pictures are kept", (refusal(lambda: link.differ(kept[0])), refusal(lambda: link.differ(before))), ("done", "gone"))
        expect("a place outside is refused", refusal(lambda: link.snap((-900, -900, 50, 50))), "gone")

        # Stopping in the middle of a long line
        link.press(find("Pencil"))
        until(lambda: told("Tool"), "Pencil", 1)
        failed = []

        def draw():
            try:
                link.stroke([[(x + 20, y + 20 + 5 * i) if i % 2 else (x + w - 20, y + 20 + 5 * i) for i in range(20)]])
            except (Stopped, Refused) as error:
                failed.append((type(error).__name__, getattr(error, "kind", "")))
        thread = threading.Thread(target=draw)
        thread.start()
        time.sleep(0.6)
        began = time.monotonic()
        b.stop.set()
        thread.join(3)
        ended = time.monotonic() - began
        line = lines(6)[-1]
        expect("a stop ends a drawing", (failed, ended < 0.3), ([("Stopped", "")], True))
        expect("lets go of the button, and draws no further", (100 < len(line["places"]) < 1000, len(told("Lines"))), (True, 6))
        b.stop.clear()
        link.go()
        expect("and later it goes on", (link.stroke([[(x + 30, y + 200), (x + 90, y + 200)]]), len(lines(7))), (1, 7))

        if unseen.here():
            failed.clear()
            thread = threading.Thread(target=draw)
            thread.start()
            time.sleep(0.6)
            b.polite = False        # only the helper itself is to notice it
            unseen.take_mouse(FOLDER)
            thread.join(3)
            line = lines(8)[-1]
            expect("the owner's hand ends a drawing at once", (failed, 100 < len(line["places"]) < 1000), ([("Refused", "stopped")], True))
            expect("and it is told", b.events, ["mouse"])
            b.events.clear()

            failed.clear()          # there the highest window counts as the one in front
            thread = threading.Thread(target=draw)
            thread.start()
            time.sleep(0.2)
            other = practice.start("forms", at=(900, 500))
            try:
                thread.join(20)
                expect("another window in front ends it, too", (failed, len(lines(9))), ([("Refused", "moved")], 9))
                expect("and is not compared", refusal(lambda: link.differ(kept[-1])), "moved")
            finally:
                practice.stop(other)


def mspaint():
    """What the Paint of this computer tells, where nobody sees it. It takes no pretended mouse, so drawing there is left to live_paint.py."""
    if not unseen.here():
        return
    if "mspaint.exe" in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower():
        print("  Paint is open, so it was left alone")       # it could open the new window itself, on the screen of the owner
        return
    with Bench("", allowed=("mspaint",)) as b:
        link = b.link

        def sheets():
            return [(e.name, e.box) for e in link.look().elements if e.role == "canvas"]

        def press(name):
            link.press(next(e for e in link.look().elements if e.name == name))
            link.settle()
        nothing = subprocess.DEVNULL
        subprocess.Popen(["mspaint.exe"], stdin=nothing, stdout=nothing, stderr=nothing)
        until(lambda: bool(sheets()), True, 15)
        front = link.look().front
        try:
            if not expect("its sheet is told as the only canvas", len(sheets()), 1):
                return
            [(name, box)] = sheets()
            expect("with the tool in its name", name, lambda name: name.startswith("Using ") and name.endswith(" tool on Canvas"))
            if any(e.name == "Show toolbar" for e in link.look().elements):
                press("Show toolbar")
            for tool in ("Pencil", "Text"):         # the tool for texts brings a toolbar that floats above the sheet
                press(tool)
                wanted = [(f"Using {tool} tool on Canvas", box)]
                expect(f"also with the tool “{tool}”", until(sheets, wanted, 2), wanted)
            for there in (True, False):
                press("Shapes")
                expect(f"its button {'opens' if there else 'closes'} the shapes", "Oval" in [e.name for e in link.look().elements], there)
            expect("menus and toolbars are no windows of their own", [w.title for w in link.look().windows], [front.title])
        finally:
            if front:       # it was opened on this desktop, so it is ours
                subprocess.run(["taskkill", "/PID", str(owner_of(front.id)), "/F"], capture_output=True)


def boards():
    """A page with a board, a map and pictures. Only what somebody can draw on is a canvas."""
    with Bench("page", page=practice.HERE / "board.html") as b:
        link = b.link
        elements = b.look().elements
        found = [e for e in elements if e.role == "canvas"]
        expect("the board and the map are canvases, the larger one first", [e.box[2] > e.box[3] > 100 for e in found], [True, True])
        expect("pictures are pictures", [(e.role, e.name) for e in elements if e.name in ("Lamp", "Chair")], [("image", "Lamp"), ("link", "Chair")])
        expect("the buttons on the board are there", {"Pen", "Share"} <= {e.name for e in elements if e.role == "button"}, True)
        x, y, w, h = found[0].box
        before = link.snap(found[0].box)
        ring = circle(x + w // 2, y + h // 2, 100)
        link.stroke([ring])
        link.settle()
        change = link.differ(before, [*ring, (x + w // 2, y + h // 2)])
        expect("a circle is drawn on it", (sum(change.points[:-1]) > 65, change.points[-1]), (True, False))
        expect("the page was told of one line", "lines drawn: 1," in link.text(None), True)


def dialogs():
    with Bench() as b:
        link, find = b.link, b.find
        link.press(find("Dialogs", "tab"))
        link.settle()
        link.press(find("Show message"))
        link.settle()
        view = b.look()
        expect("a message is in front", (view.front.title, "The parcel is on its way." in [e.name for e in view.elements]), ("Delivery news", True))
        link.press(find("OK"))
        expect("and is closed", b.done("message closed"), "message closed")
        link.settle()
        link.press(find("Show message"), way="control")
        link.settle()
        expect("one that keeps its program busy is read all the same", "The parcel is on its way." in [e.name for e in b.look().elements], True)
        link.press(find("OK"))
        expect("and closed", until(lambda: practice.state(b.process)["log"].count("message closed"), 2, 2), 2)
        link.settle()
        link.press(find("Rename…"))
        link.settle()
        link.put(find("New name"), "letter.txt")
        link.keys("enter")
        expect("a dialog with a field", b.done("renamed to letter.txt"), "renamed to letter.txt")
        link.settle()
        began = time.monotonic()
        link.press(find("Hang for 6 seconds"))
        time.sleep(0.4)
        view = b.look()
        expect("a program that hangs is noticed", (bool(view.stuck), time.monotonic() - began < 5), (True, True))
        expect("and works again later", b.done("awake again", 8), "awake again")
        link.press(find("Work slowly"))
        expect("a slow answer is waited for", b.done("slow work done", 4), "slow work done")

        window = Window(b.id, "")
        link.arrange(window, "maximize")
        time.sleep(0.6)
        expect("a window is made large", b.look().front.box[2], lambda w: w > 1200)
        link.arrange(window, "restore")
        time.sleep(0.6)
        expect("and small again", b.look().front.box[2], lambda w: w < 1200)
        link.shut(window)
        expect("a window is closed", until(b.process.poll, 0, 3), 0)
        expect("what is gone is refused", refusal(lambda: link.shut(window)), "gone")


def wpf():
    with Bench("wpf") as b:
        link, find = b.link, b.find
        names = {(e.role, e.name) for e in b.look().elements}
        wanted = {("field", "Name"), ("field", "City"), ("password", "Password"), ("choice", "Size"), ("slider", "Volume"),
                  ("check box", "Dark mode"), ("radio button", "Red"),
                  ("button", "Send letter"), ("button", "Save"), ("list item", "Song 1"), ("menu", "File")}
        expect("every control has its name and role", sorted(wanted - names), [])
        link.put(find("Name"), "Ana")
        expect("a field is filled", b.value("Name", "Ana"), "Ana")
        link.press(find("Send letter"))
        expect("a button with a picture", b.done("pressed Send letter"), "pressed Send letter")
        link.press(find("Dark mode"))
        expect("a box is ticked", b.value("Dark mode", True), True)
        link.put(find("Volume"), "70")
        expect("a slider is set", b.value("Volume", 70), 70)
        link.press(find("Size"))
        link.settle()
        link.press(find("Large"))
        expect("a choice from a list", b.value("Size", "Large"), "Large")
        link.press(find("Song 3"))
        expect("an entry with a template", b.value("Songs", "Song 3"), "Song 3")
        link.scroll("down", 10, find("Song 3"))
        link.settle()
        expect("a list that is made while it moves", "Song 3" not in [e.name for e in b.look().elements], True)
        link.press(find("File"))
        link.settle()
        link.press(find("New"))
        expect("a menu", b.done("menu New"), "menu New")
        link.press(next(e for e in b.look().elements if e.name == "Letter" or "Dear Bob" in e.value))
        link.keys("ctrl+end")
        link.type(" hello")
        expect("a rich text is written on", b.value("Letter", "Dear Bob, hello"), "Dear Bob, hello")


def page():
    with Bench("page") as b:
        link, find = b.link, b.find
        view = b.look()
        names = {(e.role, e.name) for e in view.elements}
        wanted = {("link", "Home"), ("field", "Name"), ("field", "E-mail"), ("field", "City"), ("field", "Search the shop"),
                  ("password", "Password"), ("choice", "Size"), ("check box", "Newsletter"),
                  ("radio button", "Blue"), ("button", "Save"), ("button", "Print the page"), ("tab", "Map")}
        expect("every control has its name and role", sorted(wanted - names), [])
        sentence = "This page is for tests, see the help page for more. It has a second sentence."
        expect("a sentence with a link in it is one text", sentence in [e.name for e in view.elements], True)
        text = link.text(None)
        expect("the whole page, also below", ("Practice page" in text, "At the bottom" in text, "Prices" in text), (True, True, True))
        link.press(find("Name"))
        link.type("Ana")
        expect("a field is typed into", until(lambda: link.reread(find("Name")).value, "Ana", 1.5), "Ana")
        link.put(find("City"), "Lima")
        expect("a field is filled", until(lambda: link.reread(find("City")).value, "Lima", 1.5), "Lima")
        link.press(find("Newsletter"))
        expect("a box loses its tick", until(lambda: "checked" in link.reread(find("Newsletter")).states, False, 1.5), False)
        link.press(find("Save", place="Delivery"))
        expect("the right one of two buttons is pressed", until(lambda: link.text(None).count("pressed Save"), 1, 2), 1)
        record = link.text(None).split("What happened")[-1]
        told = ("name is Ana", "city is Lima", "newsletter is off", "pressed Save in Delivery")
        expect("the page was told of everything", [what for what in told if what not in record], [])
        moved = link.scroll("down", 10)
        link.settle()
        expect("the page moves", (moved, any(e.name == "Tall area" for e in b.look().elements)), (True, True))
        view = b.look(picture=800)
        (FOLDER / "page.jpg").write_bytes(view.picture)


def links():
    """A page with more on it than anybody can use. What a look leaves out has to be told, and it must not take long."""
    path, wanted = FOLDER / "links.html", 2000
    FOLDER.mkdir(parents=True, exist_ok=True)
    text = " ".join(f'<a href="#{n}">number {n}</a> and' for n in range(wanted))
    path.write_text(f"<!doctype html><html lang=en><title>Many links</title><h1>Many links</h1><p>{text} that is all</p></html>", encoding="utf-8")
    with Bench("page", page=path) as b:
        times = []
        for _ in range(4):
            began = time.perf_counter()
            view = b.look()
            times.append(round(time.perf_counter() - began, 2))
        found = [e.name for e in view.elements if e.role == "link"]
        expect(f"looks at {len(view.elements)} elements took {times} s", max(times), lambda s: s < 4)
        expect("the first links are there, in their order", found[:3], ["number 0", "number 1", "number 2"])
        expect("that there are more is told", (len(found) < wanted, view.cut), (True, True))
        began = time.perf_counter()
        text = b.link.text(None)
        expect("the whole text goes to its end", text.strip()[-11:], "that is all")
        expect("and is there soon", round(time.perf_counter() - began, 2), lambda s: s < 2)


def board():
    """Drawing over the screen, as the owner sees it."""
    with Bench(filmed=True) as b:
        link = b.link
        x, y, w, h = b.look().front.box
        sizes = link.measure([{"text": "Hello"}, {"text": "Hello, this is longer", "size": 20, "bold": True}])
        expect("texts are measured", sizes[1][0] > sizes[0][0] > 10 and sizes[1][1] > sizes[0][1] > 8, True)
        shapes = [{"kind": "box", "x": x + 50, "y": y + 90, "w": 300, "h": 80, "line": "#d92626", "width": 4},
                  {"kind": "text", "x": x + 60, "y": y + 100, "text": "Drawn by LAL Air", "size": 18, "color": "#d92626", "bold": True}]
        before = b.look(picture=1600)
        link.draw("test", shapes)
        time.sleep(0.4)
        picture = seen(b, (x + 40, y + 80, 320, 100))
        if picture:
            (FOLDER / "board.png").write_bytes(picture)
        expect("the owner sees it", colour(x + 200, y + 90), "#d92626")
        after = b.look(picture=1600)
        expect("a drawing never gets into our own look", sum(abs(p - q) > 5 for p, q in zip(before.looks, after.looks)) < 4, True)
        expect("and is still there afterwards", until(lambda: colour(x + 200, y + 90), "#d92626", 1), "#d92626")
        link.press(b.find("Save", place="Tools"))
        expect("a control below a drawing still works", b.done("pressed Save in Tools"), "pressed Save in Tools")
        link.wipe("test")
        expect("it goes when it is wiped", until(lambda: colour(x + 200, y + 90) == "#d92626", False, 1), False)
        picture = link.paint(shapes=[{"kind": "text", "x": 10, "y": 10, "text": "Hello", "size": 20}], size=(200, 60))
        expect("a drawing becomes a picture", picture[:4], b"\x89PNG")
        link.draw("short", shapes[:1], seconds=0.5)
        expect("one for a moment comes", until(lambda: colour(x + 200, y + 90), "#d92626", 0.4), "#d92626")
        expect("and goes by itself", until(lambda: colour(x + 200, y + 90) == "#d92626", False, 1.5), False)
    with Bench() as b:
        x, y, w, h = b.look().front.box
        b.link.draw("test", [{"kind": "box", "x": x + 50, "y": y + 90, "w": 300, "h": 80, "line": "#d92626", "width": 4}])
        time.sleep(0.3)
        expect("this Windows leaves drawings out of every picture", colour(x + 200, y + 90) != "#d92626", True)
        b.link.wipe()


def film():
    """The helper as it works on an older Windows, where drawings show in pictures. Only there a picture shows what the owner sees."""
    source = FOLDER / "filmed"
    shutil.rmtree(source, ignore_errors=True)
    shutil.copytree(windows.HERE, source, ignore=shutil.ignore_patterns("__pycache__"))
    code = (source / "draw.cs").read_text(encoding="utf-8")
    line = "Win.SetWindowDisplayAffinity(Handle, 0x11);"
    if line not in code:
        raise RuntimeError("draw.cs hides its windows from pictures in another way now.")
    (source / "draw.cs").write_text(code.replace(line, ""), encoding="utf-8")
    with mock.patch.object(windows, "HERE", source):
        return windows.build(source / "made")


def colour(x, y):
    """Of one place on the screen, such as “#d92626”."""
    user.SetThreadDpiAwarenessContext(wintypes.HANDLE(-4))      # in real pixels, whatever the scaling
    screen = wintypes.HDC(user.GetDC(None))
    value = gdi.GetPixel(screen, x, y)
    user.ReleaseDC(None, screen)
    return f"#{value & 255:02x}{value >> 8 & 255:02x}{value >> 16 & 255:02x}"


def seen(b, box):
    """A small part of the screen as the owner sees it, as a PNG. Nothing at all when any of it could belong to another window than ours."""
    def only_ours():
        points = [(x + w * i // 8, y + h * j // 4) for i in range(9) for j in range(5)]
        return all(owner_of(user.GetAncestor(user.WindowFromPoint(wintypes.POINT(*p)), 2)) == b.process.pid for p in points)

    user.SetThreadDpiAwarenessContext(wintypes.HANDLE(-4))
    x, y, w, h = box
    if not only_ours():
        return b""
    screen, pixels = wintypes.HDC(user.GetDC(None)), ctypes.create_string_buffer(w * h * 4)
    memory, bitmap = wintypes.HDC(gdi.CreateCompatibleDC(screen)), wintypes.HBITMAP(gdi.CreateCompatibleBitmap(screen, w, h))
    gdi.SelectObject(memory, bitmap)
    gdi.BitBlt(memory, 0, 0, w, h, screen, x, y, 0x00CC0020)
    header = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    gdi.GetDIBits(memory, bitmap, 0, h, pixels, ctypes.create_string_buffer(header, 40), 0)
    gdi.DeleteDC(memory)
    gdi.DeleteObject(bitmap)
    user.ReleaseDC(None, screen)
    if not only_ours():
        return b""
    rows = bytearray(w * h * 3)
    rows[0::3], rows[1::3], rows[2::3] = pixels.raw[2::4], pixels.raw[1::4], pixels.raw[0::4]
    rows = b"".join(b"\0" + rows[at:at + w * 3] for at in range(0, len(rows), w * 3))

    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    head = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b"")


def owner():
    """Somebody else's input: made by this program, so it does not carry the mark of the helper."""
    with Bench(polite=False) as b:
        link = b.link
        x, y, w, h = b.look().front.box
        time.sleep(0.3)
        b.events.clear()
        link.press_at(x + w // 2, y + 20)
        link.press(b.find("City"))
        link.type("quiet")
        time.sleep(0.3)
        expect("the helper's own input is not the owner's", b.events, [])
        expect("so nobody was active", link.idle() > 5, True)

        def say(kind, *numbers):
            user.keybd_event(numbers[0], 0, numbers[1], 0) if kind == "key" else user.mouse_event(*numbers)

        for _ in range(4):
            say("mouse", 1, 8, 0, 0, 0)
            time.sleep(0.02)
        expect("a moving mouse is noticed", until(lambda: "mouse" in b.events, True, 1), True)
        expect("and when it was", link.idle() < 2, True)
        for _ in range(4):
            say("mouse", 1, -8, 0, 0, 0)
        say("key", 0x10, 0)
        say("key", 0x10, 2)
        expect("a key is noticed", until(lambda: "keys" in b.events, True, 1), True)
        for _ in range(2):
            say("key", 0x1B, 0)
            say("key", 0x1B, 2)
            time.sleep(0.15)
        expect("Escape twice", until(lambda: ("escape" in b.events, "escape twice" in b.events), (True, True), 1), (True, True))

        # Stopping in the middle of a long text
        b.stop.clear()
        link.press(b.find("Notes"))
        failed = []
        def write():
            try:
                link.type("word " * 2000)
            except Exception as error:      # noqa: BLE001  Stopped, or a refusal
                failed.append(type(error).__name__)
        thread = threading.Thread(target=write)
        thread.start()
        time.sleep(0.6)
        began = ended = time.monotonic()
        b.stop.set()
        written = -1
        while time.monotonic() - ended < 0.4:       # the window tells when it got the last letter
            now = len(practice.state(b.process)["values"]["Notes"])
            if now != written:
                written, ended = now, time.monotonic()
        thread.join(3)
        expect("a stop ends typing", (failed, 20 < written < 5000), (["Stopped"], True))
        expect("within 0.1 seconds", round(ended - began, 3), lambda s: s < 0.1)
        b.stop.clear()
        link.go()
        link.press(b.find("Send"))
        expect("and later it goes on", b.done("pressed Send"), "pressed Send")


def programs():
    with Bench("", allowed=("calculatorapp", "calculator")) as b:
        link = b.link
        began = time.perf_counter()
        apps = link.apps()
        expect("installed programs are listed", (len(apps) > 10, round(time.perf_counter() - began, 1) < 15), (True, True))
        found = [a for a in apps if "calculator" in a.hint.split(", ")]
        if expect("the calculator is known by its use", len(found), 1):
            running = {w.id for w in link.look().windows}
            link.open(found[0])
            until(lambda: any(w.id not in running and w.front for w in link.look().windows), True, 10)
            link.settle(0.3, 3)
            view = link.look()
            if expect("it comes to the front", view.front.id not in running, True):
                for name in ("7", "×", "6", "="):
                    link.press(next(e for e in link.look().elements if e.role == "button" and NAMES.get(e.name.lower(), e.name) == name))
                link.settle()
                shown = " ".join(e.name + " " + e.value for e in link.look().elements if e.role == "text")
                expect("7 × 6 is 42", "42" in shown, True)
                link.shut(view.front)
                expect("and it is closed again", until(lambda: view.front.id in {w.id for w in link.look().windows}, False, 4), False)


NAMES = {"seven": "7", "siete": "7", "six": "6", "seis": "6", "multiply by": "×", "multiplicar por": "×", "multiplicar": "×",
         "equals": "=", "es igual a": "=", "igual a": "="}
PARTS = [forms, lists, table, drawing, paint, mspaint, dialogs, wpf, page, boards, links, board, owner, programs]


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")        # a console may not know every character of a name
    if sys.argv[1:2] == ["unseen"]:
        FOLDER.mkdir(parents=True, exist_ok=True)
        said, status = unseen.run([__file__, *(sys.argv[2:] or ["paint", "boards", "mspaint"])], 90, FOLDER)
        print(said, end="")
        sys.exit(status)
    chosen = [part for part in PARTS if part.__name__ in sys.argv[1:]] or PARTS
    for part in chosen:
        print(part.__name__, flush=True)
        try:
            part()
        except Stopped:
            print("The computer is in use again, so the rest was not tried.")
            sys.exit(3)
        except (LookupError, Refused, RuntimeError, StopIteration) as error:
            expect(f"{part.__name__} went through", f"{type(error).__name__}: {error}", "")
    wrong = [what for what, good in results if not good]
    print(f"{len(results) - len(wrong)} of {len(results)} right" + (": wrong are " + "; ".join(wrong) if wrong else ""))
    sys.exit(bool(wrong))

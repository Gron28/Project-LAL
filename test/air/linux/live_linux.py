"""Tries the screen helper of Linux for real, in a container that has a desktop of its own. Nothing of it is seen on this computer.

    docker build -t lal-air-linux test/air/linux
    docker run --rm --init --memory 1500m --network none -v "$PWD:/air:ro" lal-air-linux \\
        sh /air/test/air/linux/start.sh python3 /air/test/air/linux/live_linux.py

Names of parts after it try only these: forms lists table drawing papers paint large dialogs board bar call owner terminal editors qt programs.
With `-e COMPOSITOR=none` it is a desktop without a compositor. `call` leaves a picture of every state in a folder of /out, when one is mounted there.
It judges by what really happened to the practice windows, not by what the helper says. live_talk.py tries hearing, speaking and a whole call.

On a computer with an X11 desktop these parts can be tried without a container. They show small windows and use the real mouse and keyboard for about
a minute, so leave both alone meanwhile:  /usr/bin/python3 test/air/linux/live_linux.py forms lists table drawing dialogs
"""
import ctypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk                       # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "src")]
from air.basics import Window                       # noqa: E402
from air.desktop import linux                       # noqa: E402
from air.desktop.port import Refused                # noqa: E402

FOLDER = Path(os.environ.get("AIR_LIVE") or tempfile.mkdtemp(prefix="lal-air-live-"))
results = []


class Store(dict):
    data = lambda self, name: FOLDER


class Bench:
    """A practice window, or another program, with the helper on it."""

    def __init__(self, *command, show=False, ready=""):
        self.events, self.stop, self.state = [], threading.Event(), FOLDER / "state.json"
        self.state.unlink(missing_ok=True)
        command = command or ("/usr/bin/python3", HERE / "practice.py", self.state)
        self.process = subprocess.Popen([*map(str, command)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.log = FOLDER / "desk.log"
        self.log.unlink(missing_ok=True)
        self.link = linux.connect(Store(avoid=[]), self.stop)
        self.link.show = show
        self.link.start(self.events.append)
        self.id = until(lambda: self.window(ready), lambda window: window, 15)
        self.link.settle(0.3, 3)

    def window(self, title):
        front = self.link.look(limit=1).front
        return front.id if front and title in front.title else ""

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.link.close()
        self.process.terminate()
        self.process.wait(10)
        written = self.log.read_text(encoding="utf-8", errors="replace") if self.log.exists() else ""
        expect("nothing unexpected in the log", written.strip()[:1500], "")

    def look(self, **options):
        return self.link.look(**options)

    def find(self, name, role="", place=""):
        view = self.look()
        found = [e for e in view.elements if e.name == name and role in ("", e.role) and place in ("", e.place)]
        if not found:
            raise LookupError(f"{role} {name} is not among: " + "; ".join(f"{e.role} {e.name}" for e in view.elements)[:1500])
        return found[0]

    def told(self):
        try:
            return json.loads(self.state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"log": [""], "values": {}}

    def value(self, name, wanted, seconds=1.5):
        """What the window itself says, as soon as it is as expected."""
        return until(lambda: self.told()["values"].get(name), wanted, seconds)

    def done(self, wanted, seconds=1.5):
        """The last line of its record."""
        return until(lambda: (self.told()["log"] or [""])[-1], wanted, seconds)


def until(what, wanted, seconds):
    end, good = time.monotonic() + seconds, wanted if callable(wanted) else lambda got: got == wanted
    while not good(got := what()) and time.monotonic() < end:
        time.sleep(0.02)
    return got


def expect(what, got, wanted=True):
    good = bool(wanted(got)) if callable(wanted) else got == wanted
    results.append((what, good))
    problem = "" if good else f": {str(got)[:900]!r}" + ("" if callable(wanted) else f" instead of {wanted!r}")
    print(("  ok     " if good else "  WRONG  ") + what + problem, flush=True)
    return good


def refusal(action):
    try:
        action()
    except Refused as error:
        return error.kind
    return "done"


def colour(x, y):
    """Of one place on the screen as the owner sees it, such as “#d92626”."""
    found = Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), x, y, 1, 1).get_pixels()
    return "#" + found[:3].hex()


def pointer():
    return tuple(Gdk.Display.get_default().get_default_seat().get_pointer().get_position()[1:])


def times(name, link, *buttons):
    """How long the usual things take: the middle one of nine tries, in milliseconds."""
    def middle(what):
        took = []
        for i in range(9):
            began = time.perf_counter()
            what(i)
            took.append(1000 * (time.perf_counter() - began))
        return f"{sorted(took)[4]:.0f} ms"
    controls = len(link.look().elements)
    told = [f"a look at {controls} controls {middle(lambda _: link.look())}", f"with a picture {middle(lambda _: link.look(picture=900))}"]
    if buttons:         # two of them, because two presses at one place are kept apart
        told.append(f"a press {middle(lambda i: link.press(buttons[i % 2]))}")
    print(f"         {name}: {', '.join(told)}")


# The parts -----------------------------------------------------------------------------------------------------------------------------

def forms():
    with Bench(ready="Practice") as b:
        link, find = b.link, b.find
        began = time.perf_counter()
        view = b.look()
        expect("a look takes less than half a second", round(time.perf_counter() - began, 2), lambda s: s < 0.5)
        names = {(e.role, e.name) for e in view.elements}
        wanted = {("menu", "File"), ("menu", "View"), ("tab", "General"), ("field", "Name"), ("field", "City"), ("password", "Password"),
                  ("text area", "Notes"), ("choice", "Size"), ("field", "Country"), ("number", "Amount"), ("slider", "Volume"),
                  ("check box", "Newsletter"), ("check box", "Dark mode"), ("check box", "Bold"), ("radio button", "Red"), ("button", "Send"),
                  ("button", "Preferences"), ("button", "Help page"), ("link", "the terms"), ("button", "More"), ("field", "Address"),
                  ("text", "Please read the terms first.")}
        expect("every control has its name and role", sorted(wanted - names), [])
        expect("nothing is told twice", [e.name for e in view.elements if (e.role, e.name) in names and e.name in ("Name", "City", "Dark mode")],
               lambda told: len(told) == 3)
        saves = sorted(e.place for e in view.elements if e.name == "Save")
        expect("buttons with one name are told apart", saves, ["Delivery", "Payment", "Tools"])
        expect("the values are right", {e.name: e.value for e in view.elements if e.name in ("Size", "Amount", "Volume", "Order number")},
               {"Size": "Medium", "Amount": "3", "Volume": "40", "Order number": "A-1042"})
        states = ["disabled" in find("Delete").states, "checked" in find("Red").states, "readonly" in find("Order number").states]
        expect("states are known", states, [True, True, True])
        order = [e.name for e in view.elements if e.name in ("Name", "City", "Volume", "Send", "Cancel")]
        expect("they are in reading order", order, ["Name", "City", "Volume", "Send", "Cancel"])
        times("GTK 3", link, find("Cancel"), find("Preferences"))

        # With GTK 3 a press that opens a dialog would make the program deaf until that is closed, if it were asked for it.
        expect("a button is pressed", (link.press(find("Send")), b.done("pressed Send")), ("pointer", "pressed Send"))
        link.press(find("Save", place="Delivery"))
        expect("the right one of two buttons", b.done("pressed Save in Delivery"), "pressed Save in Delivery")
        link.press(find("Preferences"))
        expect("a button with only a picture", b.done("pressed Preferences"), "pressed Preferences")
        link.press(find("Newsletter"))
        expect("a box is ticked", b.value("Newsletter", True), True)
        link.press(find("Dark mode"))
        expect("a switch is turned", b.value("Dark mode", True), True)
        expect("and read again", "checked" in link.reread(find("Dark mode")).states, True)
        link.press(find("Green"))
        expect("a radio button is chosen", b.value("Colour", "Green"), "Green")
        expect("a disabled button is refused", refusal(lambda: link.press(find("Delete"))), "failed")
        link.press(find("Help page"))
        expect("a link is followed", b.done("pressed Help page"), "pressed Help page")
        link.press(find("the terms"))
        expect("a link in a text as well", b.done("link terms"), "link terms")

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
        link.put(find("Country"), "Chile")
        expect("a list that can be typed into", b.value("Country", "Chile"), "Chile")
        expect("a number out of range is refused", refusal(lambda: link.put(find("Volume"), "300")), "failed")
        expect("a read-only field is refused", refusal(lambda: link.put(find("Order number"), "x")), "failed")
        link.press(find("Password"))
        link.type("geheim 1!")
        expect("a password is typed", b.value("Password", "geheim 1!"), "geheim 1!")
        expect("and never read", (link.reread(find("Password")).value, link.text(find("Password"))), ("", ""))

        link.press(find("City"))
        words = "Córdoba – 😀 “x” [a] {b} \\ @ € ñ Ñ"
        link.type(words)
        expect("letters of every kind are typed", b.value("City", words), words)
        link.keys("ctrl+a")
        link.type("Lima")
        expect("a shortcut works", b.value("City", "Lima"), "Lima")
        link.keys("ctrl+s")
        expect("the shortcut of a menu", b.done("menu Save"), "menu Save")
        link.press(find("City"))
        link.keys("end")
        link.keys("backspace", times=2)
        expect("a key pressed twice", b.value("City", "Li"), "Li")
        long = "The quick brown fox jumps over the lazy dog. " * 12
        link.put(find("Notes"), "")
        link.press(find("Notes"))
        began = time.perf_counter()
        link.type(long)
        took = time.perf_counter() - began
        expect(f"a long text is typed whole ({len(long) / took:.0f} letters a second)", b.value("Notes", long, 3), long)

        link.press(find("Size"))
        link.settle()
        options = [e.name for e in b.look().elements if e.role == "list item"]
        expect("an opened list shows its choices", options, ["Small", "Medium", "Large", "Extra large"])
        link.press(find("Large", "list item"))
        expect("one is chosen", b.value("Size", "Large"), "Large")
        link.settle()
        expect("the list is closed and read again", find("Size").value, "Large")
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
        link.press(find("More"))
        link.settle()
        link.press(find("Move away", "menu item"))
        expect("the menu of a button", b.done("menu Move away"), "menu Move away")

        view = b.look(picture=900)
        expect("a picture of the window", (view.picture[:2], max(view.size) <= 900, len(view.looks)), (b"\xff\xd8", True, 64 * 40))
        (FOLDER / "forms.jpg").write_bytes(view.picture)
        x, y, w, h = find("Cancel").box
        expect("the control under a place", (lambda e: e and (e.role, e.name))(link.under(x + w // 2, y + h // 2)), ("button", "Cancel"))
        link.press_at(x + w // 2, y + h // 2)
        expect("a place is pressed", b.done("pressed Cancel"), "pressed Cancel")


def lists():
    with Bench(ready="Practice") as b:
        link, find = b.link, b.find
        link.press(find("Lists", "tab"))
        expect("another tab", b.value("Tab", "Lists"), "Lists")
        link.settle()
        began = time.perf_counter()
        view = b.look()
        expect("a list of 3000 is read quickly", round(time.perf_counter() - began, 2), lambda s: s < 0.7)
        cities = [e.name for e in view.elements if e.place == "Cities"]
        expect("only its visible part", cities[:3] == ["City 1", "City 2", "City 3"] and len(cities) < 20, True)
        expect("more than a name in a row", [e.value for e in view.elements if e.name == "Song 2"], ["3 minutes"])
        link.press(find("City 4"))
        expect("an entry is chosen", b.value("Cities", "City 4"), "City 4")
        expect("and says so", "selected" in link.reread(find("City 4")).states, True)
        expect("a list moves down", link.scroll("down", 5, find("City 4")), True)
        link.settle()
        now = [e.name for e in b.look().elements if e.place == "Cities"]
        expect("and shows other entries", bool(now) and now[0] != "City 1", True)
        while link.scroll("up", 50, [e for e in b.look().elements if e.place == "Cities"][0]):
            pass
        expect("until its beginning", [e.name for e in b.look().elements if e.place == "Cities"][0], "City 1")
        link.press(find("Song 3"))
        expect("a row with several texts", b.value("Songs", "Song 3"), "Song 3")
        link.press(find("report.txt"), times=2)
        expect("a double press opens", b.done("opened report.txt"), "opened report.txt")
        link.press(find("Work", "tree item"))
        expect("a folder of a tree is chosen", b.value("Folders", "Work"), "Work")
        link.keys("shift+right")
        expect("and opened with a key", b.value("Work open", True), True)
        link.settle()
        expect("then its children are there", "Work letters" in [e.name for e in b.look().elements], True)
        link.press(find("Pictures", "check box"))
        expect("a box in a list is ticked", b.value("Options", ["Pictures"]), ["Pictures"])
        expect("a progress bar says how far", [e.value for e in b.look().elements if e.name == "Copying"], ["45 %"])


def table():
    with Bench(ready="Practice") as b:
        link, find = b.link, b.find
        link.press(find("Table", "tab"))
        link.settle()
        cells = [(e.name, e.place) for e in b.look().elements if e.role == "cell"]
        wanted = [("Apple", "Fruit"), ("1.20", "Apple, Price"), ("10", "Apple, Stock"), ("Pear", "Fruit")]
        expect("cells are known by row and heading", cells[:4], wanted)
        changed = ["Apple|1.20|10", "Pear|3.10|3", "Plum|0.90|55"]
        how = link.put(find("2.40"), "3.10")
        expect(f"a cell is changed ({how})", b.value("Prices", changed), changed)
        expect("one that cannot be changed is refused", refusal(lambda: link.put(find("Plum"), "Fig")), "unsupported")
        expect("and stays as it is", b.told()["values"].get("Prices"), changed)
        expect("without opening anything", b.done("", 0.1), lambda text: not text.startswith("opened"))
        link.press(find("Plum"), times=2)
        expect("a row is opened", b.done("opened Plum"), "opened Plum")


def drawing():
    with Bench(ready="Practice") as b:
        link, find = b.link, b.find
        link.press(find("Drawing", "tab"))
        link.settle()
        x, y, w, h = b.look().front.box
        middle = (x + w // 2, y + h // 2)
        home = pointer()
        link.press_at(*middle)
        expect("a place without a control is pressed", b.done(lambda text: text.startswith("left ")), lambda text: text.startswith("left "))
        expect("the pointer goes back to where it was", pointer(), home)
        link.drag(middle, (middle[0] + 150, middle[1] + 80))
        drawn = b.done(lambda text: text.startswith("drawn")).split()
        expect("a line is drawn with the pointer", drawn, lambda words: words[0] == "drawn" and int(words[3]) - int(words[1]) in range(147, 154))
        link.press_at(*middle, times=2)
        expect("a double press", b.done(lambda text: text.startswith("double")), lambda text: text.startswith("double"))
        link.press_at(*middle, button="right")
        link.settle()
        expect("the right button opens a menu", [e.name for e in b.look().elements if e.role == "menu item"], ["Clear drawing", "Copy drawing"])
        link.press(find("Copy drawing"))
        expect("and its entry works", b.done("menu Copy drawing"), "menu Copy drawing")


def ring(middle, radius, count=60):
    return [(round(middle[0] + radius * math.cos(2 * math.pi * i / count)), round(middle[1] + radius * math.sin(2 * math.pi * i / count)))
            for i in range(count + 1)]


def draws(b, name, near=4):
    """Two circles on the drawing area of the window in front, judged by the pixels."""
    link = b.link
    paper = next((e for e in b.look().elements if e.role == "canvas"), None)
    if not expect(f"{name} has a drawing area", bool(paper), True):
        return print("   ", [(e.role, e.name, e.box) for e in b.look().elements][:60])
    x, y, w, h = paper.box
    size, began = min(w // 2, h) // 3, time.perf_counter()
    before = link.snap(paper.box)
    middle = time.perf_counter()
    same = link.differ(before)
    print(f"         a picture of {w} × {h} pixels takes {middle - began:.2f} s, comparing it {time.perf_counter() - middle:.2f} s")
    expect("nothing changes on it by itself", (same.box, same.share), (None, 0))
    circles = [ring((x + w // 4, y + h // 2), size), ring((x + 3 * w // 4, y + h // 2), size)]
    began = time.perf_counter()
    done = link.stroke(circles)
    took = time.perf_counter() - began
    link.settle()
    points = [point for circle in circles for point in circle]
    change = link.differ(before, points, near)
    print(f"         two circles of {2 * math.pi * size:.0f} pixels around take {took:.1f} s")
    expect(f"two circles are drawn in {name}", (done, sum(change.points) / len(points)), lambda told: told[0] == 2 and told[1] > 0.97)
    wanted = x + w // 4 - size, y + h // 2 - size, w // 2 + 2 * size, 2 * size
    expect("and nothing beside them", change.box, lambda box: box and all(abs(a - b) <= 12 for a, b in zip(box, wanted)))
    inside = link.differ(before, [(x + w // 4, y + h // 2), (x + w // 2, y + h // 2)], near)
    expect("they are empty inside", inside.points, (False, False))
    return paper


def papers():
    """Drawing areas of three kinds of program: finding them, drawing on them, and seeing what is there."""
    with Bench(ready="Practice") as b:
        link, find = b.link, b.find
        link.press(find("Drawing", "tab"))
        link.settle()
        paper = draws(b, "GTK 3")
        expect("its name is told", paper.name, "Paper")
        x, y, w, h = paper.box
        link.stroke([[(x + 20, y + 20), (x + 200, y + 20)]], hold="shift")
        expect("a key is held meanwhile", b.done(lambda text: text.endswith("with Shift")), lambda text: text.startswith("drawn 20 20 200 20"))
        expect("a place outside of the screen is refused", refusal(lambda: link.stroke([[(x + 20, y + 20), (99999, y)]])), "gone")

        # The owner takes the mouse, or says stop.
        long, hand, told = [ring((x + w // 2, y + h // 2), h // 3, 200)] * 6, Hand(), []

        def draw():
            try:
                told.append(link.stroke(long))
            except Exception as error:      # noqa: BLE001  Stopped, or a refusal
                told.append(getattr(error, "kind", type(error).__name__))

        def begin():
            """A thread that draws, when the pointer is on its way."""
            home, thread = pointer(), threading.Thread(target=draw)
            thread.start()
            until(lambda: pointer() != home, True, 8)
            time.sleep(0.3)
            return thread
        thread = begin()
        b.events.clear()
        for _ in range(8):
            hand.move(3, 2)
            time.sleep(0.01)
        thread.join(1)
        moved = until(lambda: "mouse" in b.events, True, 2)     # the event comes by another way than the end of the drawing
        expect("it ends when the owner moves the mouse", (thread.is_alive(), told, moved), (False, ["stopped"], True))
        thread = begin()
        began = time.monotonic()
        b.stop.set()
        thread.join(3)
        expect("a stop ends it at once", (time.monotonic() - began < 0.3, told[1:]), (True, ["Stopped"]))
        b.stop.clear()
        link.go()
        link.press_at(x + 30, y + 60)
        expect("and nothing is still held", b.done(lambda text: text.startswith("left")), lambda text: text.startswith("left 30 60"))
    for kind, name in (("gtk4", "GTK 4"), ("qt", "Qt")):
        with Bench("/usr/bin/python3", HERE / "papers.py", kind, ready=f"Paper in {name}") as b:
            draws(b, name)


def paint():
    """Two real paint programs: take a tool, draw, look."""
    for command, title, tool in (("mtpaint", "Untitled", "Paint"), ("drawing", "Unsaved file", "Pencil")):
        with Bench(command) as b:
            window = until(lambda: next((w for w in b.look().windows if title in w.title), None), lambda found: found, 8)
            if command == "mtpaint":        # it puts a window with settings before its sheet
                subprocess.run(["xdotool", "search", "--name", "Settings Toolbar", "windowmove", "700", "0"], timeout=5, check=False)
            b.link.bring(window)
            for question in [e for e in b.look().elements if e.name == "No"]:       # whether to read the manual first
                b.link.press(question)
                b.link.settle()
            b.link.press(b.find(tool))
            b.link.settle()
            draws(b, command, 6)


def large():
    """A program that shows everything twice as large, as on a screen with very small pixels."""
    with Bench("/usr/bin/env", "GDK_SCALE=2", "/usr/bin/python3", HERE / "practice.py", FOLDER / "state.json", ready="Practice") as b:
        link, find = b.link, b.find
        x, y, w, h = find("Save", place="Tools").box
        expect("its controls are where they are seen", (w > 60, h > 50), (True, True))
        link.press(find("Save", place="Tools"))
        expect("a button is pressed", b.done("pressed Save in Tools"), "pressed Save in Tools")
        link.press(find("City"))
        link.type("Lima")
        expect("a field is found and filled", b.value("City", "Lima"), "Lima")
        link.press(find("File"))
        link.settle()
        link.press(find("Open…", "menu item"))
        expect("an open menu as well", b.done("menu Open…"), "menu Open…")


def dialogs():
    with Bench(ready="Practice") as b:
        link, find = b.link, b.find
        link.press(find("Dialogs", "tab"))
        link.settle()
        link.press(find("Show message"))
        link.settle()
        view = b.look()
        expect("a message is in front", (view.front.title, "The parcel is on its way." in [e.name for e in view.elements]), ("Delivery news", True))
        expect("its window cannot be closed before", refusal(lambda: link.shut(Window(b.id, ""))), "blocked")
        link.press(find("OK"))
        expect("and is closed", b.done("message closed"), "message closed")
        link.settle()
        link.press(find("Ask and wait"))
        link.settle()
        view = b.look()
        expect("one that keeps its program busy is read all the same", "The parcel is on its way." in [e.name for e in view.elements], True)
        expect("and told as a window of its own, although it has no title", (view.front.id != b.id, bool(view.front.title)), (True, True))
        link.press(find("OK"))
        expect("and closed", until(lambda: b.told()["log"].count("message closed"), 2, 2), 2)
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
        width = b.look().front.box[2]
        link.arrange(window, "maximize")
        expect("a window is made large", until(lambda: b.look().front.box[2], lambda w: w > 1200, 2), lambda w: w > 1200)
        link.arrange(window, "restore")
        expect("and small again", until(lambda: b.look().front.box[2], width, 2), width)
        link.arrange(window, "minimize")
        expect("and put away", until(lambda: b.look().front, None, 2), None)
        expect("and brought back", (link.bring(window), b.look().front.id), (True, b.id))
        link.shut(window)
        expect("a window is closed", until(b.process.poll, 0, 3), 0)
        expect("what is gone is refused", refusal(lambda: link.shut(window)), "gone")


def board():
    """Drawing over the screen, as the owner sees it."""
    with Bench(ready="Practice", show=True) as b:
        link = b.link
        expect("drawing works", "draw" in link.able, True)
        x, y, w, h = b.look().front.box
        sizes = link.measure([{"text": "Hello"}, {"text": "Hello, this is longer", "size": 20, "bold": True}])
        expect("texts are measured", sizes[1][0] > sizes[0][0] > 10 and sizes[1][1] > sizes[0][1] > 8, True)
        save = b.find("Save", place="Tools").box
        around = (save[0] - 10, save[1] - 10, save[2] + 20, save[3] + 20)
        shapes = [{"kind": "box", "x": around[0], "y": around[1], "w": around[2], "h": around[3], "line": "#d92626", "width": 4},
                  {"kind": "text", "x": x + 300, "y": y + 60, "text": "Drawn by LAL Air", "size": 18, "color": "#d92626", "bold": True}]
        spot = around[0] + around[2] // 2, around[1]
        before = b.look(picture=1600)
        link.draw("test", shapes)
        expect("the owner sees it", until(lambda: colour(*spot), "#d92626", 1), "#d92626")
        after = b.look(picture=1600)
        expect("a drawing never gets into our own look", sum(abs(p - q) > 5 for p, q in zip(before.looks, after.looks)) < 4, True)
        whole = b.look(picture=1600, whole=True)
        (FOLDER / "whole.jpg").write_bytes(whole.picture)
        expect("nor into a picture of the whole screen", red(whole), 0)
        expect("and is still there afterwards", until(lambda: colour(*spot), "#d92626", 1), "#d92626")
        link.press(b.find("Save", place="Tools"), way="pointer")
        expect("a control below a drawing still works", b.done("pressed Save in Tools"), "pressed Save in Tools")
        link.wipe("test")
        expect("it goes when it is wiped", until(lambda: colour(*spot) == "#d92626", False, 1), False)
        picture = link.paint(shapes=[{"kind": "text", "x": 10, "y": 10, "text": "Hello", "size": 20}], size=(200, 60))
        expect("a drawing becomes a picture", picture[:4], b"\x89PNG")
        link.draw("short", shapes[:1], seconds=0.6)
        expect("one for a moment comes", until(lambda: colour(*spot), "#d92626", 0.5), "#d92626")
        expect("and goes by itself", until(lambda: colour(*spot) == "#d92626", False, 1.5), False)
        note = [{"kind": "box", "x": x + 300, "y": y + 300, "w": 200, "h": 100, "fill": "#fff3bf"},
                {"kind": "box", "x": x + 470, "y": y + 305, "w": 24, "h": 24, "fill": "#d92626", "close": True}]
        link.draw("note", note)
        until(lambda: colour(x + 475, y + 310), "#d92626", 1)
        b.events.clear()
        subprocess.run(["xdotool", "mousemove", str(x + 482), str(y + 317), "click", "1"])
        expect("a note is closed with its button", until(lambda: "closed note" in b.events, True, 1.5), True)
        expect("then it is gone", until(lambda: colour(x + 475, y + 310) == "#d92626", False, 1), False)
        expect("a colour that is none is refused", refusal(lambda: link.draw("x", [{"kind": "box", "x": 1, "y": 1, "w": 9, "h": 9, "fill": "red"}])),
               "unsupported")


def red(view):
    """How many strongly red pixels a picture has."""
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader()
    loader.write(view.picture)
    loader.close()
    image = loader.get_pixbuf()
    pixels, row, each = image.get_pixels(), image.get_rowstride(), image.get_n_channels()
    return sum(pixels[at] > 190 and pixels[at + 1] < 80 and pixels[at + 2] < 80
               for y in range(image.get_height()) for at in range(y * row, y * row + image.get_width() * each, each))


class Hand:
    """Somebody else's mouse and keyboard: events of the devices of the X server itself, not of a program that plays them."""

    class Device(ctypes.Structure):
        _fields_ = [("id", ctypes.c_ulong), ("type", ctypes.c_ulong), ("name", ctypes.c_char_p), ("count", ctypes.c_int), ("use", ctypes.c_int),
                    ("classes", ctypes.c_void_p)]

    def __init__(self):
        x, xi, self.test = (ctypes.CDLL(name) for name in ("libX11.so.6", "libXi.so.6", "libXtst.so.6"))
        x.XOpenDisplay.restype = xi.XOpenDevice.restype = ctypes.c_void_p
        xi.XListInputDevices.restype = ctypes.POINTER(self.Device)
        self.x, self.at, count = x, ctypes.c_void_p(x.XOpenDisplay(None)), ctypes.c_int()
        found = xi.XListInputDevices(self.at, ctypes.byref(count))
        devices = {found[i].name.decode(): found[i].id for i in range(count.value)}
        names = "Xvfb mouse", "Xvfb keyboard"
        self.mouse, self.keyboard = (ctypes.c_void_p(xi.XOpenDevice(self.at, ctypes.c_ulong(devices[name]))) for name in names)

    def move(self, across, down, by=True):
        """By so far, or to this place of the screen."""
        self.test.XTestFakeDeviceMotionEvent(self.at, self.mouse, int(by), 0, (ctypes.c_int * 2)(across, down), 2, ctypes.c_ulong(0))
        self.x.XFlush(self.at)

    def click(self, button=1):
        for is_down in (1, 0):
            self.test.XTestFakeDeviceButtonEvent(self.at, self.mouse, button, is_down, None, 0, ctypes.c_ulong(0))
        self.x.XFlush(self.at)

    def key(self, *names):
        """Keys that are pressed together."""
        self.x.XStringToKeysym.restype = ctypes.c_ulong
        codes = [self.x.XKeysymToKeycode(self.at, ctypes.c_ulong(self.x.XStringToKeysym(name.encode()))) for name in names]
        for code, is_down in [(code, 1) for code in codes] + [(code, 0) for code in codes[::-1]]:
            self.test.XTestFakeDeviceKeyEvent(self.at, self.keyboard, code, is_down, None, 0, ctypes.c_ulong(0))
        self.x.XFlush(self.at)


def bar():
    """A request written over another program, a question and an answer."""
    with Bench(ready="Practice") as b:
        link, hand, told = b.link, Hand(), []
        last = lambda: told[-1] if told else None
        link.press(b.find("City"))
        link.listen("ctrl+alt+space", lambda *what: told.append(what), "Write a request", ["open the calculator"])
        hand.key("Control_L", "Alt_L", "space")
        expect("the shortcut opens the bar", until(last, ("opened", "", 0), 2), ("opened", "", 0))
        time.sleep(0.3)
        b.events.clear()
        for letter in ("t", "i", "m", "e"):
            hand.key(letter)
        time.sleep(0.2)
        expect("writing in it does not count as using another program", b.events, [])
        view = b.look(picture=1600, whole=True)
        expect("the work stays in the window behind it", (view.front.title, [w.title for w in view.windows]), ("Practice", ["Practice"]))
        hand.key("Return")
        expect("a request is said", until(last, ("said", "time", 0), 2), ("said", "time", 0))
        link.type("Lima")
        expect("then the keyboard is where it was", b.value("City", "Lima"), "Lima")
        hand.key("Control_L", "Alt_L", "space")
        until(last, ("opened", "", 0), 2)
        time.sleep(0.3)
        hand.key("Up")
        hand.key("Up")
        hand.key("Return")
        expect("earlier requests come back", until(last, ("said", "open the calculator", 0), 2), ("said", "open the calculator", 0))
        link.question(5, "Send the letter?", ["yes", "no"], ["Send", "Leave it"], default="no")
        time.sleep(1.2)
        hand.key("Return")
        expect("a question is answered", until(last, ("answered", "no", 5), 2), ("answered", "no", 5))
        link.answer(7, "Result", [[("15% of 80 is ", ""), ("12", "bold")]])
        time.sleep(0.5)
        link.type("!")
        expect("an answer leaves the keyboard alone", b.value("City", "Lima!"), "Lima!")
        link.answer(7)
        link.listen("")
        told.clear()
        hand.key("Control_L", "Alt_L", "space")
        time.sleep(0.5)
        expect("the shortcut can be given back", told, [])


class Phone(Bench):
    """The practice window, the window of a call over it, and somebody's hand."""
    LARGE = {"start": (200, 484), "mute": (74, 500), "write": (158, 500), "stop": (242, 500), "hang up": (326, 500), "small": (338, 24),
             "close": (374, 24)}
    STRIP = {"mute": (257, 502), "stop": (311, 502), "hang up": (365, 502), "text": (120, 524)}        # from where the large one would have its top

    def __init__(self, es=False, scale=1.0, theme="Adwaita", again=False):
        subprocess.run(["xrdb", "-nocpp", "-merge"], input=f"Xft.dpi: {96 * scale:.0f}\n", text=True, check=True)
        config = Path.home() / ".config" / "gtk-3.0" / "settings.ini"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(f"[Settings]\ngtk-theme-name={theme}\n")
        os.environ["LAL_AIR_HOME"] = str(FOLDER)
        if not again:
            (FOLDER / "desk" / "call-place.txt").unlink(missing_ok=True)
        super().__init__(ready="Practice")
        self.hand, self.heard, self.scale = Hand(), [], scale
        self.works = self.link.call(lambda *what: self.heard.append(what), ("en", "es")[es], "ctrl+alt+space")
        until(self.place, bool, 3)
        time.sleep(0.4)

    def place(self):
        """Where the window of the call is, or None."""
        found = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^LAL Air$", "getwindowgeometry", "--shell"], text=True,
                               capture_output=True)
        told = dict(line.split("=") for line in found.stdout.split() if "=" in line)
        return tuple(int(told[name]) for name in ("X", "Y", "WIDTH", "HEIGHT")) if "X" in told else None

    def go(self, x, y):
        """The pointer to a place of the window, in the measures of the design."""
        left, top, _, _ = self.place()
        self.hand.move(round(left + x * self.scale), round(top + y * self.scale), by=False)
        time.sleep(0.06)

    def press(self, name):
        _, _, _, tall = self.place()
        x, y = (self.LARGE if tall > 400 * self.scale else self.STRIP)[name]
        self.go(x, y if tall > 400 * self.scale else y - 560 + tall / self.scale)
        self.hand.click()
        time.sleep(0.12)

    def pull(self, x, y, across, down):
        """Drags what is at this place."""
        self.go(x, y)
        button = lambda is_down: self.hand.test.XTestFakeDeviceButtonEvent(self.hand.at, self.hand.mouse, 1, is_down, None, 0, ctypes.c_ulong(0))
        button(1)
        for part in range(1, 9):
            self.hand.move(across // 8, down // 8)
            time.sleep(0.02)
        button(0)
        self.hand.x.XFlush(self.hand.at)
        time.sleep(0.2)

    def picture(self, path):
        left, top, wide, tall = self.place()
        path.parent.mkdir(exist_ok=True)
        Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), left - 8, top - 8, wide + 16, tall + 16).savev(str(path), "png", [], [])

    def told_aloud(self):
        """What a screen reader finds in the window: the role and the name of everything that it shows, in this order."""
        sys.path.append(str(HERE.parents[2] / "src" / "air" / "desktop" / "linux"))
        import bus
        found = []

        def visit(node):
            name, role, states = bus.ask(bus.tells(node, "Accessible", "Name"), bus.asks(node, "Accessible", "GetRoleName"),
                                         bus.asks(node, "Accessible", "GetState"))
            if states and "showing" in bus.read.states(*states):
                found.append((role, name))
                for ref in bus.ask(bus.asks(node, "Accessible", "GetChildren"))[0] or ():
                    visit(bus.Node(*ref))
        for program in bus.programs():
            if bus.ask(bus.tells(program, "Accessible", "Name")) == ["lal-air-board"]:
                for ref in bus.ask(bus.asks(program, "Accessible", "GetChildren"))[0] or ():
                    visit(bus.Node(*ref))
        return found


def states():
    """A picture of the window of a call in every state."""
    import calls
    desktop = " ".join(filter(None, ("call", os.environ.get("MANAGER"), os.environ.get("COMPOSITOR"))))
    pictures = (Path("/out") if os.access("/out", os.W_OK) else FOLDER) / desktop
    for kind, es, scale, theme in (("100 en", False, 1, "Adwaita"), ("150 es", True, 1.5, "Adwaita"), ("strong es", True, 1.25, "HighContrast")):
        with Phone(es, scale, theme) as p:
            outside = []
            for state in calls.looks(p.link, p.press, lambda: p.press("text"), es):
                time.sleep(0.25)
                p.picture(pictures / f"{kind} {state}.png")
                x, y, wide, tall = p.place()
                if x < 0 or y < 0 or x + wide > Gdk.Screen.width() or y + tall > Gdk.Screen.height():
                    outside.append((state, x, y, wide, tall))
            expect(f"{kind}: every state is on the screen", outside, [])


def call():
    """What can be pressed in the window of a call, and that the work beside it goes on."""
    with Phone() as p:
        link, last = p.link, lambda: p.heard[-1] if p.heard else None
        expect("the shortcut works", p.works, True)
        link.call_state("ready")
        time.sleep(0.5)
        p.hand.key("space")
        expect("it has the keyboard, and the space bar begins", until(last, ("begin", "", 0), 1), ("begin", "", 0))
        link.call_state("listening")
        link.call_line(1, "air", "/home/air/Plans/House.docx", "file")
        time.sleep(0.5)
        read = p.told_aloud()
        print("        ", read)
        wanted = [*(("push button", name) for name in ("Mute", "Write", "Stop", "Hang up", "Make small", "Close")), ("label", "Listening"),
                  ("document text", "Conversation")]
        expect("a screen reader finds everything by its name", [one for one in wanted if one not in read], [])
        p.press("mute")
        expect("mute", until(last, ("mute", "", 0), 1), ("mute", "", 0))
        p.hand.key("m")
        expect("M is the same", until(last, ("unmute", "", 0), 1), ("unmute", "", 0))
        p.press("write")
        for letter in "time":
            p.hand.key(letter)
        p.hand.key("Return")
        expect("a request is written", until(last, ("written", "time", 0), 1), ("written", "time", 0))
        large = p.place()
        p.go(70, large[3] - 98 - 10)
        p.hand.click()
        expect("a file opens with a press", until(last, ("open", "/home/air/Plans/House.docx", 0), 1), ("open", "/home/air/Plans/House.docx", 0))

        link.bring(Window(p.id, ""))
        link.press(p.find("City"))
        link.call_state("working", doing="Drawing a circle")
        time.sleep(0.3)
        small = p.place()
        expect("while it works it is a strip in the same corner", small, (large[0], large[1] + large[3] - 72, 400, 72))
        p.events.clear()
        p.press("stop")
        expect("its buttons work", until(last, ("stop", "", 0), 1), ("stop", "", 0))
        link.type("Lima")
        expect("and the keyboard stays where the work is", p.value("City", "Lima"), "Lima")
        expect("pressing in it is not using another program", p.events, [])
        p.link.call_level(1)
        view = p.look(picture=1600, whole=True)
        expect("the work stays in the window behind it", (view.front.title, [w.title for w in view.windows]), ("Practice", ["Practice"]))
        link.call_ask(7, "Send it?", ["no", "yes"], ["Do not send", "Send"], "no", "Hi Ana!")
        time.sleep(0.9)
        place = p.place()
        p.go(290, place[3] - 72 - 50)
        p.hand.click()
        expect("a question is answered", until(last, ("answered", "yes", 7), 1), ("answered", "yes", 7))
        link.call_unask()               # as the program does after each answer
        time.sleep(0.2)
        city = p.find("City")
        p.pull(120, 30, city.box[0] - small[0] - 30, city.box[1] - small[1] - 20)
        over = p.place()
        link.press(city, times=2)
        link.type("Quito")
        expect("a press reaches what lies behind it", p.value("City", "Quito"), "Quito")
        p.heard.clear()
        link.call_state("working", doing="Drawing a circle")            # what came of the first press on “Stop”: until then the button waits
        link.press(city)
        p.press("stop")
        expect("and the next one there is the owner's", until(last, ("stop", "", 0), 1), ("stop", "", 0))
        p.pull(120, 30, 240, 160)
        moved = p.place()
        expect("it goes where it is dragged", (moved[0] - over[0], moved[1] - over[1]), lambda by: abs(by[0] - 240) < 3 and abs(by[1] - 160) < 3)
        p.press("text")
        expect("a press on its text opens the whole window", until(p.place, large, 1), large)
        p.press("small")
        expect("and it remembers both places", until(p.place, moved, 1), moved)
        time.sleep(5)
        first = link.process
        first.kill()                # as if it had crashed
        expect("a fresh helper shows the same", until(lambda: link.process is not first and p.place(), moved, 10), moved)
        time.sleep(0.5)
        p.hand.key("Control_L", "Alt_L", "space")
        expect("and its shortcut ends the call", until(last, ("end", "", 0), 2), ("end", "", 0))
        link.call_state("ended", seconds=65)
        time.sleep(0.5)
        p.press("close")
        expect("closed", (until(last, ("closed", "", 0), 1), p.place()), (("closed", "", 0), None))


def owner():
    with Bench(ready="Practice") as b:
        link, hand = b.link, Hand()
        expect("the owner can be noticed", "watch" in link.able, True)
        x, y, w, h = b.look().front.box
        time.sleep(0.3)
        b.events.clear()
        link.press_at(x + w // 2, y + 20)
        link.press(b.find("City"))
        link.type("quiet")
        time.sleep(0.3)
        expect("the helper's own input is not the owner's", b.events, [])
        expect("so nobody was active", link.idle() > 5, True)
        for _ in range(4):
            hand.move(8, 0)
            time.sleep(0.02)
        expect("a moving mouse is noticed", until(lambda: "mouse" in b.events, True, 1), True)
        expect("and when it was", link.idle() < 2, True)
        hand.key("Shift_L")
        expect("a key is noticed", until(lambda: "keys" in b.events, True, 1), True)
        hand.click()
        expect("a click is noticed", until(lambda: "click" in b.events, True, 1), True)
        expect("and where it was", (link.clicked() or (0, 0))[:2], pointer())
        hand.key("Escape")
        time.sleep(0.15)
        hand.key("Escape")
        expect("Escape twice", until(lambda: ("escape" in b.events, "escape twice" in b.events), (True, True), 1), (True, True))

        # Stopping in the middle of a long text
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
        began = time.monotonic()
        b.stop.set()
        thread.join(3)
        took = time.monotonic() - began
        length = len(b.told()["values"]["Notes"])
        time.sleep(0.5)
        more = len(b.told()["values"]["Notes"]) - length
        expect("a stop ends typing at once", (took < 0.5, failed, more < 60), (True, ["Stopped"], True))
        b.stop.clear()
        link.go()
        link.press(b.find("Send"))
        expect("and later it goes on", b.done("pressed Send"), "pressed Send")


def terminal():
    """Our own terminal is in front, and the work happens in the window behind it."""
    with Bench(ready="Practice"):
        told = FOLDER / "inside.json"
        told.unlink(missing_ok=True)
        inside = subprocess.Popen(["xterm", "-T", "Terminal", "-e", "python3", str(Path(__file__)), "--inside", str(told)], stdin=subprocess.DEVNULL)
        found = json.loads(until(lambda: told.read_text() if told.exists() else "", lambda text: text.endswith("}"), 15) or "{}")
        inside.terminate()
        inside.wait(5)
        expect("the front is the window behind it", found.get("front"), "Practice")
        expect("it is not among the windows", found.get("windows"), ["Practice"])
        expect("the window behind can be used", found.get("typed"), "from the terminal")
        expect("and the terminal comes back", found.get("back"), True)


def inside(path):
    """Runs in a terminal of its own: what the helper sees from there."""
    stop = threading.Event()
    link = linux.connect(Store(avoid=[]), stop)
    link.start()
    link.mine()
    view = link.look()
    link.press(next(e for e in view.elements if e.name == "City"))
    link.type("from the terminal")
    typed = until(lambda: json.loads((FOLDER / "state.json").read_text())["values"]["City"], "from the terminal", 2)
    answer = {"front": view.front.title, "windows": [w.title for w in view.windows], "typed": typed, "back": link.bring_terminal()}
    link.close()
    Path(path).write_text(json.dumps(answer))


def editors():
    """Text editors made with GTK 4 and GTK 3."""
    for command, wanted in (("gnome-text-editor", ""), ("mousepad", "")):
        with Bench(command, ready=wanted) as b:
            until(lambda: any(e.role in ("document", "text area") for e in b.look().elements), True, 8)
            view = b.look()
            page = next((e for e in view.elements if e.role in ("document", "text area")), None)
            if not expect(f"{command} has a page to write on", bool(page), True):
                print("   ", view.front, [(e.role, e.name, e.box) for e in view.elements][:40])
                continue
            letter = "Dear Ana,\n\n¿cómo estás? 20 € ñ\n"
            b.link.press(page)
            b.link.type(letter)
            expect("a letter is typed", until(lambda: b.link.text(None), letter, 2), letter)
            told = sorted({e.name for e in b.look().elements if e.role in ("button", "menu", "tab")})
            expect("its buttons have names", len([name for name in told if name]) >= 3, True)
            times(command, b.link)


def qt():
    state = FOLDER / "state.json"
    with Bench("/usr/bin/python3", HERE / "practice_qt.py", state, ready="Practice Qt") as b:
        link, find = b.link, b.find
        view = b.look()
        names = {(e.role, e.name) for e in view.elements}
        wanted = {("field", "Name"), ("choice", "Size"), ("number", "Amount"), ("slider", "Volume"), ("check box", "Newsletter"), ("button", "Send"),
                  ("menu", "File"), ("list item", "City 1")}
        expect("every control has its name and role", sorted(wanted - names), [])
        link.put(find("Name"), "Ana Pérez")
        expect("a field is filled", b.value("Name", "Ana Pérez"), "Ana Pérez")
        link.press(find("Send"))
        expect("a button is pressed", b.done("pressed Send"), "pressed Send")
        link.press(find("Newsletter"))
        expect("a box is ticked", b.value("Newsletter", True), True)
        link.put(find("Volume"), "70")
        expect("a slider is set", b.value("Volume", 70), 70)
        link.put(find("Amount"), "12")
        expect("a number is set", b.value("Amount", 12), 12)
        link.press(find("Size"))
        link.settle()
        link.press(find("Large", "list item"))
        expect("a choice from a list", b.value("Size", "Large"), "Large")
        link.settle()
        link.press(find("City 3"))
        expect("an entry of a list", b.value("Cities", "City 3"), "City 3")
        link.press(find("File"))
        link.settle()
        link.press(find("New", "menu item"))
        expect("a menu", b.done("menu New"), "menu New")
        times("Qt", link, find("Send"), find("Newsletter"))
        prices = [e.place for e in b.look().elements if e.role == "cell" and e.name == "2.40"]
        expect("cells have headings", prices, lambda told: "Price" in str(told))


def programs():
    with Bench(ready="Practice") as b:
        link = b.link
        began = time.perf_counter()
        apps = link.apps()
        expect("installed programs are listed", (len(apps) >= 3, round(time.perf_counter() - began, 1) < 3), (True, True))
        found = [a for a in apps if "calculator" in a.hint.split(", ")]
        if expect("the calculator is known by its use", len(found), 1):
            link.open(found[0])
            expect("it comes to the front", until(lambda: link.look(limit=1).front.title, "Calculator", 15), "Calculator")
            link.settle(0.3, 3)
            for name in ("7", "×", "6", "="):
                link.press(next(e for e in link.look().elements if e.role == "button" and NAMES.get(e.name.lower(), e.name) == name))
            link.settle()
            shown = [e.name + " " + e.value for e in link.look().elements if e.role in ("text", "field", "text area", "document", "list item")]
            expect("7 × 6 is 42", any("42" in text for text in shown), True) or print("   ", shown[:20])
            named = lambda name: [e for e in link.look().elements if e.name == name]
            states = lambda name: [sorted(e.states) for e in named(name)]
            if expect("the button of a menu is one control", states("Basic"), [["collapsed"]]):
                link.press(named("Basic")[0])
                expect("the entries of its menu have names", until(lambda: [e.role for e in named("Advanced")], ["menu item"], 3), ["menu item"])
                link.press(named("Advanced")[0])
                expect("and one is chosen", until(lambda: states("Advanced"), [["collapsed"]], 4), [["collapsed"]])
            front = link.look().front
            link.shut(front)
            expect("and it is closed again", until(lambda: front.id in {w.id for w in link.look().windows}, False, 4), False)
        letter = FOLDER / "letter.txt"
        letter.write_text("Hello from a file\n")
        link.open_place(letter)
        expect("a file opens in its program", until(lambda: "letter.txt" in link.look(limit=1).front.title, True, 15), True)
        expect("one that is not there is refused", refusal(lambda: link.open_place(FOLDER / "nothing.txt")), "gone")


NAMES = {"seven": "7", "six": "6", "multiply": "×", "multiplication": "×", "equals": "=", "calculate result": "=", "solve": "=", "result": "="}
PARTS = [forms, lists, table, drawing, papers, paint, large, dialogs, board, bar, states, call, owner, terminal, editors, qt, programs]

if __name__ == "__main__":
    if "--inside" in sys.argv:
        inside(sys.argv[-1])
        sys.exit()
    os.environ["AIR_LIVE"] = str(FOLDER)
    began = time.monotonic()
    for part in [part for part in PARTS if part.__name__ in sys.argv[1:]] or PARTS:
        print(part.__name__, flush=True)
        try:
            part()
        except (LookupError, Refused, RuntimeError, StopIteration, AttributeError, IndexError) as error:
            expect(f"{part.__name__} went through", f"{type(error).__name__}: {error}", "")
    wrong = [what for what, good in results if not good]
    print(f"{len(results) - len(wrong)} of {len(results)} right in {time.monotonic() - began:.0f} s"
          + (": wrong are " + "; ".join(wrong) if wrong else ""))
    sys.exit(bool(wrong))

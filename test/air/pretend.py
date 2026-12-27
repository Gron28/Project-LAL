"""A pretend desktop with pretend programs.

It behaves like a real one as far as LAL Air can tell: windows, controls with roles and values, menus, lists that open, dialogs, scrolling, a
keyboard focus. Tests and the benchmark judge by the state of the programs, so nothing here can be talked into a success.
"""
import hashlib
import math
from operator import itemgetter
import pathlib
import re
import struct
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import App, Change, Element, Snap, View, Window
from air.core.kinds import Pane, Sent, Shot, Spot, Stir
from air.desktop.port import Desktop, Refused

ROWS, HEIGHT = 24, 26
WINDOW, DIALOG = (100, 60, 900, 680), (300, 200, 500, 300)
HELD = "ctrl", "alt", "altgr", "shift", "win"       # keys that change what another one does
KEY = re.compile(r"ctrl|alt|shift|win|enter|tab|escape|space|backspace|delete|insert|home|end|page ?up|page ?down|up|down|left|right|f\d\d?|menu|plus|"
                 r"minus|print screen|caps lock|num lock|volume (?:up|down|mute)|play pause|next track|previous track|.")


class Control:
    """`hard` is what a real press with the pointer does, where asking the control does something else."""

    def __init__(self, role, name="", value="", *, place="", press=None, put=None, states=(), key=None, twice=None, right=None, box=None, hard=None):
        self.role, self.name, self.value, self.place, self.box, self.hard = role, name, str(value), place, box, hard
        self.press, self.put, self.states, self.key, self.twice, self.right, self.middle = press, put, set(states), key, twice, right, press


class Program:
    """A program is its state plus controls(), which describes the window as it is now."""
    name, hint, rows = "", "", ROWS
    box, away, higher, unseen = WINDOW, False, False, False         # where its window lies; minimised; with more rights than Air; black in pictures

    def __init__(self, desk):
        self.desk, self.opened, self.offset, self.dialog, self.context = desk, "", 0, None, None

    # What a program describes itself with
    def button(self, name, action, place="", enabled=True, role="button"):
        return Control(role, name, place=place, press=action, states=() if enabled else ("disabled",))

    def check(self, name, field, place=""):
        return Control("check box", name, place=place, press=lambda: setattr(self, field, not getattr(self, field)),
                       states=("checked",) if getattr(self, field) else ())

    def field(self, name, field, place="", role="field"):
        return Control(role, name, getattr(self, field), place=place, put=lambda text: setattr(self, field, text))

    def slider(self, name, field, place=""):
        def put(text):
            setattr(self, field, max(0, min(100, int(float(text)))))
        return Control("slider", name, getattr(self, field), place=place, put=put)

    def choice(self, name, field, options, place=""):
        """A drop-down list: closed it is one control, open it shows its entries first."""
        def toggle():
            self.opened = "" if self.opened == name else name

        def pick(option):
            setattr(self, field, option)
            self.opened = ""
        entries = [Control("list item", o, place=name, press=lambda o=o: pick(o), states=("selected",) if getattr(self, field) == o else ())
                   for o in options] if self.opened == name else []
        return entries + [Control("choice", name, getattr(self, field), place=place, press=toggle, states=("expanded",) if self.opened == name else ())]

    def menu(self, name, entries):
        """A menu with its commands: {"Save": action}."""
        def toggle():
            self.opened = "" if self.opened == name else name

        def run(action):
            self.opened = ""
            action()
        items = [Control("menu item", n, place=name, press=lambda a=a: run(a)) for n, a in entries.items()] if self.opened == name else []
        return items, Control("menu", name, press=toggle, states=("expanded",) if self.opened == name else ())

    def title(self):
        return self.name

    def controls(self):
        return []

    def key(self, keys):
        if keys == "escape":
            self.opened = ""

    def letter(self, letter):
        """A typed letter that no field took."""

    def closing(self):
        """True when the window may close."""
        return True


class Calculator(Program):
    name, hint = "Calculator", "calculadora, math"
    NAMES = {"Zero": "0", "One": "1", "Two": "2", "Three": "3", "Four": "4", "Five": "5", "Six": "6", "Seven": "7", "Eight": "8", "Nine": "9",
             "Decimal separator": ".", "Plus": "+", "Minus": "-", "Multiply by": "*", "Divide by": "/", "Equals": "=", "Clear": "C", "Backspace": "<"}

    def __init__(self, desk):
        super().__init__(desk)
        self.shown, self.total, self.sign, self.fresh, self.sum = "0", None, "", True, ""

    def push(self, sign):
        if sign.isdigit() or sign == ".":
            self.shown, self.fresh = (sign if self.fresh else self.shown + sign), False
        elif sign == "C":
            self.shown, self.total, self.sign, self.fresh, self.sum = "0", None, "", True, ""
        elif sign == "<":
            self.shown = self.shown[:-1] or "0"
        else:
            now = float(self.shown)
            self.sum = f"{self.sum} {self.shown} =" if sign == "=" else f"{self.shown} {sign}"
            if self.sign and not self.fresh and self.total is not None:
                now = {"+": self.total + now, "-": self.total - now, "*": self.total * now, "/": self.total / now if now else 0}[self.sign]
            self.total, self.sign, self.fresh = now, "" if sign == "=" else sign, True
            self.shown = f"{now:g}"

    def controls(self):
        return [Control("text", f"Expression is {self.sum}", key="sum")] * bool(self.sum) + [Control("text", f"Display is {self.shown}", key="display")] + [
            self.button(name, lambda s=sign: self.push(s), "Number pad" if sign in "0123456789." else "Standard operators") for name, sign in self.NAMES.items()]

    def letter(self, letter):
        sign = {"x": "*", "×": "*", "÷": "/", "\n": "=", ",": "."}.get(letter, letter)
        if sign in self.NAMES.values():
            self.push(sign)

    def key(self, keys):
        self.letter({"enter": "=", "escape": "C", "backspace": "<"}.get(keys, ""))


class Notes(Program):
    name, hint = "Notes", "text editor, notepad, bloc de notas"

    def __init__(self, desk, file="", text=""):
        super().__init__(desk)
        self.file, self.text, self.saved, self.wanted, self.after = file, text, text, "", None

    def title(self):
        return f"{'*' if self.text != self.saved else ''}{self.file or 'Untitled'} – Notes"

    def controls(self):
        if self.dialog == "save as":
            return [self.field("File name", "wanted"), self.button("Save", self.store), self.button("Cancel", self.cancel)]
        if self.dialog == "replace":
            return [Control("text", f"{self.wanted} already exists. Do you want to replace it?"), self.button("Yes", self.store), self.button("No", self.save_as)]
        if self.dialog == "closing":
            return [Control("text", f"Do you want to save the changes to {self.file or 'Untitled'}?"), self.button("Save", self.save),
                    self.button("Don't save", lambda: self.desk.remove(self)), self.button("Cancel", self.cancel)]
        files, file = self.menu("File", {"New": self.new, "Save": self.save, "Save as…": self.save_as, "Print…": lambda: self.desk.note("printed", self.text)})
        edits, edit = self.menu("Edit", {"Select all": lambda: self.key("ctrl+a"), "Clear all": lambda: setattr(self, "text", "")})
        return files + edits + [file, edit, Control("document", "Text editor", self.text, put=lambda t: setattr(self, "text", t), key="text"),
                                Control("text", f"{len(self.text.split())} words")]

    def new(self):
        self.file, self.text, self.saved = "", "", ""

    def save_as(self):
        self.dialog, self.wanted = "save as", self.file

    def save(self):
        if not self.file:
            return self.save_as()
        self.desk.files[self.file], self.saved, self.dialog = self.text, self.text, None
        if self.after == "close":
            self.desk.remove(self)

    def store(self):
        if self.wanted.strip():
            wanted = self.wanted.strip() if "." in self.wanted else self.wanted.strip() + ".txt"
            if wanted in self.desk.files and wanted != self.file and self.dialog != "replace":
                self.dialog = "replace"
                return
            self.file = wanted
            self.save()

    def cancel(self):
        self.dialog, self.after = None, None

    def key(self, keys):
        super().key(keys)
        if keys == "ctrl+s":
            self.save()
        elif keys == "ctrl+shift+s":
            self.save_as()
        elif keys == "ctrl+n":
            self.desk.launch(Notes(self.desk))
        elif keys == "escape" and self.dialog:
            self.cancel()
        elif keys == "enter" and self.dialog == "save as":
            self.store()

    def closing(self):
        if self.text == self.saved:
            return True
        self.dialog, self.after = "closing", "close"
        return False


class Settings(Program):
    name, hint = "Settings", "configuración, preferences, ajustes"
    PAGES = ("Display", "Sound", "Network", "Privacy", "About")

    def __init__(self, desk):
        super().__init__(desk)
        self.page, self.dark, self.size, self.brightness, self.night = "Display", False, "Medium", 70, False
        self.volume, self.silent, self.device = 50, False, "Speakers"
        self.wifi, self.network, self.plane = True, "Home", False
        self.location, self.camera, self.history = True, True, 12

    def title(self):
        return "Settings"

    def controls(self):
        pages = [Control("list item", p, place="Pages", press=lambda p=p: (setattr(self, "page", p), setattr(self, "opened", "")),
                         states=("selected",) if p == self.page else ()) for p in self.PAGES]
        body = {"Display": lambda: [self.check("Dark mode", "dark"), *self.choice("Text size", "size", ("Small", "Medium", "Large", "Extra large")),
                                    self.slider("Brightness", "brightness"), self.check("Night light", "night")],
                "Sound": lambda: [self.slider("Volume", "volume"), self.check("Mute", "silent"),
                                  *self.choice("Output device", "device", ("Speakers", "Headphones", "TV"))],
                "Network": lambda: [self.check("Wi-Fi", "wifi"), self.check("Airplane mode", "plane"), Control("text", f"Connected to {self.network}")] +
                                   [self.button("Connect", lambda n=n: setattr(self, "network", n), n) for n in ("Home", "Office", "Guests")],
                "Privacy": lambda: [self.check("Location", "location"), self.check("Camera access", "camera"), Control("text", f"{self.history} entries in the history"),
                                    self.button("Clear history", lambda: setattr(self, "history", 0))],
                "About": lambda: [Control("text", "Device name: workbench"), Control("text", "Version 4.2.1"), Control("text", "Memory: 16 GB")]}[self.page]()
        return pages + [Control("text", self.page)] + body


class Browser(Program):
    name, hint = "Web Browser", "internet, navegador, firefox, chrome"
    LINKS = {"start": ["News", "Weather", "Shop", "Sign-up form"], "News": ["Bridge opens after three years", "Rain expected on Friday", "Local team wins 3–1"]}
    TEXTS = {"Bridge opens after three years": "The river bridge opened on 4 May. It cost 5 million and is 310 metres long.",
             "Rain expected on Friday": "Rain and 14 degrees are expected on Friday, sun on Saturday.", "Local team wins 3–1": "The team won 3–1 on Sunday."}

    def __init__(self, desk):
        super().__init__(desk)
        self.page, self.past, self.address, self.cart, self.orders = "start", [], "", [], 0
        self.name_, self.mail, self.country, self.letters, self.sent = "", "", "Argentina", False, []

    def title(self):
        return f"{'New tab' if self.page == 'start' else self.page} – Web Browser"

    def go(self, page):
        self.past.append(self.page)
        self.page, self.address, self.offset = page, "" if page == "start" else page.lower().replace(" ", "-") + ".test", 0

    def visit(self):
        said = self.address.strip()
        query = parse_qs(urlsplit(said).query)
        for name in ("q", "search_query", "k", "search"):
            if name in query:
                return self.go(f"Results for {query[name][0]}")
        known = {name.lower().replace(" ", "-"): name for name in (*self.LINKS["start"], *self.LINKS["News"])}
        word = re.sub(r"^https?://|^www\.|\.test.*$", "", said.lower())
        self.go(known.get(word, f"Results for {said}") if said else "start")

    def controls(self):
        top = [self.button("Back", lambda: setattr(self, "page", self.past.pop() if self.past else "start"), "Toolbar"),
               Control("field", "Address and search bar", self.address, place="Toolbar", put=lambda t: setattr(self, "address", t), key="address")]
        link = lambda name: Control("link", name, press=lambda: self.go(name))
        if self.page in self.LINKS:
            return top + [link(n) for n in self.LINKS[self.page]]
        if self.page in self.TEXTS:
            return top + [Control("text", self.page), Control("text", self.TEXTS[self.page]), link("News")]
        if self.page == "Weather":
            return top + [Control("text", "Today: 21 degrees, sunny"), Control("text", "Tomorrow: 17 degrees, cloudy")]
        if self.page == "Shop":
            goods = {"Lamp": 25, "Desk": 140, "Chair": 80}
            return top + [c for n, p in goods.items() for c in (Control("text", f"{n}: {p} dollars"), self.button("Add to cart", lambda n=n: self.cart.append(n), n))] + [
                Control("text", f"Cart: {len(self.cart)} items"), self.button("Buy now", lambda: setattr(self, "orders", self.orders + 1), "Cart")]
        if self.page == "Sign-up form":
            if self.sent:
                return top + [Control("text", f"Thank you, {self.sent[-1]['name']}!")]
            return top + [self.field("Full name", "name_"), self.field("Email", "mail"), *self.choice("Country", "country", ("Argentina", "Chile", "Spain", "Uruguay")),
                          self.check("Send me the newsletter", "letters"),
                          self.button("Submit", lambda: self.sent.append({"name": self.name_, "mail": self.mail, "country": self.country, "letters": self.letters}))]
        return top + [Control("text", self.page), link("News"), link("Weather")] + [Control("link", f"Result {i}") for i in range(1, 6)]

    def key(self, keys):
        super().key(keys)
        if keys == "enter" and self.desk.focus.endswith("/address"):
            self.visit()
        elif keys == "alt+left" and self.past:
            self.page = self.past.pop()


class Mail(Program):
    name, hint = "Mail", "e-mail, correo, outlook"
    INBOX = [("Ana Ruiz", "Lunch on Thursday?", "Shall we meet at 13:00 at the corner café?"), ("Bank", "Your statement", "Your balance is 1,204.50."),
             ("Tom Berg", "Project files", "The files are ready. The password is not in this mail.")]

    def __init__(self, desk):
        super().__init__(desk)
        self.reading, self.writing, self.to, self.subject, self.body, self.sent = None, False, "", "", "", []

    def title(self):
        return "New message – Mail" if self.writing else "Inbox – Mail"

    def controls(self):
        if self.writing:
            return [self.field("To", "to"), self.field("Subject", "subject"), self.field("Message", "body", role="text area"), self.button("Send", self.send),
                    self.button("Discard draft", lambda: setattr(self, "writing", False))]
        shown = [Control("list item", f"{who}: {what}", press=lambda i=i: setattr(self, "reading", i), states=("selected",) if self.reading == i else ())
                 for i, (who, what, _) in enumerate(self.INBOX)]
        text = [] if self.reading is None else [Control("text", self.INBOX[self.reading][2]), self.button("Reply", self.reply)]
        return [self.button("New message", self.new)] + shown + text

    def new(self):
        self.writing, self.to, self.subject, self.body = True, "", "", ""

    def reply(self):
        self.new()
        self.to, self.subject = self.INBOX[self.reading][0], "Re: " + self.INBOX[self.reading][1]

    def send(self):
        self.sent.append((self.to, self.subject, self.body))
        self.writing = False


class Files(Program):
    name, hint = "Files", "file manager, explorador de archivos, archivos"

    def __init__(self, desk):
        super().__init__(desk)
        self.chosen, self.new_name = "", ""

    def title(self):
        return "Documents – Files"

    def controls(self):
        if self.dialog == "delete":
            return [Control("text", f"Delete {self.chosen} for ever?"), self.button("Delete", self.delete), self.button("Cancel", lambda: setattr(self, "dialog", None))]
        if self.dialog == "rename":
            return [self.field("New name", "new_name"), self.button("Rename", self.rename), self.button("Cancel", lambda: setattr(self, "dialog", None))]
        about = [Control("menu item", n, place="Context menu", press=a) for n, a in (("Open", self.start), ("Rename", self.ask_name), ("Delete", self.ask))] if self.context else []
        return about + [Control("list item", f, place="Documents", press=lambda f=f: self.choose(f), twice=self.start, right=lambda f=f: self.choose(f, True),
                                states=("selected",) if f == self.chosen else ()) for f in sorted(self.desk.files)]

    def choose(self, file, menu=False):
        self.chosen, self.context = file, menu

    def start(self):
        self.context = None
        if self.chosen.endswith(".txt"):
            self.desk.launch(Notes(self.desk, self.chosen, self.desk.files[self.chosen]))

    def ask(self):
        self.context, self.dialog = None, "delete"

    def ask_name(self):
        self.context, self.dialog, self.new_name = None, "rename", self.chosen

    def delete(self):
        self.desk.files.pop(self.chosen, None)
        self.dialog = None

    def rename(self):
        self.desk.files[self.new_name] = self.desk.files.pop(self.chosen)
        self.chosen, self.dialog = self.new_name, None

    def key(self, keys):
        super().key(keys)
        self.context = None
        if keys == "delete" and self.chosen:
            self.ask()
        elif keys == "f2" and self.chosen:
            self.ask_name()
        elif keys == "enter" and self.chosen and not self.dialog:
            self.start()


class Music(Program):
    name, hint = "Music", "música, player, spotify"
    SONGS = [f"{n} – {who}" for n, who in (("Morning Rain", "The Harbours"), ("Slow Train", "Lena Holt"), ("Paper Moon", "The Harbours"), ("Night Bus", "Oro"),
                                           ("Salt", "Lena Holt"), ("Long Way Home", "Oro"))] + [f"Track {i} – Various" for i in range(7, 60)]

    def __init__(self, desk):
        super().__init__(desk)
        self.song, self.playing, self.volume = 0, False, 40

    def controls(self):
        return [self.button("Pause" if self.playing else "Play", lambda: setattr(self, "playing", not self.playing), "Player"),
                self.button("Next", lambda: setattr(self, "song", self.song + 1), "Player"), self.slider("Volume", "volume", "Player"),
                Control("text", f"{'Playing' if self.playing else 'Paused'}: {self.SONGS[self.song]}")] + [
            Control("list item", s, place="Songs", press=lambda i=i: setattr(self, "song", i), twice=lambda: setattr(self, "playing", True),
                    states=("selected",) if i == self.song else ()) for i, s in enumerate(self.SONGS)]


class Picture:
    """The pixels of a sheet, one byte each: the number of a colour. 0 is the paper, 255 the ground around it."""
    COLOURS = {0: (255, 255, 255), 1: (0, 0, 0), 2: (237, 28, 36), 3: (63, 72, 204), 4: (34, 177, 76), 5: (255, 242, 0), 6: (127, 127, 127), 7: (136, 0, 21),
               8: (255, 127, 39), 9: (0, 162, 232), 10: (163, 73, 164), 11: (195, 195, 195), 12: (185, 122, 87), 13: (255, 174, 201), 14: (255, 201, 14),
               15: (239, 228, 176), 16: (181, 230, 29), 17: (153, 217, 234), 18: (112, 146, 190), 19: (200, 191, 231), 255: (218, 222, 230)}

    def __init__(self, box, ground=0):
        """`box` is what the program calls its canvas. The paper lies inside of it, `ground` pixels away from the edge."""
        self.box, self.ground, (_, _, self.wide, self.high) = box, ground, box
        self.pixels, self.kept, self.told = bytearray([255 if ground else 0]) * (self.wide * self.high), {}, None
        self.frame, self.cover = None, 0        # the box around what is selected; how many rows a toolbar hides at the top
        for y in range(ground, self.high - ground):
            self.pixels[y * self.wide + ground:(y + 1) * self.wide - ground] = bytes(self.wide - 2 * ground)

    def dot(self, x, y, colour, wide=3):
        half, g = wide // 2, self.ground
        for row in range(max(g, y - half), min(self.high - g, y + half + 1)):
            a, b = max(g, x - half), min(self.wide - g, x + half + 1)
            if a < b:
                self.pixels[row * self.wide + a:row * self.wide + b] = bytes([colour]) * (b - a)

    def line(self, points, colour, wide=3):
        for (x, y), (to_x, to_y) in zip(points, points[1:]):
            steps = max(1, round(max(abs(to_x - x), abs(to_y - y))))
            for i in range(steps + 1):
                self.dot(round(x + (to_x - x) * i / steps), round(y + (to_y - y) * i / steps), colour, wide)

    def flood(self, x, y, colour):
        was, todo = self.pixels[y * self.wide + x], [(x, y)]
        while todo and was not in (colour, 255):
            x, y = todo.pop()
            if 0 <= x < self.wide and 0 <= y < self.high and self.pixels[y * self.wide + x] == was:
                a, b, start = x, x, y * self.wide
                while a > 0 and self.pixels[start + a - 1] == was:
                    a -= 1
                while b < self.wide - 1 and self.pixels[start + b + 1] == was:
                    b += 1
                self.pixels[start + a:start + b + 1] = bytes([colour]) * (b - a + 1)
                todo += [(i, row) for row in (y - 1, y + 1) for i in range(a, b + 1)
                         if 0 <= row < self.high and self.pixels[row * self.wide + i] == was and (i == a or self.pixels[row * self.wide + i - 1] != was)]

    def ink(self):
        return len(self.pixels) - self.pixels.count(0) - self.pixels.count(255)

    def snap(self, number, box, grid):
        (left, top, wide, high), (columns, rows), pixels = box, grid, self.shown()
        left, top, busy, mean = left - self.box[0], top - self.box[1], bytearray(), bytearray()
        known, was, old_busy, old_mean = self.told if self.told and self.told[0] == (box, grid) else (None, b"", b"", b"")
        for row in range(rows):
            starts = [y * self.wide for y in range(top + high * row // rows, top + high * (row + 1) // rows) if 0 <= y < self.high]
            part = slice(starts[0], starts[-1] + self.wide) if starts else slice(0)
            if known and was[part] == pixels[part]:             # nothing new in this row, which saves most of the time
                busy += old_busy[row * columns:(row + 1) * columns]
                mean += old_mean[3 * row * columns:3 * (row + 1) * columns]
                continue
            for column in range(columns):
                a, b = left + wide * column // columns, left + wide * (column + 1) // columns
                cell = b"".join([pixels[start + a:start + b] for start in starts])
                counts = {colour: cell.count(colour) for colour in set(cell)}
                if len(counts) == 1:                            # most cells are empty
                    busy.append(0)
                    mean += bytes(self.COLOURS[next(iter(counts))])
                    continue
                rgb = [[self.COLOURS[c][i] for c in counts] or [240] for i in range(3)]
                busy.append(max(max(channel) - min(channel) for channel in rgb))
                mean += bytes(round(sum(self.COLOURS[c][i] * n for c, n in counts.items()) / len(cell)) if counts else 240 for i in range(3))
        self.kept[number] = bytes(pixels)
        self.told = (box, grid), self.kept[number], bytes(busy), bytes(mean)
        return Snap(number, box, grid, bytes(busy), bytes(mean))

    def shown(self):
        """The pixels with what the program lays over them: the frame of what is selected, a toolbar."""
        if not self.frame and not self.cover:
            return self.pixels
        own, self.pixels = self.pixels, bytearray(self.pixels)
        if self.frame:
            a, b, c, d = self.frame
            for x in range(a, c, 8):
                self.line([(x, b), (min(c, x + 3), b)], 3, 1)
                self.line([(x, d), (min(c, x + 3), d)], 3, 1)
            for y in range(b, d, 8):
                self.line([(a, y), (a, min(d, y + 3))], 3, 1)
                self.line([(c, y), (c, min(d, y + 3))], 3, 1)
            for x in (a, (a + c) // 2, c):
                for y in (b, (b + d) // 2, d):
                    if (x, y) != ((a + c) // 2, (b + d) // 2):
                        self.dot(x, y, 18, 7)
        self.pixels[:self.cover * self.wide] = bytes([1]) * (self.cover * self.wide)
        shown, self.pixels = self.pixels, own
        return shown

    def differ(self, snap, points, near):
        old, new, wide, rows = self.kept[snap.number], self.shown(), self.wide, {}
        for y in range(self.high):
            before, after = old[y * wide:(y + 1) * wide], new[y * wide:(y + 1) * wide]
            if before != after:
                rows[y] = (int.from_bytes(before, "big") ^ int.from_bytes(after, "big")).to_bytes(wide, "big")      # not 0 where something changed
        (across, down), cells, first, last = snap.grid, [0] * (snap.grid[0] * snap.grid[1]), wide, 0
        if not rows:
            return Change(points=tuple(False for _ in points), cells=bytes(cells))
        for y, row in rows.items():
            for run in re.finditer(rb"[^\0]+", row):
                x, end = run.span()
                first, last = min(first, x), max(last, end)
                while x < end:
                    column = x * across // wide
                    edge = min(end, -(-(column + 1) * wide // across))
                    cells[y * down // self.high * across + column] += edge - x
                    x = edge
        size, (left, top) = wide * self.high / len(cells), self.box[:2]
        there = lambda x, y: any(rows[row][max(0, x - near):max(0, x + near + 1)].strip(b"\0") for row in range(y - near, y + near + 1) if row in rows)
        return Change((left + first, top + min(rows), last - first, max(rows) - min(rows) + 1), sum(cells) / len(new),
                      tuple(there(round(x) - left, round(y) - top) for x, y in points), bytes(min(255, -(-255 * count // round(size))) for count in cells))


class Paint(Program):
    """Like Paint of Windows 11. Only the name of the canvas tells which tool is in use. The shapes are behind a button, each of them is there twice, and
    the first press outside only closes them. What was just drawn stays selected: it has a frame, a colour goes to it, a drag inside of it moves it."""
    name, hint, rows = "Paint", "paint, drawing, dibujo", 200
    TOOLS = {"Pencil": "Pencil", "Fill": "Fill with color", "Text": "Text", "Eraser": "Eraser", "Color picker": "Color picker", "Magnifier": "Magnifier"}
    SHAPES = ("Line", "Curve", "Oval", "Rectangle", "Rounded rectangle", "Polygon", "Triangle", "Right triangle", "Diamond", "Pentagon", "Hexagon",
              "Right arrow", "Left arrow", "Up arrow", "Down arrow", "Four-point star", "Five-point star", "Six-point star", "Heart", "Lightning")
    SWATCHES = {"Black": 1, "Gray": 6, "Dark red": 7, "Red": 2, "Orange": 8, "Yellow": 5, "Green": 4, "Turquoise": 9, "Indigo": 3, "Purple": 10, "White": 0,
                "Light gray": 11, "Brown": 12, "Rose": 13, "Gold": 14, "Light yellow": 15, "Lime": 16, "Light turquoise": 17, "Blue-gray": 18, "Lavender": 19}
    BOX = (140, 220, 860, 500)
    FOLDS = False           # True: the toolbar is hidden until somebody asks for it, and then it lies over the sheet

    def __init__(self, desk, ground=0):
        super().__init__(desk)
        self.tool, self.colour, self.picture, self.shapes, self.folded = "Brush", "Black", Picture(self.BOX, ground), [], self.FOLDS
        self.past, self.undone = [], []         # the pixels before each step
        self.selected, self.again = None, None  # the box of the shape that is still selected, and what draws it once more
        self.marked, self.caret, self.written = False, None, ""

    def title(self):
        return f"{'*' if self.past else ''}Untitled - Paint"

    def take(self, tool, close=True):
        self.tool, self.marked, self.caret = tool, False, None
        self.select(None)
        self.opened = "" if close else self.opened

    def select(self, box, again=None):
        self.selected, self.again, self.picture.frame = box, again, box

    def toggle(self, name):
        self.opened = "" if self.opened == name else name

    def fold(self, folded):
        self.folded, self.opened, self.picture.cover = folded, "", 0 if folded else 90

    def pick(self, colour):
        self.colour = colour
        if self.selected:
            self.picture.pixels = bytearray(self.past[-1])
            self.again(self.SWATCHES[colour])

    def tools(self):
        """What stands in the toolbar, from the left."""
        shapes = self.opened == "Shapes"
        menus = lambda name, able=True: Control("button", name, press=lambda: self.toggle(name), states=("expanded",) if self.opened == name else ("collapsed",) if able else ("disabled",))
        return [*(Control("check box", name, place="Tools", press=lambda called=called: self.take(called), states=("checked",) if self.tool == called else ())
                  for name, called in self.TOOLS.items()),
                # asked directly, it only marks itself; a real press takes the brush
                Control("radio button", "Brushes", place="Brushes", press=lambda: setattr(self, "marked", True), hard=lambda: self.take("Brush"),
                        states=("checked", "collapsed") if self.tool == "Brush" or self.marked else ("collapsed",)),
                menus("Shapes"), menus("Shape fill", self.tool in self.SHAPES),
                *(Control("radio button", f"Color {i}: {name}", place="Colors", press=lambda: None, states=("checked",) if i == 1 else ())
                  for i, name in ((1, self.colour), (2, "White"))),
                *(Control("list item", name, place="Colors", press=lambda name=name: self.pick(name)) for name in self.SWATCHES)], [
                *(control for i, name in enumerate(self.SHAPES) if shapes for control in (
                    Control("list item", name, place="Shapes", press=lambda: None, hard=lambda name=name: self.take(name, False), box=(300 + 28 * (i % 7), 290 + 28 * (i // 7), 26, 26)),
                    Control("check box", name, place=name, press=lambda name=name: self.take(name, False), states=("checked",) if name == self.tool else (),
                            box=(301 + 28 * (i % 7), 291 + 28 * (i // 7), 24, 24)))),
                *(Control("menu item", name, place="Shape fill", press=lambda: self.toggle("")) for name in ("No fill", "Solid color", "Crayon", "Marker")
                  if self.opened == "Shape fill")]

    def controls(self):
        toolbar, opened = self.tools() if not self.folded else ([], [])
        above = [self.button("File", lambda: None, role="menu"), self.button("Save", lambda: None), self.button("Undo", self.undo, enabled=bool(self.past)),
                 *([self.button("Show toolbar" if self.folded else "Hide toolbar", lambda: self.fold(not self.folded))] if self.FOLDS else [])]
        for i, control in enumerate(above):
            control.box = 110 + 60 * i, 70, 56, 24
        for i, control in enumerate(toolbar):
            control.box = 145 + 30 * (i % 28), (225 if self.FOLDS else 105) + 30 * (i // 28), 26, 26
        return opened + above + toolbar + [Control("canvas", f"Using {self.tool} tool on Canvas", box=self.BOX, key="canvas"),
                                           Control("text", f"{self.BOX[2]} × {self.BOX[3]}px", box=(140, 730, 110, 16))]

    def step(self, before):
        """One thing that can be undone."""
        if self.picture.pixels != before:
            self.past.append(before)
            self.undone.clear()

    def undo(self, back=False):
        old, new = (self.undone, self.past) if back else (self.past, self.undone)
        if old:
            new.append(bytes(self.picture.pixels))
            self.picture.pixels = bytearray(old.pop())
            self.select(None)

    def key(self, keys):
        super().key(keys)
        if keys == "escape":
            self.select(None)
        elif keys in ("ctrl+z", "ctrl+y"):
            self.undo(keys == "ctrl+y")

    def letter(self, letter):
        """With the text tool, letters appear where was pressed: here as small blocks."""
        if self.tool == "Text" and self.caret:
            before = bytes(self.picture.pixels)
            self.picture.line([self.caret, (self.caret[0], self.caret[1] + 12)], self.SWATCHES[self.colour], 5)
            self.step(before)
            self.caret, self.written = (self.caret[0] + 10, self.caret[1]), self.written + letter

    def stroke(self, points):
        """What a drag with the chosen tool leaves on the sheet."""
        if self.opened:
            self.opened = ""
            return
        picture, points = self.picture, [(round(x) - self.BOX[0], round(y) - self.BOX[1]) for x, y in points]
        (x, y), (to_x, to_y) = points[0], points[-1]
        if not (0 <= x < picture.wide and picture.cover <= y < picture.high):
            return
        before = bytes(picture.pixels)
        if self.selected and self.selected[0] <= x <= self.selected[2] and self.selected[1] <= y <= self.selected[3]:
            self.shapes.append(("moved", self.selected))
            return
        self.select(None)
        if self.tool == "Text":
            self.caret = x, y
        elif self.tool in ("Pencil", "Brush", "Eraser"):
            wide = {"Pencil": 1, "Brush": 5, "Eraser": 9}[self.tool]
            picture.line(points if len(points) > 1 else points * 2, 0 if self.tool == "Eraser" else self.SWATCHES[self.colour], wide)
        elif self.tool == "Fill with color":
            picture.flood(x, y, self.SWATCHES[self.colour])
        elif self.tool in self.SHAPES and (x, y) != (to_x, to_y):
            a, b, c, d = min(x, to_x), min(y, to_y), max(x, to_x), max(y, to_y)
            corners = {"Line": [(x, y), (to_x, to_y)], "Oval": [((a + c) / 2 + (c - a) / 2 * math.cos(i / 32 * math.pi), (b + d) / 2 + (d - b) / 2 * math.sin(i / 32 * math.pi))
                       for i in range(65)], "Triangle": [((a + c) / 2, b), (c, d), (a, d), ((a + c) / 2, b)],
                       "Diamond": [((a + c) / 2, b), (c, (b + d) / 2), ((a + c) / 2, d), (a, (b + d) / 2), ((a + c) / 2, b)]}
            again = lambda colour, outline=corners.get(self.tool, [(a, b), (c, b), (c, d), (a, d), (a, b)]): picture.line(outline, colour)
            again(self.SWATCHES[self.colour])
            self.select((a, b, c, d), again)
            self.shapes.append((self.tool, (a, b, c, d)))
        self.step(before)


class Pretend(Desktop):
    """The computer: a terminal of our own, and whatever is started."""
    system, able = "pretend", frozenset({"look", "act", "draw", "watch"})
    PROGRAMS = (Calculator, Notes, Settings, Browser, Mail, Files, Music, Paint)
    DIALOGS = {"save as": "Save as", "replace": "Confirm Save as", "closing": "Notes", "delete": "Delete file", "rename": "Rename"}

    def __init__(self, *programs):
        self.running, self.focus, self.number, self.looked = [], "", 0, 0
        self.files = {"Report.txt": "The report is due on 12 March.", "Shopping.txt": "milk\nbread\napples", "Old notes.txt": "nothing much", "Photo.png": "(picture)"}
        self.log, self.drawn, self.since, self.on_owner, self.last_click = [], {}, 1000.0, None, None
        self.meddle = None      # called before each look: tests use it to change something behind the back of LAL Air
        self.halted, self.target, self.kept = False, "", []        # between stop() and go(); the window of the last look; the pictures that are still there
        # For the bare device. `ours`: where the window of the call lies. `film`: a place that never rests. `speed`: how much faster than real time
        # events are sent, `pace`: seconds for a letter. `clock`: (box, seconds), a place that looks different after so many seconds. `used`: when the
        # owner last clicked, turned the wheel or pressed a key. `down`: the keys and buttons that are held right now.
        self.monitors = [{"box": (0, 0, 1280, 800), "scale": 1.0, "main": True}]
        self.at, self.ours, self.avoided, self.film, self.speed, self.pace, self.locked = (640, 700), None, [], None, 1.0, 0.0, False
        self.down, self.coming, self.painted, self.clicks = [], [], None, (0.0, None, 0)
        self.playing, self.cutting, self.hand, self.sent = False, threading.Event(), False, []
        self.about = None                                       # the program of the last look, which text() is about
        self.late, self.clock, self.used = 0, None, None        # `late`: so many answers of spot() do not come in time
        for kind in programs:
            self.launch(kind(self))

    def start(self, on_owner=None):
        self.on_owner = on_owner

    # Running programs
    def note(self, what, data=""):
        self.log.append((what, data))

    def launch(self, program):
        self.number += 1
        program.id = f"w{self.number}"
        self.running.insert(0, program)
        self.focus = ""
        return program

    def remove(self, program):
        self.running.remove(program)

    def program(self, kind):
        return next((p for p in self.running if isinstance(p, kind)), None)

    def described(self, program):
        """Its controls with keys, focus and boxes; only the rows in view."""
        controls, counts, result = program.controls(), {}, []
        rows = controls[program.offset:program.offset + program.rows]
        left, top = (330, 230) if program.dialog else (program.box[0] + 20, program.box[1] + 30)
        for i, control in enumerate(controls):
            base = control.key or f"{control.role}/{control.name}/{control.place}"
            counts[base] = counts.get(base, 0) + 1
            key = f"{program.id}{program.dialog or ''}/{base}" + (f"#{counts[base]}" if counts[base] > 1 else "")
            if control in rows:
                states = control.states | ({"focused"} if key == self.focus else set())
                result.append((control, Element(key, control.role, control.name, control.value.replace("\n", "⏎"), frozenset(states),
                                                control.box or (left, top + HEIGHT * (i - program.offset), 200, HEIGHT - 4), control.place)))
        return result

    # What LAL Air sees
    def screens(self):
        return [dict(monitor) for monitor in self.monitors]

    def apps(self):
        return [App(kind.name, kind.name, kind.hint) for kind in self.PROGRAMS]

    def idle(self):
        return self.since

    def acted(self):
        return time.monotonic() - self.used if self.used else super().acted()

    def clicked(self):
        return self.last_click and (*self.last_click[:2], time.monotonic() - self.last_click[2])

    def look(self, picture=0, whole=False, limit=300, part=None, window=""):
        if self.meddle:
            self.meddle, meddle = None, self.meddle
            meddle()
        self._pass()
        self.looked += 1
        windows = []
        for p in self.running:
            if p.dialog:
                windows.append(Window(f"{p.id} {p.dialog}", self.DIALOGS[p.dialog], p.name.lower(), DIALOG))
            windows.append(Window(p.id, p.title(), p.name.lower(), p.box))
        if windows:
            windows[0].front = True
        if window:
            wanted, its = next((w for w in windows if w.id == window), None), next((p for p in self.running if p.id == window.split()[0]), None)
            if not wanted:
                raise Refused("This window is closed.", "gone")
            self.about = its
            behind = bool(its.dialog) and window == its.id          # the dialog in front of it is what the program describes
            return View(self.looked, wanted, windows, [] if behind else [e for _, e in self.described(its)][:limit], (0, 0, 1280, 800))
        self.target = self.running[0].id if self.running else ""
        self.about = self.running[0] if self.running else None
        elements = [e for _, e in self.described(self.running[0])][:limit] if self.running else []
        painted = self.running[0].picture.ink() if self.running and isinstance(self.running[0], Paint) else 0
        looks = hashlib.sha256(repr([painted, [(e.key, e.name, e.value, sorted(e.states - {"focused"})) for e in elements]]).encode()).digest() * 80
        return View(self.looked, windows[0] if windows else None, windows, elements, (0, 0, 1280, 800), b"", (0, 0), looks[:2560])

    def _find(self, element):
        for control, now in self.described(self.running[0]) if self.running else ():
            if now.key == element.key:
                return control, now
        raise Refused("This control is not there any more.", "gone")

    def reread(self, element):
        try:
            return self._find(element)[1]
        except Refused:
            return None

    def under(self, x, y):
        for _, e in self.described(self.running[0]) if self.running else ():
            if e.box[0] <= x <= e.box[0] + e.box[2] and e.box[1] <= y <= e.box[1] + e.box[3]:
                return e
        return None

    def text(self, element=None, limit=40000):
        """That of the window of the last look, which may be one behind the others."""
        its = self.about if self.about in self.running else self.running[0] if self.running else None
        if element:
            own = [control for control, now in self.described(its) if now.key == element.key] if its else []
            return (own[0] if own else self._find(element)[0]).value[:limit]
        controls = its.controls() if its else []
        if isinstance(its, Browser):
            return "\n".join(c.name for c in controls if c.role in ("text", "link"))[:limit]
        return next((c.value for c in controls if c.role == "document"), "")[:limit]

    # What LAL Air does. Both real helpers refuse the same things in the same words.
    def stop(self):
        self.halted = True

    def go(self):
        self.halted = False

    def ready(self):
        """The program that an action is meant for: the one that was in front at the last look, and still is."""
        if self.halted:
            raise Refused("The work was stopped.", "stopped")
        if not self.running:
            raise Refused("No window is open.", "gone")
        if self.target and self.target != self.running[0].id:
            if not any(program.id == self.target for program in self.running):
                raise Refused("This window is closed.", "gone")
            raise Refused(f"“{self.running[0].title()}” came to the front.", "moved")
        return self.running[0]

    def _window(self, window):
        if self.halted:
            raise Refused("The work was stopped.", "stopped")
        for program in self.running:
            if window.id.split()[0] == program.id:
                return program
        raise Refused("This window is closed.", "gone")

    def _usable(self, element):
        self.ready()
        control, now = self._find(element)
        if "disabled" in now.states:
            raise Refused(f"“{now.name}” is switched off at the moment.")
        return control, now

    def press(self, element, button="left", times=1, way=""):
        control, now = self._usable(element)
        self.note("press", now.name)
        self.focus = now.key
        action = control.right if button == "right" else control.middle if button == "middle" else control.hard if control.hard and way == "pointer" else control.press
        if action:
            action()
        if times == 2 and control.twice:
            control.twice()
        return way or "control"

    def put(self, element, text):
        control, now = self._usable(element)
        if not control.put or control.role in ("document", "text area"):
            raise Refused("This control cannot be filled directly.", "unsupported")
        self.note("put", text)
        self.focus = now.key
        control.put(text)
        return "control"

    def type(self, text):
        self.ready()
        self.note("type", text)
        self._letters(text)

    def _letters(self, text):
        for letter in text:
            if not self.running:
                return
            program = self.running[0]
            target = next(((c, e) for c, e in self.described(program) if e.key == self.focus), None)
            if target and target[0].put and target[0].role != "slider":
                if letter == "\n" and target[0].role == "field":
                    program.key("enter")
                else:
                    target[0].put(("" if self.selected else target[0].value) + letter)
            else:
                program.letter(letter)
            self.selected = False

    selected = False

    def keys(self, combination, times=1):
        self.ready()
        for part in combination.split("+") if combination != "+" else ():
            if not KEY.fullmatch(part):
                raise Refused(f"There is no key “{part}” on this keyboard.", "unsupported")
        self.note("keys", combination)
        self._combine(combination, times)

    def _combine(self, combination, times=1):
        for _ in range(times):
            if self.running:
                target = next((c for c, e in self.described(self.running[0]) if e.key == self.focus), None)
                if combination in ("backspace", "delete") and target and target.put:
                    target.put("" if self.selected else target.value[:-1])
                elif combination == "alt+f4" and not self.running[0].dialog:
                    if self.running[0].closing():
                        self.remove(self.running[0])
                else:
                    self.running[0].key(combination)
                self.selected = combination == "ctrl+a"

    def scroll(self, way, amount=3, element=None):
        program = self.ready()
        if element:
            self._find(element)
        most = max(0, len(program.controls()) - program.rows)
        before, program.offset = program.offset, max(0, min(most, program.offset + {"down": amount, "up": -amount}.get(way, 0)))
        return program.offset != before

    def drag(self, start, end):
        self.ready()
        self.note("drag", (start, end))
        if self.running and isinstance(self.running[0], Paint):
            self.running[0].stroke([start, end])

    def stroke(self, lines, hold=""):
        self.ready()
        self.note("stroke", len(lines))
        if not self.running or not isinstance(self.running[0], Paint):
            raise Refused("Nothing can be drawn here.", "unsupported")
        for line in lines:
            self.running[0].stroke(line)
        return len(lines)

    def press_at(self, x, y, button="left", times=1):
        self.ready()
        self.note("press at", (x, y))
        if self.running and isinstance(self.running[0], Paint):
            self.running[0].stroke([(x, y)])

    def snap(self, box, grid=(48, 32)):
        if not self.running or not isinstance(self.running[0], Paint):
            raise Refused("There is no picture here.", "unsupported")
        self.ready()
        self.number += 1
        self.kept = [*self.kept[-7:], self.number]
        return self.running[0].picture.snap(self.number, box, grid)

    def differ(self, snap, points=(), near=4):
        if snap.number not in self.kept:
            raise Refused("This picture is not kept any more.", "gone")
        if not isinstance(self.ready(), Paint):
            raise Refused("Another window came to the front.", "moved")
        return self.running[0].picture.differ(snap, points, near)

    def open(self, app):
        if self.halted:
            raise Refused("The work was stopped.", "stopped")
        kind = next((kind for kind in self.PROGRAMS if kind.name == app.key), None)
        if not kind:
            raise Refused(f"There is no program “{app.name}” on this computer.", "gone")
        self.note("open", app.name)
        self.launch(kind(self))

    def open_place(self, address):
        self.note("open place", str(address))
        browser = self.program(Browser) or self.launch(Browser(self))
        browser.address = str(address)
        browser.visit()

    def bring(self, window):
        program = self._window(window)
        self.running.remove(program)
        self.running.insert(0, program)
        self.target = program.id
        return True

    def bring_terminal(self):
        return True

    def shut(self, window):
        program = self._window(window)
        if program.dialog:
            raise Refused("A question of this program is open in front of it.", "blocked", "Answer it first.")
        if program.closing():
            self.remove(program)

    def arrange(self, window, how):
        self._window(window)
        self.note(how, window.title)

    # Drawing
    def draw(self, layer, shapes, seconds=0, grow=0, stay=False):
        self.drawn[layer] = shapes

    def wipe(self, layer=""):
        if layer:
            self.drawn.pop(layer, None)
        else:
            self.drawn = {name: shapes for name, shapes in self.drawn.items() if name == "reminder"}

    def measure(self, texts):
        return [(len(t["text"]) * t.get("size", 14) * 0.52, t.get("size", 14) * 1.35) for t in texts]

    # The bare device -----------------------------------------------------------------------------------------------------

    def leave_alone(self, words):
        self.avoided = [word.lower() for word in words]

    def later(self, seconds, change):
        """A program that is slow: `change()` happens after so many seconds, as soon as somebody looks."""
        self.coming.append((time.monotonic() + seconds, change))

    def _pass(self):
        due = [one for one in self.coming if one[0] <= time.monotonic()]
        self.coming = [one for one in self.coming if one not in due]
        for _, change in due:
            change()

    def _menu(self, program):
        """The entries that a menu or a list of this program shows, which lie in a window of their own."""
        place = "Context menu" if program.context else program.opened
        return [(c, e) for c, e in self.described(program) if place and c.place == place and c.role in ("menu item", "list item")]

    def panes(self):
        """What lies on the screen, the highest first."""
        result = [Pane(Window("ours", "LAL Air", "lal air", self.ours), "ours")] if self.ours else []
        for p in self.running:
            private = any(word in f"{p.title()} {p.name}".lower() for word in self.avoided)
            title, app = ("private", "") if private else (p.title(), p.name.lower())
            marks = dict(private=private, higher=p.higher, unseen=p.unseen)
            if p.away:
                result.append(Pane(Window(p.id, title, app, (0, 0, 0, 0)), away=True, **marks))
                continue
            if entries := [e.box for _, e in self._menu(p)]:
                a, b = min(x for x, *_ in entries), min(y for _, y, *_ in entries)
                c, d = max(x + w for x, _, w, _ in entries), max(y + h for _, y, _, h in entries)
                result.append(Pane(Window(f"{p.id} menu", "", app, (a, b, c - a, d - b)), "menu", owner=p.id, **marks))
            if p.dialog:
                result.append(Pane(Window(f"{p.id} {p.dialog}", "private" if private else self.DIALOGS[p.dialog], app, DIALOG), owner=p.id, **marks))
            result.append(Pane(Window(p.id, title, app, p.box), **marks))
        x, y, wide, high = self.monitors[0]["box"]
        result += [Pane(Window("bar", "", "explorer", (x, y + high - 40, wide, 40)), "taskbar"),
                   Pane(Window("desk", "Desktop", "explorer", (x, y, wide, high)), "desktop")]
        front = self._front()
        for pane in result:
            pane.window.front = pane.window.id == front
        return result

    def _front(self):
        """The id of the window with the keyboard. A menu leaves it to the window that it belongs to."""
        p = next((p for p in self.running if not p.away), None)
        return "desk" if not p else f"{p.id} {p.dialog}" if p.dialog else p.id

    def _pane(self, at):
        """The highest window at a place. Our own ones do not count, as on the real desktop."""
        return next((p for p in self.panes() if p.kind != "ours" and not p.away and _inside(at, p.window.box)), None)

    def _control(self, pane, at):
        """What lies at a place of a window: (the program, the control, the element); without a place what has the keyboard in it."""
        program = next((p for p in self.running if pane and p.id == pane.window.id.split()[0]), None)
        if not program or program.dialog and pane.window.id == program.id:
            return program, None, None
        menu = [e.key for _, e in self._menu(program)]
        for control, element in self.described(program):
            if element.key == self.focus if at is None else _inside(at, element.box) and (element.key in menu) == (pane.kind == "menu"):
                return program, control, element
        return program, None, None

    def _area(self):
        boxes = [monitor["box"] for monitor in self.monitors]
        left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
        return left, top, max(b[0] + b[2] for b in boxes) - left, max(b[1] + b[3] for b in boxes) - top

    def _paint(self, area):
        """The screen as rows of numbers of colours: 0 the desktop, 1 a window, 2 what must not be seen, 3 the taskbar, and for each control a colour
        that comes from everything that it shows."""
        left, top, wide, high = area
        rows = [bytearray(wide) for _ in range(high)]

        def fill(box, colour):
            a, b = max(0, box[0] - left), min(wide, box[0] + box[2] - left)
            for y in range(max(0, box[1] - top), min(high, box[1] + box[3] - top)) if a < b else ():
                rows[y][a:b] = bytes([colour]) * (b - a)
        for pane in reversed(self.panes()):
            if pane.kind in ("ours", "desktop") or pane.away:
                continue
            x, y, across, _ = pane.window.box
            fill(pane.window.box, 2 if pane.private or pane.unseen else 3 if pane.kind == "taskbar" else 1)
            program, _, _ = self._control(pane, (-1, -1))
            if not program or pane.private or pane.unseen:
                continue
            fill((x, y, across, 20), _colour(pane.window.title))
            if program.dialog and pane.window.id == program.id:
                continue
            menu = [e.key for _, e in self._menu(program)]
            for control, e in self.described(program):
                if (e.key in menu) == (pane.kind == "menu"):
                    fill(e.box, _colour(control.role, e.name, control.value, sorted(e.states)))
                    if control.role == "canvas":
                        pixels, across = program.picture.shown(), program.picture.wide
                        for row in range(max(0, e.box[1] - top), min(high, e.box[1] - top + program.picture.high)):
                            start = (row + top - e.box[1]) * across
                            rows[row][max(0, e.box[0] - left):e.box[0] - left + across] = pixels[start + max(0, left - e.box[0]):start + across]
                            del rows[row][wide:]
        if self.clock:
            box, seconds = self.clock
            fill(box, 20 + int(time.monotonic() / seconds) % 200)
        return rows

    def shot(self, screen=None, box=None, longest=1280, pointer=True):
        if self.meddle:
            self.meddle, meddle = None, self.meddle
            meddle()
        self._pass()
        panes, front = self.panes(), self._front()
        if screen is None:
            place = box or next(p.window.box for p in panes if p.window.id == front)
            share = [_shared(place, monitor["box"]) for monitor in self.monitors]
            screen = share.index(max(share))
        area = tuple(box or self.monitors[screen]["box"])
        shot = Shot(area=area, screen=screen, panes=panes, front=front, pointer=self.at, cursor="arrow")
        if self.locked:
            return Shot(screen=screen, area=area, why="The screen is locked, or Windows is asking something that only you can answer.")
        if longest:
            rows, scale = self._paint(area), min(longest / max(area[2:]), 4 if box else 1)
            shot.size = wide, high = max(1, round(area[2] * scale)), max(1, round(area[3] * scale))
            across = itemgetter(*(min(area[2] - 1, int((x + 0.5) * area[2] / wide)) for x in range(wide)), 0)
            small = [bytearray(across(rows[min(area[3] - 1, int((y + 0.5) * area[3] / high))])[:-1]) for y in range(high)]
            if pointer and (at := shot.of_picture(*self.at)):
                for row in small[at[1]:at[1] + 3]:
                    row[at[0]:at[0] + 3] = b"\4" * len(row[at[0]:at[0] + 3])
            shot.picture = _png(small, wide, high)
            if any(p.private or p.unseen for p in panes):
                shot.why = "A window that is left alone is painted over."
            if not box:
                self.painted = b"".join(self._paint(self._area()))
        return shot

    def spot(self, x=None, y=None):
        self._pass()
        at = None if x is None or y is None else (x, y)
        pane = self._pane(at) if at else next((p for p in self.panes() if p.window.front), None)
        element = None if not pane or pane.private or pane.higher else self._control(pane, at)[2]
        if self.late and pane and not (pane.private or pane.higher):
            self.late -= 1
            return Spot(at, pane, None, True)
        return Spot(at, pane, element)

    def stir(self, change=0.0, still=0.25, most=3.0, box=None):
        began, area, first = time.monotonic(), self._area(), self.painted
        now, moved, self.playing = first, began - 1000, True
        self.cutting.clear()
        while True:
            self._pass()
            before, now = now, b"".join(self._paint(area))
            passed = time.monotonic() - began
            if now != before and before is not None:
                moved = began + passed
            changed = first is None or now != first
            if passed >= most or self.cutting.is_set() or time.monotonic() - moved >= still and (changed or passed >= change):
                break
            time.sleep(0.01)
        self.painted, self.playing = now, False
        known = first is not None and changed
        return Stir(changed, time.monotonic() - moved >= still, passed, _differs(first, now, area) if known else None,
                    _separate(first, now, area) if known else (), self.film)

    def play(self, events, keys_to="", over=()):
        events, below = [list(event) for event in events], {int(at): (str(window), *name) for at, window, *name in over}
        self.sent.append((events, keys_to, below))
        if self.halted:
            raise Refused("The work was stopped.", "stopped")
        if why := self._wrong(events, keys_to, below):
            return Sent(0, len(events), "refused", why)
        began, self.playing, self.hand, held = time.monotonic(), True, False, {}
        self.cutting.clear()
        sent = Sent(0, len(events))
        try:
            for number, (what, *more) in enumerate(events):
                sent.why, sent.text = self._send(what, more, keys_to, below.get(number), held, sent)
                if sent.why:
                    break
                sent.done += 1
        finally:
            self.down, self.playing = [], False
            self.cutting.clear()
        sent.took = time.monotonic() - began
        return sent

    def cut(self):
        if self.playing:
            self.cutting.set()

    def _wrong(self, events, keys_to, below):
        """Why a list is refused as a whole, before anything is sent."""
        moved = False
        for number, (what, *more) in enumerate(events):
            if what not in ("move", "push", "down", "up", "wheel", "press", "release", "text", "wait"):
                return f"There is no event “{what}”."
            if what == "move" and not any(_inside(more[:2], monitor["box"]) for monitor in self.monitors):
                return f"Event {number}: This place is not on the screen."
            if what in ("down", "wheel") or what == "up" and moved:
                if number not in below:
                    return f"Event {number}: it is not said which window must lie there."
            if what in ("press", "release") and not re.fullmatch(KEY.pattern + "|altgr", more[0]):
                return f"There is no key “{more[0]}” on this keyboard."
            if what in ("press", "text") and not keys_to:
                return f"Event {number}: it is not said which window it is meant for."
            moved = what == "move" or moved and what not in ("down", "up")
        return ""

    def _wait(self, seconds):
        """"" when the time is over, or why it ended before."""
        until = time.monotonic() + seconds / self.speed
        while True:
            self._pass()
            why = "stopped" if self.halted else "cut" if self.cutting.is_set() else "owner" if self.hand else ""
            left = until - time.monotonic()
            if why or left <= 0:
                return why
            time.sleep(min(left, 0.005))

    def _send(self, what, more, keys_to, below, held, sent):
        reasons = {"": "", "stopped": "The work was stopped.", "cut": "This was ended.", "owner": "The owner used the mouse or the keyboard."}
        why = self._wait(more[-1] if what in ("wait", "move", "push") else 0)
        if why:
            return why, reasons[why]
        if what == "move":
            self.at = tuple(more[:2])
            held.setdefault("way", []).append(self.at)
        elif what in ("down", "up", "wheel"):
            pane = self._pane(self.at)
            if below and pane.window.id != below[0] and not (what == "up" and pane.window.id == held.get("window")):
                return "moved", f"“{pane.window.title}” lies there now." if pane.window.title else "Another window lies there now."
            if pane.private or pane.higher:
                return "refused", "This window is on your list of things to leave alone."
            program, control, element = self._control(pane, self.at)
            if below and below[1:] and below[1] and (not element or element.name != below[1]):
                return "moved", f"“{below[1]}” does not lie there any more."
            if what == "wheel":
                if program:
                    most = max(0, len(program.controls()) - program.rows)
                    program.offset = max(0, min(most, program.offset + 3 * more[1]))
            elif what == "down":
                self.down.append(more[0])
                held.update(window=pane.window.id, start=self.at, way=[self.at], on=element.key if element else "")
            elif more[0] in self.down:
                self.down.remove(more[0])
                self._released(more[0], pane, program, control, element, held)
        elif what in ("press", "text"):
            if self._front() != keys_to:
                front = next(p.window.title for p in self.panes() if p.window.front)
                return "moved", f"“{front}” came to the front."
            if what == "text":
                return self._write(more[0], keys_to, sent, reasons)
            self.down.append(more[0])
            if more[0] not in HELD:
                self._pressed("+".join([*(key for key in HELD if key in self.down), more[0]]))
        elif what == "release" and more[0] in self.down:
            self.down.remove(more[0])
        return "", ""

    def _write(self, text, keys_to, sent, reasons):
        for number, letter in enumerate(text):
            why = self._wait(self.pace)
            if not why and self._front() != keys_to:
                why = "moved"
            if why:
                sent.part = number
                return why, reasons.get(why, "Another window came to the front.")
            self._letters(letter)
        self.note("text", text)
        target = self._focused()
        sent.heard = "unknown" if not target else "same" if target.value.endswith(text) else "other"
        return "", ""

    def _focused(self):
        return next((c for c, e in self.described(self.running[0]) if e.key == self.focus), None) if self.running else None

    def _pressed(self, combination):
        """A key as a program meets it: on a button Enter and the space bar press it, Tab goes on to the next control."""
        self.note("pressed", combination)
        if not self.running:
            return
        there = [(c, e) for c, e in self.described(self.running[0]) if c.role != "text"]
        control = self._focused()
        if combination in ("tab", "shift+tab") and there:
            at = next((i for i, (_, e) in enumerate(there) if e.key == self.focus), -1 if combination == "tab" else 0)
            self.focus = there[(at + (1 if combination == "tab" else -1)) % len(there)][1].key
        elif combination in ("enter", "space") and control and control.press and "disabled" not in control.states:
            control.press()
        elif len(combination.replace("shift+", "")) == 1:
            letter = combination[-1]
            self._letters(letter.upper() if combination.startswith("shift+") else letter)
        elif combination == "space":
            self._letters(" ")
        else:
            self._combine(combination)

    def _released(self, button, pane, program, control, element, held):
        """A button comes up again: a click, a double one, a drag, or a stroke on a sheet."""
        start, way = held["start"], held["way"]
        if not program:
            return
        if self.running[0] is not program:
            self.running.remove(program)
            self.running.insert(0, program)
        if isinstance(program, Paint) and button == "left" and _inside(start, program.BOX):
            program.stroke(way)
            return
        if held["on"] != (element.key if element else "") or math.dist(start, self.at) > 40:
            self.note("dragged", (start, self.at))
            return
        now, same = time.monotonic(), (button, element.key if element else "", program.id)
        times = self.clicks[2] + 1 if self.clicks[1] == same and now - self.clicks[0] < 0.5 else 1
        self.clicks = now, same, times
        self.note("clicked", (button, element.name if element else ""))
        if program.opened and pane.kind != "menu" and (not control or control.role not in ("menu", "choice")):
            program.opened = ""
        if not control or "disabled" in control.states:
            return
        self.focus = element.key
        action = control.right if button == "right" else control.middle if button == "middle" else control.hard or control.press
        if action:
            action()
        if times == 2 and button == "left" and control.twice:
            control.twice()

    def owner_moves(self):
        """The owner takes the mouse, now."""
        self.hand, self.since = True, 0.0

    # What the owner does
    def owner_presses(self, name):
        """The owner presses a control themselves."""
        control, element = next((c, e) for c, e in self.described(self.running[0]) if e.name == name)
        self.focus, self.last_click = element.key, (*element.centre, time.monotonic())
        if control.press:
            control.press()
        if self.on_owner:
            self.on_owner("click")


def _inside(at, box):
    return box[0] <= at[0] < box[0] + box[2] and box[1] <= at[1] < box[1] + box[3]


def _shared(a, b):
    return max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))


def _colour(*shown):
    return 20 + zlib.crc32(repr(shown).encode()) % 230


def _differs(before, now, area):
    """The box around what is different between two paintings of the same area."""
    left, top, wide, high = area
    rows = [y for y in range(high) if before[y * wide:(y + 1) * wide] != now[y * wide:(y + 1) * wide]]
    if not rows:
        return None
    ends = [[x for x in range(wide) if before[y * wide + x] != now[y * wide + x]] for y in {rows[0], rows[-1], *rows[::16]}]
    a, b = min(e[0] for e in ends), max(e[-1] for e in ends)
    return left + a, top + rows[0], b - a + 1, rows[-1] - rows[0] + 1


def _separate(before, now, area):
    """A box for each thing that is different, as the helpers tell them: squares that touch each other belong together."""
    left, top, wide, high = area
    rest = {(x // 32, y // 32) for y in range(high) if before[y * wide:(y + 1) * wide] != now[y * wide:(y + 1) * wide]
            for x in range(wide) if before[y * wide + x] != now[y * wide + x]}
    found = []
    while rest:
        group = [rest.pop()]
        for a, b in group:
            beside = {(x, y) for x in (a - 1, a, a + 1) for y in (b - 1, b, b + 1)} & rest
            rest -= beside
            group += beside
        x, y = min(a for a, _ in group) * 32, min(b for _, b in group) * 32
        across, down = min(wide, max(a for a, _ in group) * 32 + 32) - x, min(high, max(b for _, b in group) * 32 + 32) - y
        rows = [r for r in range(y, y + down) if before[r * wide + x:r * wide + x + across] != now[r * wide + x:r * wide + x + across]]
        columns = [c for r in rows for c in range(x, x + across) if before[r * wide + c] != now[r * wide + c]]
        found.append((left + min(columns), top + rows[0], max(columns) - min(columns) + 1, rows[-1] - rows[0] + 1))
    return tuple(found)


def _png(rows, wide, high):
    part = lambda name, data: struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    colours = bytes(v for i in range(256) for v in ((70, 110, 160), (250, 250, 250), (128, 128, 128), (30, 30, 40),
        (0, 0, 0))[i:i + 1] or [(i * 67 % 256, i * 131 % 256, i * 29 % 256)] for v in v)
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 3, 0, 0, 0)) + part(b"PLTE", colours)
            + part(b"IDAT", zlib.compress(b"".join(b"\0" + bytes(row) for row in rows), 1)) + part(b"IEND", b""))

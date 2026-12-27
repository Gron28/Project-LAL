"""The screen helper for Linux without a Linux desktop: what it decides, on a pretend screen with pretend programs. What only a real X server,
real programs and the accessibility service can show is tried in test/air/linux/live_linux.py."""
import base64
from collections import deque
import io
import json
from pathlib import Path
import random
import re
import sys
import threading
import time
import types
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[2] / "src"
sys.path[:0] = [str(SOURCE), str(SOURCE / "air" / "desktop" / "linux")]


# Stand-ins for what only the Python of a Linux desktop has -----------------------------------------------------------------------

class Variant:
    def __init__(self, form, value):
        self.value = value

    def unpack(self):
        return self.value


class Failed(Exception):
    """GLib.Error. `late`: the answer did not come in time."""

    def __init__(self, message="", late=False):
        super().__init__(message)
        self.message, self.late = message, late

    def matches(self, *_):
        return self.late


class Context:
    """The loop of GLib: hands over one answer after the other."""
    waiting = deque()
    new = classmethod(lambda cls: cls())
    push_thread_default = pop_thread_default = lambda self: None

    def iteration(self, _):
        if not self.waiting:
            raise AssertionError("This would wait for ever.")
        self.waiting.popleft()()


GLib = types.SimpleNamespace(Variant=Variant, Error=Failed, MainContext=Context, KeyFileFlags=mock.MagicMock(), KeyFile=mock.MagicMock)
Gio = types.SimpleNamespace(DBusCallFlags=mock.MagicMock(), DBusConnectionFlags=mock.MagicMock(), io_error_quark=lambda: 0, BusType=mock.MagicMock(),
                            IOErrorEnum=mock.MagicMock(), AppLaunchContext=object, AppInfo=mock.MagicMock())
repository = types.ModuleType("gi.repository")
vars(repository).update(GLib=GLib, Gio=Gio, GdkPixbuf=mock.MagicMock())
gi = types.ModuleType("gi")
gi.repository, gi.require_version = repository, lambda name, version: None
sys.modules.update({"gi": gi, "gi.repository": repository, "cairo": mock.MagicMock()})

import act                              # noqa: E402
import base                             # noqa: E402
import board                            # noqa: E402
import bus                              # noqa: E402
import camera                           # noqa: E402
import desk                             # noqa: E402
import keys                             # noqa: E402
import look                             # noqa: E402
import read                             # noqa: E402
import shop                             # noqa: E402
import watch                            # noqa: E402
import wire                             # noqa: E402
import x11                              # noqa: E402
from air.basics import Trouble          # noqa: E402
from air.desktop import linux           # noqa: E402
from base import Refused                # noqa: E402
from read import Node                   # noqa: E402

SEEN = ("enabled", "sensitive", "visible", "showing")


def control(kind, name="", box=(0, 0, 0, 0), *states, kids=(), text=None, off=False, **more):
    """A control that can be seen, for a tree that is read without asking anybody."""
    node = Node("", f"/{control.count}", kind, name, box, (*(SEEN[2:] if off else SEEN), *states), kids)
    control.count += 1
    node.text = text
    for name, value in more.items():
        setattr(node, name, value)
    return node


control.count, trees = 0, []


def listed(*kids, box=(0, 0, 800, 600), title="Letter", kind="frame", scale=1.0, plain=lambda box: False):
    """What is told of a window with these controls."""
    reader = read.Reader(scale)
    root = control(kind, title, box, kids=kids)
    for node in root.every():
        node.web = node.web or bool(node.parent and node.parent.web) or node.kind in read.WEB
    trees.append(root)
    reader.read(root, 7, box, title, plain=plain)
    return reader.things()


def lines(things):
    return [" | ".join(part for part in (t.role, t.name, t.value, t.place, " ".join(t.states)) if part) for t in things]


class Words(unittest.TestCase):
    def test_marks_that_nobody_sees_are_dropped(self):
        self.assertEqual(base.clean(" Save\u200b as\u00a0…\t\ufffc\u202a "), "Save as …")
        self.assertEqual(base.plain("Configuración "), "configuracion")

    def test_what_is_left_of_a_box(self):
        self.assertEqual(sorted(base.left_over((0, 0, 100, 100), [(20, 0, 60, 100)])), [(0, 0, 20, 100), (80, 0, 20, 100)])
        self.assertEqual(base.left_over((10, 10, 50, 50), [(0, 0, 40, 100), (40, 0, 40, 100)]), [])


# The keyboard ----------------------------------------------------------------------------------------------------------------------

def layout(spare=(200, 201), caps=False):
    """A Spanish keyboard in small: letters, ñ, digits with signs above them, @ and € with AltGr."""
    symbols = {(code, 0): 0 for code in spare}
    for code, (plain, shifted) in enumerate(["aA", "bB", "cC", "eE", "tT", "ñÑ", "2\"", "+*"], 10):
        symbols[code, 0], symbols[code, 1] = ord(plain), ord(shifted)
    symbols[16, 2], symbols[13, 2] = ord("@"), 0x20ac
    symbols.update({(80, 0): 0xff9c, (80, 1): ord("1")})         # the 1 of the number pad needs Num Lock
    for code, name in ((50, "shift"), (37, "ctrl"), (108, "altgr"), (64, "alt"), (28, "enter"), (23, "tab"), (67, "f1"), (119, "delete")):
        symbols[code, 0] = keys.NAMES[name]
    return keys.Layout(symbols, lambda symbol: chr(symbol) if 32 <= symbol < 0x3000 else "", caps)


class Keyboard(unittest.TestCase):
    def test_letters_are_made_as_the_layout_wants(self):
        found = layout()
        self.assertEqual([found.stroke(c) for c in "aÑ@€\n"], [([], 10), ([50], 15), ([108], 16), ([108], 13), ([], 28)])
        self.assertIsNone(found.stroke("1"), "the number pad would move the cursor instead")

    def test_caps_lock_changes_letters_only(self):
        found = layout(caps=True)
        self.assertEqual([found.stroke(c) for c in "aA2\"ñ"], [([50], 10), ([], 10), ([], 16), ([50], 16), ([50], 15)])

    def test_letters_without_a_key_borrow_one(self):
        self.assertEqual(keys.portions("a“b”a“", layout()), [({"“": 201, "”": 200}, "a“b”a“")])
        self.assertEqual(keys.portions("a“b”c“", layout(spare=[200])), [({"“": 200}, "a“b"), ({"”": 200}, "”c"), ({"“": 200}, "“")])
        with self.assertRaises(Refused):
            keys.portions("“", layout(spare=()))

    def test_combinations(self):
        found = layout()
        self.assertEqual(found.combination("Ctrl+C"), [37, 12])
        self.assertEqual(found.combination("ctrl+shift+t"), [37, 50, 14])
        self.assertEqual([found.combination(wanted) for wanted in ("ctrl++", "ctrl+plus", "+")], [[37, 17], [37, 17], [17]])
        self.assertEqual(found.combination("shift"), [50])
        with self.assertRaisesRegex(Refused, "“hyper”"):
            found.combination("hyper+a")

    def test_several_layouts_at_once(self):
        """Enter has only the first group, whichever layout is chosen; the key beside it has a letter of its own in the second one."""
        there = {(36, 0, 0): keys.NAMES["enter"], (47, 0, 0): ord(";"), (47, 1, 0): ord("ñ"), (47, 1, 1): ord("Ñ")}
        ask = lambda *place: there.get(place, 0)
        first, second, third = (keys.in_group(ask, (36, 47, 99), group) for group in range(3))
        self.assertEqual({found[36, 0] for found in (first, second, third)}, {keys.NAMES["enter"]})
        self.assertEqual([chr(found[47, 0]) for found in (first, second, third)], [";", "ñ", ";"])
        self.assertEqual((second[47, 1], second[99, 0]), (ord("Ñ"), 0))

    def test_a_line_break_ends_a_piece(self):
        text = "Dear Ana,\n\nthis line is longer than one piece\n"
        self.assertEqual("".join(keys.pieces(text)), text)
        self.assertEqual(keys.pieces(text)[:3], ["Dear Ana,\n", "\n", "this line is lon"])


# Reading ---------------------------------------------------------------------------------------------------------------------------

class Reading(unittest.TestCase):
    def test_the_numbers_of_kinds_and_states(self):
        """As at-spi2-core counts them."""
        self.assertEqual([read.kind(n) for n in (7, 11, 23, 29, 43, 61, 79, 88, 95, 130, 999)],
                         ["check box", "combo box", "frame", "label", "push button", "text", "entry", "link", "document web", "switch", "unknown"])
        self.assertEqual(read.states(1 << 4 | 1 << 12 | 1 << 25, 1 << (41 - 32)), {"checked", "focused", "showing", "checkable"})

    def test_a_form_in_reading_order(self):
        """GTK lists the controls in the order in which they were made."""
        things = listed(
            control("push button", "Send", (20, 200, 80, 30)),
            control("text", "", (120, 60, 200, 30), "editable", "single line", "focused", text="Ana"),
            control("label", "Name:", (20, 66, 60, 18)),
            control("check box", "Newsletter", (20, 120, 120, 24), "checked"),
            control("push button", "Delete", (110, 203, 80, 30), off=True))
        self.assertEqual(lines(things), ["field | Name | Ana | focused", "check box | Newsletter | checked", "button | Send",
                                         "button | Delete | disabled"])

    def test_a_group_tells_two_buttons_apart(self):
        save = lambda top: control("push button", "Save", (20, top, 80, 30))
        things = listed(control("panel", "Delivery", (0, 0, 400, 100), kids=[save(30)]),
                        control("panel", "Payment", (0, 100, 400, 100), kids=[save(130)]))
        self.assertEqual(lines(things), ["button | Save | Delivery", "button | Save | Payment"])

    def test_a_label_belongs_to_the_nearest_box(self):
        field = lambda top: control("text", "", (120, top, 200, 30), "editable", "single line", text="")
        things = listed(control("label", "City", (20, 26, 40, 18)), field(20), field(60), control("label", "Notes", (120, 100, 60, 18)),
                        control("text", "", (120, 120, 300, 100), "editable", "multi line", text="one\ntwo"))
        self.assertEqual(lines(things), ["field | City", "field", "text area | Notes | one⏎two"])

    def test_a_password_is_never_asked_for(self):
        secret = control("password text", "Password", (10, 10, 200, 30), "editable")
        self.assertFalse(read.writes(secret))
        secret.text = "geheim"
        self.assertEqual(lines(listed(secret)), ["password | Password"])

    def test_the_same_control_twice(self):
        things = listed(control("push button", "OK", (10, 10, 60, 30)), control("push button", "OK", (12, 11, 60, 30)),
                        control("push button", "OK", (200, 10, 60, 30)))
        self.assertEqual([t.box[0] for t in things], [10, 200])

    def test_what_is_scrolled_out_of_view(self):
        rows = [control("list item", f"City {i}", (10, 100 + 30 * i, 200, 30), "selectable") for i in range(5)]
        things = listed(control("scroll pane", "", (10, 100, 200, 75), kids=[control("list box", "Cities", (10, 100, 200, 150), kids=rows)]))
        self.assertEqual([(t.name, t.box[3]) for t in things], [("City 0", 30), ("City 1", 30), ("City 2", 15)])
        self.assertEqual({t.place for t in things}, {"Cities"})

    def test_an_open_list_comes_first(self):
        entries = [control("menu item", name, (120, 100 + 30 * i, 100, 30), "selectable") for i, name in enumerate(("Small", "Large"))]
        size = control("combo box", "Small", (120, 60, 100, 30), "expanded", chosen="Small",
                       kids=[control("menu", "", (120, 100, 100, 60), kids=entries)])
        things = listed(control("push button", "Send", (10, 10, 80, 30)), control("label", "Size", (20, 66, 40, 18)), size)
        self.assertEqual(lines(things), ["list item | Small | Size", "list item | Large | Size", "button | Send",
                                         "choice | Size | Small | expanded"])

    def test_menus(self):
        large = control("menu item", "Large", (160, 60, 100, 25))
        zoom = control("menu", "Zoom", (60, 60, 100, 25), "selected", kids=[large])
        view = control("menu", "View", (60, 30, 50, 25), "selected", kids=[zoom, control("check menu item", "Toolbar", (60, 85, 100, 25), "checked")])
        things = listed(control("menu bar", "", (0, 30, 800, 25), kids=[control("menu", "File", (0, 30, 50, 25)), view]))
        self.assertEqual(lines(things), ["menu item | Zoom | View", "menu item | Large | Zoom", "menu item | Toolbar | View | checked",
                                         "menu | File", "menu | View | expanded"])

    def test_the_shortcut_is_no_part_of_the_name(self):
        self.assertEqual([read.caption(name) for name in ("Save\tCtrl+S", "Save (Ctrl+S)", "Copiar  Ctrl+Mayús+C", "Print (2 pages)")],
                         ["Save", "Save", "Copiar", "Print (2 pages)"])

    def test_a_table_with_headings(self):
        heads = [control("table column header", name, (100 * i, 100, 100, 25)) for i, name in enumerate(("Fruit", "Price"))]
        cells = [control("table cell", name, (100 * (i % 2), 125 + 25 * (i // 2), 100, 25), "selectable", "single line")
                 for i, name in enumerate(("Apple", "1.20", "Pear", "2.40"))]
        things = listed(control("table", "Prices", (0, 100, 200, 75), kids=[*heads, *cells]))
        self.assertEqual(lines(things), ["button | Fruit | Prices", "button | Price | Prices", "cell | Apple | Fruit", "cell | 1.20 | Apple, Price",
                                         "cell | Pear | Fruit", "cell | 2.40 | Pear, Price"])

    def test_a_table_with_one_column_is_a_list(self):
        cells = [control("table cell", name, (30, 25 * i, 100, 25), "selectable", "single line") for i, name in enumerate(("Pictures", "Music"))]
        ticks = [control("table cell", "", (0, 25 * i, 30, 25), *(["checked"] if i else [])) for i in range(2)]
        options = lambda kids: lines(listed(control("table", "Options", (0, 0, 130, 50), kids=kids)))
        self.assertEqual(options(cells), ["list item | Pictures | Options", "list item | Music | Options"])
        self.assertEqual(options([*ticks, *cells]),
                         ["check box | Pictures | Options", "check box | Music | Options | checked"])

    def test_a_table_without_headings_is_a_list_as_well(self):
        cells = [control("table cell", name, (100 * (i % 3), 25 * (i // 3), 100, 25), "selectable")
                 for i, name in enumerate(("report.txt", "12 KB", "today", "song.mp3", "3 MB", "")) if name]
        self.assertEqual(lines(listed(control("tree table", "Files", (0, 0, 300, 50), kids=cells))),
                         ["tree item | report.txt | 12 KB, today | Files", "tree item | song.mp3 | 3 MB | Files"])
        songs = [control("list item", "", (0, 30 * i, 300, 30), "selectable", kids=[control("label", "Song", (0, 30 * i, 99, 30)),
                                                                                    control("label", length, (150, 30 * i, 99, 30))])
                 for i, length in enumerate(("2 minutes", "3 minutes"))]
        self.assertEqual(lines(listed(control("list box", "", (0, 0, 300, 60), kids=songs))),
                         ["list item | Song | 2 minutes", "list item | Song | 3 minutes"])

    def test_a_sentence_of_a_page_with_its_links(self):
        link = control("link", "the terms", (60, 100, 60, 20), "focusable", text="the terms")
        sentence = control("paragraph", "", (0, 100, 400, 20), kids=[link], text="Please read \ufffc, then go on.")
        things = listed(control("document web", "Shop", (0, 50, 800, 500), kids=[sentence, control("push button", "Buy", (0, 130, 60, 30))]))
        self.assertEqual(lines(things), ["text | Please read the terms, then go on.", "link | the terms", "button | Buy"])

    def test_the_whole_text_of_a_page(self):
        page = control("document web", "", kids=[
            control("heading", "", text="Prices"), control("push button", "Buy"),
            control("paragraph", "", text="Bread is \ufffc today.", kids=[control("link", "cheap", text="cheap")])])
        self.assertEqual(read.prose(page), "Prices\nBuy\nBread is cheap today.")

    def test_a_letter_in_a_word_processor(self):
        lines_ = [control("paragraph", "", (100, 100 + 30 * i, 400, 20), "editable", text=text)
                  for i, text in enumerate(("Dear Ana,", "", "see you"))]
        page = listed(control("document text", "Letter 1", (90, 90, 600, 480), "editable", kids=lines_), title="Letter 1 - Writer")
        self.assertEqual(lines(page), ["document | Letter 1 | Dear Ana,⏎⏎see you"])
        guide = control("document text", "Guide", (90, 90, 600, 480), kids=[control("paragraph", "", (90, 90, 9, 9), text="x")])
        self.assertEqual(listed(guide)[0].states, ["readonly"])

    def test_programs_with_gtk_4(self):
        rows = [control("option pane", "", (0, 40 * i, 300, 40), "selectable", kids=[control("label", name, (10, 40 * i, 100, 20))])
                for i, name in enumerate(("Wi-Fi", "Sound"))]
        things = listed(control("list box", "", (0, 0, 300, 80), kids=rows),
                        control("switch", "", (400, 0, 60, 30), "checked", "checkable", label="Dark style"))
        self.assertEqual(lines(things), ["list item | Wi-Fi", "list item | Sound", "check box | Dark style | checked"])

    def test_a_bar_says_how_far(self):
        self.assertEqual(lines(listed(control("progress bar", "Copying", (0, 0, 200, 20), number=(0.45, 0, 1)))), ["text | Copying | 45 %"])

    def test_the_button_of_a_picture_is_called_by_its_description(self):
        self.assertEqual(lines(listed(control("push button", "", (0, 0, 40, 40), about="Print this page (Ctrl+P)"))), ["button | Print this page"])
        self.assertEqual(lines(listed(control("list item", "", (0, 0, 40, 40), about="Pencil (Alt+P)"))), ["list item | Pencil"])

    def test_an_entry_that_only_holds_other_controls(self):
        """So a paint program keeps its tool bars."""
        entry = control("list item", "", (0, 0, 300, 50), "focusable", kids=[control("push button", "", (10, 10, 30, 30), about="Cut")])
        self.assertEqual(lines(listed(control("table", "", (0, 0, 300, 50), kids=[entry]))), ["button | Cut"])

    def test_buttons_that_open_a_menu(self):
        more = lambda *states: control("toggle button", "More", (10, 10, 80, 30), "has popup", *states)
        self.assertEqual([lines(listed(more())), lines(listed(more("pressed"))), lines(listed(more("expanded")))],
                         [["button | More | collapsed"], ["button | More | expanded"], ["button | More | expanded"]])
        self.assertEqual(lines(listed(control("toggle button", "Bold", (10, 10, 80, 30), "pressed"))), ["check box | Bold | checked"])

    def test_a_menu_button_of_gtk_4_is_one_control(self):
        """It has a button in it, and while the menu is open its name has all the words of the menu too."""
        words = control("panel", "", (19, 15, 62, 20), kids=[control("label", "Basic", (19, 15, 40, 20))])
        menu = control("menu", "Basic", (10, 40, 200, 80), kids=[control("menu item", "Advanced", (20, 50, 180, 30))])
        face = lambda name, *states: control("toggle button", name, (19, 15, 80, 30), *states, kids=[words])
        closed = control("push button", "Basic", (10, 10, 80, 30), "has popup", kids=[face("Basic")])
        opened = control("push button", "Basic Advanced", (10, 10, 80, 30), "has popup", "expanded", kids=[face("Basic Advanced", "pressed"), menu])
        self.assertEqual(lines(listed(closed)), ["button | Basic | collapsed"])
        self.assertEqual(lines(listed(opened)), ["menu item | Advanced | Basic", "button | Basic | expanded"])

    def test_a_list_of_gtk_3_opens_like_a_menu(self):
        """What it opens is a window with a menu in it."""
        entries = lambda: control("window", "", (120, 90, 100, 60), kids=[control("menu", "", (120, 90, 100, 60), kids=[
            control("menu item", name, (120, 90 + 30 * i, 100, 30), *(["selected"] if i else [])) for i, name in enumerate(("Small", "Large"))])])

        def told(opener):
            reader = read.Reader()
            reader.read(entries(), 7, (120, 90, 100, 60), popup=True)
            reader.read(control("frame", "Letter", (0, 0, 800, 600), kids=[opener]), 7, (0, 0, 800, 600), "Letter")
            return lines(reader.things())[:2]
        size = control("combo box", "Size", (120, 60, 100, 30), "expanded", kids=[control("menu", "", (120, 90, 100, 60))])
        self.assertEqual(told(size), ["list item | Small | Size", "list item | Large | Size | selected"])
        view = control("menu", "View", (60, 30, 50, 25), kids=[control("menu item", "x", (60, 60, 9, 9))])
        view = control("menu bar", "", (0, 30, 800, 25), kids=[view])
        self.assertEqual(told(view), ["menu item | Small | View", "menu item | Large | View"])

    def test_qt_goes_on_telling_of_a_closed_list(self):
        rows = [control("list item", name, (120, 100 + 30 * i, 100, 30), "selectable") for i, name in enumerate(("Small", "Large"))]
        size = control("combo box", "Small", (120, 60, 100, 30), kids=[control("list", "", (120, 100, 0, 0), kids=rows)])
        self.assertEqual(lines(listed(size)), ["choice | Small"])


class Sheets(unittest.TestCase):
    """Which places are told as something to draw on."""

    def canvases(self, *kids, **more):
        return [(t.name, t.box) for t in listed(*kids, **more) if t.role == "canvas"]

    def test_what_says_that_it_is_one(self):
        paper = control("drawing area", "Paper", (100, 100, 200, 150))
        self.assertEqual(self.canvases(paper), [("Paper", (100, 100, 200, 150))])
        self.assertEqual(self.canvases(control("drawing area", "Colour", (100, 100, 100, 99))), [], "too small")
        page = control("document web", "Board", (0, 0, 800, 600), kids=[control("canvas", "", (0, 50, 700, 500), about="Whiteboard")])
        self.assertEqual(self.canvases(page), [("Whiteboard", (0, 50, 700, 500))])

    def test_what_does_not_say_so(self):
        """Many programs only tell of a part that has nothing in it."""
        sheet = lambda **more: control("panel", "", (150, 100, 600, 450), **more)
        self.assertEqual(self.canvases(sheet()), [("", (150, 100, 600, 450))])
        self.assertEqual(self.canvases(sheet(), plain=lambda box: True), [], "empty room")
        self.assertEqual(self.canvases(sheet(kids=[control("push button", "OK", (700, 500, 40, 30))])), [], "a part of the window")
        self.assertEqual(self.canvases(sheet(kids=[control("label", "Nothing here yet", (300, 300, 200, 20))])), [])
        self.assertEqual(self.canvases(control("panel", "", (150, 100, 300, 200))), [], "only a small part of the window")
        page = control("document web", "News", (0, 0, 800, 600), kids=[control("image", "A cat", (0, 0, 700, 500))])
        self.assertEqual(self.canvases(page), [], "a picture on a page")
        self.assertEqual(self.canvases(sheet(kids=[control("list", "", (150, 550, 600, 0))])), [], "a list without entries")

    def test_only_what_can_be_seen_of_it(self):
        sheet = control("drawing area", "", (90, 90, 2000, 3000))
        ground = control("scroll pane", "", (100, 100, 600, 400), kids=[control("viewport", "", (100, 100, 600, 400), kids=[sheet])])
        self.assertEqual(self.canvases(ground), [("", (100, 100, 600, 400))])

    def test_a_page_of_gtk_3_lies_in_its_tab(self):
        tab = control("page tab", "Drawing", (300, 100, 60, 30), kids=[control("drawing area", "Paper", (10, 130, 780, 460))])
        self.assertEqual(self.canvases(control("page tab list", "", (10, 100, 780, 490), kids=[tab])), [("Paper", (10, 130, 780, 460))])

    def test_three_at_most_and_the_largest_first(self):
        sizes = (300, 200), (160, 110), (200, 150), (400, 200)
        areas = [control("drawing area", f"{w}", (10, 1 + sum(h for _, h in sizes[:i]), w, h)) for i, (w, h) in enumerate(sizes)]
        self.assertEqual([name for name, _ in self.canvases(*areas, box=(0, 0, 800, 800))], ["400", "300", "200"])

    def test_what_is_written_on_it_is_told_as_well(self):
        words = control("paragraph", "", (200, 200, 300, 40), text="Results")
        slide = control("document presentation", "Slide 1", (100, 100, 600, 400), kids=[words])
        self.assertEqual(lines(listed(slide)), ["canvas | Slide 1", "text | Results"])


# A pretend program and a pretend screen ----------------------------------------------------------------------------------------------

class Program:
    """Answers on the accessibility bus as programs do. `busy` answers nothing in time."""
    NAME, PID = ":1.7", 4711

    def __init__(self, *windows):
        self.windows, self.at, self.busy, self.asked, self.done, self.actions, self.kit = windows, {}, False, 0, [], {}, "Qt 5.15"
        for window in windows:
            self.at.update({node.path: node for node in [window, *self.within(window)]})

    def within(self, node):
        for kid in node.raw:
            yield kid
            yield from self.within(kid)

    def ref(self, node):
        return self.NAME, node.path

    def other(self, node, what):
        """Another control that says something about this one."""
        path = f"{node.path}/{what}"
        self.at[path] = Node(self.NAME, path, "label", getattr(node, what), (5, 5, 50, 20), SEEN)
        return self.NAME, path

    def answer(self, path, method, values):
        self.asked += 1
        if method == "GetConnectionUnixProcessID":
            return self.PID
        if path == bus.ROOT and method == "GetChildren":
            return [(self.NAME, "/program")]
        if self.busy:
            raise Failed("no reply", True)
        if path == bus.ROOT and method == "Get":
            return dict(zip(("ToolkitName", "Version"), self.kit.split()))[values[1]]
        if path == "/program":
            return [self.ref(window) for window in self.windows] if method == "GetChildren" else 75
        node = self.at.get(path)
        if not node:
            raise Failed("there is no such object")
        if not hasattr(self, method):
            raise Failed("there is no such method")
        return getattr(self, method)(node, *values)

    def Get(self, node, face, name):
        number = dict(zip(("CurrentValue", "MinimumValue", "MaximumValue"), node.number or ()))
        found = {"Name": node.name, "ChildCount": len(node.raw), "Description": node.about, "CaretOffset": 0, **number,
                 "NActions": len(self.actions.get(node.name, ()))}
        if node.text is not None:
            found["CharacterCount"] = len(node.text)
        if name not in found:
            raise Failed("there is no such property")
        return found[name]

    GetRole = lambda self, node: read.KINDS.index(node.kind)
    GetChildren = lambda self, node: list(map(self.ref, node.raw))
    GetChildAtIndex = lambda self, node, i: self.ref(node.raw[i])
    GetExtents = lambda self, node, kind: node.box if kind == bus.SCREEN else (node.box[0] - 100, node.box[1] - 50, *node.box[2:])
    GetText = lambda self, node, start, end: node.text[start:end if end >= 0 else None]
    GetRelationSet = lambda self, node: [(2, [self.other(node, "label")])] if node.label else []
    GetSelectedChild = lambda self, node, i: self.other(node, "chosen") if node.chosen else (self.NAME, bus.NOWHERE)
    GetActions = lambda self, node: [("Pulsar", "", "") for _ in self.actions.get(node.name, ())]       # translated, on a Spanish desktop
    GetName = lambda self, node, i: self.actions[node.name][i]

    def GetState(self, node):
        bits = sum(1 << read.STATES.index(state) for state in node.states)
        return [bits & 0xFFFFFFFF, bits >> 32]

    def DoAction(self, node, i):
        self.done.append((self.actions[node.name][i], node.name))
        if node.kind == "check box":
            node.states ^= {"checked"}
        return True

    def GrabFocus(self, node):
        for one in self.at.values():
            one.states -= {"focused"}
        node.states |= {"focused"}
        return True

    def SetTextContents(self, node, text):
        if "editable" in node.states and node.name != "Stubborn":
            node.text = text
        return True

    def Set(self, node, face, name, value):
        self.done.append((name, value.unpack()))
        node.number = (value.unpack(), *node.number[1:])
        return None

    # What Gio offers for it
    is_closed = lambda self: False

    def call(self, name, path, face, method, values, form, flags, left, cancel, done, about):
        if name:        # for a question to nobody GLib writes a warning and never calls back
            Context.waiting.append(lambda: done(self, (path, method, values.unpack() if values else ()), about))

    def call_finish(self, question):
        return Variant("", (self.answer(*question),))

    def call_sync(self, name, path, face, method, values, *_):
        return Variant("", (self.answer(path, method, values.unpack() if values else ()),))


class Gtk4(Program):
    """Knows nothing about places on the screen, and says that everything is at 0, 0 there."""
    GetExtents = lambda self, node, kind: (*((0, 0) if kind == bus.SCREEN else (node.box[0] - 100, node.box[1] - 50)), *node.box[2:])

    def other(self, node, what):
        """A label has no name there, only a text."""
        name, path = super().other(node, what)
        self.at[path].name, self.at[path].text = "", getattr(node, what)
        return name, path


class Screen(x11.Display):
    """An X server with windows that only exist here."""
    root = 1

    def __init__(self):
        self.facts, self.boxes, self.order, self.front, self.menus = {}, {}, [], 0, set()
        self.place, self.buttons, self.log, self.stubborn, self.over = (900, 700), set(), [], False, 0
        self.framed = {}            # frame of the window manager: the window in it

    def add(self, number, title, program, box, *states, pid=0, main=0, kind=""):
        """A window above all others."""
        self.order.append(number)
        self.boxes[number] = box
        self.facts.update({(number, "_NET_WM_NAME"): title.encode(), (number, "WM_CLASS"): f"{program}\0{program}\0".encode(),
                           (number, "_NET_WM_PID"): [pid], (number, "_NET_WM_STATE"): [f"_NET_WM_STATE_{state}" for state in states],
                           (number, "WM_TRANSIENT_FOR"): [main] if main else [],
                           (number, "_NET_WM_WINDOW_TYPE"): [f"_NET_WM_WINDOW_TYPE_{kind}"] if kind else []})
        self.front = number

    def get(self, window, name):
        if window == self.root:
            listed = [number for number in self.order if number not in self.menus]
            return {"_NET_CLIENT_LIST_STACKING": listed, "_NET_ACTIVE_WINDOW": [self.front]}.get(name, [])
        return self.facts.get((window, name), [])

    atom = lambda self, name: name
    box = lambda self, window: self.boxes.get(window, base.EMPTY)
    about = lambda self, window: types.SimpleNamespace(map_state=2, kind=1, override=window in self.menus) if window in self.boxes else None
    every = lambda self: self.order[::-1]
    top = lambda self, window: window
    monitors = lambda self: [((0, 0, 1280, 800), True)]
    scale = lambda self: 1.0
    now = lambda self: 1
    failed = lambda self: False
    flush = lambda self: None
    pointer = lambda self: (*self.place, self.buttons)

    def at_place(self, left, top, within=0):
        if within:
            return self.framed.get(within, 0)
        return self.over or next((window for window in self.every() if base.inside((left, top), self.boxes[window])), 0)

    def send(self, window, name, *numbers):
        self.log.append((name, window))
        if name == "_NET_ACTIVE_WINDOW" and not self.stubborn:
            self.front = window

    def move(self, left, top):
        self.place = left, top
        self.log.append(("move", left, top))

    def button(self, number, down):
        self.log.append(("button", number, down))

    def key(self, code, down):
        self.log.append(("key", code, down))


TERMINAL, LETTER, FILES = 0x600001, 0x400001, 0x200001


class Desk(unittest.TestCase):
    """A file window, a letter and on top of them our own terminal, which has the keyboard."""

    def setUp(self):
        self.screen = Screen()
        self.send = control("push button", "Send", (120, 300, 80, 30))
        self.name = control("text", "Name", (220, 100, 200, 30), "editable", "single line", text="Ana")
        self.volume = control("slider", "Volume", (120, 200, 200, 30), number=(40.0, 0.0, 100.0))
        self.news = control("check box", "News", (120, 250, 200, 30))
        self.city = control("list item", "Lima", (500, 100, 100, 30), "selectable")
        self.window = control("frame", "Letter", (100, 50, 600, 400), kids=[self.name, self.volume, self.news, self.send, self.city])
        self.program = Program(self.window)
        self.program.actions = {"Send": ["click"], "News": ["click"]}
        self.screen.add(FILES, "Files", "nautilus", (0, 0, 500, 500), pid=12)
        self.screen.add(LETTER, "Letter", "letters", (100, 50, 600, 400), pid=Program.PID)
        self.screen.add(TERMINAL, "Terminal", "xterm", (650, 300, 600, 400), pid=13)
        for module in (act, camera, desk, look):
            self.start(mock.patch.object(module, "here", lambda: self.screen))
        self.start(mock.patch.object(bus, "connection", lambda: self.program))
        self.start(mock.patch.object(camera, "add", lambda *_: None))
        self.start(mock.patch.object(shop, "called", lambda name, pid: name.split("\0")[0]))
        self.start(mock.patch.multiple(desk, own=TERMINAL, last=0, words=[]))
        self.start(mock.patch.multiple(look, known={}, frames={}, last=[], page=None))
        self.start(mock.patch.object(act, "layout", layout))
        self.start(mock.patch.object(act, "free", lambda: None))
        self.start(mock.patch.object(act, "pressed", (0, 0, 0)))
        self.lent = self.start(mock.patch.object(act, "lend"))
        for known in (bus.processes, bus.kits, camera.shots):
            known.clear()
        act.go()

    def start(self, patch):
        self.addCleanup(patch.stop)
        return patch.start()

    def look(self):
        answer = look.look({"limit": 300})
        self.keys = {e["name"]: e["key"] for e in answer["elements"]}
        return answer

    def refused(self, kind, what, *with_):
        with self.assertRaises(Refused) as caught:
            what(*with_)
        self.assertEqual(caught.exception.kind, kind, caught.exception.text)
        return caught.exception.text

    def pointer(self):
        return [entry for entry in self.screen.log if entry[0] in ("move", "button")]


class Windows(Desk):
    def test_work_happens_behind_our_own_terminal(self):
        windows = self.look()["windows"]
        self.assertEqual([(w["title"], w["front"], w["own"]) for w in windows],
                         [("Letter", True, False), ("Terminal", False, True), ("Files", False, False)])

    def test_a_clock_that_stays_on_top_is_not_meant(self):
        self.screen.add(0x800001, "Clock", "clock", (0, 0, 100, 100), "ABOVE")
        self.screen.front = TERMINAL
        self.assertEqual(desk.front_of(desk.every()).title, "Letter")
        self.screen.front = 0x800001
        self.assertEqual(desk.front_of(desk.every()).title, "Clock")
        self.screen.front = TERMINAL
        self.assertEqual(desk.front_of(desk.every()).title, "Clock", "it was used last")
        self.screen.add(0xa00001, "LAL Air", desk.CLASS, (300, 100, 600, 60), "ABOVE", kind="DIALOG")
        desk.every()
        self.assertEqual(desk.front_of(desk.every()).title, "Clock", "writing a request about it is no use of another program")

    def test_the_request_bar_is_no_window_to_work_in(self):
        self.look()
        self.screen.add(0x800001, "LAL Air", desk.CLASS, (300, 100, 600, 60), "ABOVE", "SKIP_TASKBAR", kind="DIALOG")
        windows = desk.every()
        self.assertEqual(([w.title for w in windows], desk.front_of(windows).title), (["Terminal", "Letter", "Files"], "Letter"))
        act.press({"key": self.keys["Send"], "window": str(LETTER)})        # that the bar has the keyboard is no reason to stop
        self.assertEqual(self.screen.front, LETTER)

    def test_panels_and_minimised_windows(self):
        self.screen.add(0x800001, "Panel", "panel", (0, 0, 1280, 30), kind="DOCK")
        self.screen.add(0xa00001, "Notes", "notes", (0, 0, 100, 100), "HIDDEN")
        self.screen.front = TERMINAL
        found = desk.every()
        self.assertEqual([w.title for w in found], ["Notes", "Terminal", "Letter", "Files"])
        self.assertEqual(desk.front_of(found).title, "Letter")
        self.assertEqual(found[0].told(False)["box"], [0, 0, 0, 0])

    def test_what_is_to_be_left_alone(self):
        desk.avoid(["Létter"])
        answer = self.look()
        self.assertEqual((answer["windows"][0]["title"], answer["elements"]), ("private", []))
        for what in (lambda: act.press({"x": 130, "y": 310, "window": str(LETTER)}), lambda: act.shut({"window": str(LETTER)}),
                     lambda: act.type_({"text": "x", "window": str(LETTER)}), lambda: look.under({"x": 110, "y": 60})):
            self.refused("blocked", what)
        self.assertEqual(self.screen.log, [])

    def test_a_question_without_a_title(self):
        """GTK gives none to its messages."""
        self.screen.add(LETTER + 5, "", "letters", (200, 100, 320, 180), "MODAL", pid=Program.PID, main=LETTER, kind="DIALOG")
        self.program.windows += (control("alert", "", (200, 100, 320, 180), kids=[control("push button", "No", (210, 260, 80, 30))]),)
        self.program.at.update({node.path: node for node in [self.program.windows[1], *self.program.windows[1].kids]})
        answer = self.look()
        self.assertEqual([(w["title"], w["id"]) for w in answer["windows"] if w["app"] == "letters"],
                         [("letters", str(LETTER + 5)), ("Letter", str(LETTER))])
        self.assertEqual([e["name"] for e in answer["elements"]], ["No"])
        self.screen.add(LETTER + 6, "", "letters", (0, 0, 9, 9), pid=Program.PID, main=LETTER)
        self.assertEqual(len(desk.every()), 4, "one that is no question is only a part of its window")
        self.assertEqual(desk.now(), LETTER)

    def test_a_dialog_belongs_to_its_window(self):
        self.screen.add(LETTER + 5, "Save changes?", "letters", (200, 100, 300, 200), "MODAL", pid=Program.PID, main=LETTER)
        self.assertTrue(desk.belongs(LETTER + 5, LETTER))
        self.assertFalse(desk.belongs(FILES, LETTER))
        self.assertEqual(desk.behind(desk.front_of(desk.every()), desk.every()), [], "it has to be answered first")
        self.assertIn("question", self.refused("blocked", act.shut, {"window": str(LETTER)}))


class Looking(Desk):
    def test_a_window_is_read(self):
        elements = self.look()["elements"]
        self.assertEqual([(e["role"], e["name"], e["value"]) for e in elements], [
            ("field", "Name", "Ana"), ("list item", "Lima", ""), ("slider", "Volume", "40"), ("check box", "News", ""), ("button", "Send", "")])
        self.assertEqual(elements[0]["box"], [220, 100, 200, 30])

    def test_one_control_is_read_again(self):
        self.look()
        self.name.text = "Eva"
        self.assertEqual(look.reread({"key": self.keys["Name"]})["element"]["value"], "Eva")
        del self.program.at[self.send.path]
        self.assertIsNone(look.reread({"key": self.keys["Send"]})["element"])
        self.assertIsNone(look.reread({"key": "never seen"})["element"])

    def test_a_control_that_is_read_again_is_the_same(self):
        """The main program takes one that got another name for something else. Tried with everything that the tests of the reading show."""
        trees.clear()
        for name in unittest.defaultTestLoader.getTestCaseNames(Reading):
            getattr(Reading(name), name)()
        self.assertGreater(len(trees), 15)
        for tree in trees:
            self.program, self.screen.boxes[LETTER] = Program(tree), tree.box
            self.screen.facts[LETTER, "_NET_WM_NAME"] = tree.name.encode()
            for told in self.look()["elements"]:
                with self.subTest(f"{told['role']} {told['name']}"):
                    self.assertEqual(look.reread({"key": told["key"]})["element"], told)

    def test_a_row_that_is_wider_than_its_list(self):
        """Its middle would lie on something else."""
        row = control("list item", "Rome", (120, 100, 1000, 30), "selectable")
        cities = control("list", "Cities", (120, 100, 200, 90), kids=[row])
        self.program = Program(control("frame", "Letter", (100, 50, 600, 400), kids=[cities, self.send]))
        self.assertEqual({e["name"]: e["box"] for e in self.look()["elements"]}["Rome"], [120, 100, 200, 30])
        self.assertEqual(look.reread({"key": self.keys["Rome"]})["element"]["box"], [120, 100, 200, 30])
        row.box = (120, 300, 1000, 30)
        self.assertIsNone(look.reread({"key": self.keys["Rome"]})["element"], "the list was moved on, and now another control is at this place")
        self.screen.boxes[LETTER] = (150, 50, 600, 400)
        row.box = (170, 100, 1000, 30)
        self.assertEqual(look.reread({"key": self.keys["Rome"]})["element"]["box"][:2], [170, 100], "the whole window has moved")

    def test_libreoffice_forgets_its_menu_bar(self):
        """What it says about places inside its window is too high by the height of the menu bar, also when one control is asked alone."""
        bold = control("toggle button", "Bold", (300, 80, 30, 30))
        pane = control("root pane", "", (100, 25, 600, 400), kids=[bold])
        self.program = Program(control("frame", "Letter", (100, 50, 600, 400), kids=[pane]))
        told = next(e for e in self.look()["elements"] if e["name"] == "Bold")
        self.assertEqual(told["box"], [300, 105, 30, 30])
        self.assertEqual(look.reread({"key": told["key"]})["element"]["box"], [300, 105, 30, 30])

    def test_an_open_list_of_gtk_4_is_where_the_screen_says(self):
        """The program counts places in it as if it began at the corner of its button."""
        rows = [control("option pane", "", (300, 60 + 30 * i, 200, 30), "selectable", kids=[control("label", name, (310, 60 + 30 * i, 80, 30))])
                for i, name in enumerate(("Basic", "Advanced"))]
        opened = control("panel", "", (300, 60, 200, 150), kids=[control("list", "", (300, 60, 200, 60), kids=rows)])
        button = control("toggle button", "Mode", (300, 60, 100, 30), "has popup", kids=[opened])
        self.program = Gtk4(control("frame", "Letter", (100, 50, 600, 400), kids=[button]))
        self.screen.menus.add(LETTER + 9)
        self.screen.add(LETTER + 9, "", "letters", (420, 200, 200, 150), pid=Program.PID)
        self.screen.front = LETTER
        boxes = {e["name"]: e["box"] for e in self.look()["elements"]}
        self.assertEqual(boxes, {"Basic": [420, 200, 200, 30], "Advanced": [420, 230, 200, 30], "Mode": [300, 60, 100, 30]})
        act.press({"key": self.keys["Advanced"], "window": str(LETTER)})
        self.assertEqual(self.pointer()[0], ("move", 520, 245))

    def pages(self, *names, tabs=(), focus="", title="Letter", drawn=""):
        """A window of GTK 4 with pages that lie on one another. It says of all of them that they can be seen. Returns what the look tells."""
        made, picture = [], bytearray(b"\xff" * 600 * 400 * 4)
        for i, name in enumerate(names):
            texts = [control("label", f"{name} {k}", (130 + 40 * i, 120 + 50 * k + 20 * i, 120, 18)) for k in range(3)]
            edit = control("text", "", (120, 300, 460, 130), "editable", "multi line", *(["focused"] if name == focus else []), text=f"In {name}.")
            made.append(control("panel", "", (120, 100, 480, 340), kids=[*texts, edit]))
            for x, y, w, h in [t.box for t in texts] if name == drawn else ():
                for row in range(y - 50 + 4, y - 50 + h - 4):
                    picture[4 * (600 * row + x - 100 + 10):4 * (600 * row + x - 100 + 60)] = b"\x20" * 200
        bar = [control("page tab", name, (120 + 90 * i, 60, 90, 30)) for i, name in enumerate(tabs)]
        self.program = Gtk4(control("frame", title, (100, 50, 600, 400), kids=[*bar, control("panel", "", (120, 100, 480, 340), kids=made)]))
        self.screen.facts[LETTER, "_NET_WM_NAME"] = title.encode()
        surface = types.SimpleNamespace(get_data=lambda: memoryview(picture), get_stride=lambda: 2400)
        with mock.patch.object(camera, "window", return_value=(surface, (100, 50, 600, 400))):
            return [e["name"] or e["value"] for e in self.look()["elements"] if e["role"] != "tab"]

    def test_a_menu_in_a_window_that_fills_the_screen(self):
        """GTK 3 counts from the corner of the menu for what is in it. Only its places on the screen are right."""
        entry = control("menu item", "Open", (0, 45, 150, 25))
        view = control("menu", "File", (0, 20, 50, 25), kids=[entry])
        self.program = Program(control("frame", "Letter", (0, 0, 1280, 800), kids=[control("menu bar", "", (0, 20, 1280, 25), kids=[view])]))
        self.program.GetExtents = lambda node, kind: (0, 0, 150, 25) if node is entry and kind == bus.WINDOW else node.box
        self.screen.boxes[LETTER] = (0, 0, 1280, 800)
        for kit, wanted in (("gtk 3.24", [0, 45, 150, 25]), ("Qt 5.15", [0, 45, 150, 25])):
            self.program.kit = kit
            bus.kits.clear()
            self.assertEqual(self.look()["elements"][0]["box"], wanted, kit)

    def test_a_menu_of_gtk_4_has_its_words_in_labels(self):
        entry = control("radio menu item", "", (110, 100, 180, 30), "checked", label="Advanced")
        face = control("toggle button", "View", (110, 60, 80, 30), "pressed")
        menu = control("menu", "View", (110, 95, 200, 80), kids=[entry])
        view = control("push button", "View", (110, 60, 80, 30), "has popup", "expanded", kids=[face, menu])
        self.program = Gtk4(control("frame", "Letter", (100, 50, 600, 400), kids=[view]))
        self.assertEqual([(e["role"], e["name"], e["states"]) for e in self.look()["elements"]],
                         [("menu item", "Advanced", ["checked"]), ("button", "View", ["expanded"])])

    def test_pages_of_gtk_4_that_were_replaced(self):
        page = lambda name: [f"{name} 0", f"{name} 1", f"{name} 2", f"In {name}."]
        self.assertEqual(self.pages("Sound", "Network", "Mouse", drawn="Network"), page("Network"), "only these words are really there")
        self.assertEqual(self.pages("Sound", "Network", focus="Sound", drawn="Network"), page("Sound"), "where the keyboard is, there is the page")
        self.assertEqual(self.pages("One", "Two", "Three", tabs=("one.txt", "two.txt", "three.txt"), title="two.txt - Editor"), page("Two"))
        self.assertEqual(self.pages("Start", "Details"), page("Details"), "the last one is the newest")

    def test_things_that_lie_on_a_page(self):
        """A message at the edge of a page does not replace it."""
        page = control("panel", "", (120, 100, 480, 340), kids=[control("label", "Mail", (130, 120, 60, 18))])
        toast = control("panel", "", (120, 100, 480, 40), kids=[control("push button", "Undo", (500, 105, 80, 30))])
        self.program = Gtk4(control("frame", "Letter", (100, 50, 600, 400), kids=[control("panel", "", (120, 100, 480, 340), kids=[page, toast])]))
        self.assertEqual({e["name"] for e in self.look()["elements"]}, {"Mail", "Undo"})

    def test_a_window_of_gtk_4_has_moved(self):
        self.program = Gtk4(self.window)
        self.look()
        self.screen.boxes[LETTER] = (170, 80, 600, 400)
        self.assertEqual(look.reread({"key": self.keys["Send"]})["element"]["box"], [190, 330, 80, 30])
        self.assertEqual(look.reread({"key": self.keys["Send"]})["element"]["box"], [190, 330, 80, 30], "it moved only once")

    def test_the_control_under_a_place(self):
        self.assertEqual(look.under({"x": 130, "y": 310})["element"]["name"], "Send")

    def test_only_what_can_be_seen_of_a_long_list(self):
        cities = control("list", "Cities", (100, 50, 200, 300), kids=[
            control("list item", f"City {i}", (100, 50 + 30 * (i - 5000), 200, 30), *([] if 5000 <= i < 5010 else ["defunct"]))
            for i in range(10000)])
        self.program = Program(control("frame", "Letter", (100, 50, 600, 400), kids=[cities]))
        names = [e["name"] for e in self.look()["elements"]]
        self.assertEqual(names, [f"City {i}" for i in range(5000, 5010)])
        self.assertLess(self.program.asked, 250)

    def test_a_spreadsheet(self):
        """A million rows, and the first cell in view is B3."""
        said, across, down = {(3, 1): "Rent", (3, 2): "900", (4, 1): "Food"}, 16384, 1048576

        class Sheet(Program):
            NRows, NColumns = down, across

            def Get(self, node, face, name):
                return getattr(self, name) if node.kind == "table" and name.startswith("N") and name != "Name" else super().Get(node, face, name)

            def GetAccessibleAt(self, node, row, column):
                path = f"/cell/{row}/{column}"
                if path not in self.at:
                    states = {"showing": 2 <= row < 22 and 1 <= column < 9, "focused": (row, column) == (10, 4)}
                    cell = Node("", path, "table cell", f"{chr(65 + column)}{row + 1}", (100 + 60 * column, 100 + 20 * row, 60, 20),
                                ("enabled", "visible", "editable", *(name for name, on in states.items() if on)))
                    cell.text, cell.place = said.get((row, column), ""), row * across + column
                    self.at[path] = cell
                return self.NAME, path

            GetAccessibleAtPoint = lambda self, node, x, y, kind: self.GetAccessibleAt(node, 2, 1)
            GetIndexInParent = lambda self, node: node.place
            GetRowAtIndex = lambda self, node, i: i // across
            GetColumnAtIndex = lambda self, node, i: i % across
        table = control("table", "Sheet Budget", (160, 140, 480, 400), "manages descendants")
        self.program = Sheet(control("frame", "Letter", (100, 50, 600, 500), kids=[table]))
        self.screen.boxes[LETTER] = (100, 50, 600, 500)
        elements = [e for e in self.look()["elements"] if e["role"] == "cell"]
        self.assertEqual([(e["name"], e["value"], e["place"]) for e in elements],
                         [("B3", "", ""), ("B4", "Rent", ""), ("C4", "900", "Rent"), ("D4", "", "Rent"), ("B5", "Food", ""), ("C5", "", "Food"),
                          ("B6", "", ""), ("E11", "", "")])
        self.assertLess(self.program.asked, 900)
        for told in elements:
            self.assertEqual(look.reread({"key": told["key"]})["element"], told)
        cell = self.program.at["/cell/3/2"]
        with mock.patch.object(act, "write", lambda text, window: setattr(cell, "text", text.strip())):
            act.put({"key": self.keys["C4"], "window": str(LETTER), "text": "950"})
        self.assertIn(("button", 1, True), self.screen.log, "it gets a click before something is typed into it")
        self.assertEqual(look.reread({"key": self.keys["C4"]})["element"]["value"], "950")

    def test_a_program_that_hangs(self):
        self.look()
        self.program.busy = True
        answer = self.look()
        self.assertEqual((answer["stuck"], answer["elements"], answer["windows"][0]["title"]), ("Letter", [], "Letter"))
        self.assertIn("does not answer", self.refused("timeout", look.get, look.known and next(iter(look.known))))

    def test_a_control_without_an_address(self):
        """GTK 4 tells of one that way as long as it has not announced it."""
        self.program.ref = lambda node: ("", bus.NOWHERE) if node is self.volume else (Program.NAME, node.path)
        answer = self.look()
        self.assertEqual([e["name"] for e in answer["elements"]], ["Name", "Lima", "News", "Send"])
        self.assertFalse(answer["cut"])

    def test_when_the_time_is_up_the_rest_is_told(self):
        """Some parts answer and one does not."""
        slow = self.volume.path
        real = self.program.answer
        self.program.answer = lambda path, *rest: real(path, *rest) if path != slow else (_ for _ in ()).throw(Failed("no reply", True))
        answer = self.look()
        self.assertTrue(answer["cut"])
        self.assertEqual([e["name"] for e in answer["elements"]], ["Name", "Lima", "News", "Send"])

    def test_a_whole_text(self):
        self.name.text = "x" * 3000
        self.assertEqual(len(self.look()["elements"][0]["value"]), 400)
        self.assertEqual(len(look.text({"key": self.keys["Name"]})["text"]), 3000)


class Places(unittest.TestCase):
    def test_programs_count_in_their_own_ways(self):
        client, seen, frame = (110, 80, 600, 400), (100, 50, 620, 440), (100, 50, 620, 440)
        self.assertEqual(bus.fit(*[(0, 0, 1280, 800)] * 5).kind, bus.WINDOW, "GTK 4 says 0, 0 of everything, and here it is right for the window")
        self.assertEqual(bus.fit(*[(0, 0, 1280, 800)] * 5, knows=True).kind, bus.SCREEN)
        cases = {"as it is": ((110, 80, 600, 400), (0, 0, 600, 400), (10, 20, 30, 40), (10, 20, 30, 40), bus.SCREEN),
                 "in units of two pixels": ((55, 40, 300, 200), (0, 0, 300, 200), (60, 50, 30, 40), (120, 100, 60, 80), bus.SCREEN),
                 "always at 0, 0": ((0, 0, 600, 400), (0, 0, 600, 400), (10, 20, 30, 40), (120, 100, 30, 40), bus.WINDOW),
                 "does not know where it is": ((7, 7, 600, 400), (0, 0, 600, 400), (10, 20, 30, 40), (120, 100, 30, 40), bus.WINDOW)}
        for name, (screen, window, told, wanted, kind) in cases.items():
            with self.subTest(name):
                places = bus.fit(screen, window, client, seen, frame)
                self.assertEqual((places.kind, places.box(told)), (kind, wanted))

    def test_what_is_not_on_the_screen_has_no_place(self):
        self.assertEqual(bus.Places().box((-2 ** 31, -2 ** 31, 10, 10)), base.EMPTY)


# Comparing pictures ---------------------------------------------------------------------------------------------------------------

class Comparing(Desk):
    """Whether something was drawn, on a white window with a dark ground around it."""

    def setUp(self):
        super().setUp()
        self.stride = 4 * 600 + 12
        self.pixels = bytearray(b"\xff\xff\xff\x00" * 600 + b"\x55" * 12) * 400
        surface = types.SimpleNamespace(get_data=lambda: memoryview(self.pixels), get_stride=lambda: self.stride)
        self.start(mock.patch.object(camera, "window", lambda front, popups: (surface, tuple(front.box))))

    def dot(self, x, y, w, h, red, green, blue):
        """Paints a box; places are those of the screen."""
        for line in range(y - 50, y - 50 + h):
            at = self.stride * line + 4 * (x - 100)
            self.pixels[at:at + 4 * w] = bytes((blue, green, red, 7)) * w

    def snap(self, *box, grid=(4, 2)):
        answer = camera.snap({"box": box, "grid": grid})
        return answer, base64.b64decode(answer["busy"]), base64.b64decode(answer["mean"])

    def test_how_a_part_looks(self):
        self.dot(200, 100, 50, 50, 200, 100, 0)
        self.dot(260, 100, 10, 50, 0, 0, 0)
        answer, busy, mean = self.snap(200, 100, 200, 100)
        self.assertEqual((answer["box"], answer["grid"], list(busy)), ([200, 100, 200, 100], [4, 2], [0, 255, 0, 0, 0, 0, 0, 0]))
        self.assertEqual([tuple(mean[i:i + 3]) for i in (0, 3, 6)], [(200, 100, 0), (204, 204, 204), (255, 255, 255)])
        self.assertEqual(self.snap(690, 440, 200, 100, grid=(48, 32))[0]["box"], [690, 440, 10, 10], "only what is in the window")
        self.assertIn("not on the screen", self.refused("gone", self.snap, 900, 100, 50, 50))

    def test_a_palette_in_front_of_the_sheet(self):
        """The sheet is behind it, and where the palette lies nothing can be drawn."""
        self.screen.add(LETTER + 5, "Brushes", "letters", (120, 60, 190, 60), pid=Program.PID, main=LETTER)
        answer, busy, _ = self.snap(200, 100, 200, 100)
        self.assertEqual(list(busy), [255, 255, 255, 0, 0, 0, 0, 0])
        self.assertEqual(camera.compare({"snap": answer["snap"]})["box"], None)
        self.screen.front = LETTER
        self.assertEqual(camera.compare({"snap": answer["snap"]})["box"], None, "it is the same window")

    def test_what_has_changed(self):
        number = self.snap(200, 100, 200, 100)[0]["snap"]
        same = camera.compare({"snap": number, "points": [[210, 110]]})
        self.assertEqual((same["box"], same["share"], same["points"], base64.b64decode(same["cells"])), (None, 0, "0", bytes(8)))
        self.dot(210, 110, 20, 4, 0, 0, 0)
        self.dot(300, 180, 1, 1, 255, 255, 100)         # one pixel, and only its blue
        self.dot(350, 120, 40, 40, 240, 240, 240)       # hardly to be seen
        self.dot(420, 120, 40, 40, 0, 0, 0)             # beside it
        change = camera.compare({"snap": number, "points": [[215, 111], [233, 112], [234, 113], [300, 176], [390, 190], [205, 90]], "near": 4})
        self.assertEqual((change["box"], change["share"], change["points"]), ([210, 110, 91, 71], 81 / 20000, "110100"))
        self.assertEqual(list(base64.b64decode(change["cells"])), [9, 0, 0, 0, 0, 0, 1, 0])

    def test_what_cannot_be_compared(self):
        numbers = [self.snap(200, 100, 100, 100)[0]["snap"] for _ in range(camera.MOST + 1)]
        self.assertIn("not kept", self.refused("gone", camera.compare, {"snap": numbers[0]}))
        self.assertEqual(camera.compare({"snap": numbers[1]})["share"], 0)
        self.screen.boxes[LETTER] = (130, 50, 600, 400)
        self.assertIn("another place", self.refused("moved", camera.compare, {"snap": numbers[1]}))
        self.screen.front = FILES
        self.assertIn("Another window", self.refused("moved", camera.compare, {"snap": numbers[1]}))
        desk.avoid(["Files"])
        self.refused("blocked", self.snap, 0, 0, 100, 100)

    def test_the_arithmetic_with_all_pixels_at_once(self):
        """The same as looking at one after the other."""
        change = random.Random(4)
        for count in (1, 2, 3, 500):
            a = bytes(change.randrange(256) for _ in range(4 * count))
            b = bytes(max(0, min(255, value + change.choice((0, 0, 24, -24, 25, -25, 200)))) for value in a)
            far = [any(abs(a[4 * i + k] - b[4 * i + k]) > camera.UNLIKE for k in range(3)) for i in range(count)]
            self.assertEqual(camera.unlike(a, b), bytes(far))

    def test_empty_room_is_no_sheet(self):
        front, empty = desk.front_of(desk.every()), lambda: camera.bare(front)((200, 100, 200, 100))
        self.assertFalse(empty(), "white, like a new sheet")
        self.dot(200, 100, 200, 100, 246, 245, 244)
        self.assertTrue(empty())
        self.dot(200, 100, 5, 100, 0, 0, 0)
        self.assertFalse(empty(), "something is shown there")


# Acting ---------------------------------------------------------------------------------------------------------------------------

class Acting(Desk):
    def setUp(self):
        super().setUp()
        self.look()
        self.q = {"window": str(LETTER)}

    def press(self, name, **more):
        return act.press({**self.q, "key": self.keys[name], **more})["how"]

    def put(self, name, text):
        return act.put({**self.q, "key": self.keys[name], "text": text})["how"]

    def test_a_button_is_asked_to_do_it(self):
        self.assertEqual((self.press("Send"), self.program.done, self.pointer()), ("control", [("click", "Send")], []))
        self.assertEqual(self.screen.front, LETTER, "the window comes to the front first")

    def test_what_cannot_be_asked_gets_the_pointer(self):
        self.assertEqual(self.press("Lima"), "pointer")
        self.assertEqual(self.pointer(), [("move", 550, 115), ("button", 1, True), ("button", 1, False), ("move", 900, 700)])
        self.screen.log.clear()
        self.press("Send", times=2)
        self.assertEqual([entry for entry in self.pointer() if entry[0] == "button"], [("button", 1, True), ("button", 1, False)] * 2)

    def test_programs_that_go_deaf_get_the_pointer(self):
        """GTK 3 opens a dialog while it answers, and hears nothing more until the dialog is closed."""
        self.program.kit = "gtk 3.24"
        bus.kits.clear()
        self.assertEqual((self.press("Send"), self.program.done), ("pointer", []))
        self.assertIn(("move", 160, 315), self.pointer())
        self.screen.over = FILES
        self.assertEqual((self.press("Send"), self.program.done), ("control", [("click", "Send")]), "the pointer does not reach it")

    def test_two_presses_at_one_place_are_no_double_press(self):
        with mock.patch.object(act, "rest") as waited:
            self.press("Lima")
            self.assertLess(max(call.args[0] for call in waited.call_args_list), 0.1)
            waited.reset_mock()
            self.press("Lima")
            self.assertGreater(max(call.args[0] for call in waited.call_args_list), 0.3)
            waited.reset_mock()
            act.click((300, 400), LETTER, "left", 1)
            self.assertLess(max(call.args[0] for call in waited.call_args_list), 0.1, "far away from the last one")

    def test_a_box_that_does_not_change_gets_the_pointer(self):
        self.program.DoAction = lambda node, i: True
        self.assertEqual(self.press("News"), "pointer")

    def test_a_box_in_a_list_is_ticked_without_opening_its_row(self):
        """The action “activate” of a cell is the double click on its row."""
        cells = [control("table cell", "", (120, 100, 30, 25), "checked"), control("table cell", "Music", (150, 100, 100, 25), "selectable")]
        self.program = Program(control("frame", "Letter", (100, 50, 600, 400), kids=[control("table", "Options", (120, 100, 200, 50), kids=cells)]))
        self.program.actions = {"": ["expand or contract", "edit", "activate"]}
        self.look()
        self.assertEqual((self.press("Music"), self.program.done), ("pointer", []))
        self.assertEqual(self.pointer()[0], ("move", 135, 112), "the box itself, not the words beside it")

    def test_an_opened_menu_is_not_closed_again(self):
        """Some programs do not say that a menu is open, but the X server shows it."""
        view = control("menu", "View", (120, 60, 50, 25))
        self.program = Program(control("frame", "Letter", (100, 50, 600, 400), kids=[control("menu bar", "", (100, 60, 600, 25), kids=[view])]))
        self.program.actions = {"View": ["click"]}

        def opens(node, i):
            self.screen.menus.add(LETTER + 9)
            self.screen.add(LETTER + 9, "", "letters", (120, 85, 150, 200), pid=Program.PID)
            self.screen.front = LETTER
            return True
        self.look()
        self.program.DoAction = opens
        self.assertEqual((self.press("View"), self.pointer()), ("control", []))

    def test_a_press_that_would_reach_something_else(self):
        self.screen.over = FILES
        self.assertIn("“Files” came to the front", self.refused("moved", self.press, "Lima"))
        self.screen.facts[9, "WM_CLASS"] = f"{desk.CLASS}\0".encode()
        self.screen.over = 9
        self.assertIn("drawing", self.refused("failed", self.press, "Lima"))
        self.screen.over, self.screen.framed = 8, {8: 9}
        self.assertIn("drawing", self.refused("failed", self.press, "Lima"), "it is the same with a frame around it")
        self.assertEqual(self.pointer(), [])

    def test_the_window_of_a_call_steps_aside(self):
        """A press finds the frame that the window manager has put around it, which does not say whose it is."""
        asked = []
        self.screen.over = 9
        with mock.patch.object(board, "aside", lambda *at: (asked.append(at), setattr(self.screen, "over", 0))):
            self.assertEqual(self.press("Lima"), "pointer")
            self.press("Lima")
        self.assertEqual(asked, [(550, 115)], "nothing is asked when nothing is in the way")

    def test_controls_that_cannot_be_used(self):
        self.send.states -= {"enabled", "sensitive"}
        self.assertIn("“Send” is switched off", self.refused("failed", self.press, "Send"))
        self.name.states -= {"editable"}
        self.look()
        self.assertIn("only be read", self.refused("failed", self.put, "Name", "x"))
        del self.program.at[self.news.path]
        self.refused("gone", self.press, "News")

    def test_numbers(self):
        self.assertEqual((self.put("Volume", "65"), self.put("Volume", "50 %"), self.put("Volume", "1,5")), ("control",) * 3)
        self.assertEqual(self.program.done, [("CurrentValue", 65.0), ("CurrentValue", 50.0), ("CurrentValue", 1.5)])
        self.assertIn("goes from 0 to 100", self.refused("failed", self.put, "Volume", "300"))
        self.assertIn("“loud” is not a number", self.refused("failed", self.put, "Volume", "loud"))

    def test_a_text_is_set_and_checked(self):
        self.assertEqual((self.put("Name", "Ana Pérez"), self.name.text), ("control", "Ana Pérez"))
        self.name.name = "Stubborn"
        self.refused("unsupported", self.put, "Name", "Eva")

    def test_cells_of_gtk_3(self):
        """A click on a cell that can be changed opens a box for it, and takes the keyboard from the table."""
        price, fruit = control("table cell", "1.20", (320, 100, 100, 25)), control("table cell", "Apple", (220, 100, 100, 25))
        heads = [control("table column header", name, (220 + 100 * i, 75, 100, 25)) for i, name in enumerate(("Fruit", "Price"))]
        fruits = control("table", "Fruit", (220, 75, 200, 50), kids=[*heads, fruit, price])
        self.program = Program(control("frame", "Letter", (100, 50, 600, 400), kids=[fruits]))
        self.program.actions = {"1.20": ["edit", "activate"], "Apple": ["edit", "activate"]}
        self.program.GrabFocus = lambda node: fruits.__setattr__("states", fruits.states | {"focused"}) or True
        real = self.screen.button

        def button(number, down):
            real(number, down)
            if base.inside(self.screen.place, price.box):
                fruits.states -= {"focused"}
        self.screen.button = button
        self.look()
        with mock.patch.object(act, "write", side_effect=lambda text, window: setattr(price, "name", text.strip())) as written:
            self.assertEqual((self.put("1.20", "1.50"), written.call_args.args[0]), ("control", "1.50\n"))
            written.reset_mock()
            self.refused("unsupported", self.put, "Apple", "Plum")
            written.assert_not_called()

    def stroke(self, *lines_, **more):
        return act.stroke({**self.q, "lines": lines_, **more})

    def test_the_window_in_front_was_just_closed(self):
        """The window manager still names it for a moment."""
        real, named = self.screen.get, [999, 999]
        self.screen.get = lambda window, name: [named.pop()] if name == "_NET_ACTIVE_WINDOW" and named else real(window, name)
        self.assertEqual(self.stroke([[200, 200], [210, 200]]), {"done": 1})

    def test_lines_are_drawn(self):
        self.assertEqual(self.stroke([[200, 200], [260, 200], [260, 240]], [[300, 300], [300.4, 310.2]]), {"done": 2})
        log = self.pointer()
        first, last = log.index(("button", 1, True)), log.index(("button", 1, False))
        self.assertEqual((log[first - 1], log[last - 1]), (("move", 200, 200), ("move", 260, 240)))
        way = [entry[1:] for entry in log[first - 1:last] if entry[0] == "move"]
        self.assertLessEqual(max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(way, way[1:])), act.STRIDE)
        self.assertIn((260, 200), way, "no corner is cut")
        self.assertEqual([entry for entry in log if entry[0] == "button"], [("button", 1, True), ("button", 1, False)] * 2)
        self.assertEqual(log[-1], ("move", 900, 700), "the pointer goes back")

    def test_a_key_that_is_held_while_something_is_drawn(self):
        self.stroke([[200, 200], [230, 200]], hold="shift")
        kept = [entry for entry in self.screen.log if entry[0] in ("key", "button")]
        self.assertEqual(kept, [("key", 50, True), ("button", 1, True), ("button", 1, False), ("key", 50, False)])

    def test_the_owner_takes_the_mouse_from_us(self):
        """Their hand adds to every one of our movements."""
        real = self.screen.move
        self.screen.move = lambda left, top: (real(left, top), setattr(self.screen, "place", (left, top + 2)))
        with mock.patch.object(watch, "say") as heard, mock.patch.multiple(watch, on=True, told={}, used=None, hand=None):
            self.refused("stopped", self.stroke, [[200, 200], [400, 200]])
            self.assertEqual(heard.call_args.args[0], {"event": "owner", "what": "mouse"})
            self.assertIsNotNone(watch.used)
        self.assertEqual(self.screen.log[-1], ("button", 1, False), "nothing is held any more, and the pointer stays where they have it")
        self.assertLess(len(self.screen.log), 20)
        self.assertFalse(watch.busy.is_set())

    def test_the_owner_types_while_something_is_drawn(self):
        real = self.screen.move

        def move(left, top):
            real(left, top)
            if 300 < left < 500:
                watch.theirs("keys", time.monotonic())
        self.screen.move = move
        with mock.patch.multiple(watch, on=False, used=None, hand=None):
            self.refused("stopped", self.stroke, [[200, 200], [500, 200]])
        self.assertEqual(self.screen.log[-2:], [("button", 1, False), ("move", 900, 700)])

    @unittest.skipIf(time.get_clock_info("monotonic").resolution > 0.001, "before Python 3.13 the clock of Windows goes in steps of 16 ms")
    def test_the_owner_takes_the_mouse_just_before(self):
        ready = act.ready
        used = lambda q: (ready(q), watch.theirs("mouse", time.monotonic()))[0]
        with mock.patch.multiple(watch, on=False, used=None, hand=None), mock.patch.object(act, "ready", used):
            self.refused("stopped", self.stroke, [[200, 200], [500, 200]])
        self.assertNotIn(("button", 1, True), self.screen.log)

    def test_nothing_is_drawn_on_another_window(self):
        self.refused("gone", self.stroke, [[200, 200], [5000, 200]])
        self.assertEqual(self.pointer(), [])
        real = self.screen.move
        self.screen.move = lambda left, top: (real(left, top), left > 300 and setattr(self.screen, "front", FILES))
        self.assertIn("“Files”", self.refused("moved", self.stroke, [[200, 200], [600, 200]]))
        self.assertEqual(self.pointer()[-2][:2], ("button", 1), "it lets go")

    def test_nothing_is_typed_into_another_window(self):
        real = self.screen.key

        def key(code, down):
            real(code, down)
            if len(self.screen.log) > 40:
                self.screen.front = FILES           # it comes up while something is typed
        self.screen.key = key
        self.assertIn("“Files” came to the front", self.refused("moved", act.type_, {**self.q, "text": "abcet" * 40}))
        self.assertLess(len(self.screen.log), 2 * 200)
        self.screen.stubborn = True
        self.refused("moved", act.type_, {**self.q, "text": "abc"})

    def test_the_pointer_rests_on_something_and_goes_home(self):
        home = self.screen.place
        self.assertEqual(act.hover({**self.q, "x": 300, "y": 220}), {})
        self.assertEqual(act.hover({**self.q, "x": 340, "y": 220}), {})
        self.assertEqual(self.pointer(), [("move", 297, 220), ("move", 300, 220), ("move", 337, 220), ("move", 340, 220)])
        act.hover({})
        self.assertEqual(self.screen.place, home)
        act.hover({**self.q, "x": 300, "y": 220})
        self.screen.place = 640, 480                # the owner takes the mouse, and keeps it
        act.hover({})
        self.assertEqual(self.screen.place, (640, 480))

    def test_letters_that_no_key_makes(self):
        act.type_({**self.q, "text": "a“b"})
        self.assertEqual([entry[1] for entry in self.screen.log if entry[0] == "key" and entry[2]], [10, 201, 11])
        self.assertEqual([list(call.args[0]) for call in self.lent.call_args_list], [[("“", 201)], [("", 201)]])

    def test_stop_lets_go_of_every_key_at_once(self):
        with mock.patch.object(act, "rest", side_effect=lambda _: act.stop() or act.check()):
            self.refused("stopped", act.keys, {**self.q, "keys": "ctrl+shift+t"})
        self.assertEqual([entry for entry in self.screen.log if entry[0] == "key"],
                         [("key", 37, True), ("key", 50, True), ("key", 14, True), ("key", 14, False), ("key", 50, False), ("key", 37, False)])
        self.refused("stopped", self.press, "Send")
        act.go()
        self.assertEqual(self.press("Send"), "control")

    def test_keys_that_only_the_owner_may_press(self):
        self.refused("blocked", act.keys, {**self.q, "keys": "alt+ctrl+delete"})
        self.assertEqual(self.screen.log, [])

    def test_the_wheel_stays_away_from_what_it_would_turn(self):
        volume = next(thing for thing in look.last if thing.name == "Volume")
        x, y = act.calm_place((120, 180, 200, 70))
        self.assertFalse(base.inside((x, y), volume.box))

    def test_windows_are_arranged(self):
        act.arrange({**self.q, "how": "maximize"})
        act.shut(self.q)
        self.assertEqual(self.screen.log, [("_NET_WM_STATE", LETTER), ("_NET_CLOSE_WINDOW", LETTER)])
        self.refused("unsupported", act.arrange, {**self.q, "how": "sideways"})
        self.refused("gone", act.shut, {"window": "99"})


# The owner -------------------------------------------------------------------------------------------------------------------------

class Owner(unittest.TestCase):
    MOUSE, KEYBOARD, OURS, ESCAPE = 10, 11, 5, 9

    def setUp(self):
        self.screen, self.now, self.heard = Screen(), 100.0, []
        self.screen.add(LETTER, "Letter", "letters", (0, 0, 600, 800))
        self.screen.add(TERMINAL, "Terminal", "xterm", (650, 0, 600, 800))
        self.screen.front = LETTER
        self.screen.device = {self.MOUSE: "Mouse", self.KEYBOARD: "Keyboard", self.OURS: "Virtual core XTEST pointer"}.get
        self.screen.place, self.screen.at = (300, 300), 0
        codes = types.SimpleNamespace(XkbKeycodeToKeysym=lambda at, code, group, level: watch.ESCAPE if code == self.ESCAPE else code)
        here = lambda: self.screen
        for patch in (mock.patch.multiple(watch, x=codes, here=here, time=types.SimpleNamespace(monotonic=lambda: self.now), on=True, used=None,
                                          pressed=None, hand=None, told={}, say=lambda data: self.heard.append(data["what"])),
                      mock.patch.multiple(desk, here=here, own=TERMINAL)):
            patch.start()
            self.addCleanup(patch.stop)
        self.watcher = watch.Watcher(self.screen)

    def move(self, *places, device=MOUSE, pause=0.02):
        for place in places:
            self.now += pause
            self.screen.place = place
            self.watcher.take(watch.MOTION, device, 0)

    def key(self, code, pause=0.3):
        self.now += pause
        self.watcher.take(watch.KEY, self.KEYBOARD, code)
        self.watcher.take(watch.KEY_UP, self.KEYBOARD, code)

    def test_a_movement(self):
        self.move((304, 300), (300, 300), (303, 302), pause=0.3)
        self.assertEqual(self.heard, [], "a table that shakes")
        self.move((306, 300), (312, 300), (330, 300), (360, 300))
        self.assertEqual(self.heard, ["mouse"], "told once")

    def test_while_we_lead_the_pointer_our_steps_are_not_theirs(self):
        watch.busy.set()
        self.addCleanup(watch.busy.clear)
        self.move((340, 300), (380, 300), (420, 300))
        self.assertEqual(self.heard, [], "act.Hand notices them, because only it knows where the pointer should be")

    def test_our_own_pointer_is_not_the_owner(self):
        self.move((500, 500), (300, 300), device=self.OURS)
        self.move((301, 300))
        self.assertEqual((self.heard, watch.idle()["seconds"]), ([], 1000))

    def test_escape(self):
        self.key(self.ESCAPE)
        self.key(self.ESCAPE)
        self.key(self.ESCAPE)
        self.assertEqual([what for what in self.heard if what != "keys"], ["escape", "escape twice", "escape"])
        self.heard.clear()
        self.key(30)
        self.key(self.ESCAPE)
        self.key(self.ESCAPE, pause=1.5)
        self.assertNotIn("escape twice", self.heard)

    def test_typing_in_our_own_terminal(self):
        self.screen.front = TERMINAL
        self.key(30)
        self.move((800, 300), (900, 300))
        self.assertEqual(self.heard, [])
        self.key(self.ESCAPE)
        self.assertEqual(self.heard, ["escape"])

    def test_writing_a_request_in_the_bar(self):
        self.screen.add(0x800001, "LAL Air", desk.CLASS, (200, 100, 600, 60), "ABOVE", kind="DIALOG")
        self.key(30)
        self.move((300, 120), (400, 120))
        self.assertEqual((self.heard, watch.idle()["seconds"]), ([], 1000))

    def test_using_the_window_of_a_call(self):
        """It has a frame that the window manager has put around it, and that does not say whose it is."""
        self.screen.over, self.screen.framed = 9, {9: 0x800001}
        self.screen.facts[0x800001, "WM_CLASS"] = f"{desk.CLASS}\0".encode()
        self.move((400, 120), (300, 120))
        self.watcher.take(watch.BUTTON, self.MOUSE, 1)
        self.assertEqual((self.heard, watch.idle(), watch.pointer()), ([], {"seconds": 1000, "clicked": None}, None))
        self.screen.framed = {9: LETTER}
        self.watcher.take(watch.BUTTON, self.MOUSE, 1)
        self.assertEqual((self.heard, watch.pointer()), (["click"], [300, 120]), "another program has such a frame as well")

    def test_where_they_pressed(self):
        self.watcher.take(watch.BUTTON, self.MOUSE, 1)
        self.now += 2
        self.watcher.take(watch.BUTTON, self.MOUSE, 5)
        self.now += 1
        self.assertEqual(self.heard, ["click", "mouse"], "the second one was the wheel")
        self.assertEqual(watch.idle(), {"seconds": 1.0, "clicked": [300, 300, 3.0]})

    def test_what_the_mouse_rests_on(self):
        self.assertEqual(watch.pointer(), [300, 300])
        self.screen.place = (800, 300)
        self.assertIsNone(watch.pointer(), "over the terminal, where the question was written")
        with mock.patch.object(desk, "own", -1):
            self.assertEqual(watch.pointer(), [800, 300], "with the request bar no window is our terminal")
        self.screen.add(0x800001, "LAL Air", desk.CLASS, (700, 100, 600, 400), "ABOVE", kind="DIALOG")
        with mock.patch.object(desk, "own", -1):
            self.assertIsNone(watch.pointer(), "over the request bar")

    def test_nothing_is_told_before_the_program_asks(self):
        watch.on = False
        self.move((500, 500), (300, 300))
        self.assertEqual(self.heard, [])


# Requests and drawings ----------------------------------------------------------------------------------------------------------------

class Wire(unittest.TestCase):
    def ask(self, *lines_):
        with mock.patch.object(base, "output", [io.BytesIO()]) as output, mock.patch.dict(wire.jobs, clear=True), mock.patch("sys.stderr"):
            wire.on(lambda job: job(), "count", lambda q: {"twice": 2 * q["number"]})
            wire.on(lambda job: job(), "stop", lambda q: None)
            for line in lines_:
                wire.take(line if isinstance(line, bytes) else json.dumps(line).encode())
            return [json.loads(line) for line in output[0].getvalue().splitlines()]

    def test_answers(self):
        self.assertEqual(self.ask({"n": 1, "do": "count", "number": 4, "new": "ignored"}, {"do": "stop"}), [{"twice": 8, "ok": True, "n": 1}])

    def serve(self, why, *questions, **modules):
        """What the whole helper says when it is started and asked, on a desktop where `why` says what does not work."""
        said, done = [], threading.Event()

        def say(data):
            said.append(data)
            if len(said) > len(questions):
                done.set()
        with mock.patch.dict(wire.jobs, clear=True), mock.patch.object(wire, "working", []), mock.patch.object(wire, "say", say), \
                mock.patch.object(wire, "parts", return_value=why), mock.patch.object(wire, "log"), mock.patch.dict("sys.modules", modules):
            wire.serve([json.dumps({"n": i, "do": question}).encode() for i, question in enumerate(questions)])
            done.wait(5)
            return said[0], {questions[answer["n"]]: answer for answer in said[1:]}, set(wire.jobs)

    def test_it_knows_every_request_of_the_main_program(self):
        wanted = set(re.findall(r'_ask\(\s*"([\w ]+)"', (SOURCE / "air/desktop/link.py").read_text(encoding="utf-8")))
        hello, _, known = self.serve(dict.fromkeys(("look", "act", "draw", "watch"), ""))
        self.assertGreater(len(wanted), 25)
        self.assertEqual(wanted - known, set())
        self.assertEqual((hello["able"], hello["notes"]), (["look", "act", "draw", "watch"], []))

    def test_under_wayland_it_says_no_and_not_yes(self):
        programs = mock.patch.object(shop, "apps", return_value={"apps": [{"name": "Files", "key": "files.desktop"}]})
        with programs:
            hello, answers, _ = self.serve(dict.fromkeys(("look", "act", "draw", "watch"), wire.WAYLAND), "look", "press", "draw", "listen", "bring",
                                           "mine", "apps", "idle")
        self.assertEqual((hello["able"], hello["notes"]), ([], [wire.WAYLAND]))
        for what in ("look", "press", "draw", "listen", "bring"):
            self.assertEqual((answers[what]["ok"], answers[what]["kind"], answers[what]["error"]), (False, "unsupported", wire.WAYLAND), what)
        self.assertEqual(answers["mine"], {"n": 5, "ok": True, "window": ""})
        self.assertIsNone(answers["idle"]["pointer"], "nobody tells where the mouse is")
        self.assertTrue(answers["apps"]["ok"], "programs can still be listed and started")

    def test_a_call_opens_its_window_also_under_wayland(self):
        with mock.patch.object(board, "send", lambda q: wire.say({"n": q["n"], "ok": True, "keys": False})):
            _, answers, _ = self.serve(dict.fromkeys(("look", "act", "draw", "watch"), wire.WAYLAND), "call", "call state", "call line", "draw")
        self.assertEqual([answers[what]["ok"] for what in ("call", "call state", "call line", "draw")], [True, True, True, False])

    def test_the_request_bar(self):
        """A question gets to know whether the owner is typing somewhere else. And no window is our terminal any more."""
        with mock.patch.object(board, "send", lambda q: wire.say(q)), mock.patch.object(desk, "own", TERMINAL), \
                mock.patch.object(watch, "idle", return_value={"seconds": 0.4}):
            _, answers, _ = self.serve(dict.fromkeys(("look", "act", "draw", "watch"), ""), "listen", "question")
            self.assertNotIn(desk.own, (TERMINAL, 0), "0 would be guessed again")
        self.assertEqual(answers["question"], {"n": 1, "do": "question", "idle": 0.4})

    def test_where_the_mouse_is(self):
        with mock.patch.object(watch, "pointer", return_value=[30, 40]):
            _, answers, _ = self.serve({"look": "", "act": "", "draw": "", "watch": "No."}, "idle")
        self.assertEqual(answers["idle"], {"n": 0, "ok": True, "seconds": 1000, "acted": 1000, "clicked": None, "pointer": [30, 40]})

    def test_a_part_of_the_system_is_missing(self):
        hello, answers, _ = self.serve({}, "begin", "look", act=None)
        self.assertEqual(hello["able"], [])
        self.assertIn("sudo apt install", hello["notes"][0])
        self.assertIn("sudo apt install", answers["begin"]["error"], "so the main program goes on without a screen")

    def test_a_desktop_that_does_not_allow_it(self):
        with mock.patch.dict("os.environ", {"XDG_SESSION_TYPE": "wayland"}), mock.patch.object(board, "start", return_value="") as start:
            why = wire.parts()
            time.sleep(0.05)
        start.assert_not_called()       # the first request does that; a call comes at once and would find it half started, and start a second one
        self.assertEqual(set(why), {"look", "act", "draw", "watch"})
        self.assertTrue(all("Wayland" in text and "Xorg" in text for text in why.values()))
        with self.assertRaisesRegex(Refused, "Wayland"):
            wire.refused(why["look"])({"do": "look"})

    def test_a_part_that_does_not_start_is_told(self):
        starts = {"look": lambda: "", "act": lambda: "No XTEST.", "draw": lambda: 1 / 0, "watch": lambda: ""}
        with mock.patch.dict("os.environ", {"XDG_SESSION_TYPE": "x11"}), mock.patch.object(base, "log"), mock.patch.object(wire, "log"), \
                mock.patch.object(look, "start", starts["look"]), mock.patch.object(act, "start", starts["act"]), \
                mock.patch.object(board, "start", starts["draw"]), mock.patch.object(watch, "start", starts["watch"]):
            why = wire.parts()
        self.assertEqual((why["look"], why["act"], why["watch"]), ("", "No XTEST.", ""))
        self.assertIn("ZeroDivisionError", why["draw"])

    def test_every_request_is_answered(self):
        unknown, broken, wrong = self.ask({"n": 2, "do": "fly"}, b'{"n": 3, "do": "cou', {"n": 4, "do": "count"})
        self.assertEqual((unknown["n"], unknown["kind"], unknown["error"]), (2, "unsupported", "There is no request “fly”."))
        self.assertEqual((broken["n"], broken["kind"]), (3, "unsupported"))
        self.assertEqual((wrong["n"], wrong["kind"], wrong["ok"]), (4, "failed", False))


class Drawings(unittest.TestCase):
    def test_what_is_in_the_way_is_waited_for(self):
        told = []

        def tell(q):
            told.append(q)
            threading.Timer(0.05, board.pass_on, [[json.dumps({"n": q["n"], "ok": True}).encode()]]).start()

        with mock.patch.multiple(board, process=object(), asked=set(), tell=tell):
            began = time.monotonic()
            board.aside(400, 300)
            took = time.monotonic() - began
        self.assertEqual([(q["do"], q["x"], q["y"]) for q in told], [("aside", 400, 300)])
        self.assertTrue(0.04 < took < 0.5, took)
        self.assertEqual(board.waiting, {})

    def test_answers_go_past_the_helper(self):
        said, gone = [], threading.Event()
        with mock.patch.object(board, "say", said.append), mock.patch.multiple(board, asked={7, 8}, waiting={"hide 1": gone}):
            board.pass_on([b'{"n": "hide 1", "ok": true}', b'{"n": 7, "ok": true}', b'{"event": "closed", "layer": "note"}'])
        self.assertTrue(gone.is_set())
        self.assertEqual(said[:2], [{"n": 7, "ok": True}, {"event": "closed", "layer": "note"}])
        self.assertEqual([(data["n"], data["ok"]) for data in said[2:]], [(8, False)], "the drawing process ended with one request open")

    def test_nobody_is_listened_to_without_a_window(self):
        """When the drawing process breaks down during a call, the helper ends. The main program starts it again, and the window with it."""
        for lines, ends in (([], 1), ([b'{"event": "call", "what": "mute"}'], 1), ([b'{"event": "call", "what": "closed"}'], 0)):
            nothing = dict.fromkeys(("tell", "say", "log"), lambda _: None)
            with mock.patch.multiple(board, process=types.SimpleNamespace(poll=lambda: None), asked=set(), calling=False, **nothing), \
                    mock.patch.object(board, "end") as end:
                board.pass_on([])
                end.assert_not_called()
                board.send({"n": 1, "do": "call"})
                board.pass_on(lines)
                self.assertEqual(end.call_count, ends, lines)

    def test_the_window_of_a_call_is_told_when_our_press_is_done(self):
        told = []
        with mock.patch.multiple(board, process=object(), apart=False, tell=told.append, wait=lambda *_, **__: None), \
                mock.patch.object(act, "press", side_effect=[None, Refused("moved", "Another window came.")]):
            for n in range(2):
                board.apart = n > 0
                with mock.patch.object(wire, "parts", return_value=dict.fromkeys(("look", "act", "draw", "watch"), "")), \
                        mock.patch.dict(wire.jobs, clear=True), mock.patch.object(wire, "working", []), mock.patch.object(wire, "say") as say:
                    wire.serve([b'{"n": 1, "do": "press"}'])
                    until = time.monotonic() + 3
                    while say.call_count < 2 and time.monotonic() < until:
                        time.sleep(0.005)
                self.assertEqual(told, [{"do": "return"}] * n, "also when the press was refused, and only when it had stepped aside")


# Programs -----------------------------------------------------------------------------------------------------------------------------

class Info:
    """An entry of the menu."""

    def __init__(self, id, name, file, kinds="", shown=True, window=""):
        self.told = {"id": id + ".desktop", "display_name": name, "executable": file, "categories": kinds, "startup_wm_class": window,
                     "commandline": file, "filename": None}
        self.shown = shown

    def __getattr__(self, name):
        return lambda: self.told[name.removeprefix("get_")]

    should_show = lambda self: self.shown


class Programs(unittest.TestCase):
    ALL = [Info("org.gnome.Calculator", "Rechner", "gnome-calculator", "GNOME;Calculator;"),
           Info("org.gnome.TextEditor", "Text Editor", "gnome-text-editor", "TextEditor;"),
           Info("org.kde.kate", "Kate", "/usr/bin/kate", "Qt;TextEditor;"), Info("com.slack.Slack", "Slack", "/usr/bin/flatpak", "Network;"),
           Info("xterm", "Terminal", "xterm", "System;TerminalEmulator;"), Info("hidden", "Print Settings Helper", "helper", shown=False),
           Info("readme", "Kate Manual", "xdg-open"), Info("firefox", "Firefox", "firefox", "WebBrowser;", window="Navigator")]

    def setUp(self):
        usual = mock.Mock(side_effect=lambda kind, _: self.ALL[1] if kind == "text/plain" else None)
        for patch in (mock.patch.object(Gio, "AppInfo", mock.Mock(get_all=lambda: self.ALL, get_default_for_type=usual)),
                      mock.patch.multiple(shop, names={}, found={}, file_of={9: "kate", 8: "python3.12"}.get,
                                          other_names=lambda info: ["Calculator"] if info is self.ALL[0] else [])):
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_list(self):
        listed_ = {app["name"]: app["hint"] for app in shop.apps()["apps"]}
        self.assertEqual(sorted(listed_), ["Firefox", "Kate", "Rechner", "Slack", "Terminal", "Text Editor"])
        self.assertTrue(listed_["Rechner"].startswith("gnome-calculator, Calculator, calculator"))
        self.assertIn("notepad", listed_["Text Editor"], "the usual one for texts")
        self.assertNotIn("notepad", listed_["Kate"])
        self.assertNotIn("flatpak", listed_["Slack"], "that only starts it")

    def test_whose_window_it_is(self):
        self.assertEqual(shop.called("Navigator\0Firefox\0", 0), "Firefox")
        self.assertEqual(shop.called("slack\0Slack\0", 0), "Slack")
        self.assertEqual(shop.called("xterm\0XTerm\0", 0), "xterm", "terminals are known by their file")
        self.assertEqual(shop.called("", 9), "Kate")
        self.assertEqual(shop.called("practice.py\0Practice.py\0", 8), "Practice.py", "Python only runs it")

    def test_a_program_that_is_not_there(self):
        with self.assertRaisesRegex(Refused, "no program “Paint”"):
            shop.open_program({"key": "paint.desktop", "name": "Paint"})
        with self.assertRaisesRegex(Refused, "no file or folder"):
            shop.open_file({"path": "/nowhere/letter.txt"})


class Missing(unittest.TestCase):
    def test_what_is_not_installed_is_said_with_the_command(self):
        check = linux.CHECK.replace('"gi"', '"no_such_module"')
        with mock.patch.multiple(linux, PYTHON=sys.executable, CHECK=check, SERVICE="no such file"):
            self.assertEqual(linux.missing(), ["python3-gi", "at-spi2-core"])
            with self.assertRaises(Trouble) as caught:
                linux.connect({}, threading.Event())
        self.assertIn("python3-gi, at-spi2-core", str(caught.exception))
        self.assertIn("sudo apt install", caught.exception.fix)


if __name__ == "__main__":
    unittest.main()

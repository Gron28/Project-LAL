"""The bare eyes of the Linux helper on a pretend X server: its own code, with stand-ins for what only a Linux
desktop has. Not tried on a real one."""
from __future__ import annotations

import base64
import contextlib
import ctypes
import json
import random
import threading
import types
import unittest
from unittest import mock

import test_linux_helper as helper      # it puts the stand-ins in place
import board
import bus
import camera
import desk
import look
import see
from squares import Squares
import watch
import wire
import x11

RED, WHITE, BLUE, GREEN, NAVY = (20, 20, 230), (250, 250, 250), (160, 60, 30), (60, 140, 20), (128, 0, 0)      # blue, green, red
GREY = (128, 128, 128)
ROOT, OURS = 1, 0x900001


class Painted(helper.Screen):
    """An X server whose windows have colours, and a clock."""

    def __init__(self, size=(320, 200)):
        super().__init__()
        self.size, self.colours, self.depths, self.through, self.clock, self.together = size, {}, {}, set(), 1000.0, True
        self.shape, self.more, self.empty = "left_ptr", lambda paint, now: None, False

    def window(self, number, title, box, colour, *states, **more):
        self.add(number, title, more.pop("program", "app"), box, *states, **more)
        self.colours[number] = colour

    def about(self, window):
        found = super().about(window)
        if found:
            found.map_state = 0 if self.says(window, "_NET_WM_STATE", "_NET_WM_STATE_HIDDEN") else 2
            found.depth, found.width, found.height, found.border = self.depths.get(window, 24), *self.boxes[window][2:], 0
        return found

    monitors = lambda self: [((0, 0, *self.size), True)]
    shown = lambda self, window: window in self.boxes and self.about(window).map_state == 2
    composited = lambda self: self.together
    lets_through = lambda self, window: window in self.through
    _tree = lambda self, window: (0, [])

    def says(self, window, name, *values):
        return any(value in self.get(window, name) for value in values)

    def at_place(self, x, y, within=0):
        if within:
            return 0
        return next((w for w in self.every() if self.shown(w) and w not in self.through and helper.base.inside((x, y), self.boxes[w])), 0)

    def cursor(self):
        return 5, 5, (0, 0), (2, 2), b"\xff" * 16, self.shape

    def picture(self, drawable, area, skip=()):
        if self.empty:
            return None
        x, y, w, h = area
        pixels = bytearray(bytes((90, 40, 60, 0)) * (w * h))

        def paint(box, colour, share=1.0):
            a, b, c, d = helper.base.meet(box, area)
            if share >= 1:
                line = bytes((*colour, 0)) * c
                for row in range(b - y, b - y + d):
                    pixels[4 * (row * w + a - x):4 * (row * w + a - x + c)] = line
            elif c:
                for row in range(b - y, b - y + d, 5):
                    for column in range(a - x, a - x + c, 5):
                        at = 4 * (row * w + column)
                        pixels[at:at + 3] = bytes(round(old * (1 - share) + new * share) for old, new in zip(pixels[at:at + 3], colour))
        self.windows(paint, skip)
        self.more(paint, self.clock)
        return pixels, False, w, h

    def windows(self, paint, skip):
        for number in self.order:
            if number not in skip:
                paint(self.boxes[number], self.colours[number])

    def contents(self, window):
        x, y, w, h = self.boxes[window]
        return bytearray(bytes((*self.colours[window], 0)) * (w * h)), False, w, h


class Case(unittest.TestCase):
    size = 320, 200

    def setUp(self):
        self.screen, self.hidden, self.shapes = Painted(self.size), [], []
        for module in (desk, look, see, camera):
            self.start(mock.patch.object(module, "here", lambda: self.screen))
        self.start(mock.patch.object(see, "time", types.SimpleNamespace(monotonic=lambda: self.screen.clock, sleep=self.sleep)))
        self.start(mock.patch.object(helper.shop, "called", lambda name, pid: name.split("\0")[0]))
        self.start(mock.patch.multiple(desk, own=0, last=0, words=[]))
        self.start(mock.patch.multiple(see.Moves, when={}, secret=set(), last=-60.0))
        self.start(mock.patch.multiple(see.Known, area=None, pixels=None, ours=[], elsewhere={}, when=0.0, squares=None))
        self.start(mock.patch.object(see, "slow", {}))
        self.start(mock.patch.object(bus, "replies", lambda pid, seconds: True))
        # Instead of cairo: the pixels as they are.
        self.start(mock.patch.object(camera, "surface", lambda found: found))
        self.start(mock.patch.object(camera, "smaller", lambda found, *size: found))
        self.start(mock.patch.object(camera, "jpeg", lambda found, quality: bytes(found[0])))
        self.start(mock.patch.object(see, "point", lambda *parts: self.shapes.append(parts)))
        self.start(mock.patch.object(board, "hidden", self.hide))

    def start(self, patch):
        self.addCleanup(patch.stop)
        return patch.start()

    def sleep(self, seconds):
        self.screen.clock += seconds

    @contextlib.contextmanager
    def hide(self):
        self.hidden.append(1)
        order = self.screen.order
        if self.screen.together:        # without a compositor nothing becomes invisible
            self.screen.order = [w for w in order if w != OURS]
        yield
        self.screen.order = order

    def ours(self, box):
        self.screen.window(OURS, "", box, NAVY, program="lal-air-board")
        self.screen.menus.add(OURS)

    def pixel(self, shot, x, y):
        left, top, width, _ = shot["area"]
        at = 4 * ((y - top) * width + x - left)
        return tuple(base64.b64decode(shot["picture"])[at:at + 3])


class Lying(Case):
    def test_what_lies_on_the_screen(self):
        s = self.screen
        s.window(1001, "", (0, 0, 320, 200), GREY, kind="DESKTOP")
        s.window(1002, "Letter", (10, 10, 200, 100), BLUE, program="writer")
        s.window(1003, "Bank", (50, 50, 100, 100), RED)
        s.window(1004, "", (0, 180, 320, 20), GREEN, kind="DOCK")
        s.window(1005, "", (60, 60, 40, 60), WHITE)
        s.window(1006, "Clock", (0, 0, 320, 200), WHITE)
        s.window(1007, "Put away", (5, 5, 90, 90), WHITE, "HIDDEN")
        self.ours((20, 20, 30, 30))
        s.menus.add(1005)
        s.through.add(1006)
        s.front, desk.words = 1002, ["bank"]
        found = [(pane.kind, pane.title, pane.private, pane.away, pane.owner) for pane in desk.panes()]
        self.assertEqual(found, [("ours", "", False, False, 0), ("menu", "", False, False, 1002), ("taskbar", "app", False, False, 0),
                                 ("window", "Bank", True, False, 0), ("window", "Letter", False, False, 0), ("desktop", "Desktop", False, False, 0),
                                 ("window", "Put away", False, True, 0)])
        told = [pane.told(1002) for pane in desk.panes()]
        self.assertEqual((told[3]["title"], told[3]["app"], told[4]["app"], told[4]["front"], told[1]["owner"]),
                         ("private", "", "writer", True, "1002"))
        self.assertEqual((desk.at(25, 25), desk.at(70, 70), desk.at(140, 130), desk.at(5, 5), desk.at(5, 190)), (1002, 1005, 1003, 1001, 1004))
        s.front = 0
        self.assertEqual(desk.keyboard(), 1001)

    def test_only_what_is_solid_hides_something(self):
        s = self.screen
        s.window(1002, "Diary", (50, 50, 100, 100), RED)
        s.window(1003, "Round", (100, 0, 200, 200), BLUE)
        s.depths[1003] = 32
        s.facts[1003, "_NET_WM_OPAQUE_REGION"] = [10, 10, 180, 180]
        self.assertEqual(desk.panes()[0].solid, ((110, 10, 180, 180),))
        desk.words = ["diary"]
        shot = see.shot({"longest": 320})
        self.assertEqual([self.pixel(shot, *at) for at in ((60, 60), (105, 60), (115, 60))], [GREY, GREY, BLUE])

    def test_a_picture_and_its_words(self):
        self.screen.window(1002, "Letter", (10, 10, 200, 100), BLUE)
        shot = see.shot({"longest": 160})
        self.assertEqual((shot["size"], shot["area"], shot["screen"], shot["front"], shot["pointer"], shot["cursor"], shot["why"]),
                         ([160, 100], [0, 0, 320, 200], 0, "1002", [5, 5], "arrow", ""))
        self.assertEqual(len(self.shapes), 1)
        near = see.shot({"longest": 800, "box": [100, 50, 40, 20], "pointer": False})
        self.assertEqual((near["size"], near["area"], len(self.shapes)), ([160, 80], [100, 50, 40, 20], 1))
        only = see.shot({"longest": 0})
        self.assertNotIn("picture", only)
        self.assertEqual(len(only["panes"]), 1)
        for wrong in ({"screen": 3}, {"box": [900, 900, 10, 10]}):
            with self.assertRaises(helper.Refused):
                see.shot(wrong)
        self.screen.empty = True
        self.assertEqual(see.shot({"longest": 160})["why"], "The screen gives no picture.")

    def test_the_names_of_the_pointer(self):
        for name, shape in {"xterm": "text", "hand2": "hand", "watch": "wait", "left_ptr_watch": "wait", "sb_h_double_arrow": "resize ↔",
                                   "nesw-resize": "resize ⤢", "": "", "my-own": ""}.items():
            self.screen.shape = name
            self.assertEqual(see.pointer()[1], shape)
        self.screen.cursor = lambda: (5, 5, (0, 0), (2, 2), b"\0" * 16, "left_ptr")
        self.assertEqual(see.pointer()[1], "hidden")
        self.screen.cursor = lambda: None
        self.assertEqual(see.pointer(), ((900, 700), "", None))

    def test_what_lies_under_ours_is_in_the_picture(self):
        s = self.screen
        s.window(1002, "Low", (0, 0, 320, 200), BLUE)
        s.window(1003, "High", (100, 0, 220, 200), GREEN)
        self.ours((80, 40, 60, 60))
        shot = see.shot({"longest": 320})
        self.assertEqual([self.pixel(shot, *at) for at in ((85, 50), (110, 50), (139, 99), (79, 50))], [BLUE, GREEN, GREEN, BLUE])
        self.assertEqual(self.hidden, [], "and nothing had to flicker for it")
        s.boxes[1002] = (90, 0, 230, 200)           # now something under ours has no window that could be asked
        shot = see.shot({"longest": 320})
        self.assertEqual((self.pixel(shot, 85, 50), self.hidden), ((90, 40, 60), [1]))

    def test_a_screen_without_a_compositor(self):
        """There our window cannot be made invisible for a moment, and it must not stay in the picture for that."""
        s = self.screen
        s.together = False
        s.window(1002, "Low", (90, 0, 230, 200), BLUE)
        self.ours((80, 40, 60, 60))
        shot = see.shot({"longest": 320})
        self.assertEqual([self.pixel(shot, *at) for at in ((91, 50), (139, 99), (85, 50), (79, 50))], [BLUE, BLUE, GREY, (90, 40, 60)])
        self.assertEqual((self.hidden, shot["why"]), ([], see.UNDER), "and what cannot be seen is said")

    def test_a_window_that_is_not_in_front_is_read(self):
        self.screen.window(1002, "Low", (0, 0, 320, 200), BLUE)
        self.screen.window(1003, "High", (100, 0, 220, 200), GREEN)
        asked = []
        with mock.patch.object(look, "controls", lambda front, popups, windows: asked.append(front.id) or ([], None, False)), \
                mock.patch.object(camera, "add", lambda *_: None):
            answer = look.look({"window": "1002"})
            look.look({})
        self.assertEqual((asked, [(w["title"], w["front"]) for w in answer["windows"]]), ([1002, 1003], [("High", True), ("Low", False)]))
        with self.assertRaises(helper.Refused):
            look.look({"window": "77"})


class Asking(Case):
    def spot(self, things, **place):
        with mock.patch.object(look, "controls", lambda window, popups, windows: (things(window) if callable(things) else things, None, False)):
            return see.spot(place)

    def thing(self, name, box, *states):
        return types.SimpleNamespace(box=box, role="button", states=states, told=lambda: {"name": name})

    def test_what_lies_at_a_place(self):
        s = self.screen
        s.window(1002, "Form", (0, 0, 320, 200), BLUE)
        s.window(1003, "Bank", (200, 0, 100, 100), RED)
        self.ours((0, 0, 60, 60))
        s.front, desk.words = 1002, ["bank"]
        things = [self.thing("Panel", (0, 0, 200, 200)), self.thing("Save", (10, 10, 30, 30)), self.thing("Name", (10, 90, 30, 30), "focused")]
        found = self.spot(things, x=20, y=20)
        self.assertEqual((found["pane"]["title"], found["element"]), ("Form", {"name": "Save"}), "ours is not in the way")
        found = self.spot(things, x=220, y=20)
        self.assertEqual((found["pane"]["title"], found["element"]), ("private", None))
        self.assertEqual(self.spot(things)["element"], {"name": "Name"}, "what has the keyboard")

    def test_a_program_that_is_too_slow(self):
        self.screen.window(1002, "Form", (0, 0, 320, 200), BLUE)
        go, asked = threading.Event(), []
        with mock.patch.multiple(see, LIMIT=0.1, LONG=0.3):
            found = self.spot(lambda window: (asked.append(1), go.wait(10), [])[-1], x=20, y=20)
            self.assertEqual((found["pane"]["title"], found["element"], found["late"]), ("Form", None, True), "nobody knows, and that is said")
            things = lambda window: asked.append(2) or [self.thing("Send", (0, 0, 90, 90))]
            self.assertTrue(self.spot(things, x=20, y=20)["late"], "it is still busy with the first question")
            threading.Timer(0.1, go.set).start()
            found = self.spot(things, x=20, y=20)
        self.assertEqual((found["element"], found["late"], asked), ({"name": "Send"}, False, [1, 2]), "whoever asks again waits for it")

    def test_a_window_that_takes_a_second_to_be_read(self):
        self.screen.window(1002, "Form", (0, 0, 320, 200), BLUE)
        slowly = lambda window: threading.Event().wait(0.25) or [self.thing("Password", (0, 0, 90, 90))]
        with mock.patch.multiple(see, LIMIT=0.1, LONG=0.6):
            self.assertTrue(self.spot(slowly, x=20, y=20)["late"])
            self.assertEqual(self.spot(slowly, x=20, y=20)["element"], {"name": "Password"})
            self.assertEqual(self.spot(slowly, x=20, y=20)["element"], {"name": "Password"}, "from now on it has the time that it needs")

    def test_a_program_that_hangs_or_was_read_only_in_part(self):
        self.screen.window(1002, "Form", (0, 0, 320, 200), BLUE)
        self.assertFalse(self.spot([], x=20, y=20)["late"], "it has answered: there is nothing")
        with mock.patch.object(bus, "replies", lambda pid, seconds: False):
            self.assertTrue(self.spot([], x=20, y=20)["late"])
        text, button = self.thing("Terms", (0, 0, 90, 90)), self.thing("Pay", (0, 0, 90, 90))
        text.role = "text"
        for things, late in (([], True), ([text], True), ([text, button], False)):
            with mock.patch.object(look, "controls", lambda *_, things=things: (things, None, True)):
                self.assertEqual(see.spot({"x": 20, "y": 20})["late"], late)
        with mock.patch.object(look, "controls", lambda *_: 1 / 0):
            self.assertTrue(see.spot({"x": 20, "y": 20})["late"])

    def test_a_button_on_a_panel_and_in_its_menu(self):
        """No list of windows has a panel, and the menu that it opens has no owner in it either."""
        s = self.screen
        s.window(1002, "Form", (0, 0, 320, 200), BLUE)
        s.window(0x700001, "panel", (0, 180, 320, 20), GREEN, kind="DOCK", program="panel", pid=33)
        s.window(0x700005, "", (0, 100, 80, 80), WHITE, program="panel", pid=33)
        s.menus.add(0x700005)
        s.front = 1002

        def things(window):
            self.assertEqual(window.pid, 33)
            return [self.thing("Log out", (0, 100, 80, 20)), self.thing("Applications", (0, 180, 40, 20))]
        for place, kind, name in (((10, 190), "taskbar", "Applications"), ((10, 110), "menu", "Log out")):
            found = self.spot(things, x=place[0], y=place[1])
            self.assertEqual((found["pane"]["kind"], found["element"]), (kind, {"name": name}))
        desk.words = ["panel"]
        self.assertIsNone(self.spot(things, x=10, y=190)["element"])

    def test_a_long_text_says_that_it_was_cut(self):
        for kind, some, missing in (("text", "abc", "end"), ("terminal", "def", "start")):
            node = types.SimpleNamespace(kind=kind)
            whole = lambda node, most: "abcdef"[-most:] + chr(10) * 3 if node.kind == "terminal" else "abcdef"[:most]
            with mock.patch.object(look, "page", node), mock.patch.object(bus, "whole", whole):
                self.assertEqual(look.text({"limit": 3}), {"text": some, "missing": missing})
                self.assertEqual(look.text({"limit": 6})["missing"], "")

    def test_it_became_private_while_it_was_asked(self):
        self.screen.window(1002, "Form", (0, 0, 320, 200), BLUE)

        def ask(window):
            desk.words = ["form"]
            return [self.thing("Secret", (0, 0, 200, 200))]
        found = self.spot(ask, x=20, y=20)
        self.assertEqual((found["pane"]["title"], found["element"]), ("private", None))


# What must not be seen ----------------------------------------------------------------------------------------------------------

class Tale(Painted):
    """Windows that come, go, move and change their names while pictures are taken. Every question takes a little time."""

    def __init__(self, chance):
        super().__init__((160, 100))
        self.chance, self.actors, self.told, self.clock = chance, [], 0.0, 1000 + chance.random()

    def tell(self):
        """The events until now, a moment late, as the server sends them."""
        until = self.clock - 0.002
        for when, kind, number in sorted(event for actor in self.actors for event in actor.events if self.told < event[0] <= until):
            clock, self.clock = self.clock, when
            see.note(kind, number)
            self.clock = clock
        self.told = until

    def settle(self):
        self.order = [a.number for a in self.actors if a.since <= self.clock < a.until]
        for a in self.actors:
            self.boxes[a.number], self.facts[a.number, "_NET_WM_NAME"] = a.box(self.clock), (b"secret" if a.secret(self.clock) else b"plain")
        self.front = self.order[-1] if self.order else 0
        self.tell()

    def windows(self, paint, skip):
        for a in self.actors:
            fade = 0.25         # the desktop lets windows appear and disappear softly
            share = (0 if self.clock < a.since else min(1, (self.clock - a.since) / fade)
                     if self.clock < a.until else 1 - (self.clock - a.until) / fade)
            if share > 0:
                at = min(self.clock, a.until - 0.001)
                paint(a.box(at), a.colour(at), share)

    def picture(self, drawable, area, skip=()):
        self.clock += self.chance.uniform(0.001, 0.025)
        found = super().picture(drawable, area, skip)
        self.late = 0.035       # so long the rest of the picture takes
        self.tell()
        return found

    late = 0.0

    def pass_(self):
        self.clock += self.chance.uniform(0.001, 0.012) + self.late
        self.late = 0.0
        self.settle()


class Secrets(Case):
    def story(self, seed):
        chance = random.Random(seed)
        self.screen = tale = Tale(chance)
        start = tale.clock
        see.Moves.when, see.Moves.secret, see.Moves.last = {}, set(), -60.0
        for number in range(11, 15):
            somewhere = lambda: (chance.randrange(-20, 110), chance.randrange(-15, 65), chance.randrange(30, 100), chance.randrange(25, 75))
            first, second, when, kind = somewhere(), somewhere(), start + chance.uniform(-0.7, 0.9), chance.randrange(7)
            secret, plain = number == 12 or not chance.randrange(4), [BLUE, WHITE, GREEN, GREY][number - 11]
            a = types.SimpleNamespace(number=number, since=start - 50, until=start + 900, events=[], box=lambda t, first=first: first,
                                      secret=lambda t, secret=secret: secret, colour=lambda t, c=RED if secret else plain: c)
            if kind == 1:
                a.since, a.events = when, [(when, 19, number)]
            elif kind == 2:
                a.until, a.events = when, [(when, 18, number), (when + 0.0001, 17, number)]
            elif kind == 3:
                a.box, a.events = lambda t, first=first, second=second, when=when: first if t < when else second, [(when, 22, number)]
            elif kind == 4:
                a.box = lambda t, f=first, when=when: (f[0] + round(max(0, min(0.4, t - when)) * 100), *f[1:])
                a.events = [(when + 0.015 * i, 22, number) for i in range(28)]
            elif kind == 5 and secret:      # a page becomes private: first it shows it, and a little later its title says so
                late = chance.uniform(0, 0.03)
                a.secret, a.colour = lambda t, at=when + late: t >= at, lambda t, when=when, plain=plain: RED if t >= when else plain
            elif kind == 6 and secret:      # and one stops being private: the title says so before the page has changed
                late = chance.uniform(0, 0.03)
                a.secret, a.colour = lambda t, when=when: t < when, lambda t, at=when + late, plain=plain: RED if t < at else plain
            tale.actors.append(a)
            tale.add(number, "", "app", first)
        tale.settle()
        panes = desk.panes

        def slowly():
            tale.pass_()
            return panes()
        pictures = leaks = 0
        with mock.patch.object(desk, "panes", slowly):
            see.listed()
            tale.clock += 0.5
            for _ in range(2):
                tale.told = min(tale.told, tale.clock)
                shot = see.shot({"longest": 160, "pointer": False})
                if shot.get("picture"):
                    data = base64.b64decode(shot["picture"])
                    pictures += 1
                    leaks += any(red - max(blue, green) > 25 for blue, green, red in zip(data[::4], data[1::4], data[2::4]))
                tale.clock += chance.uniform(0, 0.2)
        return pictures, leaks

    def test_nothing_private_is_ever_seen(self):
        desk.words = ["secret"]
        pictures = leaks = 0
        for seed in range(2000):
            some, bad = self.story(seed)
            pictures, leaks = pictures + some, leaks + bad
            self.assertFalse(bad, f"story {seed}")
        self.assertGreater(pictures, 2500)

    def test_the_stories_would_find_a_leak(self):
        desk.words = ["secret"]
        for name, patch in {"no second look": mock.patch.multiple(see, hides=lambda panes, area: [], listed=lambda: desk.panes()),
                                    "no waiting": mock.patch.object(see, "CALM", 0),
                            "no doubt about what opens": mock.patch.object(see, "settled", lambda window: True),
                            "nothing painted": mock.patch.object(see, "paint", lambda *_: None)}.items():
            with self.subTest(name), patch:
                self.assertTrue(any(self.story(seed)[1] for seed in range(250)))


# Whether something stirs ----------------------------------------------------------------------------------------------------------

class Stirring(Case):
    size = 640, 400

    def after(self, more, calls=1, pause=0.0, window=True, **q):
        """What a watching says of a screen that paints this, after a picture of it."""
        if window:
            self.screen.window(1001, "Page", (0, 0, 640, 400), WHITE)
        start = self.screen.clock
        self.screen.more = lambda paint, now: more(paint, now - start)
        see.shot({"longest": 640})
        found = []
        for _ in range(calls):
            self.screen.clock += pause
            found.append(see.stir({"change": 0.7, "still": 0.25, "most": 3, **q}))
        return found[0] if calls == 1 else found

    def says(self, stir, changed, still, least, most):
        self.assertEqual((stir["changed"], stir["still"]), (changed, still), stir)
        self.assertTrue(least <= stir["took"] <= most, stir)

    def test_nothing_happens(self):
        self.says(self.after(lambda paint, now: None), False, True, 0.7, 0.8)

    def test_a_caret(self):
        self.says(self.after(lambda paint, now: int(now / 0.53) % 2 and paint((300, 200, 1, 20), NAVY)), False, True, 0.7, 0.8)

    def test_a_letter_beside_it(self):
        def more(paint, now):
            if now > 0.1:
                paint((301, 202, 2, 14), NAVY)
            paint((306 if now > 0.1 else 300, 200, 1, 20), NAVY)
        stir = self.after(more)
        self.says(stir, True, True, 0.4, 0.8)
        self.assertEqual(stir["box"], [300, 200, 7, 20])

    def test_a_slow_program(self):
        """The button lights up at once, and the page only comes after that."""
        stir = self.after(lambda paint, now: (now > 0.06 and paint((50, 50, 60, 20), BLUE), now > 0.45 and paint((100, 100, 500, 280), NAVY)))
        self.says(stir, True, True, 0.65, 0.9)
        self.assertEqual(stir["box"], [50, 50, 550, 330])

    def test_two_things_at_two_places(self):
        stir = self.after(lambda paint, now: now > 0.1 and (paint((50, 50, 60, 20), BLUE), paint((400, 300, 100, 50), NAVY)))
        self.assertEqual((sorted(stir["parts"]), stir["box"]), ([[50, 50, 60, 20], [400, 300, 100, 50]], [50, 50, 450, 300]))
        self.assertEqual(see.stir({"change": 0, "still": 0, "most": 0})["parts"], [])

    def test_a_wheel_and_a_film(self):
        def film(box):
            return lambda paint, now: paint(box, tuple(random.Random(int(now * 25)).randrange(256) for _ in range(3)))
        stirs = self.after(film((40, 40, 200, 120)), 3, change=0.2)
        self.assertLess(stirs[0]["took"], 1.5)
        for stir in stirs[1:]:
            self.says(stir, False, True, 0.2, 0.4)
            self.assertEqual(stir["restless"], [40, 40, 200, 120])
        stirs = self.after(film((0, 0, 640, 400)), 3, window=False, pause=4)
        for stir in stirs[1:]:
            self.says(stir, True, False, 0.2, 1.2)
        # It has stopped, and is an ordinary part of the page again.
        stirs = self.after(lambda paint, now: now > 4.8 and paint((40, 40, 200, 120), BLUE), 3, window=False, pause=0.6)
        self.assertEqual([(s["changed"], s["restless"]) for s in stirs[1:]], [(False, None), (False, None)])
        stir = self.after(lambda paint, now: now > 0.2 and paint((40, 40, 200, 120), BLUE), window=False)
        self.assertEqual((stir["changed"], stir["box"], stir["restless"]), (True, [40, 40, 200, 120], None))

    def test_ours_does_not_count(self):
        def more(paint, now):
            self.screen.boxes[OURS] = (300 if now > 0.2 else 100, 100, 100, 80)
        self.screen.window(1001, "Page", (0, 0, 640, 400), WHITE)
        self.ours((100, 100, 100, 80))
        self.screen.front = 1001
        self.says(self.after(more, window=False), False, True, 0.7, 0.8)

    def test_a_program_that_is_busy(self):
        self.start(mock.patch.object(bus, "replies", lambda pid, seconds: self.screen.clock > 1001.2))
        self.says(self.after(lambda paint, now: now > 1.2 and paint((100, 100, 500, 280), NAVY), change=0.1), True, True, 1.4, 1.6)

    def test_a_program_that_is_being_started(self):
        def more(paint, now):
            self.screen.shape = "left_ptr_watch" if now < 1.2 else "left_ptr"
            if now > 1.2:
                paint((100, 100, 500, 280), NAVY)
        self.says(self.after(more, change=0.1), True, True, 1.4, 1.6)

    def test_it_can_be_ended(self):
        def more(paint, now):
            if now > 0.4 and not ended:
                ended.append(see.halt())
        ended = []
        self.says(self.after(more, change=2.5, halts=see.halts), False, False, 0.35, 0.6)

    def test_another_monitor(self):
        self.screen.monitors = lambda: [((0, 0, 640, 400), True), ((640, 0, 640, 400), False)]

        def more(paint, now):
            if now > 0.3 and 1005 not in self.screen.boxes:
                self.screen.window(1005, "New", (700, 50, 200, 100), BLUE)
        stir = self.after(more)
        self.says(stir, True, True, 0.5, 0.8)
        self.assertEqual((stir["box"], stir["parts"]), ([700, 50, 200, 100], [[700, 50, 200, 100]]))
        shot = see.shot({"longest": 640})
        self.assertEqual((shot["screen"], shot["area"]), (1, [640, 0, 640, 400]), "and the next picture is of that one")

    def test_one_comparison(self):
        self.after(lambda paint, now: now > 0.8 and paint((10, 10, 30, 30), BLUE))
        self.screen.clock += 0.5
        stir = see.stir({"change": 0, "still": 0, "most": 0})
        self.assertEqual((stir["changed"], stir["box"]), (True, [10, 10, 30, 30]))
        self.assertFalse(see.stir({"change": 0, "still": 0, "most": 0})["changed"], "from now on it is known")

    def test_the_odd_edge_of_a_screen(self):
        squares = Squares((100, 50, 70, 45))
        one, other = bytearray(4 * 70 * 45), bytearray(4 * 70 * 45)
        other[-4:] = b"\1\1\1\1"
        squares.begin(0)
        squares.add(one, other, 0, 0, squares.area)
        self.assertEqual(squares.box(False), (169, 94, 1, 1))

    def test_what_moves_ten_times_a_second_moves_by_itself(self):
        """Copies are made about twenty times a second, so most of them show no change."""
        for every, wanted in ((0.1, True), (0.53, False)):          # a small picture that turns; a block that blinks where text goes in
            squares, looks = Squares((0, 0, 64, 64)), [bytearray(4 * 64 * 64), bytearray(b"\x80" * 4 * 64 * 64)]
            squares.begin(0)
            shown = [looks[int(at * 0.045 / every) % 2] for at in range(60)]
            for at in range(1, 60):
                squares.add(shown[at - 1], shown[at], at * 0.045, 0.045, squares.area)
            self.assertEqual(bool(squares.restless), wanted, every)

    def test_a_film_on_a_slow_computer(self):
        """Two copies in a second are enough to learn that something never rests; it only takes longer."""
        for changes, wanted in ((range(1, 9), True), ((1,), False)):            # a film; a page that has come
            squares, look = Squares((0, 0, 64, 64)), bytearray(4 * 64 * 64)
            squares.begin(0)
            for at in range(1, 9):
                before = bytes(look)
                if at in changes:
                    look[:] = bytes([at]) * len(look)
                squares.add(before, bytes(look), at * 0.45, 0.45, squares.area)
            self.assertEqual(bool(squares.restless), wanted)


class Asked(unittest.TestCase):
    """What is asked of the X server and of the helper itself."""

    def display(self, **functions):
        one = x11.Display.__new__(x11.Display)
        one.at, one.root, one.atoms, one.own = 7, 1, {}, 0
        nothing = {"XQueryExtension": lambda *_: 1, "XFixesQueryExtension": lambda *_: 1, "XSelectInput": lambda *_: 1, "XFree": self.freed.append}
        patch = mock.patch.object(x11, "x", types.SimpleNamespace(**{**nothing, **functions}))
        self.addCleanup(patch.stop)
        patch.start()
        return one

    def setUp(self):
        self.freed = []

    def test_the_picture_of_the_pointer(self):
        pixels = (x11.W * 6)(*[0xFF102030 + i for i in range(6)])
        told = x11.Pointer(300, -4, 3, 2, 1, 1, 9, pixels, 0, b"xterm")
        d = self.display(XFixesGetCursorImage=lambda at: ctypes.pointer(told))
        x, y, tip, size, data, name = d.cursor()
        self.assertEqual((x, y, tip, size, name, len(data), data[:8]),
                                 (300, -4, (1, 1), (3, 2), "xterm", 24, bytes((0x30, 0x20, 0x10, 255, 0x31, 0x20, 0x10, 255))))
        self.assertEqual(len(self.freed), 1)
        self.assertIsNone(self.display(XFixesGetCursorImage=lambda at: None).cursor())
        self.assertIsNone(self.display(XQueryExtension=lambda *_: 0).cursor())

    def test_what_lets_presses_through(self):
        for count, through in ((0, True), (1, False)):
            def ask(at, window, kind, number, order, count=count):
                self.assertEqual(kind, 2)       # where input goes, not what is seen
                number.value = count
            d = self.display(XShapeGetRectangles=ask, XGetWindowAttributes=lambda *_: 1)
            self.assertEqual(d.lets_through(5), through)
        self.assertFalse(self.display(XShapeGetRectangles=ask, XGetWindowAttributes=lambda *_: 0).lets_through(5), "it is gone")

    def test_what_moves(self):
        waiting = [(22, 50), (28, 51), (19, 52)]

        def following(at, event):
            event.type, event.message.window, event.message.kind = waiting[0][0], 1, waiting.pop(0)[1]
        moves = self.display(XNextEvent=following).moves()
        self.assertEqual([next(moves), next(moves)], [(22, 50), (19, 52)])

    def test_a_stop_also_ends_what_waits_for_its_turn(self):
        """The first watching holds the lane. The stop comes after both, so both must see that one came."""
        go, done, seen, said = threading.Event(), threading.Event(), [], []

        def watch(q):
            go.wait(5)
            seen.append(q["halts"] != see.halts)
            if len(seen) == 3:
                done.set()
        lines = [json.dumps({"n": i, "do": what}).encode() for i, what in enumerate(("stir", "stir", "cut", "stir"))]
        with mock.patch.dict(wire.jobs, clear=True), mock.patch.object(wire, "working", []), mock.patch.object(wire, "say", said.append), \
                mock.patch.object(wire, "parts", lambda: dict.fromkeys(("look", "act", "draw", "watch"), "")), mock.patch.object(see, "stir", watch):
            wire.serve(lines)
            go.set()
            self.assertTrue(done.wait(5))
        self.assertEqual(seen, [True, True, False])


class Owner(unittest.TestCase):
    def test_a_mouse_that_was_only_moved_is_no_act(self):
        """What the X server tells of the owner's mouse and keyboard, 5 seconds after each other."""
        clock, at, said = [1000.0], [0], []
        d = types.SimpleNamespace(at=0, pointer=lambda: (at[0], 0, 0), device=lambda number: "a mouse")
        keys = types.SimpleNamespace(XkbKeycodeToKeysym=lambda *_: 0x61)
        with mock.patch.multiple(watch, time=types.SimpleNamespace(monotonic=lambda: clock[0]), hand=None, used=None, pressed=None, x=keys,
                                 is_ours=lambda *_: False, say=said.append), \
                mock.patch.multiple(desk, active=lambda: 1002, is_ours=lambda window: False), mock.patch.object(board, "leave", lambda: None):
            watcher, found = watch.Watcher(d), []
            for kind, detail in ((watch.MOTION, 0), (watch.BUTTON, 1), (watch.MOTION, 0), (watch.BUTTON, 5), (watch.KEY, 38), (watch.MOTION, 0)):
                clock[0], at[0] = clock[0] + 5, at[0] + (300 if kind == watch.MOTION else 0)
                watcher.take(kind, 9, detail)
                found.append((watch.idle()["seconds"], watch.acted()))
        self.assertEqual(found, [(0, 1000), (0, 0), (0, 5), (0, 0), (0, 0), (0, 5)])


if __name__ == "__main__":
    unittest.main()

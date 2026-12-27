"""The bare hands on Linux without a Linux desktop: a pretend X server that keeps count of what is down, and a pretend program that writes what
the keys make. What only a real server and real programs can show is not tried here."""
import contextlib
import math
import random
import threading
import time
import types
import unittest
from unittest import mock

import test_linux_helper as helper      # first: it puts the folder of the Linux helper on the path, with stand-ins for GTK
import act
import board
import bus
import desk
import keys
import letters
import play
import see
import shop
import watch
from air.core import gestures
from base import Refused
import test_core_play

CONTROL = see.control
FILES, LETTER, TERMINAL = helper.FILES, helper.LETTER, helper.TERMINAL
SPOT, OTHER = (550, 115), (50, 480)      # in the window of the letter; in the one of the files
WORDS = "abcdefghijklmnopqrstuvwxyz"


def layout(spare=(200, 201), caps=False, numbers=True):
    """An American keyboard in small."""
    symbols = {(code, 0): 0 for code in spare}
    for code, pair in enumerate([c + c.upper() for c in WORDS] + ["1!", "2@", "9(", "0)", "/?", ",<", ".>", "'\"", "-_", "  "], 110):
        symbols[code, 0], symbols[code, 1] = map(ord, pair)
    for code, name in ((50, "shift"), (37, "ctrl"), (105, "rightctrl"), (108, "altgr"), (64, "alt"), (36, "enter"), (23, "tab"), (67, "f1"),
                       (119, "delete"), (122 + 60, "mute"), (113 + 60, "left")):
        symbols[code, 0] = keys.NAMES[name]
    symbols.update({(87, 0): 0xff9c, (87, 1): 0xffb1, (104, 0): 0xff8d, (104, 1): 0xff8d})      # 1 and Enter of the number pad
    return keys.Layout(symbols, lambda symbol: chr(symbol) if 32 <= symbol < 0x3000 else "", caps, numbers)


class Screen(helper.Screen):
    """Counts what is down, and writes. `whim` changes what the program makes of a text; `lost`: letters that it never gets."""

    def __init__(self):
        super().__init__()
        self.down, self.page, self.map, self.whim, self.lost = set(), "", {}, None, ()
        self.typed, self.holds, self.wrong, self.pushed = 0, False, [], (0, 0)
        self.when = []

    lets_through = lambda self, window: False
    shown = lambda self, window: window in self.boxes
    says = lambda self, window, name, *values: any(value in self.get(window, name) for value in values)

    def about(self, window):
        found = super().about(window)
        if found:
            found.depth = 24
        return found

    def move(self, left, top):
        if not self.holds:
            super().move(left, top)
        self.when.append(time.monotonic())

    def push(self, across, down):
        self.pushed = self.pushed[0] + across, self.pushed[1] + down
        self.log.append(("push", across, down))

    def note(self, kind, number, down):
        if down == ((kind, number) in self.down):
            self.wrong.append((kind, number, down))
        (self.down.add if down else self.down.discard)((kind, number))
        self.log.append((kind, number, down))

    def button(self, number, down):
        self.note("button", number, down)
        self.buttons = {number for kind, number in self.down if kind == "button"}

    def held(self):
        return {number for kind, number in self.down if kind == "key"}

    def key(self, code, down):
        self.note("key", code, down)
        if down and code not in (50, 37, 105, 108, 64) and not self.held() & {37, 105, 64} and self.front == LETTER:
            sign = self.map.get(code) or next((c for c, place in layout().letters.items() if place == (code, int(50 in self.held()))), "")
            sign = {36: "\n", 23: "\t"}.get(code, sign)
            self.typed += 1
            if self.typed not in self.lost:
                self.page += sign


class Hands(unittest.TestCase):
    def setUp(self):
        self.screen, self.role, self.changes = Screen(), "field", {}
        self.screen.add(FILES, "Files", "nautilus", (0, 0, 500, 500), pid=12)
        self.screen.add(LETTER, "Letter", "letters", (100, 50, 600, 400), pid=11)
        self.marks = []
        node = types.SimpleNamespace(bus=":1", path="/field")
        thing = types.SimpleNamespace(role="field", name="Name", node=node, edit=None)
        self.thing = thing

        def ask(*questions, seconds=1.0):
            shown = (self.screen.whim or (lambda text: text))(self.screen.page)
            return [None if shown is None else len(shown) if question[-1] == "CaretOffset" else shown[question[1]:question[2]]
                    for question in questions]
        here = lambda: self.screen
        no_keys = types.SimpleNamespace(XkbGetState=lambda *_: None, XkbKeycodeToKeysym=lambda *_: 0)
        for patch in (mock.patch.object(act, "here", here), mock.patch.object(desk, "here", here), mock.patch.object(play, "here", here),
                      mock.patch.multiple(desk, own=TERMINAL, last=0, words=[]), mock.patch.object(act, "layout", lambda: layout()),
                      mock.patch.object(act, "lend", lambda pairs: self.screen.map.update({code: c for c, code in pairs})),
                      mock.patch.object(act, "x", no_keys), mock.patch.object(play, "x", no_keys),
                      mock.patch.object(play, "owner_holds", lambda: False), mock.patch.object(shop, "called", lambda name, pid: name.split("\0")[0]),
                      mock.patch.object(see, "control", lambda pane, place: (self.thing, False)),
                      mock.patch.multiple(bus, ask=ask, replies=lambda pid, seconds: True, tells=lambda node, face, name: (name,),
                                          asks=lambda node, face, method, form, start, end: ("", start, end)),
                      mock.patch.multiple(watch, used=None, told={}, on=False),
                      mock.patch.multiple(board, calling=False, resting=None, apart=False, quietly=self.marks.append,
                                          wait=lambda do, seconds, **more: self.marks.append({"do": do, **more}))):
            patch.start()
            self.addCleanup(patch.stop)
        act.go()
        self.addCleanup(lambda: self.assertEqual((self.screen.down, self.screen.wrong, act.held, act.grip), (set(), [], [], None)))

    def play(self, *events, over=None, keys_to=LETTER):
        """All presses are meant for the letter, if nothing else is said."""
        if over is None:
            over = [[i, str(LETTER), ""] for i, event in enumerate(events) if event[0] in ("down", "wheel", "up")]
        return play.events({"events": [list(event) for event in events], "keys_to": str(keys_to or ""), "over": over})

    def later(self, seconds, what):
        timer = threading.Timer(seconds, what)
        timer.start()
        self.addCleanup(timer.join)

    def entries(self, *kinds):
        return [entry for entry in self.screen.log if entry[0] in kinds]

    def test_every_list_that_the_core_makes(self):
        for events in (gestures.click(SPOT, "left", 2, "ctrl"), gestures.click(SPOT, "back"), gestures.drag([SPOT, (400, 200), (300, 300)]),
                       gestures.wheel(SPOT, 0, 3), gestures.press("ctrl+shift+s", 2), gestures.press("numpad1"), gestures.press("rightctrl+a")):
            self.screen.log.clear()
            answer = self.play(*events)
            self.assertEqual((answer["done"], answer["why"], answer["part"]), (len(events), "", 0), (events, answer))
            pressed = [entry[1] for entry in self.entries("key", "button") if entry[2]]
            self.assertTrue(pressed)
        self.assertEqual(self.entries("button"), [])

    def test_the_buttons_and_the_wheel(self):
        for button, number in (("left", 1), ("middle", 2), ("right", 3), ("back", 8), ("forward", 9)):
            self.screen.log.clear()
            self.play(*gestures.click(SPOT, button))
            self.assertEqual(self.screen.log, [("move", *SPOT), ("button", number, True), ("button", number, False)])
        for turned, number in (((0, 3), 5), ((0, -3), 4), ((3, 0), 7), ((-3, 0), 6)):
            self.screen.log.clear()
            self.play(("move", *SPOT, 0), ("wheel", *turned))
            self.assertEqual([entry[1] for entry in self.entries("button") if entry[2]], [number] * 3)

    def test_the_time_of_a_way(self):
        began = time.monotonic()
        answer = self.play(("move", 200, 200, 0), ("move", 400, 300, 0.2), ("wait", 0.1), ("move", 500, 400, 0.1))
        self.assertAlmostEqual(answer["took"], 0.4, delta=0.06)
        self.assertAlmostEqual(time.monotonic() - began, 0.4, delta=0.08)
        self.assertGreater(len(self.screen.when), 20)
        self.assertIn(("move", 400, 300), self.screen.log)

    def test_a_push_goes_by_the_mouse_itself(self):
        self.play(("push", 100, -40, 0.1), keys_to=0)
        self.assertEqual((self.screen.pushed, self.entries("move")), ((100, -40), []))

    def test_a_wrong_list_presses_nothing(self):
        for events, words in (([("jump", 1)], "no event"), ([("press", "a"), ("press", "a"), ("release", "a")], "down already"),
                              ([("press", "a"), ("release", "b")], "not down"), ([("press", "漢"), ("release", "漢")], "no key"),
                              ([("move", 5000, 5, 0)], "no screen"), ([("wait", "soon")], "no number"), ([("wait", 1e9)], "no number"),
                              ([("press", "ctrl"), ("text", "x"), ("release", "ctrl")], "held"), ([("text", "a\x1b[A")], "control character"),
                              ([("text", "a\ud83d")], "half"), ([("press", "a"), ("move", 5, "x", 0)], "no number"), ([("text",)], "needs 1 value"),
                              ([("press", "ctrl"), ("press", "alt"), ("press", "delete")], "only the owner")):
            answer = self.play(*events)
            self.assertEqual((answer["done"], answer["why"]), (0, "refused"), events)
            self.assertIn(words, answer["text"], events)
        self.assertIn("“over”", self.play(("move", *SPOT, 0), ("down", "left"), ("up", "left"), over=[])["text"])
        self.assertIn("“keys_to”", self.play(("text", "a"), keys_to=0)["text"])
        self.assertEqual(self.entries("move", "key", "button"), [])

    def test_another_window_lies_there(self):
        answer = self.play(*gestures.click(OTHER))
        self.assertEqual(answer["why"], "moved")
        self.assertIn("“Files”", answer["text"])
        self.assertEqual(self.entries("button"), [])

    def test_a_control_goes_by_its_name(self):
        at = [event[0] for event in gestures.click(SPOT)].index("down")
        over = lambda name: [[at, str(LETTER), name]]
        self.assertEqual(self.play(*gestures.click(SPOT), over=over("Name…"))["why"], "")
        self.screen.log.clear()
        self.assertEqual(self.play(*gestures.click(SPOT), over=over("Send"))["why"], "moved")
        self.thing = None
        self.assertIn("does not say", self.play(*gestures.click(SPOT), over=over("Send"))["text"])
        self.assertEqual(self.entries("button"), [])

    def named(self, events, name="Name"):
        return [[i, str(LETTER), name] for i, event in enumerate(events) if event[0] == "down"]

    def test_a_double_click_stays_one_in_a_slow_program(self):
        """Desktops take two presses for a double click when at most 0.4 seconds lie between them."""
        def control(pane, place):
            time.sleep(0.45)
            return self.thing, False
        events, stamps, press = gestures.click(SPOT, times=2), [], Screen.button
        with mock.patch.object(Screen, "button", lambda screen, *more: (more[1] and stamps.append(time.monotonic()), press(screen, *more))), \
                mock.patch.object(see, "control", control):
            answer = self.play(*events, over=self.named(events))
        self.assertEqual((answer["why"], len(stamps)), ("", 2), answer)
        self.assertLess(stamps[1] - stamps[0], 0.35)

    def test_the_second_press_of_a_double_click_finds_another_control(self):
        def button(screen, number, down):
            press(screen, number, down)
            self.thing.name = "Send"
        events, press = gestures.click(SPOT, times=2), Screen.button
        with mock.patch.object(Screen, "button", button):
            answer = self.play(*events, over=self.named(events))
        self.assertEqual((answer["why"], len(self.entries("button"))), ("moved", 2), answer)

    def late(self, *answers):
        """A program that is late with its first answers, or always when there are no others."""
        left = list(answers)
        return mock.patch.object(see, "control", lambda pane, place: left.pop(0) if left else (time.sleep(0.05), (None, True))[1])

    def test_a_press_of_a_control_that_is_late_with_its_name(self):
        events = gestures.click(SPOT)
        with self.late((None, True), (self.thing, False)):
            self.assertEqual(self.play(*events, over=self.named(events))["why"], "")
        self.screen.log.clear()
        with self.late():
            answer = self.play(*events, over=self.named(events))
        self.assertEqual((answer["why"], self.entries("button")), ("refused", []))
        self.assertIn("again in a moment", answer["text"])

    def test_no_text_while_nobody_knows_whether_a_field_is_for_a_password(self):
        secret = types.SimpleNamespace(role="password", name="", node=self.thing.node, edit=None)
        with self.late((None, True), (None, True), (secret, False)):
            answer = self.play(("text", "hunter two"))
        self.assertEqual((answer["why"], self.screen.page), ("refused", ""))
        self.assertIn("Only the owner", answer["text"])
        with self.late(), mock.patch.object(play, "SECRECY", 0.5, create=True):
            answer = self.play(("text", "hunter two"))
            self.assertEqual((answer["why"], self.screen.page), ("refused", ""))
            self.assertIn("again in a moment", answer["text"])
        with self.late((self.thing, False), (self.thing, False)), mock.patch.object(play, "SECRECY", 0.5, create=True):
            answer = self.play(("text", "Ann\thunter two"))        # the tab leads into a field that nobody knows
            self.assertEqual((answer["why"], answer["part"], self.screen.page), ("refused", 4, "Ann\t"))
        self.screen.page = ""
        with self.late((None, True), (self.thing, False)):
            self.assertEqual((self.play(("text", "at last"))["why"], self.screen.page), ("", "at last"))

    def test_a_window_that_takes_a_second_to_read(self):
        """With the question of the eyes themselves."""
        for role, why, page in (("password", "refused", ""), ("field", "", "hunter two")):
            thing = types.SimpleNamespace(**{**vars(self.thing), "role": role})
            with mock.patch.object(see, "control", CONTROL), mock.patch.dict(see.slow, clear=True), \
                    mock.patch.object(see, "asked", lambda pane, place: (time.sleep(1), (thing, False))[1]):
                answer = self.play(("text", "hunter two"))
            self.assertEqual((answer["why"], self.screen.page), (why, page), answer)

    def test_single_keys_do_not_wait_for_a_late_program(self):
        with self.late():
            answer = self.play(*[event for c in "wasdwasdwasd" for event in (("press", c), ("release", c))])
        self.assertEqual((answer["why"], self.screen.page), ("", "wasdwasdwasd"))
        self.assertLess(answer["took"], 0.5)

    def test_the_desktop_has_the_keyboard_while_no_window_has(self):
        self.screen.add(0x55, "Desktop", "desktop", (0, 0, 1280, 800), kind="DESKTOP")
        self.screen.order.insert(0, self.screen.order.pop())
        self.screen.front = 0
        self.assertEqual(desk.keyboard(desk.panes()), 0x55)
        answer = self.play(("press", "f1"), ("wait", 0.1), ("release", "f1"), keys_to=0x55)
        self.assertEqual((answer["done"], answer["why"]), (3, ""), answer)
        answer = self.play(("press", "f1"), ("release", "f1"))
        self.assertEqual((answer["done"], answer["why"]), (0, "moved"), "keys for a window are not for the desktop")

    def test_a_tremor_does_not_stop_a_press(self):
        """The mouse trembles by a few pixels all the time, and the press goes to the right place all the same."""
        places, press = [], Screen.button

        def tremble():
            for i in range(100):
                watch.stirs.append(time.monotonic())
                self.screen.place = self.screen.place[0] + (-1) ** i * 6, SPOT[1]
                time.sleep(0.004)
        thread = threading.Thread(target=tremble)
        with mock.patch.object(Screen, "button", lambda screen, *more: (places.append(screen.place), press(screen, *more))):
            thread.start()
            answer = self.play(*gestures.click(SPOT, times=2))
        thread.join()
        self.assertEqual((answer["why"], len(places)), ("", 4), answer)
        self.assertLessEqual(max(math.dist(place, SPOT) for place in places), 6)

    def test_a_program_that_holds_the_pointer(self):
        self.screen.holds = True
        answer = self.play(*gestures.click(SPOT))
        self.assertEqual((answer["why"], self.entries("button")), ("refused", []))
        self.assertIn("relative", answer["text"])

    def test_a_drag_that_is_ended_goes_back(self):
        for end, why in ((play.cut, "cut"), (act.stop, None)):
            self.screen.log.clear()
            act.go()
            self.later(0.15, end)
            with contextlib.nullcontext() if why else self.assertRaises(Refused):
                answer = self.play(("move", 300, 200, 0), ("down", "left"), ("move", 600, 400, 1), ("up", "left"))
                self.assertEqual((answer["why"], answer["done"]), (why, 2))
            self.assertEqual(self.screen.log[-2:], [("move", 300, 200), ("button", 1, False)])
        act.go()

    def test_a_cut_ends_whatever_is_done(self):
        for events in ([("press", "a"), ("wait", 5), ("release", "a")], [("wait", 5)], [("text", "abc " * 400)], [("push", 900, 0, 5)]):
            self.later(0.1, play.cut)
            began = time.monotonic()
            self.assertEqual(self.play(*events)["why"], "cut", events)
            self.assertLess(time.monotonic() - began, 0.4)

    def test_the_owner_comes_first(self):
        self.later(0.1, lambda: watch.theirs("keys", time.monotonic()))
        self.assertEqual(self.play(("press", "a"), ("wait", 5), ("release", "a"))["why"], "owner")
        self.assertEqual(self.play(("press", "a"), ("release", "a"))["why"], "owner", "they are still there")
        watch.used = None

        def grab():
            """Their hand moves the mouse away, while a drag leads the pointer."""
            for _ in range(60):
                watch.stirs.append(time.monotonic())
                self.screen.place = self.screen.place[0] - 3, self.screen.place[1]
                time.sleep(0.005)
        self.later(0.1, grab)
        answer = self.play(("move", 300, 200, 0), ("down", "left"), ("move", 600, 400, 2), ("up", "left"))
        self.assertEqual((answer["why"], answer["done"]), ("owner", 2))

    def test_a_program_may_lead_the_pointer_itself(self):
        """The mouse has not moved, so it is not the owner."""
        def lead():
            for _ in range(30):
                self.screen.place = self.screen.place[0] + 9, 200
                time.sleep(0.005)
        self.later(0.05, lead)
        self.assertEqual(self.play(("move", 300, 200, 0), ("wait", 0.3))["why"], "")

    def test_keys_go_to_their_window_only(self):
        self.screen.front = FILES
        self.assertEqual(self.play(("press", "a"), ("release", "a"))["why"], "moved")
        self.screen.front = LETTER
        self.later(0.1, lambda: setattr(self.screen, "front", FILES))
        answer = self.play(("press", "a"), ("wait", 1), ("release", "a"))
        self.assertEqual((answer["why"], answer["done"]), ("moved", 1))
        self.assertLess(answer["took"], 0.5)
        self.assertEqual(self.play(("press", "mute"), ("release", "mute"), keys_to=0)["why"], "")

    def test_texts(self):
        for text in ("Hello there, it is 12.", "It's (so)? Yes!", "one\ntwo\n\nthree", "a “quoted” – and é", "漢字かな all at once", "tab\tand on", "x"):
            self.screen.page = "Before. "
            answer = self.play(("text", text))
            self.assertEqual((answer["done"], answer["why"], answer["part"]), (1, "", 0), (text, answer))
            self.assertEqual(self.screen.page, "Before. " + text)
            self.assertIn(answer["heard"], ("same", "unknown") if "\n" in text or "\t" in text else ("same",))
        self.screen.page = ""
        self.assertEqual(self.play(("text", "one\r\ntwo\rthree"))["done"], 1)
        self.assertEqual(self.screen.page, "one\ntwo\nthree", "a line break of Windows is one Enter")

    def test_how_much_of_a_text_went_out(self):
        self.later(0.2, play.cut)
        text = "ab\r\n" * 300
        answer = self.play(("text", text))
        self.assertEqual((answer["why"], answer["done"]), ("cut", 0))
        self.assertEqual(self.screen.page, text[:answer["part"]].replace("\r\n", "\n"))

    def test_lost_letters_are_noticed_before_the_enter(self):
        self.screen.lost = range(6, 13)
        answer = self.play(("text", "the quick brown fox jumps\nnext"))
        self.assertEqual((answer["why"], answer["heard"]), ("text", "other"), answer)
        self.assertNotIn("\n", self.screen.page)
        self.assertNotIn("next", self.screen.page)

    def test_what_a_program_makes_of_a_text_is_not_called_wrong(self):
        for text, whim in (("first thing", lambda text: "1. " + text), ("1234567", lambda text: f"{int(text or 0):,}"), ("hello", str.upper),
                           ("slow", lambda text: None), ("late one", lambda text: text[:4])):
            self.screen.page, self.screen.whim = "", whim
            answer = self.play(("text", text))
            self.assertEqual((answer["done"], answer["why"]), (1, ""), text)
            self.assertIn(answer["heard"], ("same", "unknown"), text)

    def test_a_password_is_never_typed(self):
        self.thing.role = "password"
        for events in ([("text", "secret")], [("press", "s"), ("release", "s")]):
            answer = self.play(*events)
            self.assertEqual((answer["why"], answer["done"]), ("refused", 0))
            self.assertIn("password", answer["text"])
        self.assertEqual(self.entries("key"), [])
        self.thing.role = "field"

        def control(pane, place):
            """The tab leads into the field for the password."""
            return types.SimpleNamespace(**{**vars(self.thing), "role": "password" if "\t" in self.screen.page else "field"}), False
        with mock.patch.object(see, "control", control):
            answer = self.play(("text", "ana\tsecret"))
        self.assertEqual((answer["why"], self.screen.page), ("refused", "ana\t"))

    def test_questions_do_not_pile_up_connections(self):
        """Each thread has a connection to the X server of its own, and the server takes only so many."""
        for _ in range(5):
            self.play(("text", "x"))
        self.assertEqual(sum(thread.name == "focus" for thread in threading.enumerate()), 1)

    def test_a_long_text_does_not_feel_frozen(self):
        self.assertLess(self.play(("text", "some words " * 40))["took"], 8)

    def test_the_window_of_a_call_stays_aside_for_the_resting_pointer(self):
        board.calling = True
        with mock.patch.object(board, "stay", lambda: None):
            self.play(("move", *SPOT, 0))
            board.return_()
            self.assertEqual(self.marks, [{"do": "aside", "x": SPOT[0], "y": SPOT[1]}], "a menu there would close otherwise")
            watch.theirs("mouse", time.monotonic())
            self.assertEqual(self.marks[-1], {"do": "return"}, "the next press there is the owner's, perhaps on “Stop”")
            board.return_()
            self.assertEqual(len(self.marks), 2)

    def test_nothing_stays_down_whatever_ends_a_list(self):
        chance, ends = random.Random(7), {}
        place = lambda: (chance.randint(200, 680), chance.randint(80, 420))
        for _ in range(60):
            events = chance.choice((lambda: gestures.drag([place(), place(), place()], held=chance.choice((None, "shift")), seconds=0.1),
                                    lambda: gestures.click(place(), chance.choice(("left", "right", "back")), 2, chance.choice((None, "ctrl"))),
                                    lambda: gestures.press("ctrl+shift+a", 3), lambda: gestures.hold("shift+w", 0.1),
                                    lambda: [("text", "Some “more” words\n")], lambda: gestures.wheel(place(), 0, 4, "ctrl")))()
            end = chance.choice((None, play.cut, act.stop, lambda: watch.theirs("click", time.monotonic())))
            timer = threading.Timer(chance.uniform(0, 0.12), end or (lambda: None))
            timer.start()
            try:
                why = self.play(*events)["why"]
            except Refused as error:
                why = error.kind
            timer.join()
            ends[why] = ends.get(why, 0) + 1
            self.assertEqual((self.screen.down, self.screen.wrong, act.held, act.grip), (set(), [], [], None), (events, why))
            act.go()
            watch.used = None
        self.assertEqual(set(ends), {"", "cut", "stopped", "owner"}, ends)

    def test_what_an_ended_helper_left_down(self):
        self.screen.down |= {("key", 37), ("key", 64), ("button", 1)}
        self.screen.buttons = {1}
        self.assertEqual(play.release({"keys": ["ctrl", "a"], "buttons": ["left", "right"]}), {"released": 2})
        self.assertEqual(self.screen.down, {("key", 64)}, "nobody has asked for that one")
        self.screen.down.clear()


class Names(unittest.TestCase):
    def test_every_key_that_the_model_may_name(self):
        self.assertLessEqual(set(gestures.KEYS), set(keys.NAMES))

    def test_the_number_pad_follows_num_lock(self):
        for numbers, expected in ((True, [87]), (False, [50, 87])):
            found = layout(numbers=numbers)
            self.assertEqual((found.named("numpad1"), found.named("numpadenter")), (expected, [104]))

    def test_signs(self):
        found = layout()
        self.assertEqual((found.named("A"), found.named("A", led=True), found.named("?"), found.bare("?"), found.named("nokey")),
                         ([50, 110], [110], [50, 140], "/", None))


class Comparing(unittest.TestCase):
    """The same examples as for windows/letters.cs in test_core_play.py."""

    def compare(self, typed, after, before="", whole=True):
        shown = lambda text: letters.Written("1", text, whole)
        return letters.compare(shown(before), shown(after), typed, layout().bare)[0]

    def test_the_same_text(self):
        for typed, before, after in (("Hello there", "", "Hello there"), ("it's “so”", "", "it’s \"so\""), ("a b", "", "a\u00a0b"),
                                     ("wait...", "", "wait…"), ("end", "The ", "The end"), ("the end", "the end ", "the end the end"),
                                     ("one\ntwo", "", "one\r\ntwo")):
            self.assertEqual(self.compare(typed, after, before), letters.SAME, (typed, after))
        self.assertEqual(self.compare("the end", "x" * 500 + " the end", "x" * 500 + " ", whole=False), letters.SAME)

    def test_what_programs_do_with_a_text_is_never_called_another_one(self):
        for typed, after in (
                ("first", "1. first"), ("1. first", "first"), ("- milk", "• milk"), ("1234567", "1,234,567"), ("5491122334455", "+54 9 11 2233-4455"),
                ("25122026", "25/12/2026"), ("the colour of it", "the color of it"), ("occassionally so", "occasionally so"), ("teh end", "the end"),
                ("adress of ana", "address of Ana"), ("Hello There", "HELLO THERE"), ("fine :) then", "fine 🙂 then"), ("ok 👍", "ok "),
                ("to Ana Lopez, hi", "hi"), ("to ana lopez, hi", "to hi"), ("(see) [this]", "see this"), ("a\tb", "a    b"), ("12 kg", "12"),
                ("https://example.com/a/very/long/way ok", "example.com/a/ve… ok"), ("==bold==", "bold"), ("x^2 + 1", "x² + 1"),
                ("some text", "something else entirely"), ("ABCDEF", "F"), ("dd2w", "x = 1"), ("foo(bar", "foo(bar)"), ("a" * 30, "a" * 12)):
            self.assertNotEqual(self.compare(typed, after), letters.OTHER, (typed, after))
            self.assertNotEqual(self.compare(typed, "Something was here. " + after, "Something was here. "), letters.OTHER, (typed, after))

    def test_a_link_that_a_program_makes_is_no_lost_text(self):
        for typed, after in test_core_play.Comparing.LINKS:
            self.assertEqual(self.compare(typed, after), letters.UNKNOWN, (typed, after))
            self.assertEqual(self.compare(typed, "Before. " + after, "Before. "), letters.UNKNOWN, (typed, after))
        typed, after = "please look at [the report](https://example.com/q3) today", "please lk at [the reort](https://exampom/q3) tday"
        self.assertEqual(self.compare(typed, after), letters.OTHER, "letters that are lost are still noticed")

    def test_the_ways_in_which_typing_goes_wrong(self):
        for typed, after in (("LAL Air", "LAL rrr"), ("the quick brown fox", "the quiown fox"),
                             ("Dear Ana, how are you today?", "Dar An, ho are yu tday?"), ("ñandúes", "ñssssss"),
                             ("Is it so? Yes! (really)", "is it so/ yes1 9really0")):
            self.assertEqual(self.compare(typed, after), letters.OTHER, (typed, after))
            self.assertEqual(self.compare(typed, "Before. " + after, "Before. "), letters.OTHER, (typed, after))


if __name__ == "__main__":
    unittest.main()

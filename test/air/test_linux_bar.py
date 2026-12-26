"""The request bar for Linux without a Linux desktop: the shortcut, the line, questions and answers. GTK, the window manager and the X server are
replaced by small stand-ins, on top of those in test_linux_draw.py. The real ones are tried in test/air/linux/live_linux.py."""
from collections import deque
import re
import sys
import types
import unittest
from unittest import mock

import test_linux_draw as desktop
from test_linux_draw import Gdk, Gtk, Pango, loop

ACCENT = (0x4f, 0x5e, 0x0c)


class Widget:
    """A part of a window. It keeps what it is told: set_size(1, 2) is found in how["size"]."""

    def __init__(self, **how):
        self.how, self.kids, self.parent, self.told, self.names, self.visible = how, [], None, {}, set(), False

    def __getattr__(self, name):
        if name.startswith("set_"):
            return lambda *value: self.how.__setitem__(name[4:], value[0] if len(value) == 1 else value)
        raise AttributeError(name)

    get_style_context = lambda self: types.SimpleNamespace(add_class=self.names.add)
    get_children, get_child = lambda self: list(self.kids), lambda self: self.kids[0]
    set_properties = lambda self, **how: self.how.update(how)
    set_visible = lambda self, visible: setattr(self, "visible", visible)
    get_mapped = lambda self: isinstance(self.top(), Window) and self.top().visible
    get_allocation = lambda self: types.SimpleNamespace(x=18, y=22, width=12, height=12)
    connect = lambda self, signal, what: self.told.setdefault(signal, []).append(what)

    def top(self):
        return self.parent.top() if self.parent else self

    def emit(self, signal, *data):
        return any([what(self, *data) for what in self.told.get(signal, ())])

    def add(self, kid):
        self.kids.append(kid)
        kid.parent = self
    add_overlay = add

    def remove(self, kid):
        self.kids.remove(kid)
        kid.parent = None

    def destroy(self):
        self.parent.remove(self)

    def show_all(self):
        self.visible = True
        for kid in self.kids:
            kid.show_all()

    def every(self):
        return [self, *(one for kid in self.kids for one in kid.every())]

    # A letter is 8 pixels wide and a row 20 high.

    def get_preferred_width(self):
        across = [kid.get_preferred_width()[0] for kid in self.kids]
        wide = 8 * len(self.how.get("label", "")) if not self.how.get("wrap") else 8
        return (max([wide, *across]) if self.how.get("orientation") == "vertical" else wide + sum(across),) * 2

    def get_preferred_height_for_width(self, wide):
        down = [kid.get_preferred_height_for_width(wide)[0] for kid in self.kids]
        tall = 20 * -(-8 * len(self.how.get("label", "")) // wide)
        return (tall + (sum(down) if self.how.get("orientation") == "vertical" else max([0, *down])),) * 2

    get_text = lambda self: self.how["label"]
    set_text = lambda self, text: self.how.update(label=text)


class Button(Widget):
    def press(self):
        self.emit("clicked")


class Iter:
    """A place in a text."""

    def __init__(self, buffer, at):
        self.buffer, self.at = buffer, max(0, min(at, len(buffer.letters)))
    copy = lambda self: Iter(self.buffer, self.at)
    has_tag = lambda self, tag: self.at < len(self.buffer.letters) and tag in self.buffer.letters[self.at][1]
    starts_tag = lambda self, tag: self.has_tag(tag) and not Iter(self.buffer, self.at - 1).has_tag(tag) or self.at == 0

    def backward_to_tag_toggle(self, tag):
        while self.at and Iter(self.buffer, self.at - 1).has_tag(tag):
            self.at -= 1

    def forward_to_tag_toggle(self, tag):
        while self.has_tag(tag):
            self.at += 1


class Buffer:
    def __init__(self):
        self.letters, self.caret, self.selected, self.told = [], 0, (), []

    connect = lambda self, _, what: self.told.append(what)
    get_char_count, get_insert = lambda self: len(self.letters), lambda self: "caret"
    get_iter_at_offset, get_iter_at_mark = lambda self, at: Iter(self, at), lambda self, _: Iter(self, self.caret)
    get_end_iter, get_bounds = lambda self: Iter(self, len(self.letters)), lambda self: (Iter(self, 0), self.get_end_iter())
    get_selection_bounds, get_has_selection = lambda self: tuple(Iter(self, at) for at in self.selected), lambda self: bool(self.selected)
    get_text = lambda self, start, end, _: "".join(c for c, _ in self.letters[start.at:end.at])
    create_tag = lambda self, _, **how: types.SimpleNamespace(**how)

    def changed(self):
        for what in self.told:
            what(self)

    def set_text(self, text):
        self.letters, self.caret = [(c, []) for c in text], len(text)
        self.changed()

    def insert_with_tags(self, at, text, *tags):
        self.letters[at.at:at.at] = [(c, list(tags)) for c in text]
        self.changed()
    insert = insert_with_tags

    def delete(self, start, end):
        del self.letters[start.at:end.at]
        self.changed()

    def apply_tag(self, tag, start, end):
        for _, tags in self.letters[start.at:end.at]:
            tags.append(tag)


class View(Widget):
    """Gtk.TextView with rows of ten letters."""

    def __init__(self, **how):
        super().__init__(**how)
        self.buffer, self.method_wants_it = Buffer(), False

    get_buffer = lambda self: self.buffer
    im_context_filter_keypress = lambda self, _: self.method_wants_it
    create_pango_layout = lambda self, _: types.SimpleNamespace(get_pixel_size=lambda: (16, 20))
    get_line_yrange = lambda self, _: (0, 20 * self.row(len(self.buffer.letters)) + 20)
    get_iter_location = lambda self, place: types.SimpleNamespace(y=20 * self.row(place.at))
    window_to_buffer_coords = lambda self, _, x, y: (x, y)

    def row(self, at):
        rows = "".join(c for c, _ in self.buffer.letters[:at]).split("\n")
        return sum(max(0, len(row) - 1) // 10 for row in rows) + len(rows) - 1

    def get_iter_at_location(self, x, y):
        return x // 8 < len(self.buffer.letters), Iter(self.buffer, x // 8)


class Window(desktop.Window, Widget):
    """A window that a window manager looks after: it gets the keyboard when it asks with the time of something that has just happened."""

    def __init__(self, type="managed", **how):
        desktop.Window.__init__(self, type)
        Widget.__init__(self, **how)
        self.opacity, self.asked = 1, 0

    connect, get_visible = Widget.connect, lambda self: self.visible
    set_keep_above = lambda self, _: None
    get_origin, get_position = lambda self: (1, self.x, self.y), lambda self: (self.x, self.y)

    def painted(self):
        if self.kind != "managed":
            told, self.told = self.told, {"draw": self.told["draw"][0]}
            try:
                return desktop.Window.painted(self)
            finally:
                self.told = told
        made = desktop.Surface(0, self.width, self.height)
        made.data[:] = b"\xff" * len(made.data)
        for x in range(18, 30):
            for y in range(22, 34):
                made.put(x, y, (*ACCENT, 255), True)
        return made

    def show(self):
        if self.kind == "managed":
            self.width, self.height = self.kids[0].how["size_request"][0], 60
        desktop.Window.show(self)

    def present_with_time(self, at):
        self.asked = at
        self.show()
        if at > desktop.screen.used:
            desktop.screen.give(self)

    def set_opacity(self, opacity):
        self.opacity = opacity
        self.since, self.until = (loop.now, desktop.math.inf) if opacity else (self.since, loop.now)

    def destroy(self):
        self.visible, self.until = False, loop.now
        if desktop.screen.front is self:
            desktop.screen.give(desktop.screen.program)

    def press(self, key, state=0):
        """A key, as GTK hands it out: True when the window has used it."""
        return self.emit("key-press-event", types.SimpleNamespace(keyval=key, state=state))


class Screen(desktop.Screen):
    """With a window manager and the program that the owner works in."""

    def __init__(self, *places):
        super().__init__(list(places))
        self.program = self.front = types.SimpleNamespace(emit=lambda *_: None)
        self.used = 5                           # when the owner last typed into that program

    get_active_window = lambda self: self.front
    get_monitor_at_window = get_monitor_at_point = lambda self, *_: types.SimpleNamespace(
        get_workarea=lambda: types.SimpleNamespace(**dict(zip(("x", "y", "width", "height"), self.places[0]))))

    def give(self, window):
        before, self.front = self.front, window
        if before is not window:
            before.emit("focus-out-event", None)


class Server:
    """The X server as far as shortcuts matter: who has which keys."""
    KEYS = {0x20: 65, 0x61: 38, 0xffc2: 71, 0: 93}         # the real one also finds a key for “no symbol”

    def __init__(self):
        self.taken, self.wrong, self.events, self.owner = {}, False, deque(), 0

    XkbSetDetectableAutoRepeat = XConnectionNumber = lambda self, *_: 9
    XKeysymToKeycode, XPending = lambda self, _, symbol: self.KEYS.get(symbol, 0), lambda self, _: len(self.events)
    XGetSelectionOwner, XSetSelectionOwner = lambda self, *_: self.owner, lambda self, _, name, owner, now: setattr(self, "owner", owner)

    def XGrabKey(self, _, code, held, root, *how):
        if self.taken.setdefault((code, held), "we") != "we":
            self.wrong = True

    def XUngrabKey(self, _, code, held, root):
        if self.taken.get((code, held)) == "we":
            del self.taken[code, held]

    def XNextEvent(self, _, event):
        event.type, event.space[7] = 0, 0
        kind, event.space[7] = self.events.popleft()
        event.type = kind

    def key(self, code, held, *kinds):
        """The owner presses or releases keys. True when the bar gets them."""
        if self.taken.get((code, held)) != "we":
            return False
        self.events.extend((kind, int(loop.now * 1000)) for kind in kinds)
        loop.watched()
        return True


class Display:
    at, root, own = 1, 2, 0
    atom = lambda self, name: name

    def failed(self):
        wrong, server.wrong = server.wrong, False
        return wrong

    def now(self):
        self.own = 7
        return int(loop.now * 1000)


server = None
settings = types.SimpleNamespace(get_property=lambda name: {"gtk-xft-dpi": 96 * 1024, "gtk-theme-name": "Pop"}[name])
clipboard = mock.MagicMock()
names = lambda *values: types.SimpleNamespace(**{value: value.lower() for value in values})
vars(Gtk).update(
    Box=Widget, Label=Widget, EventBox=Widget, Overlay=Widget, ScrolledWindow=Widget, Button=Button, TextView=View, CssProvider=Widget,
    StyleContext=mock.MagicMock(), STYLE_PROVIDER_PRIORITY_USER=800, Align=names("START", "END", "FILL"),
    Clipboard=mock.MagicMock(get=lambda _: clipboard), Orientation=names("VERTICAL"), WrapMode=names("WORD_CHAR"),
    PolicyType=names("NEVER", "AUTOMATIC", "EXTERNAL"), TextWindowType=names("WIDGET"))
vars(Gdk).update(ModifierType=types.SimpleNamespace(SHIFT_MASK=1, CONTROL_MASK=4), SELECTION_CLIPBOARD="clipboard", EventType=names("BUTTON_RELEASE"))
vars(Pango).update(EllipsizeMode=names("END"), WrapMode=names("WORD_CHAR"), TabArray=mock.MagicMock(), TabAlign=names("LEFT"),
                   Underline=names("SINGLE"))
loop.IOCondition = names("IN")

with mock.patch.dict(sys.modules, desktop.STAND_INS):
    sys.modules.pop("bar", None)
    import bar


class Base(desktop.Base):
    def setUp(self):
        global server
        super().setUp()
        desktop.screen, server = Screen((0, 0, 1000, 800)), Server()
        settings_ = types.SimpleNamespace(get_default=lambda: settings)
        loop.io_add_watch = lambda _, priority, condition, what: setattr(loop, "watched", what)
        # What is to be done soon is done when the test lets time pass.
        idle = lambda what, *data, priority=0: loop.timeout_add(0, lambda: what(*data) and False)
        for place, name, value in ((Gtk, "Window", Window), (Gtk, "Settings", settings_), (bar, "Display", Display), (bar, "x", server),
                                   (bar, "say", self.said.append), (bar, "time", desktop.draw.time), (loop, "idle_add", idle)):
            patch = mock.patch.object(place, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        clipboard.reset_mock()
        self.board = desktop.draw.Board(desktop.screen)
        self.bar = bar.Bar(self.board)
        self.jobs.update(self.bar.jobs, draw=self.board.draw, hide=self.board.hide, show=self.board.show_again)

    def do(self, what, **data):
        answer = self.ask(what, **data)
        self.assertTrue(answer["ok"], answer)
        self.said.remove(answer)
        loop.pass_time(0.01)

    def shortcut(self, held=5 + 8 - 1):
        server.key(65, held, bar.KEY, bar.KEY_UP)
        loop.pass_time(0.01)

    def events(self):
        """What was told since the last time."""
        told = [(event["what"], event["text"], event["number"]) for event in self.said]
        self.said.clear()
        return told


class Shortcut(Base):
    def test_it_opens_the_line_and_closes_it(self):
        self.do("listen", keys="ctrl+alt+space", hint="What shall I do?")
        server.key(65, 12, bar.KEY)
        loop.now += 0.5
        server.key(65, 12, bar.KEY_UP)
        loop.pass_time(0.01)
        self.assertEqual(self.events(), [("opened", "", 0)])
        window = self.bar.line.window
        self.assertIs(desktop.screen.front, window)
        self.assertEqual(window.asked, 100010)                  # the time of the key, or a window manager would keep it in the background
        self.assertEqual((window.x, window.y), (170, 160))
        self.shortcut()
        self.assertEqual((self.events(), self.bar.line, desktop.screen.front), ([("closed", "", 0)], None, desktop.screen.program))

    def test_it_works_with_caps_lock_and_num_lock_and_counts_once_when_held(self):
        self.do("listen", keys="ctrl+alt+space")
        for locks in (0, 2, 16, 18):
            self.assertTrue(server.key(65, 12 | locks, bar.KEY, bar.KEY, 28, bar.KEY, bar.KEY_UP))      # 28: something else in between
            loop.pass_time(0.01)
        self.assertEqual([what for what, *_ in self.events()], ["opened", "closed"] * 2)

    def test_others_have_these_keys(self):
        self.do("listen", keys="ctrl+a")
        server.taken[71, 4 | 2] = "another program"
        answer = self.ask("listen", keys="ctrl+f5")
        self.assertEqual((answer["kind"], answer["error"]), ("blocked", "Another program uses ctrl+f5 already."))
        self.assertIn("shortcut", answer["fix"])
        self.assertEqual(sorted(server.taken.items()), [((38, 4 | locks), "we") for locks in (0, 2, 16, 18)] + [((71, 6), "another program")])
        self.assertEqual(server.owner, 7)                       # so that a second bar can tell why it does not get them
        server.owner = 99
        self.assertEqual(self.ask("listen", keys="ctrl+f5")["kind"], "already")

    def test_other_keys_and_none(self):
        self.do("listen", keys="ctrl+a")
        self.do("listen", keys="Super+F5")
        self.assertEqual({code for code, _ in server.taken}, {71})
        self.do("listen", keys="")
        self.assertEqual(server.taken, {})

    def test_what_is_no_shortcut(self):
        for text, words in (("ctrl+banana", "banana"), ("a", "no shortcut"), ("ctrl+alt", "no shortcut")):
            answer = self.ask("listen", keys=text)
            self.assertEqual((answer["kind"], server.taken), ("failed", {}))            # “unsupported” would mean that there is no bar here
            self.assertIn(words, answer["error"])


class Line(Base):
    def setUp(self):
        super().setUp()
        self.do("listen", keys="ctrl+alt+space", hint="What shall I do?", earlier=["calculator", "draw a cat"])
        self.shortcut()
        self.events()
        self.window, self.text = self.bar.line.window, self.bar.line.field.buffer

    def test_a_request_is_sent(self):
        self.text.set_text("  what is\n2 + 2?  ")
        self.assertTrue(self.window.press(Gdk.KEY_Return))
        self.assertEqual(self.events(), [("closed", "", 0), ("said", "what is\n2 + 2?", 0)])
        self.shortcut()
        self.assertEqual(self.bar.line.field.text(), "")

    def test_a_window_manager_that_hesitates_is_asked_again(self):
        self.window.press(Gdk.KEY_Escape)
        desktop.screen.used = 10 ** 9                   # as if the owner had typed elsewhere after the shortcut
        self.shortcut()
        self.assertIs(desktop.screen.front, desktop.screen.program)
        desktop.screen.used = 0
        loop.pass_time(0.2)
        self.assertIs(desktop.screen.front, self.bar.line.window)

    def test_nothing_is_not_sent(self):
        self.text.set_text("  ")
        self.window.press(Gdk.KEY_KP_Enter)
        self.assertEqual(self.events(), [("closed", "", 0)])

    def test_shift_and_enter_and_letters_are_for_the_text(self):
        self.assertFalse(self.window.press(Gdk.KEY_Return, Gdk.ModifierType.SHIFT_MASK))
        self.assertFalse(self.window.press(0x61))
        self.assertEqual(self.events(), [])

    def test_an_input_method_gets_enter_first(self):
        self.text.set_text("にほ")
        self.bar.line.field.view.method_wants_it = True
        self.assertTrue(self.window.press(Gdk.KEY_Return))
        self.assertEqual(self.events(), [])

    def test_a_draft_waits(self):
        self.text.set_text("write to")
        self.window.press(Gdk.KEY_Escape)
        self.assertEqual(self.events(), [("closed", "", 0)])
        self.shortcut()
        self.assertEqual(self.bar.line.field.text(), "write to")

    def test_it_closes_when_another_window_gets_the_keyboard(self):
        desktop.screen.give(desktop.screen.program)
        loop.pass_time(0.2)
        self.assertEqual((self.events(), self.bar.line), ([("closed", "", 0)], None))

    def test_a_shortcut_that_takes_the_keyboard_for_a_moment_does_not_close_it(self):
        self.window.emit("focus-out-event", None)               # as for the volume keys; the window stays the active one
        loop.pass_time(0.2)
        self.assertEqual(self.events(), [])

    def test_earlier_requests(self):
        self.text.set_text("new")
        seen = []
        for key in (Gdk.KEY_Up, Gdk.KEY_Up, Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Down, Gdk.KEY_Down):
            self.assertTrue(self.window.press(key))
            seen.append(self.bar.line.field.text())
        self.assertEqual(seen, ["draw a cat", "calculator", "calculator", "draw a cat", "new", "new"])
        self.text.set_text("calculator")
        self.window.press(Gdk.KEY_Return)
        self.assertEqual(self.bar.earlier, ["draw a cat", "calculator"])

    def test_arrows_move_between_the_rows_of_a_long_text_first(self):
        self.text.set_text("one\ntwo")
        self.assertFalse(self.window.press(Gdk.KEY_Up))
        self.text.caret = 1
        self.assertFalse(self.window.press(Gdk.KEY_Down))
        self.assertTrue(self.window.press(Gdk.KEY_Up))
        self.assertEqual(self.bar.line.field.text(), "draw a cat")

    def test_it_grows_with_its_text_up_to_eight_rows(self):
        field, heights = self.bar.line.field, []
        for rows in (1, 3, 30):
            self.text.set_text("\n".join("x" * rows))
            loop.pass_time(0.01)
            heights.append((field.place.how["min_content_height"], field.place.how["policy"][1]))
        self.assertEqual(heights, [(20, "external"), (60, "external"), (184, "automatic")])

    def test_the_hint_is_there_while_nothing_is_written(self):
        hint = self.bar.line.field.hint
        self.assertEqual((hint.get_text(), hint.visible), ("What shall I do?", True))
        self.text.set_text("a")
        self.assertFalse(hint.visible)


class Questions(Base):
    def question(self, **more):
        self.do("question", **{"number": 4, "text": "Send it?", "options": ["yes", "no"], "labels": ["Send", "Do not send"], "default": "no", **more})
        self.window = self.bar.asking.window
        self.buttons = [one for one in self.window.kids[0].every() if isinstance(one, Button)]

    def test_a_button_answers(self):
        self.question()
        self.assertEqual([one.get_child().get_text() for one in self.buttons], ["Send", "Do not send"])
        self.assertIs(self.window.how["focus"], self.buttons[1])                    # Enter does what is safe
        self.assertIs(desktop.screen.front, self.window)
        loop.pass_time(1)
        self.buttons[0].press()
        self.assertEqual((self.events(), self.bar.asking), ([("answered", "yes", 4)], None))

    def test_keys_that_were_meant_for_something_else_do_not_answer(self):
        self.question()
        loop.pass_time(0.5)
        self.buttons[0].press()
        self.window.press(Gdk.KEY_Escape)
        self.assertEqual((self.events(), self.window.visible), ([], True))
        loop.pass_time(0.5)
        self.window.press(Gdk.KEY_Escape)
        self.assertEqual(self.events(), [("answered", "", 4)])

    def test_someone_who_is_typing_keeps_the_keyboard(self):
        self.question(idle=0.2)
        self.assertEqual((self.window.visible, desktop.screen.front), (True, desktop.screen.program))
        self.assertFalse(self.window.how["focus_on_map"])
        self.do("listen", keys="ctrl+alt+space")
        self.shortcut()                         # brings the keyboard to the question, not to a new line
        self.assertEqual((desktop.screen.front, self.bar.line), (self.window, None))

    def test_the_enter_that_sent_the_request_is_not_typing(self):
        self.do("bar")
        self.bar.line.field.buffer.set_text("send it")
        self.bar.line.window.press(Gdk.KEY_Return)
        loop.pass_time(0.3)
        self.events()
        self.question(idle=0.3)
        self.assertIs(desktop.screen.front, self.window)

    def test_long_answers_stand_below_each_other(self):
        self.question()
        self.assertNotIn("orientation", self.buttons[0].parent.how)
        self.question(labels=["Send it to everybody in the list with all files", "Keep it as a draft and ask me tomorrow"])
        self.assertEqual(self.buttons[0].parent.how["orientation"], "vertical")
        self.assertTrue(self.buttons[0].get_child().how["wrap"])

    def test_a_line_when_there_is_nothing_to_choose(self):
        self.question(options=[], labels=[])
        loop.pass_time(1)
        self.bar.asking.field.buffer.set_text(" Ana ")
        self.window.press(Gdk.KEY_Return)
        self.assertEqual(self.events(), [("answered", "Ana", 4)])

    def test_details_are_shown(self):
        self.question(detail="To: ana@example.org\nHello")
        box, = (one for one in self.window.kids[0].every() if isinstance(one, View))
        self.assertEqual("".join(c for c, _ in box.buffer.letters), "To: ana@example.org\nHello")
        self.assertFalse(box.how["editable"])

    def test_a_question_is_taken_back_without_an_answer(self):
        self.question()
        self.do("unask")
        self.assertEqual((self.events(), self.window.visible, self.bar.asking), ([], False, None))
        self.do("unask")

    def test_a_new_question_replaces_the_old_one(self):
        self.question()
        first = self.window
        self.question(number=5)
        self.assertEqual((first.visible, self.window.visible, self.events()), (False, True, []))


class Answers(Base):
    LINES = [[["The answer", "bold"]], [["•\t", "item"], ["see https://example.org/a.", ""]]]

    def answer(self, lines=None, **more):
        self.do("answer", **{"number": 3, "title": "2 + 2", "lines": lines or self.LINES, "labels": ["Copy", "Copied", "Close"], **more})
        self.pane = self.bar.telling
        self.buttons = [one for one in self.pane.window.kids[0].every() if isinstance(one, Button)] if self.pane else []

    def test_it_is_shown_without_taking_the_keyboard(self):
        self.answer()
        window = self.pane.window
        self.assertEqual((window.visible, window.how["accept_focus"], desktop.screen.front), (True, False, desktop.screen.program))
        self.assertEqual((window.x, window.y), (456, 100))
        self.assertEqual(self.pane.text.text(), "The answer\n•\tsee https://example.org/a.")

    def test_more_of_the_same_text_changes_only_what_is_new(self):
        self.answer([[["One", ""]], [["Tw", ""]]], more=True)
        window, buffer = self.pane.window, self.pane.text.buffer
        first = buffer.letters[0]
        self.assertEqual(len(self.buttons), 1)              # only the cross while it is still being written
        self.answer([[["One", ""]], [["Two", ""]]], more=True)
        self.answer([[["One", ""]], [["Two", ""]], [["Three", ""]]], files=[["Open", "C:/a.pdf"]])
        self.assertEqual((self.pane.window, self.pane.text.text()), (window, "One\nTwo\nThree"))
        self.assertIs(buffer.letters[0], first)
        self.assertEqual([one.get_child().get_text() for one in self.buttons], ["×", "Open", "Copy"])
        self.buttons[1].press()
        self.assertEqual(self.events(), [("open", "C:/a.pdf", 3)])

    def test_a_line_that_changes_its_length_moves_those_behind_it(self):
        for lines in (["One", "Two"], ["Longer", "Two"], ["Longer", "Three"], ["Longer"]):
            self.answer([[[line, ""]] for line in lines], more=True)
            self.assertEqual(self.pane.text.text(), "\n".join(lines))

    def test_it_is_copied(self):
        self.answer()
        self.buttons[-1].press()
        clipboard.set_text.assert_called_once_with("The answer\n•\tsee https://example.org/a.", -1)
        self.assertEqual([call[0] for call in clipboard.method_calls], ["set_text", "set_can_store", "store"])      # it outlives this program
        self.assertEqual(self.buttons[-1].get_child().get_text(), "Copied")
        loop.pass_time(2)
        self.assertEqual(self.buttons[-1].get_child().get_text(), "Copy")
        self.pane.text.buffer.selected = 4, 10
        self.buttons[-1].press()
        clipboard.set_text.assert_called_with("answer", -1)

    def test_an_address_is_opened(self):
        self.answer()
        text, address = self.pane.text, self.pane.text.text().index("example")

        def happens(at, kind="button_release", button=1):
            text.view.emit("event-after", types.SimpleNamespace(type=kind, button=types.SimpleNamespace(button=button, x=8.0 * at, y=3.0)))
        happens(address)
        happens(text.text().index("see"))
        happens(address, "motion")
        happens(address, button=3)
        text.buffer.selected = 0, 5                             # the end of selecting a part of it with the mouse
        happens(address)
        self.assertEqual(self.events(), [("open", "https://example.org/a", 3)])

    def test_what_its_owner_has_closed_does_not_come_back(self):
        self.answer(more=True)
        self.buttons[0].press()
        self.answer()
        self.assertIsNone(self.bar.telling)
        self.answer(number=4)
        fourth = self.pane.window
        self.assertTrue(fourth.visible)
        self.answer(number=5)
        self.assertEqual((fourth.visible, self.pane.window.visible, self.pane.number), (False, True, 5))

    def test_without_lines_it_goes_away(self):
        self.answer()
        window = self.pane.window
        self.do("answer", number=3, lines=[])
        self.assertEqual((window.visible, self.bar.telling), (False, None))

    def test_the_next_one_comes_where_the_owner_has_put_it(self):
        self.answer()
        window = self.pane.window
        window.begin_move_drag = lambda *_: window.move(12, 34)
        head = next(one for one in window.kids[0].every() if "button-press-event" in one.told)
        head.emit("button-press-event", types.SimpleNamespace(button=1, x_root=1.0, y_root=1.0, time=1))
        self.answer(number=4)
        self.assertEqual((self.pane.window.x, self.pane.window.y), (12, 34))


class Together(Base):
    """The bar and the drawings in one process."""

    def test_no_window_of_the_bar_is_in_a_picture_and_it_keeps_the_keyboard(self):
        self.do("question", number=1, text="Really?", options=["yes"])
        window, dot = self.bar.asking.window, (220 + 24, 160 + 28)
        loop.pass_time(0.1)
        self.assertEqual(desktop.screen.colour(*dot), ACCENT)
        self.ask("hide")
        self.assertEqual((desktop.screen.colour(*dot), window.visible, desktop.screen.front), (desktop.screen.GROUND, True, window))
        self.do("answer", number=1, lines=[[["Yes", ""]]])          # what comes meanwhile is not in it either
        self.assertEqual(self.bar.telling.window.opacity, 0)
        self.ask("show")
        loop.pass_time(0.1)
        self.assertEqual((desktop.screen.colour(*dot), self.bar.telling.window.opacity), (ACCENT, 1))
        self.do("unask")
        self.do("answer", number=1)
        self.assertEqual(self.board.panes, set())

    def test_it_fits_on_a_small_screen(self):
        desktop.screen.places = [(0, 0, 500, 400)]
        self.do("bar")
        self.assertEqual((self.bar.line.wide, self.bar.line.window.x), (476, 12))

    def test_its_look_follows_the_size_of_texts_and_strong_contrast(self):
        looks = {}
        desktop.screen.places = [(0, 0, 1920, 1080)]
        for theme, dots in (("Pop", 96), ("HighContrastInverse", 144)):
            settings.get_property = {"gtk-xft-dpi": dots * 1024, "gtk-theme-name": theme}.get
            self.do("bar")
            looks[theme], wide = self.bar.look.how["load"], self.bar.line.wide
            self.bar.line.go()
            self.assertEqual(wide, round(660 * dots / 96))
        settings.get_property = {"gtk-xft-dpi": 96 * 1024, "gtk-theme-name": "Pop"}.get
        self.assertIn("font-size: 17px", looks["Pop"])
        self.assertIn("@define-color ink #1b1e1c;", looks["Pop"])
        self.assertIn("font-size: 26px", looks["HighContrastInverse"])
        self.assertIn("@define-color ink @theme_text_color;", looks["HighContrastInverse"])
        used = set(re.findall(r"@(\w+)", bar.LOOK))
        self.assertEqual((used, set(bar.STRONG)), (set(bar.COLOURS), set(bar.COLOURS)))


Widget.load_from_data = lambda self, look: self.how.update(load=look.decode())

if __name__ == "__main__":
    unittest.main()

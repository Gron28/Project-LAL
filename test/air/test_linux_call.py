"""The window of a call for Linux without a Linux desktop: what it shows in every state, and what the owner can do in it. GTK is replaced by small
stand-ins, on top of those in test_linux_draw.py and test_linux_bar.py. The real one is tried in test/air/linux/live_linux.py."""
import ctypes
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

import test_linux_bar as bars
from test_linux_bar import desktop, loop, names

sys.path.append(str(Path(__file__).resolve().parent / "linux"))
import calls                                    # noqa: E402
from air.speech import CALL                     # noqa: E402

SPACE, M, TAB = 0x20, 0x6d, 0xff09
GOLD, INK, SKY, GREY, WHITE, EDGE = (226, 207, 0), (27, 30, 28), (250, 244, 180), (245, 244, 234), (255, 255, 255), (203, 201, 180)
ENDS = 198, 56, 44
GREEN, RED, ORANGE, TRACK, LEAF = (35, 127, 54), (176, 60, 51), (229, 154, 75), (228, 225, 200), (79, 125, 44)


class Part:
    """A part of a window. It keeps what it is told: what set_size_request(1, 2) says is given back by get_size_request()."""

    def __init__(self, **values):
        self._values, self._told, self._kids, self._parent, self.spot, self.visible = {"size_request": (1, 1), **values}, {}, [], None, (0, 0), False
        self._access = types.SimpleNamespace(name="", news=[], set_role=lambda _: None, set_description=lambda _: None)
        self._access.set_name = lambda name: setattr(self._access, "name", name)
        self._access.emit = lambda _, text, how: self._access.news.append(text)

    def __getattr__(self, name):
        kind, _, rest = name.partition("_")
        if kind == "set":
            return lambda *value: self._values.__setitem__(rest, value[0] if len(value) == 1 else value)
        if kind == "get" and rest in self._values:
            return lambda: self._values[rest]
        raise AttributeError(name)

    get_accessible, get_children, get_visible = lambda self: self._access, lambda self: list(self._kids), lambda self: self.visible
    get_allocated_width, get_allocated_height = lambda self: self.get_size_request()[0], lambda self: self.get_size_request()[1]
    get_sensitive, has_visible_focus = lambda self: self._values.get("sensitive", True), lambda self: False
    get_style_context = lambda self: types.SimpleNamespace(add_class=lambda _: None, lookup_color=lambda name: (True, bars.names(name)))
    get_state_flags = lambda self: self._values.get("flags", 0)
    get_event_window = get_window = lambda self, *_: self
    get_display = lambda self: desktop.screen
    queue_draw, show = lambda self: None, lambda self: self.set_visible(True)
    show_all, seen = show, False
    connect = connect_after = lambda self, signal, what: self._told.setdefault(signal, []).append(what)

    def set_visible(self, visible):
        self.visible, self.seen = bool(visible), self.seen or bool(visible)

    def set_size_request(self, *size):
        """GTK 3 does not take a new size of a part that is hidden, once the part has been seen."""
        if self.visible or not self.seen:
            self._values["size_request"] = size

    def get_allocation(self):
        (x, y), (width, height) = self.spot, self.get_size_request()
        return types.SimpleNamespace(x=x, y=y, width=width, height=height)

    def emit(self, signal, *data):
        return any(what(self, *data) for what in self._told.get(signal, ()))

    def add(self, kid):
        self._kids.append(kid)
        kid._parent = self

    def put(self, kid, x, y):
        self.add(kid)
        self.move(kid, x, y)

    def move(self, kid, x, y):
        assert kid in self._kids
        kid.spot = x, y

    def destroy(self):
        self._parent._kids.remove(self)

    def painted(self):
        """What it looks like, on white paper."""
        picture = desktop.Surface(0, *self.get_size_request())
        picture.data[:] = b"\xff" * len(picture.data)
        self.emit("draw", Pen(picture))
        return picture


class Entry(Part):
    text, method_wants_it = "", False
    get_text, im_context_filter_keypress = lambda self: self.text, lambda self, _: self.method_wants_it

    def set_text(self, text):
        self.text = text
        self.emit("changed")

    def set_position(self, _):
        pass


class Scroll(Part):
    """Gtk.ScrolledWindow. What is in it can be higher than itself."""

    def __init__(self, **values):
        super().__init__(**values)
        self.bar = Part(upper=1, page_size=1, value=0)
    get_vadjustment = lambda self: self.bar


class View(Part):
    """Gtk.TextView with everything in one row, of which a letter takes 8 pixels."""

    def __init__(self, **values):
        super().__init__(**values)
        self.buffer = bars.Buffer()
    get_buffer, window_to_buffer_coords = lambda self: self.buffer, lambda self, _, x, y: (x, y)
    get_iter_at_location = lambda self, x, y: (x // 8 < len(self.buffer.letters), bars.Iter(self.buffer, x // 8))


class Menu(Part):
    """Gtk.Menu and what is in it. A tick that is set when the entry is made tells nobody."""
    below, get_children = None, lambda self: list(self._kids)
    append = Part.add

    def popup_at_widget(self, part, *_):
        self.below = part

    def popdown(self):
        self.below = None


class Window(Part):
    """With a window manager that gives the keyboard to whoever asks for it, and may have it."""
    opacity, focus, hole, frozen, stiff = 1, None, None, 0, False       # stiff: the window manager keeps it at its size
    get_screen, create_pango_layout = lambda self: desktop.screen, lambda self, text: Layout(text)
    get_position, get_size = lambda self: self.spot, lambda self: self.get_size_request()
    get_focus, set_focus = lambda self: self.focus if self.focus and self.focus.visible else None, lambda self, part: setattr(self, "focus", part)
    add_events, stick, resize = lambda self, _: None, lambda self: None, lambda self, *size: self._values.__setitem__("size_request", size)
    set_opacity, input_shape_combine_region = lambda self, how: setattr(self, "opacity", how), lambda self, hole: setattr(self, "hole", hole)
    drag_check_threshold = lambda self, x, y, to_x, to_y: abs(to_x - x) + abs(to_y - y) > 8

    def set_icon_from_file(self, path):
        if not Path(path).is_file():
            raise loop.Error("there is no such picture")

    def move(self, x, y):
        self.spot = x, y

    def move_resize(self, x, y, *size):
        def done():
            self.move(x, y)
            self.resize(*size)
            self.emit("configure-event", types.SimpleNamespace(width=size[0], height=size[1]))
        if not self.stiff:
            loop.timeout_add(5, done)

    def freeze_updates(self):
        self.frozen += 1

    def thaw_updates(self):
        self.frozen -= 1

    def hide(self):
        self.visible = False
        if desktop.screen.front is self:
            desktop.screen.give(desktop.screen.program)

    def present_with_time(self, at):
        self.show()
        if at > desktop.screen.used and self.get_accept_focus():
            desktop.screen.give(self)


class Screen(bars.Screen):
    connect = lambda self, change, what: self.told.setdefault(change, []).append(what)

    def get_monitor_at_point(self, x, y):
        left, top, width, height = next((place for place in self.places if place[0] <= x < place[0] + place[2]), self.places[0])
        return types.SimpleNamespace(get_workarea=lambda: types.SimpleNamespace(x=left, y=top, width=width, height=height))


class Layout:
    """A text of which a letter is half as wide as high. Its rows are broken between words."""
    face = types.SimpleNamespace(size=10, bold=False)

    def __init__(self, text):
        self.text, self.values = text, {"spacing": 0}

    def __getattr__(self, name):
        if not name.startswith("set_"):
            raise AttributeError(name)
        return lambda value: self.values.__setitem__(name[4:], value)

    def set_font_description(self, face):
        self.face = face

    def rows(self):
        most, rows = self.values["width"] / 1024 // (self.face.size / 2) if "width" in self.values else 9999, []
        for line in self.text.split("\n"):
            row = ""
            for word in line.split(" "):
                if row and len(row) + 1 + len(word) > most and "ellipsize" not in self.values:
                    rows.append(row)
                    row = word
                else:
                    row += " " * bool(row) + word
            rows.append(row)
        return rows

    def get_pixel_size(self):
        rows, letter, own = self.rows(), self.face.size / 2, round(self.face.size * 1.2)
        wide, most = max(map(len, rows)) * letter, self.values.get("width", 1e9) / 1024
        fits = int((self.values.get("height", 1e9) / 1024 + self.values["spacing"] / 1024) // (own + self.values["spacing"] / 1024))
        rows = rows[:max(1, fits)]
        return round(min(wide, most)), round(len(rows) * own + (len(rows) - 1) * self.values["spacing"] / 1024)


class Pen(desktop.Pen):
    """With a form around what is painted, and it keeps which texts were written where."""

    def __init__(self, picture):
        super().__init__(picture)
        self.inside, self.texts = None, picture.texts if hasattr(picture, "texts") else []
        picture.texts = self.texts

    def clip(self):
        form = desktop.Surface(0, self.picture.width, self.picture.height)
        other = desktop.Pen(form)
        other.parts = self.parts[:]
        other.fill()
        self.inside = desktop.opaque(form)
        self.new_path()

    def save(self):
        self.kept.append((self.matrix, self.inside))

    def restore(self):
        self.matrix, self.inside = self.kept.pop()

    def set_source(self, colours):
        """As with cairo, the colours lie in the measures that are in use at this moment."""
        self.source = types.SimpleNamespace(at=lambda x, y, matrix=self.matrix: colours.at((y + 0.5 - matrix[3]) / matrix[1]))

    def colour(self, x, y):
        if self.inside is None or (x, y) in self.inside:
            super().colour(x, y)


class Gradient:
    """cairo.LinearGradient from the top down."""

    def __init__(self, x, top, to_x, low):
        assert x == to_x
        self.top, self.low, self.stops = top, low, []

    def add_color_stop_rgba(self, part, *colour):
        self.stops.append((part, tuple(round(255 * value) for value in colour)))

    def at(self, y):
        part = (y - self.top) / (self.low - self.top)
        for (a, one), (b, two) in zip(self.stops, self.stops[1:]):
            if part < b:
                return tuple(round(p + (q - p) * max(0, (part - a) / (b - a))) for p, q in zip(one, two))
        return self.stops[-1][1]


def show_layout(pen, layout):
    pen.texts.append((layout.text, *pen.parts[-1][0]))
    pen.new_path()


animated = {"gtk-enable-animations": True, "gtk-theme-name": "Pop", "gtk-font-name": "Cantarell 11", "gtk-xft-dpi": 96 * 1024}
settings = types.SimpleNamespace(connect=lambda *_: None, get_property=lambda name: animated[name])
flags = lambda *all_: types.SimpleNamespace(**{name: 1 << i for i, name in enumerate(all_)})
Gtk = types.SimpleNamespace(**{**vars(bars.Gtk), **dict.fromkeys(("Box", "DrawingArea", "Button", "Fixed", "Layout"), Part), "Entry": Entry,
                               "ScrolledWindow": Scroll, "Menu": Menu,
                               **dict.fromkeys(("MenuItem", "CheckMenuItem", "SeparatorMenuItem"), Part),
                               "TextView": View, "Window": Window, "CssProvider": bars.Widget,
                               "Settings": types.SimpleNamespace(get_default=lambda: settings), "StateFlags": flags("ACTIVE", "PRELIGHT"),
                               "TextWindowType": names("WIDGET", "TEXT"), "accelerator_get_default_mod_mask": lambda: 13})
Gdk = types.SimpleNamespace(**{**vars(bars.Gdk), "KEY_space": SPACE, "KEY_m": M, "KEY_M": 0x4d, "KEY_plus": 0x2b, "KEY_equal": 0x3d,
                               "KEY_KP_Add": 0xffab, "KEY_minus": 0x2d, "KEY_KP_Subtract": 0xffad, "KEY_0": 0x30, "KEY_KP_0": 0xffb0, "RGBA": lambda *colour: colour,
                               "EventMask": flags("BUTTON_PRESS_MASK", "BUTTON_RELEASE_MASK", "BUTTON1_MOTION_MASK"),
                               "CursorType": names("HAND2", "XTERM"), "Gravity": names("SOUTH_WEST", "NORTH_WEST"), "Cursor": types.SimpleNamespace(new_for_display=lambda _, form: form),
                               "EventType": names("BUTTON_PRESS", "BUTTON_RELEASE", "MOTION_NOTIFY")})
Pango = types.SimpleNamespace(**{**vars(bars.Pango), "EllipsizeMode": names("END", "MIDDLE"), "Alignment": names("CENTER"),
                                 "Weight": names("SEMIBOLD", "NORMAL"), "FontDescription": types.SimpleNamespace(from_string=desktop.Font)})
repository, cairo = types.ModuleType("gi.repository"), types.ModuleType("cairo")
vars(cairo).update({**vars(desktop.cairo), "OPERATOR_OVER": "over", "LinearGradient": Gradient})
vars(repository).update({**vars(desktop.repository), "Gtk": Gtk, "Gdk": Gdk, "Pango": Pango, "Atk": mock.MagicMock(),
                         "GObject": types.SimpleNamespace(signal_lookup=lambda name, _: name == "notification"),
                         "PangoCairo": types.SimpleNamespace(show_layout=show_layout)})
bars.Iter.get_offset = lambda self: self.at

with mock.patch.dict(sys.modules, {**desktop.STAND_INS, "gi.repository": repository, "cairo": cairo, "bar": bars.bar}):
    sys.modules.pop("call", None)
    import call


class Base(bars.Base):
    es, scale, place = False, 1, (0, 0, 1366, 728)

    reader = False          # whether a screen reader runs

    def setUp(self):
        super().setUp()
        desktop.screen = Screen(self.place)
        self.board, self.log, self.happened = desktop.draw.Board(desktop.screen), [], []
        self.board.scale = lambda: self.scale
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.server = types.SimpleNamespace(now=lambda: int(loop.now * 1000), at_place=self.at_place, atom=len)
        for patch in (mock.patch.object(call, "say", self.happened.append), mock.patch.object(call, "time", desktop.draw.time),
                      mock.patch.object(call, "here", lambda: self.server), mock.patch.object(call, "log", self.log.append),
                      mock.patch.object(call, "tell_screen_readers"), mock.patch.object(call, "reads", lambda: self.reader), mock.patch.dict(os.environ, LAL_AIR_HOME=home.name),
                      mock.patch.dict(animated)):
            patch.start()
            self.addCleanup(patch.stop)
        self.since = 0
        self.fresh()

    def at_place(self, x, y):
        """Which window a press reaches. The window manager needs a moment to change its frame around ours."""
        hole = self.w.window.hole
        if hole and not hole.boxes and not self.since:
            self.since = loop.now
        return "behind" if hole and loop.now - self.since > 0.02 else "ours"

    def fresh(self):
        """A helper that has just been started."""
        self.call = call.Call(self.board)
        self.jobs.update(self.call.jobs)

    def open(self, again=False, keys="ctrl+alt+space"):
        self.do("call", lang="en", keys=keys, icon=str(call.__file__).replace(os.path.join("desktop", "linux", "call.py"), "icon/lal-air.ico"),
                words={name: pair[self.es] for name, pair in CALL.items()}, again=again)
        self.w = self.call.phone
        loop.pass_time(0.5)

    def events(self):
        """What the owner did since the last time. That they are writing is told beside it, and has a test of its own."""
        told = [(event["what"], event["text"], event["number"]) for event in self.happened if event["what"] != "typing"]
        self.happened.clear()
        return told

    # As desktop/link.py asks
    call_state = lambda self, state, caption="", doing="", seconds=0, work=None: self.do(
        "call state", state=state, caption=caption, doing=doing, seconds=seconds, work=work)
    call_line = lambda self, number, who, text, kind="": self.do("call line", number=number, who=who, text=text, kind=kind)
    call_ask = lambda self, number, text, options=(), labels=(), default="", detail="": self.do(
        "call ask", number=number, text=text, options=options, labels=labels, default=default, detail=detail)
    call_unask, call_level = lambda self, yes=False: self.do("call unask"), lambda self, loud: self.do("call level", loud=loud)

    def button(self, name):
        """What a mouse can press, by the text on it."""
        name, parts = self.w.words.get(name, name), self.w.parts + self.w.row.get_children() * self.w.answers.visible
        return next((part for part in parts if isinstance(part, call.Push) and part.visible and part.text == name), None)

    def press(self, name):
        button = self.button(name)
        self.assertTrue(button, f"no button “{name}”")
        if button.get_sensitive():
            button.emit("clicked")
            loop.pass_time(0.01)                        # until the window manager has done its part
        return button

    def key(self, key, held=False, state=0):
        """True when it did something."""
        event = types.SimpleNamespace(keyval=key, state=state, hardware_keycode=key)
        used, focus = self.w.window.emit("key-press-event", event), self.w.window.get_focus()
        if not used and focus and key in (*call.ENTER, SPACE):
            focus.emit("activate" if focus is self.w.field else "clicked")
        if not held:
            self.w.window.emit("key-release-event", event)
        return used

    def drag(self, x, y, by=(0, 0), meanwhile=lambda: None):
        """The mouse at a place of the window that is no button."""
        left, top = self.w.window.spot
        at = lambda x, y: types.SimpleNamespace(button=1, type="button_press", time=5, x_root=left + x, y_root=top + y)
        self.w.window.emit("button-press-event", at(x, y))
        for part in (1, 2) if any(by) else ():
            self.w.window.emit("motion-notify-event", at(x + by[0] * part // 2, y + by[1] * part // 2))
            meanwhile()
        self.w.window.emit("button-release-event", at(x + by[0], y + by[1]))
        loop.pass_time(0.01)

    def box(self, part):
        """Its place in the window, or None when it is not there."""
        at = part.get_allocation()
        return (at.x, at.y, at.width, at.height) if part.visible else None

    def shown(self):
        """All texts that can be read, from the top."""
        parts = [part for part in self.w.parts if isinstance(part, call.Caption) or getattr(part, "kind", "") in ("large", "round")]
        return [part.text for part in sorted(parts, key=lambda part: part.spot[::-1]) if part.visible]


class Before(Base):
    def test_a_call_begins_with_one_press(self):
        self.open()
        self.assertEqual((self.shown(), self.button("start").get_sensitive()), (["LAL Air", "Getting ready", "Start call"], False))
        self.call_state("ready")
        self.assertEqual(self.shown(), ["LAL Air", CALL["ready"][0], CALL["can"][0], CALL["example"][0], CALL["language"][0], "Start call",
                                        "Ctrl+Alt+Space works from any program."])
        self.press("start")
        self.assertEqual(self.events(), [])             # it has only just appeared at this place
        loop.pass_time(0.5)
        self.press("start")
        self.press("start")
        self.assertEqual(self.events(), [("begin", "", 0)])
        self.call_state("trouble", "There is no microphone.")
        loop.pass_time(0.5)
        self.press("retry")
        self.assertEqual(self.events(), [("begin", "", 0)])

    def test_what_comes_beside_the_button_while_a_model_is_fetched(self):
        self.open()
        for much in ("1.2", "1.3"):
            self.call_state("ready", f"Getting the model: {much} of 3.4 GB, about 9 minutes left")
            loop.pass_time(0.5)
        self.assertIn("Getting the model: 1.3 of 3.4 GB, about 9 minutes left", self.shown())
        self.press("start")
        self.assertEqual(self.events(), [("begin", "", 0)], "a call can begin meanwhile")

    def test_the_owner_gets_the_keyboard_and_begins_with_it(self):
        self.open()
        self.assertIs(desktop.screen.front, self.w.window)
        self.key(SPACE)
        self.assertEqual(self.events(), [])             # it is not ready yet
        for key in (SPACE, call.ENTER[0]):
            self.call_state("loading")
            self.call_state("ready")
            loop.pass_time(0.5)
            self.key(key, held=True)
            self.call_state("ready")
            self.key(key)                               # still held down
            self.assertEqual(self.events(), [("begin", "", 0)])
        self.w.window.set_focus(self.w.shut)
        self.key(SPACE)
        self.assertEqual(self.events(), [("closed", "", 0)])

    def test_a_window_manager_that_hesitates_is_asked_again(self):
        desktop.screen.used = 10 ** 9
        self.do("call", words={}, keys="")
        self.assertIs(desktop.screen.front, desktop.screen.program)
        desktop.screen.used = 0
        loop.pass_time(0.2)
        self.assertIs(desktop.screen.front, self.call.phone.window)

    def test_the_shortcut_begins_and_ends(self):
        self.open()
        self.shortcut()
        self.assertEqual(self.events(), [])
        self.call_state("ready")
        loop.pass_time(0.5)
        self.shortcut()
        self.call_state("listening")
        loop.pass_time(0.5)
        self.shortcut()
        self.assertEqual(self.events(), [("begin", "", 0), ("end", "", 0)])
        self.w.close()
        self.assertEqual(bars.server.taken, {})

    def test_a_shortcut_that_another_program_has(self):
        bars.server.taken[65, 12] = "another program"
        answer = self.ask("call", keys="ctrl+alt+space", words={name: pair[0] for name, pair in CALL.items()})
        self.assertEqual((answer["ok"], answer["keys"]), (True, False))
        self.w = self.call.phone
        self.call_state("ready")
        self.assertNotIn("Ctrl", "".join(self.shown()))

    def test_a_download_shows_how_far_it_is_and_can_be_stopped(self):
        self.open()
        self.call_state("loading", "Getting the speech recogniser: 53 of 159 MB")
        self.assertIsNone(self.box(self.w.large))
        self.assertAlmostEqual(self.w.stage.share, 1 / 3)
        loop.pass_time(0.5)
        self.assertFalse(self.press("stop").get_sensitive())
        self.assertEqual(self.events(), [("stop", "", 0)])
        self.call_state("loading", "Getting ready 2 of 3")
        self.assertIsNone(self.box(self.w.halt))

    def test_nothing_before_it_is_open_and_nothing_seen_after_it_is_closed(self):
        self.assertEqual(self.ask("call state", state="ready")["error"], "The window of the call is not open.")
        self.open()
        self.call_state("listening")
        self.w.window.emit("delete-event", None)
        self.w.close()
        self.assertEqual((self.events(), self.w.window.visible, desktop.screen.front), ([("closed", "", 0)], False, desktop.screen.program))
        self.assertEqual(self.board.panes, set())
        loop.pass_time(2)
        self.assertEqual(loop.timers, {})               # and nothing goes on in the background
        self.call_state("listening")
        self.assertFalse(self.w.window.visible)
        self.w.window.set_focus(self.w.shut)
        self.open()
        self.assertEqual((self.w.window.visible, self.shown()[1]), (True, "Getting ready"))
        self.call_state("ready")
        self.assertIs(self.w.window.get_focus(), self.w.large)


class During(Base):
    def setUp(self):
        super().setUp()
        self.open()
        self.call_state("listening", seconds=1)
        loop.pass_time(0.5)
        self.events()

    def test_what_runs_can_be_stopped_while_somebody_talks(self):
        for before, works in (("listening", False), ("thinking", True)):
            for state in ("hearing", "trouble"):
                self.call_state(before)
                self.call_state(state, "the news at eight")
                self.assertEqual(self.button("stop").get_sensitive(), works, (before, state))

    def test_the_buttons(self):
        self.assertFalse(self.button("stop").get_sensitive())
        self.press("mute")
        self.assertIn("Muted", self.shown())
        self.assertIn(CALL["deaf"][0], self.shown())
        self.press("unmute")
        self.assertIn("Listening", self.shown())
        self.call_state("thinking")
        self.assertFalse(self.press("stop").get_sensitive())
        self.press("hang up")
        self.press("hang up")
        self.assertEqual([what for what, *_ in self.events()], ["mute", "unmute", "stop", "end"])
        self.call_state("ended")
        self.assertEqual(self.shown()[1:3], ["Call ended", "It lasted 1 s."])

    def test_muted_stays_until_someone_is_heard(self):
        self.call_state("muted")
        self.call_state("working")
        self.assertTrue(self.button("unmute"))
        self.assertEqual((self.w.open_, self.w.stage.mood), (False, "mute"))
        self.call_state("listening")
        self.assertTrue(self.button("mute"))

    def test_the_keyboard(self):
        self.key(M, held=True)
        self.key(M, held=True)
        self.key(M)
        self.assertEqual(self.events(), [("mute", "", 0)])
        self.key(M, state=4)
        self.assertEqual(self.events(), [])
        self.press("write")
        self.assertIs(self.w.window.get_focus(), self.w.field)
        self.assertFalse(self.key(M))                   # that is a letter now
        self.w.field.set_text("  open Paint ")
        self.key(call.ENTER[0])
        self.assertEqual((self.events(), self.box(self.w.field)), ([("written", "open Paint", 0)], None))
        self.press("write")
        self.assertEqual(self.w.field.text, "")
        self.w.field.method_wants_it = True             # an input method closes its own list first
        self.assertTrue(self.key(call.Gdk.KEY_Escape) and self.box(self.w.field))
        self.w.field.method_wants_it = False
        self.key(call.Gdk.KEY_Escape)
        self.assertIsNone(self.box(self.w.field))
        self.assertIs(self.w.window.get_focus(), self.w.stage)

    def test_what_was_asked_for_comes_back_into_the_field(self):
        for i, text in enumerate(("open Paint", "draw a circle", "open Paint")):
            self.call_line(i, "you", text)
        self.assertTrue(self.key(call.ENTER[0]) and self.w.window.get_focus() is self.w.field)
        seen = []
        for key in ("KEY_Up", "KEY_Up", "KEY_Up", "KEY_Down", "KEY_Down"):
            self.key(getattr(call.Gdk, key))
            seen.append(self.w.field.text)
        self.assertEqual(seen, ["open Paint", "draw a circle", "draw a circle", "open Paint", ""])
        self.w.field.set_text("draw a sq")
        for key, text in (("KEY_Up", "open Paint"), ("KEY_Down", "draw a sq")):         # what was being written is not lost
            self.key(getattr(call.Gdk, key))
            self.assertEqual(self.w.field.text, text)

    def test_escape_stops_the_work(self):
        self.key(call.Gdk.KEY_Escape)
        self.assertEqual(self.events(), [])
        self.call_state("thinking", work={"request": "open Paint", "phase": "thinking", "seconds": 1})
        self.key(call.Gdk.KEY_Escape)
        self.assertEqual(self.events(), [("stop", "", 0)])

    def test_larger_letters(self):
        plain = self.w.window.get_size()[0]
        self.key(call.Gdk.KEY_plus, state=4)
        loop.pass_time(0.2)
        self.assertEqual(self.w.window.get_size()[0], round(plain * 1.2))
        self.w.kept = None
        self.w.remember()
        with open(self.w.memory(), encoding="utf-8") as file:
            self.assertIn("3 120 0", file.read())
        self.key(call.Gdk.KEY_0, state=4)
        loop.pass_time(0.2)
        self.assertEqual(self.w.window.get_size()[0], plain)

    def test_a_mouse_that_stays_makes_the_letters_larger_and_smaller_again(self):
        w, place, sizes = self.w, {}, {}
        for state in ("ready", "listening"):
            self.call_state(state)
            loop.pass_time(0.5)
            first = w.window.get_position(), w.window.get_size()
            for button, other in ((w.bigger, w.smaller), (w.smaller, w.bigger)):
                self.assertTrue(button.get_sensitive())
                (left, top), (x, y, wide, tall) = w.window.get_position(), w.where[button]
                place["at"] = left + x + int(wide * 0.7), top + y + int(tall * 0.4)
                sizes[button] = [w.window.get_size()[0]]
                with mock.patch.object(w, "mouse", lambda: place["at"]):
                    while button.get_sensitive():
                        (left, top), (x, y, wide, tall) = w.window.get_position(), w.where[button]
                        self.assertTrue(0 <= place["at"][0] - left - x < wide and 0 <= place["at"][1] - top - y < tall, (state, sizes, place))
                        button.emit("clicked")
                        loop.pass_time(0.3)
                        self.assertNotEqual(w.window.get_size()[0], sizes[button][-1])
                        sizes[button].append(w.window.get_size()[0])
                self.assertTrue(other.get_sensitive())
            self.assertEqual(sizes[w.smaller], sizes[w.bigger][::-1])
            with mock.patch.object(w, "mouse", lambda: (1, 1)):
                loop.pass_time(1)
            self.assertEqual((w.window.get_position(), w.window.get_size()), first)
            self.assertFalse(w.pressed or w.leaving)

    def test_every_button_without_a_word_tells_what_it_does(self):
        self.call_state("listening")
        for button, told in ((self.w.gear, "Settings"), (self.w.log, "Show what was heard and done"), (self.w.smaller, "Smaller letters (Ctrl −)"),
                             (self.w.bigger, "Larger letters (Ctrl +)"), (self.w.fold, "Make small"), (self.w.shut, "Close"), (self.w.mute, "Mute (M)")):
            self.assertEqual(button._values["tooltip_text"], told)

    def test_what_was_heard_and_not_used_can_still_be_taken(self):
        self.call_line(5, "air", "open the mail", "unused")
        self.assertIn("Not for me: “open the mail”", self.shown())
        self.press("mine")
        self.assertEqual((self.events(), self.w.lines), ([("meant", "open the mail", 0)], []))
        self.call_line(6, "air", "the news at eight", "unused")
        self.assertTrue(self.button("mine"))
        loop.pass_time(call.DOUBTED + 1)
        self.assertIsNone(self.button("mine"))
        self.assertIn(("air", "Not for me: “the news at eight”", "note"), [tuple(line) for line in self.w.talk.lines])

    def test_another_call_begins_anew(self):
        self.call_line(1, "you", "open Paint")
        self.call_state("working", doing="Opening Paint")
        self.call_state("ended", seconds=252)
        self.call_state("listening")
        self.assertEqual((self.w.lines, self.w.window.get_size()), ([], (400, 560)))
        self.assertIn("00:00", self.shown())
        self.press("hang up")                           # it stands where the large button was a moment ago
        self.assertEqual(self.events(), [])

    def test_the_time_is_counted_also_that_of_the_work(self):
        self.call_state("thinking", work={"request": "what is the news", "phase": "thinking", "seconds": 8})
        self.assertIn("Thinking", self.shown())
        loop.pass_time(3)
        self.assertIn("Still thinking", self.shown())
        self.call_state("thinking", work={"request": "what is the news", "phase": "thinking", "seconds": 58})
        self.assertIn("0:58 · still listening", self.shown())
        loop.pass_time(4.5)
        self.assertIn("1:02 · still listening", self.shown())
        self.assertIn("00:09", self.shown())
        self.call_state("speaking", seconds=3661)
        self.assertIn("1:01:01", self.shown())
        self.call_state("ended", seconds=3720)
        self.assertIn("It lasted 1 h 2 min.", self.shown())

    def test_the_conversation(self):
        text = lambda: "".join(letter for letter, _ in self.w.talk.buffer.letters)
        self.call_line(1, "you", "open Pain")
        kept = self.w.talk.buffer.letters[:4]
        self.call_line(1, "you", "open Paint")
        self.call_line(2, "air", "Opened Paint", "done")
        self.call_line(3, "air", "/home/ana/a letter.odt", "file")
        self.assertEqual(text(), "open Paint\n✓\tOpened Paint\n→\ta letter.odt")
        self.call_line(4, "air", "It is ready.")
        whole = self.w.talk.buffer.letters[:]
        self.call_state("speaking", "It is ready.")     # it is there in large letters while it is said
        self.assertEqual((text()[-6:], self.w.now.text), ("er.odt", "It is ready."))
        self.call_state("listening")
        self.assertEqual([letter for letter, _ in whole], [letter for letter, _ in self.w.talk.buffer.letters])
        self.assertIs(self.w.talk.buffer.letters[0], whole[0])          # what was there is left alone, or a selection would be lost
        at = types.SimpleNamespace(type="button_release", button=types.SimpleNamespace(button=1, x=8 * text().index("letter"), y=5))
        self.w.talk.view.emit("event-after", at)
        self.w.talk.buffer.caret = text().index("letter")
        self.w.window.set_focus(self.w.talk.view)
        self.assertTrue(self.w.talk.view.emit("key-press-event", types.SimpleNamespace(keyval=call.ENTER[0])))
        self.assertEqual(self.events(), [("open", "/home/ana/a letter.odt", 0)] * 2)
        at.button.x = 0
        self.w.talk.view.emit("event-after", at)
        self.assertEqual(self.events(), [])
        self.assertEqual(len(kept), 4)

    def test_its_end_is_in_view_without_half_rows(self):
        for i in range(30):
            self.call_line(i, "you", "word " * 20)
        bar, (_, top, _, tall) = self.w.talk.place.bar, self.box(self.w.talk.place)
        bar._values.update(upper=900, page_size=tall)
        bar.emit("changed")
        self.assertEqual(bar.get_value(), 900 - tall)
        self.assertEqual(top + tall, 560 - 98)
        each = 3 * 20 + 8                               # three rows and the room above them
        self.assertIn(tall % each % 20, (0, 8))
        self.assertGreater(tall, 200)

    def test_a_question(self):
        self.call_ask(7, "Send it?", ["no", "yes"], ["Do not send", "Send"], default="no", detail="Hi Ana")
        self.assertIs(self.w.window.get_focus(), self.button("Do not send"))
        self.press("Send")
        self.assertEqual((self.events(), self.button("stop").get_sensitive()), ([], True))      # nobody has read it yet
        loop.pass_time(0.7)
        self.press("Send")
        self.assertEqual((self.events(), self.button("Send")), ([("answered", "yes", 7)], None))
        self.call_ask(8, "Which one?", ["a", "b"], ["only one text"], default="b")
        self.assertTrue(self.button("a") and self.button("b"))
        self.assertIs(self.w.window.get_focus(), self.button("b"))
        self.call_ask(9, "What name?")
        loop.pass_time(0.7)
        self.w.field.set_text("plans")
        self.key(call.ENTER[0])
        self.assertEqual(self.events(), [("answered", "plans", 9)])

    def test_the_loudness_moves_the_picture_and_rests(self):
        stage = self.w.stage
        self.do("call level", loud=0.8)
        loop.pass_time(0.05)
        self.assertGreater(stage.shown, 0.5)
        loop.pass_time(1.2)                             # no news for a while, and the last was a loud one
        self.assertEqual((stage.shown, stage.pace), (0, 60))            # it breathes, which needs few pictures
        self.call_state("muted")
        loop.pass_time(0.2)
        self.assertEqual(stage.timer, 0)
        self.call_state("listening")
        animated["gtk-enable-animations"] = False
        seen = set()
        for loud in (0.1, 0.5, 0.9, 0.3):
            self.do("call level", loud=loud)
            loop.pass_time(0.02)
            seen.add(stage.shown)
        self.assertEqual(seen, {0, 0.6})
        loop.pass_time(1.2)
        self.assertEqual((stage.shown, stage.timer), (0, 0))
        self.call_state("working", work=calls.work(lambda *both: both[0], "working", 1))
        loop.pass_time(0.2)
        self.assertEqual(stage.timer, 0)                # and the work stands still, too

    def test_the_work_in_the_large_window(self):
        say, line = lambda *both: both[0], "Open Paint, draw a red circle and save it as house"
        read = lambda: self.w.steps.text.split("\n") if self.w.steps.visible else []
        self.w.unfolded = True
        self.call_line(1, "you", line)
        self.call_state("working", doing="x", work=calls.work(say, "working", 1, then="open the calculator"))
        self.assertEqual(read(), [f"“{line}”", "✓ Open “Paint”", "● Draw a red circle in the middle of the sheet", "○ Save as “house”",
                                  "After that: “open the calculator”"])
        self.assertIn("Step 2 of 3 · 0:14 · still listening", self.shown())
        self.assertIsNone(self.box(self.w.talk.place))                  # the request is not there twice
        self.assertEqual(self.w.steps.get_accessible().name, self.w.steps.text)
        self.press("mute")
        self.assertIn("Step 2 of 3 · 0:14 · microphone off", self.shown())
        self.press("unmute")
        self.call_state("working", doing="x", work=calls.work(say, "nearly", 2))
        self.assertIn("Nearly done", self.shown())
        self.call_line(2, "air", "Saved it as “house”.", "done")
        self.call_state("listening", work=calls.work(say, "done", 3, text="Saved it as “house”."))
        self.assertEqual((read()[-1], self.box(self.w.talk.place)), ("Saved it as “house”.", None))
        self.assertIn("Done", self.shown())
        loop.pass_time(3)                                       # one after the other
        self.assertEqual(self.w.window.get_accessible().news[-1], "Done. Saved it as “house”.")
        self.assertFalse(self.button("stop").get_sensitive())
        self.call_state("listening", work=calls.work(say, "failed", 2, failed=(1,), known=False, text="There is no sheet."))
        self.assertEqual(read()[-2:], ["✕ Draw a red circle in the middle of the sheet", "There is no sheet."])
        self.assertIn("That did not work", self.shown())
        self.call_state("listening")
        self.assertEqual((read(), "Listening" in self.shown()), ([], True))

    def test_a_question_says_what_it_is_about(self):
        self.call_state("working", work=calls.work(lambda *both: both[0], "working", 1))
        self.call_ask(1, "Shall I go on?", ["no", "yes"], ["No", "Yes"], "no")
        shown = self.shown()
        self.assertEqual(shown[shown.index("Shall I go on?") - 1], "“Open Paint, draw a red circle and save it as house”")
        self.assertIn("I need an answer", shown)

    def test_the_models_to_choose_from(self):
        models = [{"id": "auto", "name": "Without questions", "group": "", "on": False},
                  {"id": "haiku", "name": "Claude Haiku", "group": "Claude", "on": True},
                  {"id": "sonnet", "name": "Claude Sonnet", "group": "Claude", "on": False},
                  {"id": "", "name": "It rests", "group": "Another computer"}]
        self.w.gear.emit("clicked")
        self.assertEqual(self.events(), [("models", "", 0)])
        self.do("call models", models=models)
        menu = self.w.choice
        self.assertIs(menu.below, self.w.gear)
        rows = [(kid._values.get("label"), kid._values.get("active"), kid.get_sensitive()) for kid in menu.get_children()]
        self.assertEqual(rows, [("Without questions", False, True), ("Claude", None, False), ("Claude Haiku", True, True),
                                ("Claude Sonnet", False, True), (None, None, True), ("Another computer", None, False), ("It rests", False, False)])
        self.assertEqual(self.events(), [])
        menu.get_children()[3].emit("activate")
        self.assertEqual(self.events(), [("model", "sonnet", 0)])
        self.do("call models", models=models[:1])                   # once more: the old one goes
        self.assertEqual((menu.below, self.w.choice.below), (None, self.w.gear))
        self.assertEqual(self.w.gear.get_accessible().name, CALL["models"][0])
        self.press("close")
        self.assertIsNone(self.w.choice.below)

    def test_the_voice_in_the_menu(self):
        voice = {"group": "Voice"}
        models = [{**voice, "name": "Read answers aloud", "id": "speaks", "on": True},
                  {**voice, "name": "Volume", "id": "loud", "kind": "range", "value": 80, "least": 10, "most": 100, "step": 10, "unit": "%"},
                  {**voice, "name": "Speed", "id": "pace", "kind": "range", "value": -1, "least": -3, "most": 3, "step": 1, "unit": ""},
                  {**voice, "name": "The usual one", "id": "voice ", "on": False, "under": "Voice"},
                  {**voice, "name": "Zira", "id": "voice system ZIRA 11.0", "on": True, "under": "Voice"},
                  {**voice, "name": "Fetch better voices", "id": "voices", "on": False},
                  {**voice, "name": "David", "id": "voice system DAVID", "on": False, "under": "Voice"},
                  {"group": "", "name": "Without questions", "id": "auto", "on": False}]
        self.do("call models", models=models)
        rows = self.w.choice.get_children()
        label = lambda kid: kid._values.get("label")
        self.assertEqual([label(kid) for kid in rows], ["Voice", "Read answers aloud", "Volume: 80%", "Speed: -1", "Voice: Zira",
                                                        "Fetch better voices", None, "Without questions"])
        loud, pace, voices = (rows[i]._values["submenu"].get_children() for i in (2, 3, 4))
        self.assertEqual([label(kid) for kid in loud], [f"{much}%" for much in range(10, 101, 10)])
        self.assertEqual([label(kid) for kid in loud if kid.get_active()], ["80%"])
        self.assertEqual([(label(kid), kid.get_active()) for kid in pace], [(str(much), much == -1) for much in range(-3, 4)])
        self.assertEqual([(label(kid), kid.get_active()) for kid in voices], [("The usual one", False), ("Zira", True), ("David", False)])
        self.assertEqual(self.events(), [], "to look at it changes nothing")
        for kid in (rows[1], loud[2], pace[0], voices[0], voices[2], rows[5]):
            kid.emit("activate")
        self.assertEqual([text for _, text, _ in self.events()], ["speaks", "loud 30", "pace -3", "voice ", "voice system DAVID", "voices"])
        for i in (2, 3, 4):
            rows[i].emit("activate")                                # Gtk says that also of an entry that only opens a menu
        self.assertEqual(self.events(), [])

    def test_a_slider_in_steps_that_fit_on_the_screen(self):
        slider = {"group": "Voice", "name": "Volume", "id": "loud", "kind": "range", "least": 10, "most": 100, "unit": "%"}
        for more, chosen, count in (({"value": 87, "step": 1}, "87%", 20), ({"value": 100, "step": 5}, "100%", 19),
                                    ({"value": 300, "step": 0}, "100%", 19), ({}, "10%", 19)):
            self.do("call models", models=[{**slider, **more}])
            entry = self.w.choice.get_children()[1]
            steps = entry._values["submenu"].get_children()
            labels = [kid._values["label"] for kid in steps]
            self.assertEqual((labels[:2], labels[-1], len(labels)), (["10%", "15%"], "100%", count), more)
            self.assertEqual([kid._values["label"] for kid in steps if kid.get_active()], [chosen])
            self.assertEqual(entry._values["label"], f"Volume: {chosen}")
        self.do("call models", models=[{**slider, "id": "", "value": 50, "step": 10}])
        entry = self.w.choice.get_children()[1]
        self.assertEqual([entry.get_sensitive(), *{kid.get_sensitive() for kid in entry._values["submenu"].get_children()}], [False, False])

    def test_no_buttons_for_a_language(self):
        self.assertEqual([part.text for part in self.w.parts if getattr(part, "kind", "") == "small"], ["Write instead", "A−", "A+"])

    def test_screen_readers_are_told_what_is_not_said_aloud(self):
        self.call_state("hearing", "open Paint")
        loop.pass_time(1)
        self.w.window.get_accessible().news.clear()
        self.call_state("working", doing="Opening Paint")
        self.call_state("working", doing="Opening Paint")
        loop.pass_time(1)
        self.call_state("speaking", "It is open.")
        self.call_state("working", doing="Opening Paint")
        self.call_state("trouble", "The model does not answer.")
        loop.pass_time(3)
        self.assertEqual(self.w.window.get_accessible().news, ["Opening Paint"] * 2 + ["Something is wrong. The model does not answer."])
        for part, name in ((self.w.stage, "shut"), (self.w.talk.view, "talk"), (self.w.field, "write here"), (self.w.fold, "small"),
                           (self.w.shut, "close"), (self.w.mute, "mute"), (self.w.end, "hang up")):
            self.assertEqual(part.get_accessible().name, CALL[name][0])

    def news(self):
        loop.pass_time(4)
        told = list(self.w.window.get_accessible().news)
        self.w.window.get_accessible().news.clear()
        return told

    def test_nothing_is_told_into_the_voice(self):
        self.news()
        self.call_state("speaking", "It is ready.", work=calls.work(lambda *both: both[0], "done", 3, text="Saved it."))
        self.assertEqual(self.news(), [])
        self.call_state("listening", work=calls.work(lambda *both: both[0], "done", 3, text="Saved it."))
        self.assertEqual(self.news(), ["Done. Saved it."])

    def test_without_a_voice_everything_is_told(self):
        self.call_line(0, "window", "voice off")
        self.news()
        self.call_line(4, "air", "The library is open.")
        self.call_ask(1, "Which one?", ["a", "b"], ["Plan", "Letter"], "a")
        self.assertEqual(self.news(), ["The library is open.", "Which one? Plan, Letter"])
        self.call_unask()
        self.call_line(0, "window", "voice on")
        self.call_line(5, "air", "It closes at one.")
        self.assertEqual(self.news(), [])
        self.assertFalse(any(line[1] == "window" for line in self.w.lines))

    def test_with_a_screen_reader_the_keyboard_waits_until_the_question_was_read(self):
        self.reader = True
        self.call_state("listening")
        self.call_ask(1, "Send it?", ["no", "yes"], ["No", "Yes"], "no")
        self.assertIsNot(self.w.window.get_focus(), self.button("No"))
        self.call_state("speaking", "Send it?")
        self.assertIsNot(self.w.window.get_focus(), self.button("No"))
        self.call_state("listening")
        self.assertIs(self.w.window.get_focus(), self.button("No"))

    def test_a_question_takes_nothing_from_whoever_is_writing(self):
        self.press("write")
        self.w.field.set_text("the sec")
        self.assertIn("typing", [event["what"] for event in self.happened])
        self.call_ask(1, "Which one?", ["a", "b"], ["Plan", "Letter"], "a")
        self.assertIs(self.w.window.get_focus(), self.w.field)
        self.assertTrue(self.box(self.w.field))
        self.w.field.set_text("the second one")
        self.key(call.Gdk.KEY_Return)
        self.assertEqual(self.events(), [("written", "the second one", 0)])

    def test_a_call_to_write_in(self):
        self.call_state("ready")
        loop.pass_time(1)
        self.events()
        self.press("instead")
        self.assertEqual(self.events(), [("write", "", 0)])
        self.call_state("muted")
        self.assertIs(self.w.window.get_focus(), self.w.field)

    def test_the_window_does_what_was_said(self):
        self.call_line(-1, "window", "small")
        self.assertTrue(self.w.small)
        self.call_line(6, "air", "The library is open until eight.")
        self.assertIn("The library is open until eight.", self.shown())
        loop.pass_time(10)
        self.assertNotIn("The library is open until eight.", self.shown())
        self.call_line(-1, "window", "large")
        self.call_line(-1, "window", "larger")
        self.assertEqual((self.w.small, self.w.larger), (False, 1.2))


class Strip(Base):
    def setUp(self):
        super().setUp()
        self.open()
        self.call_state("listening")
        loop.pass_time(0.5)
        self.call_state("working", doing="Drawing a circle")
        self.events()

    def test_it_makes_room_and_comes_back(self):
        self.assertEqual((self.w.window.get_size(), self.w.window.get_accept_focus()), ((400, 72), False))
        self.assertEqual(self.w.now.text, "Drawing a circle")
        self.drag(100, 30)
        self.assertEqual((self.w.window.get_size(), self.w.window.get_accept_focus()), ((400, 560), True))
        self.assertIs(desktop.screen.front, self.w.window)
        self.call_state("working", doing="Drawing a square")            # its owner wants it large for this work
        self.call_state("hearing", "make it bigger", "Drawing a square")
        self.call_state("working", doing="Drawing a square")            # also when they say something meanwhile
        self.assertEqual(self.w.window.get_size(), (400, 560))
        self.press("small")
        self.assertEqual(self.w.window.get_size(), (400, 72))
        self.drag(100, 30)
        self.call_state("hearing", "and a triangle")
        self.call_state("working", doing="Drawing a triangle")
        self.assertEqual(self.w.window.get_size(), (400, 72))
        self.call_state("ended")
        self.assertEqual(self.w.window.get_size(), (400, 560))
        self.assertEqual(self.events(), [])

    def test_alt_and_tab_open_it_but_its_buttons_do_not(self):
        event, (x, y) = call.Event(), self.w.window.spot
        event.message.type, event.message.data[0], event.message.data[1] = 33, len("WM_TAKE_FOCUS"), 5
        for desktop.screen.pointer, size in (((x + 5, y + 5), (400, 72)), ((5, 5), (400, 560))):
            self.assertEqual(self.w.offered(ctypes.pointer(event)), 0)
            loop.pass_time(0.01)
            self.assertEqual(self.w.window.get_size(), size)

    def test_it_is_not_painted_until_it_has_its_new_size(self):
        self.assertEqual(self.w.window.frozen, 0)
        self.w.told({"state": "ended"})
        self.w.told({"state": "ready"})
        self.assertEqual((self.w.window.get_size(), self.w.window.frozen), ((400, 72), 1))
        loop.pass_time(0.01)
        self.assertEqual((self.w.window.get_size(), self.w.window.frozen), ((400, 560), 0))
        self.w.window.stiff = True
        self.w.told({"state": "working", "doing": "Drawing"})
        loop.pass_time(0.11)
        self.assertEqual(self.w.window.frozen, 0)

    def test_the_work_has_a_row_of_its_own(self):
        stop, spot = self.box(self.w.stop), self.w.window.spot
        self.call_state("working", doing="Drawing", work=calls.work(lambda *both: both[0], "working", 1))
        self.assertEqual((self.w.window.get_size(), self.w.window.spot), ((400, 144), (spot[0], spot[1] - 72)))
        self.assertEqual(self.box(self.w.stop), (stop[0], stop[1] + 72, *stop[2:]))             # so nobody misses it
        self.assertEqual(self.shown()[:2], ["Working · 2 of 3 · 0:14", "Draw a red circle in the middle of the sheet"])
        self.assertIn("✓ Open “Paint”", self.w.steps.text)
        loop.pass_time(2.6)                             # the seconds are written once in a second
        self.assertEqual(self.shown()[0], "Working · 2 of 3 · 0:16")
        self.call_state("hearing", "and make it blue", "Drawing", work=calls.work(lambda *both: both[0], "working", 1, known=False))
        self.assertEqual(self.shown()[:2], ["I hear you · 0:14", "and make it blue"])
        self.assertTrue(self.button("stop").get_sensitive())
        self.call_state("listening", work=calls.work(lambda *both: both[0], "done", 3, text="Saved it."))
        self.assertEqual(self.shown()[:2], ["Done · 0:14", "Saved it."])
        self.call_state("listening")
        self.assertEqual((self.w.window.get_size(), self.w.window.spot), ((400, 72), spot))

    def test_a_question_makes_it_higher(self):
        bottom = self.w.window.spot[1] + 72
        self.call_ask(3, "Close without saving?", ["no", "yes"], ["Keep it open", "Close it"], "no")
        self.assertGreater(self.w.window.get_size()[1], 72 + 44 + 20)
        self.assertEqual(self.w.window.spot[1] + self.w.window.get_size()[1], bottom)
        self.assertFalse(self.w.window.get_accept_focus())
        self.call_ask(4, "What name?")
        self.assertTrue(self.w.window.get_accept_focus())               # there is something to write
        self.call_unask()
        self.assertEqual(self.w.window.get_size(), (400, 72))

    def test_each_has_the_place_where_it_was_put(self):
        self.assertEqual(self.w.window.spot, (1366 - 16 - 400, 728 - 16 - 72))
        self.drag(100, 30, (-300, -200))
        self.assertEqual(self.w.window.spot, (650, 440))
        self.drag(100, 30)
        self.assertEqual(self.w.window.spot, (950, 152))
        self.drag(20, 30, (999, 999))
        self.assertEqual(self.w.window.spot, (966, 168))                # it cannot be lost
        self.press("small")
        self.assertEqual(self.w.window.spot, (650, 440))
        # A fresh helper after a crash goes on in the same place, without taking the keyboard.
        self.w.window.hide()
        self.fresh()
        self.open(again=True)
        self.call_state("working", doing="Drawing a circle", seconds=65)
        self.assertEqual((self.w.window.spot, self.w.window.get_size()), ((650, 440), (400, 72)))
        self.assertIs(desktop.screen.front, desktop.screen.program)
        self.assertEqual(self.w.passed(), "01:05")
        self.assertEqual(self.log, [])

    def test_dragging_it_while_something_is_heard(self):
        seen = []

        def meanwhile():
            self.call_state("hearing", f"and then {len(seen)}")
            seen.append(self.w.window.spot)
        self.drag(100, 30, (-300, -200), meanwhile)
        self.assertEqual(seen, [(800, 540), (650, 440)])
        self.drag(100, 30, (-100, 0), lambda: self.call_state("ended"))         # it changes under the hand: the drag ends
        self.assertEqual((self.w.window.get_size(), self.w.places[False]), ((400, 560), None))

    def test_a_press_for_the_program_behind_it_goes_through(self):
        x, y = self.w.window.spot
        self.do("aside", x=x - 5, y=y)
        self.assertIsNone(self.w.window.hole)
        self.do("aside", x=x + 5, y=y + 5)
        self.assertEqual((self.at_place(x + 5, y + 5), self.w.window.opacity < 1), ("behind", True))
        loop.pass_time(1)
        self.do("aside", x=x + 5, y=y + 5)
        loop.pass_time(1)
        self.assertIsNotNone(self.w.window.hole)
        loop.pass_time(0.6)
        self.assertEqual((self.w.window.hole, self.w.window.opacity), (None, 1))

    def test_after_our_press_the_next_one_is_the_owners(self):
        """Somebody who sees that something goes wrong presses “Stop”, and the program behind it must not get that press."""
        x, y = self.w.window.spot
        for _ in range(2):
            self.do("aside", x=x + 5, y=y + 5)
            self.assertEqual(self.at_place(x + 5, y + 5), "behind")
            self.do("return")
            self.assertEqual((self.at_place(x + 5, y + 5) == "behind", self.w.window.opacity < 1), (False, True), "it does not flicker")
        loop.pass_time(2)
        self.assertEqual(self.w.window.opacity, 1)

    def test_a_picture_of_the_screen_does_not_show_it(self):
        self.w.leave()
        self.assertEqual(self.w.window.opacity, 0)
        self.w.back()
        self.assertEqual(self.w.window.opacity, 1)
        self.w.close()
        self.board.hides = 1
        self.open()
        self.assertEqual(self.w.window.opacity, 0)


class Looks(Base):
    """Every state, in several sizes and on small screens."""

    def check(self, state):
        wide, tall = self.w.window.get_size()
        _, _, width, height = self.place
        left, top = self.w.window.spot
        self.assertTrue(0 <= left <= width - wide and 0 <= top <= height - tall, f"{state} leaves the screen: {self.w.window.spot}, {wide} x {tall}")
        parts = [(part.get_accessible().name or type(part).__name__, self.box(part)) for part in self.w.parts if part.visible]
        for i, (name, (x, y, w, h)) in enumerate(parts):
            self.assertTrue(0 <= x and 0 <= y and x + w <= wide and y + h <= tall and w > 0 and h > 0, f"{state}: “{name}” is at {x, y, w, h}")
            for other, (a, b, c, d) in parts[i + 1:]:
                self.assertFalse(x < a + c and a < x + w and y < b + d and b < y + h, f"{state}: “{name}” and “{other}” overlap")
        for part in self.w.parts:
            if part.visible and isinstance(part, call.Caption):
                self.assertGreaterEqual(part.get_allocated_height(), self.w.look.row(part.how[0])[0], f"{state}: “{part.text}”")

    def test_nothing_overlaps_or_is_cut_off(self):
        for self.place, self.scale, self.es in (((0, 0, 1366, 728), 1, False), ((0, 0, 1920, 1040), 1.5, True), ((0, 0, 1366, 728), 2, True),
                                                ((0, 0, 1280, 480), 1, True), ((0, 0, 380, 640), 1, False)):
            desktop.screen.places[0] = self.place
            self.fresh()
            with self.subTest(screen=self.place, scale=self.scale):
                self.open()
                for state in calls.looks(self, self.press, lambda: self.w.unfold(1), self.es):
                    loop.pass_time(0.5)
                    self.check(state)
                    if state[:2] in ("05", "19", "20"):
                        self.call_ask(9, "and what about this one? " * 30, [f"{i} of all these plans" for i in range(12)], detail=calls.MAIL[self.es])
                        self.check(state + ", with a question that is too long for it")
                        self.call_unask()
                self.w.close()

    def test_it_opens_on_the_screen_that_is_used(self):
        desktop.screen.places, desktop.screen.pointer = [(0, 0, 1366, 728), (1366, 0, 1920, 1040)], (2000, 300)
        self.open()
        self.assertEqual(self.w.window.spot, (1366 + 1920 - 16 - 400, 1040 - 16 - 560))

    def test_the_measures_of_the_design(self):
        self.open()
        place = {}
        for state in calls.looks(self, self.press, lambda: self.w.unfold(1)):
            loop.pass_time(0.5)
            boxes = {name: self.box(getattr(self.w, name)) for name in "stage head mute write_ stop end large answers field".split()}
            place[state[:2]] = boxes, self.w.window.get_size(), self.w.head.how
        for state in ("05", "07", "17", "26"):
            self.assertEqual((place[state][0]["stage"], place[state][1]), ((142, 44, 116, 116), (400, 560)))
        self.assertEqual(place["05"][0]["large"], (28, 454, 344, 60))
        self.assertEqual(place["03"][0]["answers"], (28, 470, 344, 44))
        for name, x in (("mute", 32), ("write_", 116), ("stop", 200), ("end", 284)):
            self.assertEqual(place["07"][0][name], (x, 474, 84, 72))
        self.assertEqual(place["07"][0]["head"][1], 166)
        self.assertEqual([place[state][2][2] for state in ("07", "16", "18")], ["accent", "soft", "bad"])       # blue while the microphone is open
        self.assertEqual(place["12"][0]["stage"], (20, 44, 54, 54))
        self.assertEqual(place["17"][0]["field"], (28, 418, 344, 40))
        self.assertEqual((place["22"][1], place["25"][1]), ((400, 72), (400, 144)))
        self.assertEqual([place["22"][0][name] for name in ("stage", "mute", "stop", "end")],
                         [(12, 11, 50, 50), (230, 9, 54, 54), (284, 9, 54, 54), (338, 9, 54, 54)])
        self.assertEqual([place["25"][0][name] for name in ("stage", "mute")], [(12, 10, 58, 58), (230, 81, 54, 54)])

    def test_what_is_being_said_is_large_and_much_is_smaller_and_shows_its_end(self):
        self.open()
        self.call_state("hearing", "make it blue")
        self.assertEqual(self.w.now.how[0], 20)
        self.call_state("hearing", " ".join(f"word{i}" for i in range(200)))
        self.assertEqual((self.w.now.how[0], self.box(self.w.now)[3]), (16, 6 * 21))
        [(_, _, y)] = self.w.now.painted().texts
        self.assertLess(y, -500)

    def test_after_a_call_it_says_what_was_done(self):
        self.open()
        self.call_state("listening")
        lines = ("you", "open Paint"), ("air", "Opened Paint", "done"), ("air", "Here you are."), ("air", "No sky", "failed")
        for number, line in enumerate(lines):
            self.call_line(number, *line)
        self.call_state("ended", seconds=252)
        self.assertEqual(self.shown()[1:4], ["Call ended", "It lasted 4 min 12 s.", "What was done"])
        self.assertEqual("".join(letter for letter, _ in self.w.talk.buffer.letters), "✓\tOpened Paint\n✕\tNo sky")


class Paint(Base):
    def picture(self, state, *places, loud=0.0, **more):
        """The colours at these places of a picture that is 100 pixels wide."""
        self.call_state(state, **more)
        self.w.stage.shown = loud
        self.w.stage.set_size_request(100, 100)
        made = self.w.stage.painted()
        return [made.at(*place)[:3] for place in places]

    def test_the_picture_of_the_call(self):
        self.open()
        animated["gtk-enable-animations"] = False       # so that every form is at its place
        disc, ring, out, middle = (50, 22), (50, 7), (5, 5), (50, 50)
        self.assertEqual(self.picture("ready", disc, ring, out), [WHITE] * 3)               # the logo lies there
        self.assertEqual(self.picture("listening", disc, ring), [SKY, WHITE])
        self.assertEqual(self.picture("hearing", disc, middle, (38, 50), (44, 50), loud=0.6), [GOLD, INK, INK, GOLD])       # bars
        self.assertEqual(self.picture("speaking", disc, middle), [INK, WHITE])
        self.assertEqual(self.picture("muted", disc, ring), [GREY, WHITE])
        self.assertEqual(self.picture("trouble", (50, 14), disc, middle), [RED, WHITE, RED])
        self.assertEqual(self.picture("ended", disc), [GREY])
        self.assertEqual(self.picture("loading", (93, 50), (7, 50), caption="55 of 110 MB"), [LEAF, TRACK])

    def test_the_logo_is_yellow_at_the_top_and_green_below(self):
        self.open()
        animated["gtk-enable-animations"] = False
        peak, arms, foot, line, drop = (50, 32), ((26, 48), (74, 48)), (34, 58), (45, 49), (49, 64)
        colours = self.picture("ready", peak, *arms, foot, line, drop)
        self.assertEqual((colours[0], colours[4]), (GOLD, WHITE), "its horizontal line is left out")
        for red, green, blue in (*colours[1:4], colours[5]):
            self.assertTrue(red < green > blue, colours)
        self.assertEqual(colours[1], colours[2])
        self.w.lay()                                    # as large as in the window; its peak proves that it is gone when a picture is taken
        (x, y), (left, top) = self.w.stage.spot, self.w.window.spot
        spots = [(across - left - x, down - top - y, colour) for _, across, down, colour in self.w.spots()]
        self.assertIn((58, 37, GOLD), spots)
        self.assertEqual(self.w.stage.painted().at(58, 37)[:3], GOLD)

    def test_the_logo_beside_the_name_is_small_and_dark_enough(self):
        self.open()
        mark = self.w.mark
        self.assertEqual((self.box(mark), self.box(self.w.name)[0]), ((15, 12, 26, 22), 46))
        colours = lambda: {picture.at(x, y)[:3] for picture in (mark.painted(),) for x in range(26) for y in range(22)}
        self.assertEqual(colours(), {WHITE, LEAF})
        self.call_state("working", doing="Opening Paint")
        self.assertFalse(mark.visible, "not in the strip")

    def test_the_logo_with_strong_contrast_has_one_colour_of_the_theme(self):
        self.open()
        animated.update({"gtk-enable-animations": False, "gtk-theme-name": "HighContrast"})
        self.w.window.get_style_context = lambda: types.SimpleNamespace(lookup_color=lambda name: (True, types.SimpleNamespace(
            **dict.fromkeys(("red", "green", "blue"), 1 if name == "theme_text_color" else 0))))
        self.assertEqual(self.picture("ready", (50, 32), (50, 20), (45, 49)), [WHITE, (0, 0, 0), (0, 0, 0)])        # white on black

    def test_the_ring_of_the_work(self):
        self.open()
        animated["gtk-enable-animations"] = False
        say, first, second, third, disc = lambda *both: both[0], (91, 38), (65, 90), (9, 38), (50, 25)
        see = lambda state, *how, **more: self.picture(state, first, second, third, disc, work=calls.work(say, *how, **more))
        self.call_state("listening")
        self.assertEqual(see("working", "working", 1), [LEAF, LEAF, TRACK, SKY])
        self.assertEqual(see("working", "nearly", 2)[:2], [GREEN, GREEN])
        self.assertEqual(see("muted", "working", 1), [LEAF, LEAF, TRACK, GREY])         # the work and the microphone are seen at once
        self.assertEqual(see("listening", "done", 3), [GREEN] * 4)
        self.assertEqual(see("listening", "failed", 2, known=False), [RED] * 4)
        unknown = see("working", "working", 1, known=False)
        self.assertIn(TRACK, unknown)
        self.call_ask(1, "Go on?", ["no", "yes"], ["No", "Yes"], "no")
        self.w.stage.set_size_request(100, 100)
        self.assertEqual(self.w.stage.painted().at(*disc)[:3], ORANGE)

    def test_the_ground_tells_it_from_the_corner_of_an_eye(self):
        self.open()
        say, grounds = lambda *both: both[0], set()
        for state, how in (("listening", None), ("working", ("working", 1)), ("working", ("nearly", 2)), ("listening", ("done", 3)),
                           ("listening", ("failed", 2))):
            self.call_state(state, work=how and calls.work(say, *how))
            grounds.add(self.w.look.colours["ground"])
            self.assertGreater(min(self.w.look.colours["ground"]), 0.8)                 # always light
        self.call_ask(1, "Go on?", ["no", "yes"], ["No", "Yes"], "no")
        grounds.add(self.w.look.colours["ground"])
        self.assertEqual(len(grounds), 6)
        animated["gtk-theme-name"] = "HighContrast"
        self.w.window.get_style_context = lambda: types.SimpleNamespace(lookup_color=lambda _: (False, None))
        self.w.lay()
        self.assertEqual(self.w.look.colours["ground"], self.w.look.colours["back"])

    def test_the_buttons(self):
        self.open()
        self.call_state("listening")
        at = lambda button, x, y: button.painted().at(x, y)[:3]
        self.assertEqual([at(self.w.mute, 42, 6), at(self.w.end, 42, 6), at(self.w.mute, 2, 2)], [GREY, ENDS, WHITE])
        loop.pass_time(0.5)
        self.press("mute")
        self.assertEqual(at(self.w.mute, 42, 6), GOLD)
        self.call_state("thinking")
        self.w.stop.set_flags(call.Gtk.StateFlags.PRELIGHT)
        self.assertNotIn(at(self.w.stop, 42, 6), (GREY, WHITE))
        self.w.end.set_flags(call.Gtk.StateFlags.PRELIGHT)
        self.assertTrue(all(lit < still for lit, still in zip(at(self.w.end, 42, 6), ENDS)), "darker while the mouse is on it")
        self.call_state("listening")
        self.assertEqual(at(self.w.stop, 42, 6), GREY)          # nothing to stop, so it does not answer to the mouse
        self.assertEqual([text for text, *_ in self.w.stop.painted().texts], ["Stop"])

    def test_the_places_that_prove_that_it_is_gone_have_their_colour(self):
        self.open()
        for state in ("loading", "ready", "listening", "muted", "ended"):
            self.call_state(state)
            (left, top), right = self.w.window.spot, []
            for _, x, y, colour in self.w.spots():
                for part in self.w.end, self.w.large, self.w.stage:
                    across, down = x - left - part.spot[0], y - top - part.spot[1]
                    if part.visible and 0 <= across < part.get_allocated_width() and 0 <= down < part.get_allocated_height():
                        right.append(part.painted().at(across, down)[:3] == colour)
            self.assertIn(True, right, state)


if __name__ == "__main__":
    unittest.main()

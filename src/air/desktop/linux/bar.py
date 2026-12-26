"""The request bar: a line to write in, over whatever program is in front. A shortcut opens it from everywhere. Questions and answers have a window of
their own each. What is said in them comes from the program that started us, in the language of its owner.

It lives in the drawing process, draw.py, which has the thread of GTK. windows/bar.cs is the same for Windows.
"""
import ctypes
from functools import cached_property
import re
import time

from gi.repository import Gdk, GLib, Gtk, Pango

from base import Refused, log, say
import keys
import x11
from x11 import Display, Event, I, P, U, W, x

NAME = "_LAL_AIR_BAR"           # the server knows by this which bar has the shortcut
HELD = {"shift": 1, "ctrl": 4, "alt": 8, "super": 64, "win": 64}
LOCKS = 0, 2, 16, 18            # Caps Lock and Num Lock may be on
KEY, KEY_UP = 2, 3
ENTER = Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter
REST = 0.7                      # so many seconds a question takes no answer, because its reader may be in the middle of typing something else
LINK = re.compile(r"https?://[^\s<>\"“”]*[^\s<>\"“”.,;:!?)\]]")
SIDES = 68                      # what the edges and the dot take of the width
LOOK = """
.air, .air label, .air button, .air textview, .air text, .air scrolledwindow, .air viewport { all: unset; }
.air { background-color: @back; color: @ink; border: 1px solid @edge; padding: 16px 22px 18px 18px; }
.air .dot { background-color: @accent; border-radius: 6px; min-width: 12px; min-height: 12px; margin: 6px 14px 0 0; }
.air .write { font-size: 17px; }
.air .ask { font-size: 16px; font-weight: bold; }
.air .head { font-size: 14px; font-weight: bold; }
.air .hint, .air .head { color: @soft; }
.air .read { font-size: 15px; }
.air .quiet { background-color: @quiet; font-size: 14px; padding: 10px; }
.air .field { border: 1px solid @accent; font-size: 15px; padding: 7px 10px; }
.air button { font-size: 14px; color: @accent; border: 1px solid @edge; border-radius: 6px; padding: 7px 16px; }
.air button:hover { background-color: @quiet; }
.air button:focus { border-color: @accent; box-shadow: 0 0 0 1px @accent; }
.air button.cross { font-size: 20px; border-color: transparent; padding: 0 9px; }
"""
COLOURS = {"back": "white", "quiet": "#f5f4ea", "ink": "#1b1e1c", "soft": "#5a615b", "edge": "#cbc9b4", "accent": "#4f5e0c"}
# A theme with strong contrast says itself which colours its owner can read.
STRONG = {"back": "@theme_base_color", "quiet": "@theme_bg_color", **dict.fromkeys(("ink", "soft", "edge", "accent"), "@theme_text_color")}
ACCENT = (0x4f, 0x5e, 0x0c)

x11.FUNCTIONS["libX11.so.6"].update(
    XGrabKey=(I, P, I, U, W, I, I, I), XUngrabKey=(I, P, I, U, W), XKeysymToKeycode=(ctypes.c_ubyte, P, W),
    XkbSetDetectableAutoRepeat=(I, P, I, P), XSetSelectionOwner=(I, P, W, W, W))


def tell(what, text="", number=0):
    say({"event": "bar", "what": what, "text": text, "number": number})


def words(value):
    """As GTK can show it."""
    return str(value or "").replace("\0", "").encode("utf-8", "replace").decode()


class Ear:
    """Waits for the shortcut, whatever program is in front. It has a connection to the server of its own, which the thread of GTK looks after."""

    def __init__(self, pressed):
        self.d, self.pressed, self.taken, self.down = Display(), pressed, None, False
        x.XkbSetDetectableAutoRepeat(self.d.at, 1, None)
        GLib.io_add_watch(x.XConnectionNumber(self.d.at), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self.heard)

    def find(self, text):
        """(the code of the key, the keys held with it as a mask)"""
        code = held = 0
        for part in keys.parts(text):
            if part in HELD:
                held |= HELD[part]
                continue
            symbol = keys.NAMES.get(part) or (ord(part) if len(part) == 1 else 0)
            code = symbol and x.XKeysymToKeycode(self.d.at, symbol)
            if not code:
                raise Refused("failed", f"There is no key called “{part}”.")
        if not code or not held:
            raise Refused("failed", f"“{text}” is no shortcut. It takes Ctrl, Alt or Shift and another key.")
        return code, held

    def take(self, text):
        """Listens to these keys from now on, "" for none. When that is refused, the ones before stay."""
        wanted, d = self.find(text) if text else None, self.d
        if wanted == self.taken:
            return
        if wanted:
            d.failed()
            for locks in LOCKS:
                x.XGrabKey(d.at, wanted[0], wanted[1] | locks, d.root, 0, 1, 1)
            if d.failed():
                self.let_go(wanted)
                if x.XGetSelectionOwner(d.at, d.atom(NAME)) not in (0, d.own):
                    raise Refused("already", "The bar of LAL Air is running already.", f"Press {text}.")
                raise Refused("blocked", f"Another program uses {text} already.",
                              "Choose other keys in the setting “shortcut”, for example ctrl+alt+space.")
            now = d.now()
            x.XSetSelectionOwner(d.at, d.atom(NAME), d.own, now)
        if self.taken:
            self.let_go(self.taken)
        self.taken = wanted
        self.heard()            # what came in the meantime is waiting in the library already

    def let_go(self, taken):
        for locks in LOCKS:
            x.XUngrabKey(self.d.at, taken[0], taken[1] | locks, self.d.root)
        self.d.failed()

    def heard(self, *_):
        event = Event()
        while x.XPending(self.d.at):
            x.XNextEvent(self.d.at, event)
            if event.type == KEY and not self.down:         # held down, it counts once
                # With its time, by which window managers see that the owner wants this.
                GLib.idle_add(self.pressed, event.space[7] & 0xFFFFFFFF, priority=GLib.PRIORITY_DEFAULT)
            self.down = event.type == KEY or self.down and event.type != KEY_UP
        return True


class Bar:
    """What the program that started us asks for."""

    def __init__(self, board):
        self.board, self.look = board, None
        self.hint, self.draft, self.earlier, self.sent = "", "", [], -9     # earlier: requests, the newest last; sent: when the last one was
        self.line = self.asking = self.telling = self.closed = self.place = None
        self.jobs = {"listen": self.listen, "bar": self.open, "question": self.question, "unask": self.unask, "answer": self.answer}

    ear = cached_property(lambda self: Ear(self.pressed))
    clock = cached_property(lambda self: Display())         # asking for the time would take events from the ear

    def listen(self, q):
        self.hint = words(q.get("hint"))
        if "earlier" in q:
            self.earlier = [words(one) for one in q["earlier"]]
        self.ear.take(str(q.get("keys") or ""))

    def pressed(self, at):
        if self.asking and not self.asking.front():
            self.asking.come(at)
        elif self.line:
            self.line.go()
        else:
            self.open(at=at)

    def open(self, _=None, at=0):
        if self.line:
            self.line.come(at)
        else:
            self.line = Line(self)
            self.line.come(at)
            tell("opened")

    def question(self, q):
        """With a button for each option, or with a line to write in when there are none."""
        self.unask()
        self.asking = Question(self, q)
        # The owner may be typing in another program right now, and those keys are not meant for this window. A click or the shortcut brings the
        # keyboard here.
        self.asking.come(quiet=float(q.get("idle", 1000)) < min(1, time.monotonic() - self.sent - 0.3))

    def unask(self, _=None):
        if self.asking:
            self.asking.go()

    def answer(self, q):
        """With the same number it is the same text, written further; without lines it goes away."""
        number = q.get("number") or 0
        if self.telling and (not q.get("lines") or self.telling.number != number):
            self.telling.go()
        if q.get("lines") and number != self.closed:        # or its owner has seen enough of it
            if not self.telling:
                self.telling = Answer(self, number, q)
            self.telling.fill(q)


# Parts -----------------------------------------------------------------------------------------------------------------------------

def styled(widget, *names):
    for name in names:
        widget.get_style_context().add_class(name)
    return widget


def label(text, *names, **more):
    # It takes the room that it gets. Without a limit its window would become as wide as the whole text.
    return styled(Gtk.Label(label=words(text), xalign=0, max_width_chars=1, hexpand=True, **more), *names)


def button(text, act, *names, **more):
    made = styled(Gtk.Button(**more), *names)
    made.add(Gtk.Label(label=words(text)))
    made.connect("clicked", lambda _: act())
    return made


class Text:
    """A text box as high as its text. What takes more than `most` can be scrolled."""

    def __init__(self, look, most, **more):
        self.view, self.most = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False, **more), int(most)
        self.buffer, self.whole, self.place = self.view.get_buffer(), styled(Gtk.Box(), look), Gtk.ScrolledWindow(hexpand=True)
        self.place.add(self.view)
        self.whole.add(self.place)
        self.buffer.connect("changed", self.changed)

    def changed(self, _):
        GLib.idle_add(self.fit)         # GTK knows the height of the rows a moment later

    def fit(self):
        tall = self.view.create_pango_layout("Hg").get_pixel_size()[1]
        if self.view.get_mapped():
            top, height = self.view.get_line_yrange(self.buffer.get_end_iter())
            tall = max(tall, top + height)
        # A bar to scroll would make a single row higher.
        self.place.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC if tall > self.most else Gtk.PolicyType.EXTERNAL)
        self.place.set_min_content_height(min(tall, self.most))
        return False

    def text(self):
        return self.buffer.get_text(*self.buffer.get_bounds(), False)


class Field(Text):
    """Where something is written. It says what it is for while it is empty."""

    def __init__(self, look, most, hint=""):
        super().__init__(look, most)
        self.hint, both = label(hint, "hint", ellipsize=Pango.EllipsizeMode.END, valign=Gtk.Align.START), Gtk.Overlay()
        self.whole.remove(self.place)
        self.whole.add(both)
        both.add(self.place)
        both.add_overlay(self.hint)
        both.set_overlay_pass_through(self.hint, True)
        self.view.connect("preedit-changed", lambda _, begun: self.hint.set_visible(not begun and not self.text()))

    def changed(self, _):
        super().changed(_)
        self.hint.set_visible(not self.text())

    def at_edge(self, way):
        """Whether the caret is in the first row, or in the last one."""
        caret, edge = self.buffer.get_iter_at_mark(self.buffer.get_insert()), self.buffer.get_bounds()[way > 0]
        return self.view.get_iter_location(caret).y == self.view.get_iter_location(edge).y


# Windows ---------------------------------------------------------------------------------------------------------------------------

class Pane:
    """A window of ours: with a thin edge and the dot that says whose it is, above all others."""
    field = None

    def __init__(self, bar, wide, keyboard=True):
        self.bar, self.board, self.screen, self.scale = bar, bar.board, bar.board.screen, bar.board.scale()
        self.area = self.workplace()
        self.wide = min(self.px(wide), self.area[2] - self.px(24))
        self.dress()
        self.window = window = Gtk.Window(title="LAL Air", type_hint=Gdk.WindowTypeHint.DIALOG, decorated=False, resizable=False,
                                          skip_taskbar_hint=True, skip_pager_hint=True, accept_focus=keyboard, focus_on_map=keyboard)
        window.set_keep_above(True)
        window.connect("delete-event", lambda *_: self.dismiss() or True)
        window.connect("key-press-event", self.key)
        self.dot = styled(Gtk.Box(valign=Gtk.Align.START), "dot")
        self.inside = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=self.px(12), hexpand=True)
        body = styled(Gtk.Box(), "air")
        body.set_size_request(self.wide, -1)
        body.add(self.dot)
        body.add(self.inside)
        window.add(body)

    def px(self, size):
        return round(size * self.scale)

    def workplace(self):
        """What the monitor that the owner works on has for windows."""
        display, front = self.board.display, self.screen.get_active_window()
        if front:
            monitor = display.get_monitor_at_window(front)
        else:
            monitor = display.get_monitor_at_point(*display.get_default_seat().get_pointer().get_position()[1:])
        place = monitor.get_workarea()
        return place.x, place.y, place.width, place.height

    def dress(self):
        if not self.bar.look:
            self.bar.look = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_screen(self.screen, self.bar.look, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        self.strong = "contrast" in Gtk.Settings.get_default().get_property("gtk-theme-name").lower()
        colours = "".join(f"@define-color {name} {colour};\n" for name, colour in (STRONG if self.strong else COLOURS).items())
        try:
            self.bar.look.load_from_data((colours + re.sub(r"(\d+)px", lambda size: f"{self.px(int(size[1]))}px", LOOK)).encode())
        except GLib.Error as error:
            log(f"bar: {error}")            # it can be used without its colours

    # Coming and going

    def front(self):
        return self.screen.get_active_window() == self.window.get_window()

    def put(self, left, top):
        self.window.move(round(left), round(top))
        self.window.get_child().show_all()

    def come(self, at=0, quiet=False):
        """To the front, with the keyboard. `at` is the time of the shortcut that asked for it."""
        self.window.set_focus_on_map(not quiet)
        if quiet:
            self.window.show()
        else:
            self.window.present_with_time(at or self.bar.clock.now())
            GLib.timeout_add(150, self.insist)
        self.board.panes.add(self)
        if self.board.hides:
            self.leave()

    def insist(self):
        """Some window managers do not give the keyboard to a new window at once."""
        if self in self.board.panes and not self.front():
            self.window.present_with_time(self.bar.clock.now())
        return False

    def go(self):
        """The window manager gives the keyboard back to the window that had it before."""
        self.board.panes.discard(self)
        self.window.destroy()

    def dismiss(self):
        """The owner does not want this window any more."""
        self.go()

    def acts(self, event):
        """What a key does here, or None when it is for the text."""
        return self.dismiss if event.keyval == Gdk.KEY_Escape else None

    def key(self, _, event):
        act = self.acts(event)
        if not act:
            return False
        # An input method, such as the one for Japanese, may want Enter or the arrows for itself.
        return self.field and self.field.view.im_context_filter_keypress(event) or act() is not False

    # While a picture of the screen is taken, it cannot be seen. It keeps the keyboard. Only works with a compositor.

    def seen(self):
        return self.window.get_visible()

    def spots(self):
        _, left, top = self.window.get_window().get_origin()
        dot = self.dot.get_allocation()
        return [(0, left + dot.x + dot.width // 2, top + dot.y + dot.height // 2, ACCENT)]

    def leave(self):
        self.window.get_window().set_opacity(0)

    def back(self):
        self.window.get_window().set_opacity(1)


class Line(Pane):
    """Where a request is written."""

    def __init__(self, bar):
        super().__init__(bar, 660)
        self.at, self.new = len(bar.earlier), ""        # which of the earlier requests is shown; behind the last one it is the new one
        self.field = Field("write", self.px(8 * 23), bar.hint)
        self.inside.add(self.field.whole)
        left, top, width, height = self.area
        self.put(left + (width - self.wide) / 2, top + height / 5)
        self.window.set_focus(self.field.view)
        self.window.connect("focus-out-event", self.left)
        self.field.buffer.set_text(bar.draft)
        self.field.fit()

    def left(self, *_):
        """Someone else has the keyboard. A shortcut takes it only for a moment, so that is looked at again."""
        GLib.timeout_add(100, self.check)
        return False

    def check(self):
        if self.bar.line is self and not self.front():
            self.go()
        return False

    def go(self):
        """What is not finished waits for the next time."""
        self.bar.draft, self.bar.line = self.field.text(), None
        super().go()
        tell("closed")

    def acts(self, event):
        if event.keyval in ENTER and not event.state & Gdk.ModifierType.SHIFT_MASK:
            return self.send
        way = {Gdk.KEY_Up: -1, Gdk.KEY_Down: 1}.get(event.keyval)
        return (lambda: self.turn(way)) if way else super().acts(event)

    def send(self):
        said, earlier = self.field.text().strip(), self.bar.earlier
        self.field.buffer.set_text("")
        self.go()
        if said:
            if said in earlier:
                earlier.remove(said)
            earlier.append(said)
            self.bar.sent = time.monotonic()
            tell("said", said)

    def turn(self, way):
        """Between the rows of a long text first, then through the earlier requests. What was being written is kept."""
        if not self.field.at_edge(way):
            return False
        earlier = self.bar.earlier
        if 0 <= self.at + way <= len(earlier):
            if self.at == len(earlier):
                self.new = self.field.text()
            self.at += way
            self.field.buffer.set_text(self.new if self.at == len(earlier) else earlier[self.at])
        return True


class Question(Pane):
    """What the program wants to know, and what can be answered."""

    def __init__(self, bar, q):
        super().__init__(bar, 560)
        self.number, self.since = q.get("number") or 0, time.monotonic()
        options, labels = [str(one) for one in q.get("options") or ()], q.get("labels") or ()
        left, top, width, height = self.area
        self.inside.add(label(q.get("text"), "ask", wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR))
        detail = words(q.get("detail")).strip("\n")
        if detail.strip():
            box = Text("quiet", height * 0.4, editable=False, cursor_visible=False)
            self.inside.add(box.whole)
            box.buffer.set_text(detail)
        if options:
            first = self.buttons(options, labels if len(labels) == len(options) else options, str(q.get("default") or ""), int(height * 0.3))
        else:
            self.field = Field("field", self.px(5 * 20))
            self.inside.add(self.field.whole)
            self.field.fit()
            first = self.field.view
        self.put(left + (width - self.wide) / 2, top + height / 5)
        self.window.set_focus(first)

    def buttons(self, options, labels, other, most):
        """Beside each other, or below each other when they are long. Returns the one that is safe, which gets the keyboard."""
        row, place = Gtk.Box(spacing=self.px(10), halign=Gtk.Align.END), Gtk.ScrolledWindow()
        made = [button(text, lambda value=value: self.reply(value)) for value, text in zip(options, labels)]
        for one in made:
            row.add(one)
        place.add(row)
        self.inside.add(place)
        place.show_all()
        if row.get_preferred_width()[0] > self.wide - self.px(SIDES):
            row.set_orientation(Gtk.Orientation.VERTICAL)
            row.set_halign(Gtk.Align.FILL)
            for one in made:
                one.get_child().set_properties(xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=1, hexpand=True)
        tall = row.get_preferred_height_for_width(self.wide - self.px(SIDES))[0]
        place.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC if tall > most else Gtk.PolicyType.EXTERNAL)
        place.set_min_content_height(min(tall, most))
        return made[options.index(other) if other in options else 0]

    def acts(self, event):
        if self.field and event.keyval in ENTER:
            return lambda: self.reply(self.field.text().strip())
        return super().acts(event)

    def reply(self, value):
        """"" when there is none."""
        if time.monotonic() - self.since >= REST:
            self.go()
            tell("answered", value, self.number)

    def go(self):
        self.bar.asking = None
        super().go()

    def dismiss(self):
        self.reply("")


class Answer(Pane):
    """A text to read and to copy. It never takes the keyboard, so what was copied can be pasted at once."""

    def __init__(self, bar, number, q):
        super().__init__(bar, 520, False)
        self.number, self.lines, self.starts, self.tags = number, [], [], {}     # starts: where each line begins
        self.copied = words((list(q.get("labels") or ()) + ["Copy", "Copied", "Close"])[1])
        head, title = Gtk.Box(), Gtk.EventBox(visible_window=False)
        title.add(label(q.get("title"), "head", ellipsize=Pango.EllipsizeMode.END))
        title.connect("button-press-event", self.drag)
        head.add(title)
        head.add(button("×", self.dismiss, "cross", valign=Gtk.Align.START, tooltip_text=words((q.get("labels") or ("", "", "Close"))[2])))
        left, top, width, height = self.area
        self.text = Text("read", height * 0.6, editable=False, cursor_visible=False)
        self.text.view.connect("event-after", self.follow)
        self.under = Gtk.Box(spacing=self.px(10), halign=Gtk.Align.END)
        for part in (head, self.text.whole, self.under):
            self.inside.add(part)
        self.put(*(bar.place or (left + width - self.wide - self.px(24), top + height / 8)))
        self.come(quiet=True)

    def fill(self, q):
        self.write([[(words(part), look) for part, look in line] for line in q["lines"]])
        for old in self.under.get_children():
            old.destroy()
        if not q.get("more"):
            for name, path in list(q.get("files") or ())[:2]:
                self.under.add(button(name, lambda path=path: tell("open", path, self.number)))
            self.under.add(button((q.get("labels") or ("Copy",))[0], self.copy))
            self.under.show_all()

    def write(self, lines):
        """Changes only what is new, so that the place where the owner reads stays."""
        buffer, same = self.text.buffer, 0
        while same < min(len(lines), len(self.lines)) and lines[same] == self.lines[same]:
            same += 1
        if same < len(self.lines):
            buffer.delete(buffer.get_iter_at_offset(self.starts[same]), buffer.get_end_iter())
        del self.starts[same:]
        for i, line in enumerate(lines[same:], same):
            self.starts.append(buffer.get_char_count())
            if i:
                buffer.insert(buffer.get_end_iter(), "\n")
            begin = buffer.get_char_count()
            for part, look in line:
                buffer.insert_with_tags(buffer.get_end_iter(), part, *self.tag(look, part))
            for found in LINK.finditer("".join(part for part, _ in line)):
                buffer.apply_tag(self.tag("link")[0], *(buffer.get_iter_at_offset(begin + at) for at in found.span()))
        self.lines = lines

    def tag(self, look, sign=""):
        """How a part of a line looks."""
        key = look, len(sign) if look == "item" else 0
        if look and key not in self.tags:
            room = self.px(4 + 6 * len(sign))           # for the sign of a list and the tab behind it
            tabs = Pango.TabArray.new(1, True)
            tabs.set_tab(0, Pango.TabAlign.LEFT, room)
            soft, accent = ({} if self.strong else {"foreground": COLOURS[name]} for name in ("soft", "accent"))
            how = {"bold": {"weight": Pango.Weight.BOLD}, "code": {"family": "Monospace", "scale": 0.87}, "dim": soft,
                   "item": {**soft, "indent": -room, "tabs": tabs}, "link": {**accent, "underline": Pango.Underline.SINGLE}}.get(look, {})
            self.tags[key] = self.text.buffer.create_tag(None, **how)
        return [self.tags[key]] if look else []

    def follow(self, view, event):
        """A click on an address opens it."""
        link, click = self.tags.get(("link", 0)), event.button
        if event.type != Gdk.EventType.BUTTON_RELEASE or click.button != 1 or not link or self.text.buffer.get_has_selection():
            return
        over, at = view.get_iter_at_location(*view.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(click.x), int(click.y)))
        if over and at.has_tag(link):
            start, end = at.copy(), at.copy()
            if not start.starts_tag(link):
                start.backward_to_tag_toggle(link)
            end.forward_to_tag_toggle(link)
            tell("open", self.text.buffer.get_text(start, end, False), self.number)

    def copy(self):
        """What is selected, or everything."""
        buffer, clipboard = self.text.buffer, Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        name = self.under.get_children()[-1].get_child()
        before = name.get_text()
        if before != self.copied:
            name.set_text(self.copied)
            GLib.timeout_add(1500, lambda: name.set_text(before))
        clipboard.set_text(buffer.get_text(*(buffer.get_selection_bounds() or buffer.get_bounds()), False), -1)
        clipboard.set_can_store(None)
        clipboard.store()               # so that it stays when this program ends

    def drag(self, _, event):
        self.bar.place = True
        self.window.begin_move_drag(event.button, int(event.x_root), int(event.y_root), event.time)
        return True

    def go(self):
        if self.bar.place:
            self.bar.place = self.window.get_position()         # the next one comes where the owner has put this one
        self.bar.telling = None
        super().go()

    def dismiss(self):
        self.bar.closed = self.number
        self.go()

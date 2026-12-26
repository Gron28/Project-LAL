"""The window of a call: one large button before it, and during it what is heard, said and done. While LAL Air works in another program the window is
a strip at the edge of the screen. It shows what it is told and decides nothing. What goes on has to be seen from the corner of an eye, because
nothing of it is said aloud: Stage has the forms and motions, Phone.ground a pale colour of the whole window for each kind of news.

It lives in the drawing process, draw.py, which has the thread of GTK. windows/call.cs is the same for Windows.
"""
import ctypes
from functools import cached_property
import math
import os
import re
import time

import cairo
from gi.repository import Atk, Gdk, GLib, GObject, Gtk, Pango, PangoCairo

from bar import ENTER, Ear, styled, words
from base import Refused, log, say
from x11 import Event, here

WIDE, HIGH, LEAST, STRIP, RIM = 400, 560, 440, 72, 16       # in pixels of a screen without scaling, as all sizes here
REST, SETTLED = 0.7, 0.4        # seconds in which a question, or buttons that have just changed, take no press
# Seconds that a sentence which was not used can still be taken, and after which thinking is long; and how much larger the letters can be made.
DOUBTED, SLOW, LARGEST = 20, 10, 2
THROUGH = 0.72                  # how much of the window is seen while presses go through it: it can still be read
ASIDE = 1.5                     # and how long the window stays see-through after a press that was meant for what lies behind it
DURING = "listening", "hearing", "thinking", "working", "speaking", "muted", "changing"
# The yellow of LAL with a touch of its green, as in call.cs. A question is orange.
LIGHT = {"back": "#ffffff", "quiet": "#f5f4ea", "over": "#eceada", "ink": "#1b1e1c", "soft": "#5a615b", "edge": "#cbc9b4", "accent": "#4f5e0c",
         "fill": "#e2cf00", "on": "#1b1e1c", "leaf": "#4f7d2c", "sky": "#faf4b4", "track": "#e4e1c8", "good": "#237f36", "on good": "#ffffff",
         "bad": "#b03c33", "warn": "#e59a4b", "warn edge": "#b86612", "on warn": "#1b1e1c", "ask": "#8a5212", "end": "#c6382c", "on end": "#ffffff"}
# A theme with strong contrast says itself which colours its owner can read.
STRONG = {**dict.fromkeys(("back", "quiet", "sky", "on end"), "theme_base_color"),
          **dict.fromkeys(("ink", "soft", "edge", "accent", "bad", "warn edge", "ask", "end"), "theme_text_color"),
          **dict.fromkeys(("fill", "over", "good", "warn", "leaf"), "theme_selected_bg_color"),
          **dict.fromkeys(("on", "on warn", "on good"), "theme_selected_fg_color")}
LOOK = """
.call, .call * { all: unset; }
.call textview, .call entry { color: INK; caret-color: INK; font-size: 15px; }
.call .detail { background-color: QUIET; padding: 10px; }
.call .detail textview { font-size: 14px; }
.call entry { background-color: BACK; border: 1px solid ACCENT; padding: 0 12px; }
.call selection { background-color: FILL; color: ON; }
.call scrollbar { min-width: 10px; }
.call scrollbar slider { min-width: 5px; min-height: 28px; margin: 2px; border-radius: 4px; background-color: SOFT; }
"""
BAR = 10                        # how wide a bar to scroll is with that
STEPS = 20                      # so many steps of a slider at the most
# Lines in a box of 20 by 20, as in SVG: M moves, L goes on straight, C in a curve, Z back to the beginning. O is a circle: middle, radius.
MICROPHONE = "M7 5 C7 1 13 1 13 5 L13 9 C13 13 7 13 7 9 Z M4 9 C4 16.7 16 16.7 16 9 M10 15 L10 18.5"
SIGNS = {
    "open": MICROPHONE, "shut": MICROPHONE + " M2.5 2.5 L17.5 17.5", "small": "M1 10 L19 10", "close": "M1 1 L19 19 M19 1 L1 19",
    "keys": "M4 4.5 L16 4.5 C17.7 4.5 19 5.8 19 7.5 L19 12.5 C19 14.2 17.7 15.5 16 15.5 L4 15.5 C2.3 15.5 1 14.2 1 12.5 L1 7.5 C1 5.8 2.3 4.5 "
            "4 4.5 Z M5 8 L5 8 M8.3 8 L8.3 8 M11.7 8 L11.7 8 M15 8 L15 8 M6.7 12 L13.3 12",
    "stop": "M6 4 L14 4 C15.1 4 16 4.9 16 6 L16 14 C16 15.1 15.1 16 14 16 L6 16 C4.9 16 4 15.1 4 14 L4 6 C4 4.9 4.9 4 6 4 Z",
    "gear": "O10 10 2.6 O10 10 6 M10 4 L10 1.5 M10 16 L10 18.5 M4 10 L1.5 10 M16 10 L18.5 10 M5.8 5.8 L4 4 M14.2 5.8 L16 4 M5.8 14.2 L4 16 "
            "M14.2 14.2 L16 16",
    "history": "O10 10 8 M10 5.2 L10 10 L13.4 12",
    "again": "M16.7 10 C16.7 13.7 13.7 16.7 10 16.7 C6.3 16.7 3.3 13.7 3.3 10 C3.3 6.3 6.3 3.3 10 3.3 C12.6 3.3 14.8 4.7 15.9 6.9 "
             "M16.4 2.8 L16.4 7 L12.2 7",
    "call": "M5.6 2.6 L7 2.2 C7.8 2 8.6 2.4 8.9 3.1 L9.8 5.2 C10.1 5.9 9.9 6.7 9.4 7.2 L7.9 8.6 C8.5 10.4 9.6 11.9 11.1 13.1 L13 12.5 "
            "C13.7 12.3 14.5 12.5 14.9 13.1 L16.2 14.9 C16.7 15.6 16.6 16.5 16 17.1 L15.2 17.8 C14.4 18.5 13.3 18.7 12.4 18.2 C7.7 15.9 4.5 10.9 "
            "3.8 5.5 C3.7 4.2 4.4 3 5.6 2.6 Z",
    "end": "M1.5 10.8 C1.5 7.8 5.3 6 10 6 C14.7 6 18.5 7.8 18.5 10.8 L18.5 12 C18.5 13 17.6 13.8 16.6 13.6 L14 13.1 C13.2 12.9 12.7 12.3 12.7 11.5 "
           "L12.7 10.1 C10.9 9.6 9.1 9.6 7.3 10.1 L7.3 11.5 C7.3 12.3 6.8 12.9 6 13.1 L3.4 13.6 C2.4 13.8 1.5 13 1.5 12 Z"}
# The logo of LAL without its horizontal line, in the measures of its own picture: the zigzag with the peak in its middle, and the drop below it. With
# each: where its colours begin and end, and which they are on the way.
LOGO = (
    ("M133.851 239 L65.2117 239 C60.058 239 58.2744 245.853 62.7743 248.366 L105.068 271.979 C105.682 272.323 106.218 272.792 106.638 273.356 "
     "L187.983 382.443 C190.125 385.315 194.503 385.069 196.31 381.975 L322.133 166.479 C324.074 163.155 328.885 163.179 330.793 166.522 "
     "L453.668 381.786 C455.466 384.937 459.916 385.184 462.052 382.252 L541.354 273.387 C541.78 272.803 542.327 272.318 542.958 271.965 "
     "L585.226 248.366 C589.726 245.853 587.942 239 582.788 239 L515.123 239 C513.48 239 511.943 239.807 511.009 241.158 L460.31 314.539 "
     "C458.147 317.669 453.421 317.333 451.722 313.929 L330.889 71.7953 C329.064 68.137 323.858 68.097 321.976 71.7268 L196.362 314.049 "
     "C194.619 317.412 189.914 317.69 187.786 314.556 L137.988 241.192 C137.057 239.821 135.508 239 133.851 239 Z",
     63, 388.5, ((0.274038, "#e2cf00"), (0.677885, "#648d50"), (0.774038, "#558559"), (0.923077, "#437c65"))),
    ("M335.994 307 C291.955 307.001 293.127 360.554 296.401 488.959 C296.55 494.802 303.518 497.782 307.813 493.817 C309.207 492.53 310 490.719 "
     "310 488.822 L310 449.561 C310 447.576 310.646 445.617 311.938 444.11 C320.315 434.334 327.214 433.534 332.947 434.447 C338.066 435.263 "
     "342.296 432.015 342.296 426.831 L342.296 364.895 C342.296 361.496 344.274 358.452 347.097 356.559 C372.512 339.52 359.654 306.999 "
     "335.994 307 Z",
     307, 504, ((0, "#e2cf00"), (0.129808, "#aeb421"), (0.413462, "#648d50"), (0.793269, "#558559"), (0.923077, "#437c65"))))
LOGO_AT, LOGO_WIDE = (324, 282), 526                        # its middle, and how wide it is
MARKS = {"done": "✓", "failed": "✕", "file": "→"}
# By which of these a screen reader is told something. The older ones have neither.
ALOUD = "notification", "announcement"
FILTER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(Event), ctypes.c_void_p, ctypes.c_void_p)


# With Ctrl: larger, smaller and usual letters.
LETTERS = {**dict.fromkeys((Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add), 1), **dict.fromkeys((Gdk.KEY_minus, Gdk.KEY_KP_Subtract), -1),
           **dict.fromkeys((Gdk.KEY_0, Gdk.KEY_KP_0), 0)}


def tell(what, text="", number=0):
    say({"event": "call", "what": what, "text": text, "number": number})


class Call:
    """What the program that started us asks for."""

    def __init__(self, board):
        self.board, self.phone = board, None
        self.jobs = {"call": self.open, "call level": self.level, "aside": self.aside, "return": self.return_,
                     "call state": lambda q: self.its().told(q), "call models": lambda q: self.its().offer(q),
                     "call line": lambda q: self.its().line(q), "call ask": lambda q: self.its().ask(q), "call unask": lambda _: self.its().unask(),
                     "call cards": self.cards,
                     "call left": lambda _: None}       # only the clock at a button counts that, and here a question stands in the window

    def cards(self, _):
        """There is no window for them here yet, so the main program shows them in the conversation."""
        raise Refused("unsupported", "A window for cards that wait for a yes exists only on Windows yet.")

    def its(self):
        if not self.phone:
            raise Refused("failed", "The window of the call is not open.")
        return self.phone

    def open(self, q):
        """The answer says whether the shortcut works. Another program may have these keys, and the window is there all the same."""
        if not self.phone:
            tell_screen_readers()
            self.phone = Phone(self.board)
        return {"keys": self.phone.open(q)}

    def level(self, q):
        if self.phone and self.phone.here:
            self.phone.stage.hear(float(q.get("loud") or 0))

    def aside(self, q):
        """A press that is meant for what lies behind the window goes through it for a moment."""
        if self.phone and self.phone.here:
            self.phone.step_aside(int(q["x"]), int(q["y"]))

    def return_(self, _):
        if self.phone:
            self.phone.take_presses()


def tell_screen_readers():
    """Drawings are nothing to read, so draw.py has kept this whole process from the accessibility service. This window is."""
    if os.environ.pop("NO_AT_BRIDGE", None):
        try:
            ctypes.CDLL("libatk-bridge-2.0.so.0").atk_bridge_adaptor_init(None, None)
        except (OSError, AttributeError) as error:
            log(f"call: screen readers cannot read the window: {error}")


def reads():
    """Whether a screen reader is switched on, as the desktop knows it. Without that setting Gio would end this process, so it is looked for."""
    from gi.repository import Gio
    name, source = "org.gnome.desktop.a11y.applications", Gio.SettingsSchemaSource.get_default()
    return bool(source and source.lookup(name, True) and Gio.Settings.new(name).get_boolean("screen-reader-enabled"))


# How it looks ----------------------------------------------------------------------------------------------------------------------

def way(pen, text):
    for step, numbers in re.findall(r"([A-Z])([^A-Z]*)", text):
        at = [float(number) for number in numbers.split()]
        if step == "O":
            pen.move_to(at[0] + at[2], at[1])
            pen.arc(*at, 0, 2 * math.pi)
        else:
            {"M": pen.move_to, "L": pen.line_to, "C": pen.curve_to, "Z": pen.close_path}[step](*at)


def box(pen, x, y, wide, tall, r):
    """The way around a box with round corners."""
    r = min(r, wide / 2, tall / 2)
    pen.new_path()
    for turn, (across, down) in enumerate(((x + wide - r, y + r), (x + wide - r, y + tall - r), (x + r, y + tall - r), (x + r, y + r)), -1):
        pen.arc(across, down, r, turn * math.pi / 2, (turn + 1) * math.pi / 2)
    pen.close_path()


def mix(a, b, part):
    return tuple(x + (y - x) * part for x, y in zip(a, b))


def coloured(text):
    return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))


class Look:
    """Sizes, colours and letters. The letters are those that the owner has chosen for the desktop."""

    def __init__(self, window):
        self.window, self.known, self.scale, self.rows = window, None, 1, {}
        self.settings, self.sheet = Gtk.Settings.get_default(), Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(window.get_screen(), self.sheet, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

    def fit(self, scale):
        theme, letters = (self.settings.get_property(name) for name in ("gtk-theme-name", "gtk-font-name"))
        if self.known == (scale, theme, letters):
            return
        self.known, self.scale, self.letters, self.strong, self.rows = (scale, theme, letters), scale, letters, "contrast" in theme.lower(), {}
        self.colours = {name: coloured(colour) for name, colour in LIGHT.items()}
        for name, theirs in STRONG.items() if self.strong else ():
            found, colour = self.window.get_style_context().lookup_color(theirs)
            if found:
                self.colours[name] = colour.red, colour.green, colour.blue
        if self.strong:
            self.colours["track"] = mix(self.colours["ink"], self.colours["back"], 0.6)
        self.colours["ground"] = self.colours["back"]       # what the window lies on at this moment
        text = re.sub(r"(\d+)px", lambda size: f"{self.px(int(size[1]))}px", LOOK)
        text = re.sub(r"\b[A-Z]+\b", lambda name: "rgb({},{},{})".format(*(round(255 * part) for part in self.colours[name[0].lower()])), text)
        try:
            self.sheet.load_from_data(text.encode())
        except GLib.Error as error:
            log(f"call: {error}")               # it can be used without its colours

    def px(self, size):
        return round(size * self.scale)

    def letter(self, size, bold):
        face = Pango.FontDescription.from_string(self.letters)
        face.set_weight(Pango.Weight.SEMIBOLD if bold else Pango.Weight.NORMAL)
        face.set_absolute_size(size * self.scale * Pango.SCALE)
        return face

    def row(self, size):
        """(how high a row is, how much of that lies between two rows). All letters stand in the same rows, also those of a lower font."""
        if size not in self.rows:
            own = self.lay("Hg", size, spaced=False).get_pixel_size()[1]
            self.rows[size] = max(own, round(size * self.scale * 4 / 3)), max(0, round(size * self.scale * 4 / 3) - own)
        return self.rows[size]

    def lay(self, text, size, bold=False, wide=0, middle=False, most=0, cut=None, spaced=True):
        """A text, ready to be measured or shown. What is higher than `most` ends in …"""
        layout = self.window.create_pango_layout(text)
        layout.set_font_description(self.letter(size, bold))
        if spaced:
            layout.set_spacing(self.row(size)[1] * Pango.SCALE)
        if wide:
            layout.set_width(wide * Pango.SCALE)
            layout.set_wrap(Pango.WrapMode.WORD_CHAR)
        if middle:
            layout.set_alignment(Pango.Alignment.CENTER)
        if most:
            layout.set_height(most * Pango.SCALE)
        if most or cut:
            layout.set_ellipsize(cut or Pango.EllipsizeMode.END)
        return layout

    def tall(self, text, size, wide, bold=False):
        return self.high(self.lay(text, size, bold, wide), size)

    def high(self, layout, size):
        return layout.get_pixel_size()[1] + self.row(size)[1]

    def long(self, text, size, bold=False):
        return self.lay(text, size, bold).get_pixel_size()[0]

    def show(self, pen, layout, size, x, y, colour):
        pen.set_source_rgba(*colour, 1)
        pen.move_to(x, round(y) + self.row(size)[1] // 2)
        PangoCairo.show_layout(pen, layout)
        pen.new_path()

    def sign(self, pen, name, size, x, y, colour):
        """One of the signs, with its middle at this place. Its lines have the same thickness at every size."""
        pen.new_path()
        pen.save()
        pen.translate(x - size / 2, y - size / 2)
        pen.scale(size / 20, size / 20)
        way(pen, SIGNS[name])
        pen.restore()
        pen.set_source_rgba(*colour, 1)
        pen.set_line_width(max(1, size / 14))
        pen.set_line_cap(cairo.LINE_CAP_ROUND)
        pen.set_line_join(cairo.LINE_JOIN_ROUND)
        pen.stroke()

    def logo(self, pen, x, y, wide, colour=None):
        """The logo with its middle at this place: yellow at the top to green below, or all in one colour where that would not be clear."""
        pen.save()
        pen.translate(x, y)
        pen.scale(wide / LOGO_WIDE, wide / LOGO_WIDE)
        pen.translate(-LOGO_AT[0], -LOGO_AT[1])
        for path, top, low, colours in LOGO:
            if colour:
                pen.set_source_rgba(*colour, 1)
            else:
                way_down = cairo.LinearGradient(0, top, 0, low)
                for part, name in colours:
                    way_down.add_color_stop_rgba(part, *coloured(name), 1)
                pen.set_source(way_down)
            pen.new_path()
            way(pen, path)
            pen.fill()
        pen.restore()


# Parts -----------------------------------------------------------------------------------------------------------------------------

class Mark(Gtk.DrawingArea):
    """The logo beside the name of the window. It is small there, so it has colours that are dark enough for that."""

    def __init__(self, look):
        super().__init__()
        self.look = look
        self.connect("draw", self.paint)
        self.get_accessible().set_role(Atk.Role.IMAGE)
        self.get_accessible().set_name("LAL")

    def paint(self, _, pen):
        look, wide, tall = self.look, self.get_allocated_width(), self.get_allocated_height()
        look.logo(pen, wide / 2, tall / 2, min(wide, tall * 1.2), look.colours["ink" if look.strong else "leaf"])
        return True


class Caption(Gtk.DrawingArea):
    """A text that is only read. Of a long one its beginning is shown, or with `tail` its end."""

    def __init__(self, look, tail=False):
        super().__init__()
        self.look, self.tail, self.text, self.how = look, tail, "", (15, False, "ink", False, False)
        self.connect("draw", self.paint)
        self.get_accessible().set_role(Atk.Role.LABEL)

    def write(self, text, *how):
        """`how`: its size, whether it is bold, its colour, whether it stands in the middle of its width, and of its height."""
        if text != self.text:
            self.text = text
            self.get_accessible().set_name(text)
        self.how = how or self.how
        self.queue_draw()

    def paint(self, _, pen):
        look, (size, bold, ink, middle, centre), tall = self.look, self.how, self.get_allocated_height()
        layout = look.lay(self.text, size, bold, self.get_allocated_width(), middle, 0 if self.tail else tall)
        free = tall - look.high(layout, size)
        look.show(pen, layout, size, 0, free if self.tail and (free < 0 or not centre) else free / 2 if centre else 0, look.colours[ink])
        return True


class Stage(Gtk.DrawingArea):
    """The picture of the call. In its middle is who listens or speaks, around that is the work, so both are seen at once. Each state has a form and
    a motion of its own, and not only a colour:
      listening   a pale disc that breathes              hearing    a full one, with bars that follow the voice
      muted       a grey one, crossed out and still      speaking   a dark one with a wave
      a question  a yellow one that sends out rings      done       a green one, its tick is drawn once     failed   a red cross that shakes once
      no call     the logo of LAL on white
      at work     a ring around it: a part for each step when their number is known, otherwise one light that runs round
      nearly done the ring is green and glows
    For owners who have switched animations off, the same forms stand still."""
    FILLS = {"hear": "fill", "speak": "ink", "ask": "warn", "done": "good", "failed": "bad", "mute": "quiet", "over": "quiet", "trouble": "back",
             "rest": "back"}
    ON = {"fill": "on", "good": "on good", "warn": "on warn", "ink": "back", "bad": "back"}             # the colour of what is drawn on a disc of a colour

    def __init__(self, look):
        super().__init__(can_focus=True)
        self.look, self.mood, self.phase, self.at, self.of, self.share = look, "rest", "", 0, 0, None       # share: how much of a download is there
        self.wanted = self.shown = 0
        self.heard = self.spoken = self.last = -9
        self.timer = self.pace = self.began = 0                 # began: this mood
        self.connect("draw", self.paint)
        self.get_accessible().set_role(Atk.Role.IMAGE)

    def moves(self):
        return bool(self.look.settings.get_property("gtk-enable-animations"))

    def show_state(self, mood, phase, at, of, share):
        """`mood`: "listen", "hear", "speak", "mute", "ask", "done", "failed", "trouble", "pause", "load", "rest" or "over"."""
        if mood != self.mood:
            self.began = time.monotonic()
        self.mood, self.phase, self.at, self.of, self.share = mood, phase, at, of, share
        self.queue_draw()
        self.go()

    def hear(self, loud):
        self.wanted, self.heard = max(0, min(1, loud)), time.monotonic()
        if self.wanted > 0.15:
            self.spoken = self.heard
        if self.wanted != self.shown:
            self.go()

    def go(self):
        """A breath is slow, and a call can last for hours: only what is quick is painted often."""
        pace = 60 if self.mood == "listen" and not self.phase and max(self.wanted, self.shown) < 0.02 else 25
        if self.timer and pace == self.pace:
            return
        if self.timer:
            GLib.source_remove(self.timer)
        else:
            self.last = time.monotonic()
        self.pace, self.timer = pace, GLib.timeout_add(pace, self.step)

    def rest(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def step(self):
        """Up at once, and down as slowly as a voice fades. Without news for a moment it is quiet."""
        now, before, moves = time.monotonic(), self.shown, self.moves()
        passed, self.last = now - self.last, now
        if now - self.heard > 0.4:
            self.wanted = 0
        if moves:
            self.shown += (self.wanted - self.shown) * (1 - math.exp(-passed / (0.025 if self.wanted > self.shown else 0.108)))
            if abs(self.wanted - self.shown) < 0.004:
                self.shown = self.wanted
        else:                   # for owners who have switched animations off there is only quiet and loud
            self.shown = 0.6 if now - self.spoken < 0.5 else 0
        goes = moves and (self.phase in ("thinking", "working", "nearly") or self.mood in ("listen", "hear", "speak", "ask")
                          or self.mood == "load" and self.share is None or self.mood in ("done", "failed") and now - self.began < 1.2)
        if goes or self.shown != before:
            self.queue_draw()
        elif not self.shown:
            self.queue_draw()   # how it ends
            self.timer = 0
            return False
        timer = self.timer
        self.go()
        return self.timer == timer

    def paint(self, _, pen):
        wide, tall, moves = self.get_allocated_width(), self.get_allocated_height(), self.moves()
        size, now = min(wide, tall) / 100, time.monotonic()
        ring = self.phase and self.mood != "ask" or self.mood in ("load", "done", "failed")
        pen.save()
        pen.translate((wide - 100 * size) / 2, (tall - 100 * size) / 2)
        pen.scale(size, size)
        if ring:
            pen.set_line_cap(cairo.LINE_CAP_BUTT)
            self.ring(pen, now if moves else 0.63, moves)
        pen.set_line_cap(cairo.LINE_CAP_ROUND)
        pen.set_line_join(cairo.LINE_JOIN_ROUND)
        self.middle(pen, now - self.began if moves else 60, moves, 31 if ring else 38)
        if self.has_visible_focus():
            self.ink(pen, "ink")
            pen.set_line_width(1)
            pen.set_dash([1, 2])
            pen.new_path()
            pen.rectangle(1, 1, 98, 98)
            pen.stroke()
        pen.restore()
        return True

    def ink(self, pen, colour, part=1):
        pen.set_source_rgba(*(self.look.colours[colour] if isinstance(colour, str) else colour), max(0, min(1, part)))

    def arc(self, pen, colour, r=43, begin=0, turn=1, part=1, thick=8.5):
        """A part of a circle: where it begins and how long it is, in turns from the top."""
        self.ink(pen, colour, part)
        pen.set_line_width(thick)
        pen.new_path()
        pen.arc(50, 50, r, (begin - 0.25) * 2 * math.pi, (begin + turn - 0.25) * 2 * math.pi)
        pen.stroke()

    def disc(self, pen, colour, r, part=1):
        self.ink(pen, colour, part)
        pen.new_path()
        pen.arc(50, 50, r, 0, 2 * math.pi)
        pen.fill()

    def ring(self, pen, now, moves):
        """The work."""
        colours, nearly = self.look.colours, self.phase == "nearly"
        colour = "bad" if self.mood == "failed" else "good" if nearly or self.mood == "done" else "leaf"
        glow = wave(now, 1) if moves else 0.85
        if self.mood in ("done", "failed"):
            return self.arc(pen, colour)
        if nearly:
            self.arc(pen, colour, 47.8, part=0.1 + 0.4 * glow, thick=4)
        if self.mood == "load" and self.share is not None:
            self.arc(pen, "track")
            if self.share:
                self.arc(pen, colour, turn=self.share)
        elif 1 < self.of <= 12:
            each = 1 / self.of
            gap = min(0.03, each * 0.3)
            for i in range(self.of):
                self.arc(pen, colour if i < self.at - 1 else "track", begin=i * each + gap / 2, turn=each - gap)
            # The part of this step fills again and again: it runs, and nobody knows for how long.
            at = now % 1.6
            part, seen = (min(1, at / 1.1), 1 if at < 1.1 else 1 - (at - 1.1) / 0.5) if moves else (0.5, 1)
            self.arc(pen, colour, begin=(self.at - 1) * each + gap / 2, turn=max(0.003, (each - gap) * part), part=seen)
        elif nearly:
            self.arc(pen, colour, part=0.55 + 0.45 * glow)
        elif self.phase == "paused":
            for i in range(20):
                self.arc(pen, "track", begin=i / 20, turn=1 / 35)
        else:
            self.arc(pen, "track")
            for i in range(40):                 # a light with a tail; mixed and not seen through, so the parts can overlap
                self.arc(pen, mix(colours["track"], colours[colour], ((i + 1) / 40) ** 1.3), begin=now / 1.4 % 1 + i / 120, turn=1 / 90)

    def middle(self, pen, t, moves, r):
        """Who listens or speaks, and what the owner has to know."""
        mood, loud, strong, most = self.mood, self.shown, self.look.strong, 38 if r < 35 else 50           # the ring stays free
        fill = self.FILLS.get(mood, "sky")
        if mood == "listen":
            r += (2.2 * wave(t, 3.6) if moves else 0) + 5 * loud
        elif mood == "hear":
            r += 1 + 2 * loud
            if loud > 0.02:
                self.disc(pen, "fill", min(most, r + 9 * loud), 0.22)
        elif mood == "ask":
            r = 33
            for i in range(2):
                part = (t / 1.8 + i / 2) % 1 if moves else 0.35 + 0.4 * i
                self.arc(pen, "warn edge", r + 15 * part, part=1 - part, thick=3.5)
        elif mood == "failed" and t < 0.7:
            pen.translate(6 * math.sin(t * 38) * math.exp(-5 * t), 0)
        self.disc(pen, fill, r)
        if mood == "trouble":
            self.arc(pen, "bad", r - 2.5, thick=5)
        elif mood in ("mute", "over", "rest") or strong:
            self.arc(pen, "edge", r - 1, thick=2)

        colour = self.ON.get(fill, "accent")
        draw = lambda name, thick, path, end=pen.stroke: (self.ink(pen, name), pen.set_line_width(thick), pen.new_path(), way(pen, path), end())
        if mood in ("listen", "mute"):
            self.look.sign(pen, "shut" if mood == "mute" else "open", r * 1.1, 50, 50, self.look.colours["soft" if mood == "mute" else "accent"])
        elif mood == "ask":
            draw(colour, 6, "M41 42 C41 29 60 30 60 41 C60 49 50 49 50 57")
            draw(colour, 6, "O50 67.5 4", pen.fill)
        elif mood == "trouble":
            draw("bad", 7, "M50 32 L50 54")
            draw("bad", 7, "O50 66 4.5", pen.fill)
        elif mood == "hear":
            for i in range(-2, 3):
                beat = 0.45 + 0.35 * math.sin(t * 11 + i * 2.1) if moves else 0.5
                high, x = r * (0.1 + (1 - 0.22 * abs(i)) * loud * beat), 50 + i * r * 0.29
                draw(colour, r / 6.5, f"M{x:.2f} {50 - high:.2f} L{x:.2f} {50 + high:.2f}")
        elif mood == "done":
            part = min(1, t / 0.35)
            first, second = min(1, part / 0.35), max(0, (part - 0.35) / 0.65)
            a, b, c = (50 - 0.45 * r, 50 + 0.03 * r), (50 - 0.12 * r, 50 + 0.36 * r), (50 + 0.48 * r, 50 - 0.32 * r)
            path = "M{:.2f} {:.2f} L{:.2f} {:.2f}".format(*a, *mix(a, b, first)) + (" L{:.2f} {:.2f}".format(*mix(b, c, second)) if second else "")
            draw(colour, r / 5, path)
        elif mood == "failed":
            low, high = 50 - 0.33 * r, 50 + 0.33 * r
            draw(colour, r / 5, f"M{low} {low} L{high} {high} M{low} {high} L{high} {low}")
        elif mood == "pause":
            left, right, top, low = 50 - 0.22 * r, 50 + 0.22 * r, 50 - 0.3 * r, 50 + 0.3 * r
            draw("accent", r / 5, f"M{left} {top} L{left} {low} M{right} {top} L{right} {low}")
        elif mood == "rest":                    # its yellow would not be clear on a disc of yellow
            self.look.logo(pen, 50, 50, r * 1.55, self.look.colours["ink"] if strong else None)
        else:                                   # a voice: it moves while it speaks
            speaks, path = mood == "speak", []
            for i in range(41):
                x = i / 20 - 1
                high = r * (0.42 if speaks else 0.3) * math.cos(x * math.pi / 2) * math.sin(x * 7 - (t * 8 if speaks and moves else 0))
                path.append(f"{50 + x * r * 0.62:.2f} {50 + high:.2f}")
            draw(colour if speaks else "soft" if mood == "over" else "accent", r / 7.5, "M" + " L".join(path))


def wave(at, period):
    return 0.5 - 0.5 * math.cos(2 * math.pi * at / period)


class Steps(Gtk.DrawingArea):
    """The request as it was understood, and its steps: a tick for those that are over, a dot at the one that runs, a circle for those that come."""
    SIGNS = {"done": "✓ ", "failed": "✕ ", "now": "● ", "next": "○ ", "": ""}

    def __init__(self, look):
        super().__init__()
        self.look, self.rows, self.how, self.boxed, self.text = look, [], (0, 0, 0), False, ""      # boxed: it lies on a white card of its own
        self.connect("draw", self.paint)
        self.get_accessible().set_role(Atk.Role.LABEL)

    def begin(self, *how):
        """`how`: the room for a sign, around everything, and between the rows."""
        self.rows, self.how = [], how

    def add(self, mark, text, size, bold, ink, most):
        """`mark`: "done", "failed", "now", "next", or "" for a text that is no step. `most`: how many lines it may take."""
        if text:
            self.rows.append([mark, text.replace("\n", " "), size, bold, ink, most, 0])

    def tall(self, wide):
        """How high it has to be at this width."""
        lead, pad, gap = self.how
        for row in self.rows:
            mark, text, size, bold, _, most, _ = row
            line = self.look.row(size)[0]
            row[-1] = max(1, min(most, round(self.look.tall(text, size, wide - 2 * pad - lead * bool(mark), bold) / line))) * line
        text = "\n".join(self.SIGNS[row[0]] + row[1] for row in self.rows)
        if text != self.text:
            self.text = text
            self.get_accessible().set_name(text)
        return max(0, sum(row[-1] + gap for row in self.rows) + 2 * pad - gap)

    def paint(self, _, pen):
        look, (lead, pad, gap), wide = self.look, self.how, self.get_allocated_width()
        if self.boxed:
            for colour, act in (("back", pen.fill), ("edge" if look.strong else "track", pen.stroke)):
                box(pen, 0.5, 0.5, wide - 1, self.get_allocated_height() - 1, pad)
                pen.set_source_rgba(*look.colours[colour], 1)
                pen.set_line_width(1)
                act()
        y = pad
        for mark, text, size, bold, ink, _, high in self.rows:
            left = pad + lead * bool(mark)
            self.sign(pen, mark, pad + lead * 0.36, y + look.row(size)[0] / 2, lead * 0.2)
            look.show(pen, look.lay(text, size, bold, wide - pad - left, most=high), size, left, y, look.colours[ink])
            y += high + gap
        return True

    def sign(self, pen, mark, x, y, r):
        if not mark:
            return
        pen.set_source_rgba(*self.look.colours[{"done": "good", "failed": "bad", "now": "accent", "next": "soft"}[mark]], 1)
        pen.set_line_cap(cairo.LINE_CAP_ROUND)
        pen.set_line_join(cairo.LINE_JOIN_ROUND)
        pen.set_line_width(r * (0.3 if mark == "next" else 0.48))
        pen.new_path()
        if mark == "done":
            way(pen, f"M{x - r} {y} L{x - r * 0.25} {y + r * 0.75} L{x + r * 1.1} {y - r * 0.8}")
        elif mark == "failed":
            s = r * 0.75
            way(pen, f"M{x - s} {y - s} L{x + s} {y + s} M{x - s} {y + s} L{x + s} {y - s}")
        else:
            pen.arc(x, y, r if mark == "now" else r * 0.85, 0, 2 * math.pi)
        (pen.fill if mark == "now" else pen.stroke)()


class Push(Gtk.Button):
    """A button in one of these looks: "round" with its word below, "large", "answer", "bare", a small sign at the top of the window, and "small",
    a short word there."""

    def __init__(self, look, kind, sign, act, ends=False):
        super().__init__(focus_on_click=False)
        self.look, self.kind, self.sign, self.ends = look, kind, sign, ends         # ends: the red one that ends the call
        self.text, self.size, self.on = "", 12, False                               # on: switched on; for an answer: the safe one
        self.connect("clicked", lambda _: act())
        self.connect("draw", self.paint)
        self.connect("realize", lambda _: self.get_event_window().set_cursor(Gdk.Cursor.new_for_display(self.get_display(), Gdk.CursorType.HAND2)))

    def call(self, text):
        self.text = text
        self.get_accessible().set_name(text)

    def paint(self, _, pen):
        look, wide, tall, colours = self.look, self.get_allocated_width(), self.get_allocated_height(), self.look.colours
        flags, round_, answer, small = self.get_state_flags(), self.kind == "round", self.kind == "answer", self.kind == "small"
        bare = small or self.kind == "bare"
        enabled, down = self.get_sensitive(), bool(flags & Gtk.StateFlags.ACTIVE)
        filled, lit = self.kind == "large" or round_ and self.on, enabled and bool(flags & Gtk.StateFlags.PRELIGHT)
        still = "ground" if bare else "quiet" if round_ and colours["ground"] == colours["back"] else "back"
        fill = colours["fill" if filled else "end" if self.ends else still]
        ink = colours["on" if filled else "on end" if self.ends else "accent" if answer else "ink"]
        word = colours["ink"] if round_ else ink
        if small:                                   # the one in use lies on a ground
            fill = colours["fill" if look.strong else "over"] if self.on else fill
            word = colours[("on" if look.strong else "ink") if self.on else "soft"]
        if lit and look.strong:
            fill, ink = colours["fill"], colours["on"]
            word = word if round_ else ink
        elif lit and (filled or self.ends):         # a button that is pressed is a little darker
            fill = mix(fill, (0, 0, 0), 0.25 if down else 0.15)
        elif lit:
            fill = mix(colours["over"], (0, 0, 0), 0.06 if down else 0)
        if not enabled:
            word = colours["soft"] if look.strong or not small else mix(colours["soft"], colours["back"], 0.6)
            ink, fill = word if look.strong or filled else mix(word, colours["back"], 0.35), colours["quiet"] if filled else fill

        row, letters = look.row(self.size)[0], self.size * look.scale
        edge, size = letters / 12, tall - row - letters * 0.35 if round_ else tall
        x, y, w, h = ((wide - size) / 2, 0, size, size) if round_ else (0, 0, wide, tall)
        inner = edge * (1 if answer or bare else 2.5)
        x, y, w, h, r = x + inner, y + inner, w - 2 * inner, h - 2 * inner, tall / 5 if bare else tall
        box(pen, x, y, w, h, r)
        pen.set_source_rgba(*fill, 1)
        pen.fill()
        if answer or look.strong and not bare:
            safe = self.on and answer
            box(pen, x, y, w, h, r)
            pen.set_source_rgba(*colours["accent" if safe else "edge"], 1)
            pen.set_line_width(2 * edge if safe else edge)
            pen.stroke()
        if self.has_visible_focus():
            space = edge * (-1 if answer or bare else 2)
            box(pen, x - space, y - space, w + 2 * space, h + 2 * space, r)
            pen.set_source_rgba(*colours["ink" if filled or answer else "accent"], 1)
            pen.set_line_width(1.6 * edge)
            pen.stroke()

        if round_:
            look.sign(pen, self.sign, size * 0.4, wide / 2, size / 2, ink)
            look.show(pen, look.lay(self.text, self.size, False, wide, True, cut=Pango.EllipsizeMode.END), self.size, 0, tall - row, word)
        elif small:
            layout = look.lay(self.text, self.size, self.on, wide, True)
            look.show(pen, layout, self.size, 0, (tall - look.high(layout, self.size)) / 2, word)
        elif bare:
            look.sign(pen, self.sign, tall * 0.34, wide / 2, tall / 2, ink)
        else:
            space = (letters * 1.15, letters * 0.6) if self.sign else (0, 0)
            layout = look.lay(self.text, self.size, self.size > 14, cut=Pango.EllipsizeMode.MIDDLE)        # files often differ only at the end
            layout.set_width(min(layout.get_pixel_size()[0], round(wide - 2 * letters - sum(space))) * Pango.SCALE)
            left = (wide - layout.get_pixel_size()[0] - sum(space)) / 2
            if self.sign:
                look.sign(pen, self.sign, space[0], left + space[0] / 2, tall / 2, ink)
            look.show(pen, layout, self.size, left + sum(space), (tall - look.high(layout, self.size)) / 2, word)
        return True


class Pages:
    """A text of any length that can be selected and copied, and scrolled when it is higher than its place."""

    def __init__(self, **how):
        self.view = Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False, **how)
        self.buffer, self.place = self.view.get_buffer(), Gtk.ScrolledWindow(overlay_scrolling=False)
        self.place.add(self.view)
        self.place.show_all()

    def bar(self, there):
        self.place.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.AUTOMATIC if there else Gtk.PolicyType.EXTERNAL)


class Talk(Pages):
    """The conversation. A file in it can be opened with the mouse or with Enter."""

    def __init__(self, look):
        super().__init__()
        self.look, self.lines, self.starts, self.files, self.tags, self.from_top = look, [], [], [], {}, False   # starts: where each line begins
        self.heights, self.down = {}, 0
        self.follows = self.newest = True                   # follows: the end stays in view; newest: the owner has asked for something
        self.view.connect("event-after", self.follow)
        self.view.connect("key-press-event", self.key)
        self.place.get_vadjustment().connect("changed", self.stay)

    def stay(self, bar):
        """Whatever comes to it, its end is in view; after a call it is its beginning. Whoever reads further up is not taken away from there."""
        bar.set_value(0 if self.from_top else bar.get_upper() - bar.get_page_size() if self.follows else self.down)

    def looked_at(self):
        """Before something comes to it: whether its end is in view."""
        bar = self.place.get_vadjustment()
        self.down = bar.get_value()
        self.follows = self.newest or not self.lines or bar.get_upper() - bar.get_page_size() - self.down < 2 * self.look.row(15)[0]
        self.newest = False

    def tall(self, line, wide):
        """How high a line is, without the room above it. Its sign may come from another font, whose letters are higher."""
        look, (_, text, kind) = self.look, line
        if (text, kind, wide) not in self.heights:
            plain, signed = (look.lay(letters, 15).get_pixel_size()[1] for letters in ("Hg", MARKS.get(kind, "") + "Hg"))
            self.heights[text, kind, wide] = look.tall(shown(text, kind), 15, wide - look.px(20) * (kind in MARKS)) + signed - plain
        return self.heights[text, kind, wide]

    def fits(self, lines, wide, room):
        """How much of the room whole rows take, counted from the end that is in view. A row of which only a half can be seen looks like a mistake."""
        used, row, gap = 0, self.look.row(15)[0], self.look.px(8)
        for line in lines if self.from_top else reversed(lines):
            rows = max(1, round(self.tall(line, wide) / row))
            taken = max(0, min(rows, (room - used - (gap if self.from_top else 0)) // row))
            used += taken * row + (gap if taken == rows or self.from_top and taken else 0)
        return min(used, room)

    def fill(self, lines):
        """Changes only what is new, so that what is selected stays."""
        same, buffer = 0, self.buffer
        if self.tags.get("look") != self.look.known:
            self.tags, self.lines, self.heights = {"look": self.look.known}, [], {}
            buffer.set_text("")
            _, between = self.look.row(15)
            self.view.set_pixels_above_lines(self.look.px(8) + between // 2)
            self.view.set_pixels_below_lines(between - between // 2)
            self.view.set_pixels_inside_wrap(between)
        while same < min(len(lines), len(self.lines)) and lines[same] == self.lines[same]:
            same += 1
        if same < len(self.lines):
            buffer.delete(buffer.get_iter_at_offset(max(0, self.starts[same] - 1)), buffer.get_end_iter())
        del self.starts[same:]
        self.files = [file for file in self.files if file[0] < same]
        for i, (who, text, kind) in enumerate(lines[same:], same):
            if i:
                buffer.insert(buffer.get_end_iter(), "\n")
            self.starts.append(buffer.get_char_count())
            item = [self.tag("item")] if kind in MARKS else []
            if item:
                made = {"done": "good", "failed": "bad"}.get(kind, "accent")
                buffer.insert_with_tags(buffer.get_end_iter(), MARKS[kind] + "\t", *item, self.tag(made))
            begin = buffer.get_char_count()
            colour = ["accent", "file"] if kind == "file" else ["soft" if who == "you" or kind == "note" else "ink"]
            buffer.insert_with_tags(buffer.get_end_iter(), shown(text, kind), *item, *map(self.tag, colour))
            if kind == "file":
                self.files.append((i, begin, buffer.get_char_count(), text))
        self.lines = lines

    def tag(self, name):
        if name not in self.tags:
            if name == "item":              # rows that go on begin behind the sign
                room, tabs = self.look.px(20), Pango.TabArray.new(1, True)
                tabs.set_tab(0, Pango.TabAlign.LEFT, room)
                how = {"indent": -room, "tabs": tabs}
            elif name == "file":
                how = {"underline": Pango.Underline.SINGLE}
            else:
                how = {"foreground_rgba": Gdk.RGBA(*self.look.colours[name], 1)}
            self.tags[name] = self.buffer.create_tag(None, **how)
        return self.tags[name]

    def at(self, x, y):
        """The file at a place of the view, or None."""
        over, place = self.view.get_iter_at_location(*self.view.window_to_buffer_coords(Gtk.TextWindowType.WIDGET, int(x), int(y)))
        return self.file(place.get_offset()) if over else None

    def file(self, offset):
        return next((path for _, begin, end, path in self.files if begin <= offset < end), None)

    def follow(self, view, event):
        if event.type == Gdk.EventType.MOTION_NOTIFY:
            form = Gdk.CursorType.HAND2 if self.at(event.motion.x, event.motion.y) else Gdk.CursorType.XTERM
            view.get_window(Gtk.TextWindowType.TEXT).set_cursor(Gdk.Cursor.new_for_display(view.get_display(), form))
        elif event.type == Gdk.EventType.BUTTON_RELEASE and event.button.button == 1 and not self.buffer.get_has_selection():
            self.go(self.at(event.button.x, event.button.y))

    def key(self, _, event):
        return event.keyval in ENTER and self.go(self.file(self.buffer.get_iter_at_mark(self.buffer.get_insert()).get_offset()))

    def go(self, path):
        if path:
            tell("open", path)
        return bool(path)


def shown(text, kind):
    """A file is shown with its name."""
    return re.split(r"[\\/]", text.rstrip("\\/"))[-1] if kind == "file" else text.strip()


# The window ------------------------------------------------------------------------------------------------------------------------

class Phone:
    def __init__(self, board):
        self.board, self.words, self.lines, self.question, self.options = board, {}, [], None, []         # lines: [number, who, text, kind]
        self.state, self.caption, self.doing, self.shortcut, self.news = "loading", "", "", "", ""
        self.here = self.calling = self.muted = self.small = self.unfolded = self.writing = self.stops = False      # stops: something can be stopped
        self.open_ = False                                  # whether the microphone is
        # The work: what was asked for, how far it is, how it goes or ended, what comes after it, and how long it goes on.
        self.request = self.phase = self.tells = self.then = ""
        self.sent, self.older, self.draft, self.came = [], 0, "", 0                 # what was asked for; the arrow keys bring it back into the field
        self.larger = 1                                     # how much larger than usual the owner wants everything
        # The mouse has pressed A− or A+: (the button, the place, the part of the button). Until it goes the window changes its size around it.
        # away: it has left the two buttons, and is still over the window. where: where each part lies in the window.
        self.pressed, self.away, self.where, self.leaving = None, False, {}, 0
        self.deeds, self.marks, self.at, self.of, self.worked, self.working = [], [], 0, 0, 0, 0
        # Where the owner has put the lower right corner of the window and of the strip; where the mouse was when they opened it; what the file has.
        self.places, self.first, self.kept = [None, None], (0, 0), None
        self.began = self.changed = self.asked_at = self.lasted = 0
        self.share = self.progress = None                   # how much of a download is there, and where that is drawn
        self.waits = self.grabbed = None                    # the button that was pressed last; what the mouse holds
        self.held, self.placed, self.size, self.moved, self.second, self.apart, self.waiting = set(), set(), (0, 0), False, 0, 0, 0
        self.silent = self.writes = False                   # nobody reads aloud; the call was begun to write in it
        # What was said aloud since the last news, the news that wait until the voice is silent, and when the last ones and “typing” were told.
        self.heard, self.told_, self.coming, self.news_at, self.typed, self.passing = "", "", [], 0, 0, 0
        self.aims, self.read = None, False                  # gets the keyboard once the question was read aloud, and whether that has begun
        self.hollow = False                                 # whether it lets presses through
        self.choice = None                                  # the menu of the gear

        window = self.window = styled(Gtk.Window(title="LAL Air", type_hint=Gdk.WindowTypeHint.DIALOG, decorated=False, app_paintable=True), "call")
        window.set_visual(board.screen.get_rgba_visual() or window.get_visual())
        window.set_keep_above(True)
        window.stick()                  # wherever the work happens
        window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)
        for signal, what in (("draw", self.paint), ("delete-event", lambda *_: self.close() or True), ("key-press-event", self.key),
                             ("key-release-event", lambda _, event: self.held.discard(event.hardware_keycode)),
                             ("focus-out-event", lambda *_: self.held.clear()), ("button-press-event", self.press),
                             ("motion-notify-event", self.pull), ("button-release-event", self.release), ("realize", self.realized),
                             ("configure-event", lambda _, event: (event.width, event.height) == self.size and self.go_on())):
            window.connect(signal, what)
        self.filter = FILTER(self.offered)
        look = self.look = Look(window)
        self.mark = Mark(look)
        self.name, self.time, self.head, self.body, self.more, self.foot, self.asked, self.about, self.missed, self.latest = (
            Caption(look) for _ in range(10))
        self.now, self.stage, self.steps, self.talk = Caption(look, tail=True), Stage(look), Steps(look), Talk(look)
        self.detail = Pages(cursor_visible=False)
        self.under, self.field = styled(Gtk.Box(), "detail"), Gtk.Entry()
        self.under.add(self.detail.place)
        self.detail.place.set_hexpand(True)
        self.field.connect("activate", lambda _: self.send())
        self.field.connect("changed", lambda _: (self.field.queue_draw(), self.typing()))
        self.field.connect_after("draw", self.hint)
        self.answers, self.row = Gtk.ScrolledWindow(overlay_scrolling=False), Gtk.Fixed()
        self.answers.add(self.row)
        self.answers.show_all()
        self.large, self.halt = Push(look, "large", "call", lambda: self.do("begin")), Push(look, "answer", "", lambda: self.do("stop"))
        self.mute, self.write_ = Push(look, "round", "open", self.turn_mute), Push(look, "round", "keys", self.turn_field)
        self.stop, self.end = Push(look, "round", "stop", lambda: self.do("stop")), Push(look, "round", "end", lambda: self.do("end"), ends=True)
        self.fold, self.shut = Push(look, "bare", "small", self.make_small), Push(look, "bare", "close", self.close)
        self.gear = Push(look, "bare", "gear", lambda: tell("models"))
        self.log = Push(look, "bare", "history", lambda: tell("log"))
        self.smaller = Push(look, "small", "", lambda: self.step(self.smaller, -1))
        self.bigger = Push(look, "small", "", lambda: self.step(self.bigger, 1))
        self.smaller.text, self.bigger.text = "A−", "A+"
        self.mine = Push(look, "answer", "", self.meant)
        self.mine.size = 13
        self.instead = Push(look, "small", "", self.write_instead)
        self.instead.size = 13
        self.large.size, self.halt.size = 18, 14
        # Screen readers and the keyboard go through them in this order.
        self.parts = [self.mark, self.name, self.time, self.stage, self.head, self.body, self.more, self.steps, self.about, self.asked, self.under,
                      self.answers, self.talk.place, self.now, self.field, self.large, self.halt, self.instead, self.foot, self.latest, self.missed,
                      self.mine, self.mute,
                      self.write_, self.stop, self.end, self.gear, self.log, self.smaller, self.bigger, self.fold, self.shut]
        self.sheet = Gtk.Layout()           # it is as large as the window, whatever lies in it
        for part in self.parts:
            self.sheet.put(part, 0, 0)
        self.sheet.set_focus_chain(self.parts)
        self.sheet.show()
        window.add(self.sheet)
        for name in ("gtk-theme-name", "gtk-font-name", "gtk-xft-dpi"):
            look.settings.connect(f"notify::{name}", lambda *_: self.lay())
        for change in ("monitors-changed", "size-changed", "composited-changed"):
            board.screen.connect(change, lambda _: self.lay())

    ear = cached_property(lambda self: Ear(lambda at: self.do("end" if self.calling else "begin" if self.state != "loading" else "")))

    # What it is told -----------------------------------------------------------------------------------------------------------

    def open(self, q):
        again = bool(q.get("again"))            # a fresh helper goes on with the window of the one before
        self.words = {name: words(text) for name, text in (q.get("words") or {}).items()}
        for button, name in ((self.fold, "small"), (self.shut, "close"), (self.write_, "write"), (self.stop, "stop"), (self.halt, "stop"),
                             (self.end, "hang up"), (self.mine, "mine"), (self.instead, "instead")):
            button.call(self.word(name))
        for button, name, key in ((self.gear, "models", ""), (self.log, "log", ""), (self.smaller, "smaller", " (Ctrl −)"),
                                  (self.bigger, "larger", " (Ctrl +)"), (self.fold, "small", ""), (self.shut, "close", "")):
            button.get_accessible().set_name(self.word(name))
            button.set_tooltip_text(self.word(name) + key)
        for button, name in ((self.write_, "write"), (self.stop, "stop"), (self.end, "end call")):
            button.set_tooltip_text(self.word(name) + {"write": " (Enter)", "stop": " (Esc)"}.get(name, ""))
        self.field.get_accessible().set_name(self.word("write here"))
        self.talk.view.get_accessible().set_name(self.word("talk"))
        self.talk.view.get_accessible().set_role(Atk.Role.DOCUMENT_TEXT)
        try:
            self.window.set_icon_from_file(os.path.splitext(str(q.get("icon")))[0] + ".png")        # not every system can read the other one
        except GLib.Error as error:
            log(f"call: {error}")
        if not self.here:
            self.remembered(again)
            self.first = self.mouse()               # the owner was here when they opened it
            self.state, self.caption, self.doing, self.calling, self.muted, self.writing = "loading", "", "", again, False, False
            self.request = self.phase = ""
            self.silent, self.writes, self.aims, self.coming = False, False, None, []
            self.small, self.unfolded = again and self.small, again and self.unfolded
            self.question, self.lines, self.here, self.changed = None, [], True, time.monotonic()
            self.window.set_focus(None)             # it was on “Close” perhaps
        try:
            self.ear.take(str(q.get("keys") or ""))
            self.shortcut = str(q.get("keys") or "").title()
        except Refused:
            self.shortcut = ""
        self.lay()
        self.board.panes.add(self)
        self.window.set_focus_on_map(not again)
        if again:
            self.window.show()
        else:
            self.to_front()
            GLib.timeout_add(150, self.insist)
        if self.board.hides:
            self.leave()
        return bool(self.shortcut)

    def told(self, q):
        before, was, now = self.state, self.calling, time.monotonic()
        self.state, self.caption, self.doing = str(q.get("state") or ""), words(q.get("caption")).strip(), words(q.get("doing")).strip()
        work = q.get("work") or {}
        self.request, self.phase, self.tells, self.then = (words(work.get(name)).strip() for name in ("request", "phase", "text", "then"))
        self.deeds, self.marks = [words(deed) for deed in work.get("steps") or ()], [str(mark) for mark in work.get("marks") or ()]
        self.at, self.of, self.worked, self.working = int(work.get("at") or 0), int(work.get("of") or 0), float(work.get("seconds") or 0), now
        self.calling = self.state in DURING or self.state == "trouble" and self.calling
        if self.calling and not was:
            self.lines, self.small, self.unfolded, self.silent, self.writing, self.older = [], False, False, False, self.writes, 0
            self.window.set_focus(self.stage)           # or Enter would press the next button
        if not self.calling:
            self.small = self.writing = False
        self.muted = self.state == "muted" or self.muted and self.calling and self.state not in ("listening", "hearing")
        if self.state == "hearing" and not self.doing:
            self.unfolded = False               # the next work is a new one
        # While it hears somebody, or nobody, that is as before.
        self.stops = (self.state in ("thinking", "working", "speaking") or self.stops and self.state in ("hearing", "trouble")
                      or self.phase not in ("", "done", "failed"))
        if self.state == "working" and self.doing and not self.unfolded:
            self.small = True
        seconds = float(q.get("seconds") or 0)
        if seconds or not was:
            self.began = now - seconds
        self.lasted = now - self.began
        part = re.search(r"(\d+)\D{1,6}(\d+)\s*MB", self.caption) if self.state == "loading" else None
        self.share = min(1, int(part[1]) / max(1, int(part[2]))) if part else None
        if self.calling != was or self.state in ("ready", "ended") and before != self.state:
            self.changed = now
        if self.state != "loading":
            self.writes = False
        self.waits = None
        self.lay()
        if self.calling and not was and self.writing:
            self.window.set_focus(self.field)
        if not self.calling and not self.question and before != self.state and self.large in self.placed and self.large.get_sensitive():
            self.window.set_focus(self.large)           # the one button that matters, and a screen reader says which it is
        if self.state == "speaking":
            self.heard, self.read = f"{self.heard} {self.caption}", True
        elif self.aims and self.read:
            self.aim()
        self.announce()

    def line(self, q):
        number, line = int(q.get("number") or 0), [words(q.get(name)) for name in ("who", "text", "kind")]
        if line[0] == "window":
            return self.order(line[1])
        old = next((old for old in self.lines if old[0] == number), None)
        if old:
            old[1:] = line
        else:
            self.lines.append([number, *line])
        self.came = time.monotonic()
        if line[0] == "you":
            self.sent, self.talk.newest = [one for one in self.sent if one != line[1]] + [line[1]], True
        self.lay()
        if self.silent and line[0] == "air" and line[2] in ("", "note"):
            self.tell_reader(line[1])

    def offer(self, q):
        """What the owner can choose, in groups, below the button for it. What is in use has a tick. An entry without an id is only read. Entries with
        `under` lie together in a menu of their own, and so do the steps of a slider."""
        if self.choice:
            self.choice.popdown()
        self.choice, group, inner = Gtk.Menu(), "", {}          # it belongs to no part of the window, or it would lose its look with them
        for one in q.get("models") or ():
            if (named := words(one.get("group"))) != group:
                if group:
                    self.choice.append(Gtk.SeparatorMenuItem())
                group = named
                if group:
                    self.choice.append(Gtk.MenuItem(label=group, sensitive=False))
            menu, name, id_, under = self.choice, words(one.get("name")), str(one.get("id") or ""), words(one.get("under"))
            if under:
                if (group, under) not in inner:
                    inner[group, under] = self.deeper(menu, under)
                opens, menu = inner[group, under]
                if one.get("on"):
                    opens.set_label(f"{under}: {name}")         # so it is seen without opening it
            if one.get("kind") == "range":
                self.steps_of(menu, one, name, id_)
            else:
                self.entry(menu, name, one.get("on"), id_)
        if not self.here or not self.choice.get_children() or self.gear not in self.placed:
            return
        self.choice.show_all()
        self.choice.popup_at_widget(self.gear, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, None)

    def entry(self, menu, name, on, id_):
        made = Gtk.CheckMenuItem(label=name, active=bool(on), sensitive=bool(id_))
        made.connect("activate", lambda _: tell("model", id_))          # last, or setting the tick would choose it
        menu.append(made)

    def deeper(self, menu, name):
        """An entry that opens a menu of its own: (the entry, its menu)."""
        entry, inner = Gtk.MenuItem(label=name), Gtk.Menu()
        entry.set_submenu(inner)
        menu.append(entry)
        return entry, inner

    def steps_of(self, menu, one, name, id_):
        """A slider. A menu of Gtk takes the mouse and the keyboard for itself, so a real one in it would need every event handed on. Its steps as
        entries always work, also with the keyboard and a screen reader. The value now is one of them, and there are never more than fit."""
        least, most, step, value = (round(float(one.get(key) or 0)) for key in ("least", "most", "step", "value"))
        value, unit, step = max(least, min(most, value)), words(one.get("unit")), max(1, step)
        step *= max(1, math.ceil((most - least) / step / STEPS))
        entry, inner = self.deeper(menu, f"{name}: {value}{unit}")
        entry.set_sensitive(bool(id_))
        for each in sorted({*range(least, most, step), most, value}):
            self.entry(inner, f"{each}{unit}", each == value, id_ and f"{id_} {each}")

    def order(self, what):
        """What its owner has said about the window itself. It is no line of the conversation."""
        if what in ("voice off", "voice on"):
            self.silent = what == "voice off"
        elif what in ("larger", "smaller"):
            self.enlarge(1 if what == "larger" else -1)
        elif what == "large" and self.small:
            self.small, self.unfolded = False, True
            self.lay()
        elif what == "small" and self.calling:
            self.writing = False
            self.make_small()

    def ask(self, q):
        self.question, self.asked_at, self.read, self.options = q, time.monotonic(), False, [str(one) for one in q.get("options") or ()]
        labels = q.get("labels") or ()
        for old in self.row.get_children():
            old.destroy()
        for value, text in zip(self.options, labels if len(labels) == len(self.options) else self.options):
            button = Push(self.look, "answer", "", lambda value=value: self.answer(value))
            button.call(words(text))
            button.size, button.on = 15, value == q.get("default")
            self.row.put(button, 0, 0)
            button.show()
        self.detail.buffer.set_text(words(q.get("detail")).replace("\r\n", "\n").strip("\n"))
        self.detail.place.get_vadjustment().set_value(0)
        self.lay()
        buttons = self.row.get_children()
        if self.silent or not self.calling:
            self.tell_reader(f"{words(q.get('text'))} {', '.join(button.text for button in buttons)}\n{words(q.get('detail'))}")
        if self.writing and self.window.get_focus() is self.field:
            return                                      # or the next letter of whoever is writing would press an answer
        self.aims = next((button for button in buttons if button.on), buttons[0] if buttons else self.field)
        # A screen reader says at once what has the keyboard, into the question that is read aloud.
        if self.silent or not self.calling or not reads():
            self.aim()

    def aim(self):
        part, self.aims = self.aims, None
        if part and self.question:
            self.window.set_focus(part)

    def unask(self):
        if self.question:
            self.question = self.aims = None
            if not self.calling:
                self.changed = time.monotonic()         # the large button comes to the place of the answers
            self.lay()

    # What the owner does -------------------------------------------------------------------------------------------------------

    def too_soon(self):
        return time.monotonic() - self.changed < SETTLED

    def do(self, what):
        """It is told, and the button waits until the window is told what came of it."""
        if what and self.here and not self.too_soon():
            stop = self.halt if self.halt in self.placed else self.stop
            self.waits = {"begin": self.large, "write": self.instead, "end": self.end}.get(what, stop)
            self.waits.set_sensitive(False)
            tell(what)

    def turn_mute(self):
        if self.calling and not self.too_soon():
            self.muted = not self.muted
            if not self.muted and self.state == "muted":
                self.state = "listening"
            self.lay()
            tell("mute" if self.muted else "unmute")

    def write_instead(self):
        self.writes = True
        self.do("write")

    def typing(self):
        """Nobody is hurried while they write."""
        if self.calling and self.field.get_text() and time.monotonic() - self.typed > 3:
            self.typed = time.monotonic()
            tell("typing")

    def newest(self):
        """The strip has no room for the conversation. What was just said stands above it for as long as it takes to read."""
        last = self.lines[-1] if self.lines and self.small and self.calling and not self.question and not self.unused() else None
        if not last or last[1] != "air" or last[3] not in ("", "note"):
            return ""
        text = last[2].strip()
        seen = text in self.current() or self.request and text in self.tells
        return "" if seen or time.monotonic() - self.came > max(8, min(60, len(text) / 12)) else text

    def unused(self):
        """What was heard last and not used, as long as it is worth a question."""
        last = self.lines[-1] if self.lines and self.calling and not self.question else None
        return last if last and last[3] == "unused" and time.monotonic() - self.came < DOUBTED else None

    def meant(self):
        """“That was for you.”"""
        if last := self.unused():
            self.lines.remove(last)
            self.lay()
            tell("meant", last[2])

    def most(self):
        """How much larger than usual the window can be on this monitor, in tenths."""
        return max(1, min(LARGEST, math.floor(10 * self.fits() / self.board.scale() + 0.001) / 10))

    def fits(self):
        return min(self.work[3] / (LEAST + 2 * RIM), self.work[2] / (WIDE + 2 * RIM))

    def enlarge(self, step):
        """One step up or down, 0: the usual size. It goes back over the same sizes, also from the end, which is where the monitor ends."""
        most = self.most()
        steps = (min(self.larger, most) - 1) / 0.2
        steps = math.floor(steps + 1.001) if step > 0 else math.ceil(steps - 1.001) if step < 0 else 0
        self.larger = round(max(1, min(most, 1 + 0.2 * steps)), 1)
        self.lay()

    def step(self, button, step):
        x, y = self.mouse()
        left, top = self.window.get_position()
        a, b, wide, tall = self.where[button]
        if 0 <= x - left - a < wide and 0 <= y - top - b < tall:                    # and not the keyboard
            self.pressed, self.away = (button, x, y, (x - left - a) / wide, (y - top - b) / tall), False
            if not self.leaving:
                self.leaving = GLib.timeout_add(240, self.let)
        self.enlarge(step)

    def let(self):
        """The mouse goes away from A− and A+, so the window needs to stay around it no more. First it comes back wholly onto the monitor, and to
        its own place only when the mouse has left it: nothing runs away from a hand that is on its way to another button."""
        if self.pressed:
            (x, y), (left, top) = self.mouse(), self.window.get_position()
            on = lambda a, b, wide, tall: 0 <= x - left - a < wide and 0 <= y - top - b < tall
            if on(0, 0, *self.size) if self.away else any(on(*self.where[button]) for button in (self.smaller, self.bigger)):
                return True
            if self.away or not on(0, 0, *self.size):
                self.pressed = None
            self.away = True
            self.lay()
            if self.pressed:
                return True
        self.leaving = 0
        return False

    def earlier(self, step):
        """What was asked for before comes back into the field."""
        if not self.older:
            self.draft = self.field.get_text()              # what was being written comes back below the newest one
        self.older = max(0, min(len(self.sent), self.older + step))
        self.field.set_text(self.sent[-self.older] if self.older else self.draft)
        self.field.set_position(-1)

    def turn_field(self):
        if self.writing:
            return self.leave_field()
        self.writing, self.older = True, 0
        self.lay()
        self.to_front()
        self.window.set_focus(self.field)

    def answer(self, value):
        """False when it came too soon to be one."""
        if not self.question or time.monotonic() - self.asked_at < REST:
            return False
        number = int(self.question.get("number") or 0)
        self.unask()
        tell("answered", value, number)
        return True

    def send(self):
        text = self.field.get_text().strip()
        if not text:
            return
        if self.question and not self.options:
            if self.answer(text):
                self.field.set_text("")
            return
        self.field.set_text("")
        self.leave_field()
        tell("written", text)

    def leave_field(self):
        self.writing = False
        self.lay()
        self.window.set_focus(self.stage)

    def key(self, _, event):
        held, key = event.hardware_keycode in self.held, event.keyval       # it goes on being held down
        self.held.add(event.hardware_keycode)
        if event.state & Gtk.accelerator_get_default_mod_mask() & ~Gdk.ModifierType.SHIFT_MASK == Gdk.ModifierType.CONTROL_MASK and key in LETTERS:
            self.enlarge(LETTERS[key])
            return True
        if self.window.get_focus() is self.field:
            if key in (Gdk.KEY_Up, Gdk.KEY_Down) and not self.question:
                self.earlier(1 if key == Gdk.KEY_Up else -1)
                return True
            if key != Gdk.KEY_Escape:
                return False                # Enter comes from the field itself, once an input method has seen it
            if not self.field.im_context_filter_keypress(event):
                self.leave_field()
            return True
        if event.state & Gtk.accelerator_get_default_mod_mask() or key not in (*ENTER, Gdk.KEY_space, Gdk.KEY_m, Gdk.KEY_M, Gdk.KEY_Escape):
            return False
        if held:
            return True
        if key in (Gdk.KEY_m, Gdk.KEY_M):
            self.turn_mute()
            return self.calling
        if key == Gdk.KEY_Escape:
            if self.calling and self.stops:
                self.do("stop")
            return self.calling
        focus = self.window.get_focus()
        if key in ENTER and self.calling and not self.question and not self.small and focus in (None, self.stage):
            self.turn_field()
            return True
        if self.large in self.placed and self.large.get_sensitive() and focus in (None, self.large, self.stage):
            self.do("begin")
            return True
        return False

    def close(self):
        """Its owner closes it."""
        if self.here:
            self.here = self.calling = False
            self.question = None
            self.count_on()
            self.stage.rest()
            self.ear.take("")
            self.board.panes.discard(self)
            if self.choice:
                self.choice.popdown()
            self.window.hide()
            tell("closed")

    def make_small(self):
        self.small, self.unfolded = True, False
        self.lay()

    def unfold(self, at):
        self.small, self.unfolded = False, True
        self.lay()
        self.to_front(at)

    def to_front(self, at=0):
        self.window.present_with_time(at or here().now())

    def insist(self):
        """Some window managers do not give the keyboard to a new window at once."""
        if self.here and not self.small and self.board.screen.get_active_window() != self.window.get_window():
            self.to_front()
        return False

    def realized(self, window):
        """The strip does not take the keyboard, so GTK keeps quiet when Alt+Tab gives it to it. Then it should become large."""
        try:
            gdk = ctypes.CDLL("libgdk-3.so.0")
            gdk.gdk_window_add_filter.argtypes = ctypes.c_void_p, FILTER, ctypes.c_void_p
            gdk.gdk_window_add_filter(hash(window.get_window()), self.filter, None)
        except (OSError, AttributeError) as error:
            log(f"call: {error}")

    def offered(self, event, *_):
        """The window manager also offers the keyboard when the strip is pressed, but then the mouse is over it."""
        message = event.contents.message
        if self.small and message.type == 33 and message.data[0] == here().atom("WM_TAKE_FOCUS") and not self.covers(*self.mouse()):
            GLib.idle_add(self.unfold, message.data[1])
        return 0

    # Its place -----------------------------------------------------------------------------------------------------------------

    def mouse(self):
        return tuple(self.board.display.get_default_seat().get_pointer().get_position()[1:])

    def covers(self, x, y):
        left, top = self.window.get_position()
        return left <= x < left + self.size[0] and top <= y < top + self.size[1]

    def press(self, _, event):
        if event.button == 1 and event.type == Gdk.EventType.BUTTON_PRESS:
            self.grabbed, self.moved = (event.x_root, event.y_root, *self.window.get_position()), False
        return True

    def pull(self, _, event):
        if self.grabbed:
            x, y, left, top = self.grabbed
            if self.moved or self.window.drag_check_threshold(int(x), int(y), int(event.x_root), int(event.y_root)):
                left, top, self.moved = round(left + event.x_root - x), round(top + event.y_root - y), True
                self.pressed = None
                self.places[self.small] = left + self.size[0], top + self.size[1]       # at once: what is heard meanwhile lays the window anew
                self.window.move(left, top)
        return True

    def release(self, _, event):
        if event.button == 1 and self.grabbed:
            self.grabbed = None
            if self.moved:
                self.lay()
            elif self.small:
                self.unfold(event.time)
        return True

    @staticmethod
    def memory():
        """Beside what store.py keeps."""
        share = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        return os.path.join(os.environ.get("LAL_AIR_HOME") or os.path.join(share, "lal-air"), "desk", "call-place.txt")

    def remembered(self, again):
        try:
            with open(self.memory(), encoding="utf-8") as file:
                kept = [[int(number) for number in line.split()] for line in file]
            for which, x, y in kept:
                if which < 2:
                    self.places[which] = x, y
                elif which == 3:
                    self.larger = max(1, min(LARGEST, x / 100))
                elif again:
                    self.small, self.unfolded = bool(x), bool(y)
        except (OSError, ValueError):
            pass

    def remember(self):
        kept = [(2, int(self.small), int(self.unfolded)), *((i, *place) for i, place in enumerate(self.places) if place)]
        kept += [(3, round(100 * self.larger), 0)] if self.larger > 1 else []
        if kept != self.kept:
            self.kept, path = kept, self.memory()
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as file:
                    file.writelines(f"{which} {x} {y}\n" for which, x, y in kept)
            except OSError as error:
                log(f"call: {error}")

    def step_aside(self, x, y):
        """Returns when a press at this place reaches what lies behind."""
        if not self.covers(x, y):
            return
        if self.apart:
            GLib.source_remove(self.apart)
        self.apart = GLib.timeout_add(round(ASIDE * 1000), self.step_back)
        if self.hollow:
            return
        before, end, self.hollow = here().at_place(x, y), time.monotonic() + 0.25, True
        self.window.input_shape_combine_region(cairo.Region())
        self.window.get_window().set_opacity(THROUGH)
        self.board.display.sync()
        while before and here().at_place(x, y) == before and time.monotonic() < end:
            time.sleep(0.005)               # the window manager has a frame around it, which has to let presses through as well

    def take_presses(self):
        if self.hollow:
            self.hollow = False
            self.window.input_shape_combine_region(None)

    def step_back(self):
        self.apart = 0
        self.take_presses()
        self.window.get_window().set_opacity(1)
        return False

    # While a picture of the screen is taken, it cannot be seen. Only works with a compositor.

    def seen(self):
        return self.window.get_visible()

    def spots(self):
        """Pixels that have a colour of their own as long as it is there."""
        left, top = self.window.get_position()
        found = []
        for part, across, down, colour in ((self.end, 0.5, 0.12, "end"), (self.large, 0.1, 0.5, "fill"), (self.stage, 0.5, 0.27, "sky"),
                                           (self.stage, 0.5, 0.32, "fill")):            # the peak of the logo
            if part in self.placed:
                at = part.get_allocation()
                found.append((0, left + at.x + round(at.width * across), top + at.y + round(at.height * down),
                              tuple(round(255 * value) for value in self.look.colours[colour])))
        return found

    def leave(self):
        self.window.get_window().set_opacity(0)

    def back(self):
        self.window.get_window().set_opacity(THROUGH if self.apart else 1)

    # How it looks --------------------------------------------------------------------------------------------------------------

    def word(self, which):
        return self.words.get(which, "")

    def put(self, part, x, y, wide, tall):
        """Everything that is not put anywhere is not seen. A part that is hidden does not hear of a new size from GTK, so it is shown first."""
        part.show()
        self.sheet.move(part, x, y)
        self.where[part] = x, y, wide, tall
        part.set_size_request(wide, tall)
        self.placed.add(part)

    def write(self, part, text, size, x, y, wide, bold=False, ink="ink", middle=False, most=9999):
        """A text at this place. Returns where it ends."""
        row = self.look.row(size)[0]
        tall = min(most // row * row, self.look.tall(text, size, wide, bold))
        part.write(text, size, bold, ink, middle, False)
        self.put(part, x, y, wide, tall)
        return y + tall

    def lay(self):
        if not self.here:
            return
        self.remember()
        look, stage, state = self.look, self.stage, self.state
        corner = self.places[self.small] or self.places[0] or self.first
        area = self.board.display.get_monitor_at_point(corner[0] - 1, corner[1] - 1).get_workarea()
        self.work = area.x, area.y, area.width, area.height
        # On a small screen it is smaller than the owner wants texts to be.
        look.fit(min(self.board.scale() * self.larger, self.fits()))
        if self.small:
            self.pressed = None
        self.placed, self.progress = set(), None
        look.colours["ground"] = self.ground()
        self.open_ = self.calling and not self.muted and state not in ("trouble", "changing")
        stage.show_state(self.mood(), "" if self.question else self.phase, self.at, self.of, self.share)
        stage.get_accessible().set_name(self.word("open" if self.open_ else "shut"))
        stage.get_accessible().set_description(self.headline())
        for button in (self.fold, self.shut, self.mute, self.write_, self.stop, self.end):
            button.set_can_focus(not self.small)
            button.size = 11 if self.small else 12
        self.mute.on, self.mute.sign = self.muted, "shut" if self.muted else "open"
        self.mute.call(self.word("unmute" if self.muted else "mute"))
        self.mute.set_tooltip_text(self.mute.text + " (M)")
        # The one that can do nothing is dimmed. If it had the keyboard, that goes to the other one.
        up, down = self.larger < self.most(), 1 < self.larger and self.most() > 1
        for button, works, other in ((self.bigger, up, self.smaller if down else self.stage), (self.smaller, down, self.bigger if up else self.stage)):
            if works:
                button.set_sensitive(True)
            elif self.window.get_focus() is button:
                other.set_sensitive(True)
                self.window.set_focus(other)
        self.bigger.set_sensitive(up)
        self.smaller.set_sensitive(down)
        for button, works in ((self.end, True), (self.halt, True), (self.large, state != "loading"), (self.instead, True), (self.stop, self.stops)):
            button.set_sensitive(works and button is not self.waits or button is self.stop and bool(self.question and self.calling))
        tall = self.lay_strip() if self.small else self.lay_window()
        for part in self.parts:
            part.set_visible(part in self.placed)
            part.queue_draw()
        # The strip leaves the keyboard to the program that is worked in, unless something is to be written here.
        self.window.set_accept_focus(not self.small or self.field in self.placed)
        if self.large in self.placed and self.large.get_sensitive() and not self.window.get_focus():
            self.window.set_focus(self.large)
        self.go_to(look.px(WIDE), tall, corner if self.places[self.small] else None)
        self.count_on()

    def go_to(self, wide, tall, corner):
        """To this size, with its lower right corner where it was put or in the corner of the screen."""
        left, top, width, height = self.work
        rim = self.look.px(RIM)
        x, y = corner or (left + width - rim, top + height - rim)
        place = x - wide, y - tall
        if self.pressed:
            button, x, y, across, down = self.pressed
            a, b, c, d = self.where[button]
            place = round(x - a - across * c), round(y - b - down * d)
        if not self.pressed or self.away:
            place = max(left, min(place[0], left + width - wide)), max(top, min(place[1], top + height - tall))
        if self.size != (wide, tall):
            self.size, self.grabbed = (wide, tall), None        # a hand that is dragging it had hold of another form
        if self.window.get_visible():
            if (self.window.get_position(), self.window.get_size()) != (place, self.size) and not self.grabbed:
                if self.window.get_size() != self.size and not self.waiting:
                    # Nothing is painted before the window manager has made it as large as that, or a strip would be seen in the large window.
                    self.waiting = GLib.timeout_add(100, self.go_on)
                    self.window.get_window().freeze_updates()
                self.window.get_window().move_resize(*place, wide, tall)        # both at once, or it would be seen at a wrong place
        else:
            self.window.move(*place)
            self.window.resize(wide, tall)
        self.window.queue_draw()

    def go_on(self):
        if self.waiting:
            GLib.source_remove(self.waiting)
            self.waiting = 0
            self.window.get_window().thaw_updates()
        return False

    def mood(self):
        """What the picture shows in its middle. What the owner has to know at once comes first."""
        state = self.state
        if state == "trouble":
            return "trouble"
        if self.question and self.calling:
            return "ask"
        if not self.calling:
            return {"loading": "load", "ended": "over"}.get(state, "rest")
        if state == "hearing":
            return "hear"
        if self.phase in ("done", "failed"):
            return self.phase
        if state in ("speaking", "changing"):
            return "speak" if state == "speaking" else "load"
        return "pause" if self.phase == "paused" else "mute" if self.muted else "listen"

    def ground(self):
        """A pale colour under everything, which is seen without looking: white while it only listens, blue at work, green when it is nearly or quite
        done, yellow for a question and red when something went wrong."""
        mood = self.mood()
        if self.look.strong:
            return self.look.colours["back"]
        return coloured("#fdf0e0" if mood == "ask" else "#fde9e7" if mood in ("failed", "trouble") else "#ddf3db" if mood == "done"
                        else "#f0f7dc" if self.phase == "nearly" else "#fcf9df" if self.phase else LIGHT["back"])

    def headline(self):
        """The state in one or two words."""
        mood = self.mood()
        if mood in ("ask", "done", "failed", "hear"):
            return self.word({"ask": "asks", "done": "finished", "hear": "hearing"}.get(mood, mood))
        if mood in ("trouble", "load", "speak") or not self.calling:
            return self.word(self.state)
        if self.unclear():
            return self.word("long" if self.seconds() >= SLOW else "thinking")
        return self.word(self.phase or ("muted" if self.muted else self.state))

    def seconds(self):
        return int(self.worked + (0 if self.phase in ("done", "failed") else time.monotonic() - self.working))

    def unclear(self):
        """The request was heard, and nobody knows yet what the first step is. Until then its words are what there is to see."""
        return bool(self.request and not self.marks and not self.doing and self.phase in ("thinking", "working"))

    def nears(self):
        """What is known about how it goes, beyond that it thinks."""
        return "" if self.tells.strip(" .…") == self.word("thinking") else self.tells

    def head_ink(self):
        mood = self.mood()
        if self.look.strong or mood == "ask":
            return "ask" if mood == "ask" else "ink"
        if mood in ("failed", "trouble"):
            return "bad"
        if mood == "done" or self.phase == "nearly" and mood not in ("hear", "speak"):
            return "good"
        return "accent" if self.open_ or self.phase else "soft"

    def beside(self, brief):
        """“Step 2 of 3 · 0:14 · still listening”"""
        if not self.phase:
            return ""
        ended = self.phase in ("done", "failed")
        passed = self.seconds()
        parts = [f"{passed // 60}:{passed % 60:02}"]
        if self.of > 1 and not ended:
            parts.insert(0, self.word("part" if brief else "step").replace("{at}", str(self.at)).replace("{of}", str(self.of)))
        if self.muted:
            parts.append(self.word("off"))
        elif not brief and self.mood() == "listen":
            parts.append(self.word("still"))
        return " · ".join(parts)

    def present(self):
        """The words that are heard, said or wrong right now. What is done stands in the list of the steps."""
        if not self.phase:
            return self.doing if self.state == "working" and self.doing else self.word("deaf") if self.muted and not self.caption else self.caption
        return self.caption if self.state in ("hearing", "speaking", "trouble") or self.phase == "paused" else ""

    def current(self):
        """What it is doing, in one sentence for the strip."""
        if self.present() or self.phase in ("done", "failed"):
            return self.present() or self.tells
        if "now" in self.marks:
            return self.deeds[self.marks.index("now")]
        return f"“{self.request}”" if self.unclear() else self.doing or self.tells

    def passed(self):
        passed = int(time.monotonic() - self.began)
        return (f"{passed // 3600}:" if passed >= 3600 else "") + f"{passed // 60 % 60:02}:{passed % 60:02}"

    def count(self):
        self.time.write(self.passed())
        if self.request and not self.question:
            if self.small:
                self.head.write(f"{self.headline()} · {self.beside(True)}")
            elif self.more in self.placed:
                self.more.write(self.beside(False))
                self.head.write(self.headline())
        if self.mine in self.placed and not self.unused() or self.latest in self.placed and not self.newest():
            self.lay()
        if self.aims and not self.read and time.monotonic() - self.asked_at > 4:
            self.aim()                          # nobody reads it aloud
        return True

    def count_on(self):
        """The seconds are counted during a call, and nothing else of the window has a clock."""
        if self.second and not self.calling:
            GLib.source_remove(self.second)
            self.second = 0
        elif self.calling and not self.second:
            self.second = GLib.timeout_add(1000, self.count)

    def lay_strip(self):
        """While it works the strip has a second row above the first, so its buttons stay where they are. The upper one says what it is doing, the
        lower one what was asked for and what is done already."""
        px, look = self.look.px, self.look
        top = self.lay_question(px(20), px(16), px(WIDE - 40), self.work[3] - px(STRIP + 2 * RIM), False) + px(4) if self.question else 0
        above = self.lay_unused(px(16), px(8), px(WIDE - 32)) if self.unused() else 0
        if text := self.newest():
            most = min(8 * look.row(15)[0], self.work[3] - px(2 * STRIP + 2 * RIM + 20))
            above = self.write(self.latest, text, 15, px(20), px(14), px(WIDE - 40), most=most) + px(4)
        top = above or top
        if self.request and not self.question:
            top = above + px(STRIP)
            self.put(self.stage, px(12), above + px(10), px(58), px(58))
            x, wide, text, row, line = px(82), px(WIDE - 82 - 16), self.current(), look.row(12.5)[0], look.row(15)[0]
            tall = min(2 * line, look.tall(text, 15, wide, True)) if text else 0
            y = above + max(px(6), (px(STRIP + 4) - row - px(1) - tall) // 2)
            y = self.write(self.head, f"{self.headline()} · {self.beside(True)}", 12.5, x, y, wide, True, self.head_ink(), most=row) + px(1)
            if text:
                self.now.tail = self.state == "hearing"
                self.write(self.now, text, 15, x, y, wide, True, most=2 * line)
            room = px(STRIP) - px(10)
            high = self.fill_steps(True, px(210), room)
            self.steps.boxed = False
            self.put(self.steps, px(14), top + max(0, (room - high) // 2), px(210), min(high, room))
        else:
            self.put(self.stage, px(12), top + px(11), px(50), px(50))
            text, self.now.tail = "" if self.question else self.present(), True
            self.now.write(text or self.headline(), 14, not text, "ink" if text else self.head_ink(), False, True)
            three = 3 * look.row(14)[0]
            self.put(self.now, px(72), top + (px(STRIP) - three) // 2, px(152), three)
        for button, left, right in ((self.mute, 230, 284), (self.stop, 284, 338), (self.end, 338, 392)):
            self.put(button, px(left), top + px(9), px(right) - px(left), px(54))
        return top + px(STRIP)

    def lay_unused(self, x, y, wide):
        """What was heard and not used, and a button that says it was meant. Returns where it ends."""
        px, look = self.look.px, self.look
        button, tall, row = look.long(self.mine.text, 13) + px(28), px(30), look.row(13)[0]
        text = self.word("unused").replace("{what}", f"“{self.unused()[2]}”")
        self.write(self.missed, text, 13, x, y + (tall - row) // 2, wide - button - px(8), ink="soft", most=row)
        self.put(self.mine, x + wide - button, y, button, tall)
        return y + tall

    def fill_steps(self, brief, wide, room):
        """The request and its steps, as many of them as there is room for. Returns how high that is."""
        steps, marks, deeds, px, ended = self.steps, self.marks, self.deeds, self.look.px, self.phase in ("done", "failed")
        over = next((i for i, mark in enumerate(marks) if mark in ("now", "next")), len(marks))
        here = marks.index("now") if "now" in marks and not ended else None
        rest = deeds[over + (here is not None):]
        before, after, small = min(over, 2 if brief else 5), 0 if brief else min(len(rest), 4), 12.5 if brief else 14
        while True:
            steps.begin(px(16 if brief else 22), 0 if brief else px(12), px(1 if brief else 5))
            hidden, later = over - before, len(rest) - after
            if not self.unclear():
                steps.add("", f"“{self.request}”", small, False, "soft", max(1, 3 - before - bool(self.then)) if brief else 2)
            elif not brief:
                steps.add("", f"“{self.request}”", 18, True, "ink", 4)
            if hidden and not brief:
                steps.add("" if "failed" in marks[:hidden] else "done", self.word("earlier").replace("{count}", str(hidden)), small, False, "soft", 1)
            for mark, deed in zip(marks[hidden:over], deeds[hidden:over]):
                steps.add(mark, deed, small, False, "soft", 1)
            if not brief:
                if here is not None:
                    steps.add("now", deeds[here], 15, True, "ink", 3)
                elif self.unclear():
                    steps.add("now", self.nears(), small, False, "soft", 2)
                else:
                    steps.add("" if ended else "now", self.tells, 15, True, "ink", 4 if ended else 2)
                for deed in rest[:after]:
                    steps.add("next", deed, small, False, "soft", 1)
                if later:
                    steps.add("next", self.word("later").replace("{count}", str(later)), small, False, "soft", 1)
            elif self.unclear():
                steps.add("now", self.nears(), small, False, "soft", 2)
            if self.then:
                steps.add("", self.word("then").replace("{what}", f"“{self.then}”"), small, False, "soft", 1)
            tall = steps.tall(wide)
            if tall <= room or not before and not after:
                return tall
            if after > 1 or not before:
                after -= 1
            else:
                before -= 1

    def lay_window(self):
        px, state = self.look.px, self.state
        tall, left = min(px(HIGH), self.work[3] - 2 * px(RIM)), px(28)
        if self.pressed:                    # around the mouse it is a little lower rather than below the end of the monitor
            _, _, y, _, down = self.pressed
            tall = max(px(LEAST), min(tall, self.work[1] + self.work[3] - y + px(11) + int(down * px(26))))
        wide, name = px(WIDE) - 2 * left, self.look.long("LAL Air", 14, True) + px(8)
        self.put(self.mark, px(15), px(12), px(26), px(22))
        self.write(self.name, "LAL Air", 14, px(46), px(14), name, bold=True)
        self.put(self.shut, px(WIDE - 44), px(8), px(36), px(32))
        right = WIDE - (80 if self.calling else 44)
        self.put(self.bigger, px(right - 40), px(11), px(38), px(26))
        self.put(self.smaller, px(right - 79), px(11), px(38), px(26))
        self.put(self.log, px(right - 116), px(8), px(36), px(32))
        self.put(self.gear, px(right - 154), px(8), px(36), px(32))
        self.now.tail = True
        if self.calling:
            at = px(52) + name
            self.write(self.time, self.passed(), 14, at, px(14), min(px(80), px(right - 156) - at), ink="soft")
            self.put(self.fold, px(WIDE - 44) - px(36), px(8), px(36), px(32))
        if self.question and self.calling:
            self.put(self.stage, px(20), px(44), px(54), px(54))
            self.write(self.head, self.headline(), 16, px(86), px(60), px(290), bold=True, ink=self.head_ink())
            self.lay_question(px(24), px(108), px(WIDE - 48), tall - px(98), False)
            self.lay_buttons(tall)
            return tall
        big = 116 if tall >= px(500) else 84                    # on a low screen the picture makes place for the words
        self.put(self.stage, px((WIDE - big) / 2), px(44), px(big), px(big))
        if self.question:
            self.lay_question(left, px(196), wide, tall - px(46), True)
            return tall
        if self.calling:
            y = self.write(self.head, self.headline(), 17, 0, px(44 + big + 6), px(WIDE), bold=True, ink=self.head_ink(), middle=True)
            if self.phase:
                y = self.write(self.more, self.beside(False), 13, 0, y + px(1), px(WIDE), ink="soft", middle=True)
            y, low = y + px(10), tall - px(98)
            if self.writing:
                low -= px(48)
                self.put(self.field, left, low + px(4), wide, px(40))
            if self.unused():
                low -= px(40)
                self.lay_unused(left, low + px(6), wide)
            if self.request:
                most = low - y - (px(60) if self.present() else 0)                  # what is heard needs its place, too
                high = min(self.fill_steps(False, px(WIDE - 32), most), most)
                self.steps.boxed = True
                self.put(self.steps, px(16), y, px(WIDE - 32), high)
                y += high + px(8)
            self.lay_talk(left, y, wide, low, False)
            self.lay_buttons(tall)
            return tall
        y = self.write(self.head, self.word(state), 24, px(20), px(188), px(WIDE - 40), bold=True, middle=True) + px(6)
        below = tall - px(106)
        self.large.sign = "again" if state == "trouble" else "call"
        self.large.call(self.word({"trouble": "retry", "ended": "again"}.get(state, "start")))
        if self.share is None:
            self.put(self.large, left, below, wide, px(60))
            if state != "loading":
                width = self.look.long(self.instead.text, 13) + px(24)
                self.put(self.instead, (px(WIDE) - width) // 2, below + px(61 if self.shortcut else 66), width, px(22 if self.shortcut else 30))
        if state == "ready":
            y = self.write(self.body, self.word("can"), 15, left, y, wide, ink="soft", middle=True) + px(12)
            if self.look.tall(self.word("example"), 15, wide) <= below - y - px(48):
                y = self.write(self.asked, self.word("example"), 15, left, y, wide, middle=True) + px(12)
            self.write(self.more, self.caption or self.word("language"), 12.5, left, y, wide, ink="soft", middle=True, most=below - y)
            if self.shortcut:
                self.write(self.foot, self.word("keys").replace("{keys}", self.shortcut), 12.5, px(10), tall - px(21), px(WIDE - 20), ink="soft",
                           middle=True, most=px(21))
        elif state == "ended":
            y = self.write(self.body, self.word("lasted").replace("{time}", self.long_ago()), 15, left, y, wide, ink="soft", middle=True) + px(10)
            if self.caption:
                y = self.write(self.more, self.caption, 15, left, y, wide, middle=True, most=px(84)) + px(10)
            self.lay_talk(left, y, wide, below - px(14), True)
        elif self.caption:
            y = self.write(self.body, self.caption, 15, left, y, wide, ink="ink" if state == "trouble" else "soft", middle=True,
                           most=below - y - px(8)) + px(16)
            if self.share is not None:
                self.progress = left + px(28), y, wide - px(56), px(6)
                self.put(self.halt, (px(WIDE) - px(110)) // 2, y + px(24), px(110), px(38))
        return tall

    def long_ago(self):
        """“4 min 12 s”"""
        all_ = int(self.lasted + 0.001)
        return f"{all_ // 3600} h {all_ // 60 % 60} min" if all_ >= 3600 else f"{all_ // 60} min {all_ % 60} s" if all_ >= 60 else f"{all_} s"

    def lay_buttons(self, tall):
        px = self.look.px
        for i, button in enumerate((self.mute, self.write_, self.stop, self.end)):
            self.put(button, px(WIDE) // 2 + (i - 2) * px(84), tall - px(86), px(84), px(72))

    def lay_talk(self, x, y, wide, low, over):
        """The conversation from the bottom upwards, with what is being said now below it in large letters. After a call: what was done."""
        look, px, text, lines = self.look, self.look.px, "" if over else self.present(), []
        for line in self.lines:
            if line[3] == "unused":
                lines += [] if line is self.unused() else [(line[1], self.word("unused").replace("{what}", f"“{line[2]}”"), "note")]
            else:
                lines.append(tuple(line[1:]))
        if text:
            size = 16 if self.state == "trouble" or look.tall(text, 20, wide) > 5 * look.row(20)[0] else 20
            end = self.write(self.now, text, size, x, 0, wide, most=min(low - y, 6 * look.row(size)[0]))
            low -= end
            self.sheet.move(self.now, x, low)
            low -= px(2)
            if lines and text in lines[-1][1]:          # the sentence that is being said is already there in large letters
                lines.pop()
        if self.request and not over:                   # and the request that is being done above, with how it ended
            mine = next((i for i in reversed(range(len(lines))) if lines[i][0] == "you" and self.request.startswith(lines[i][1])), None)
            ended = ("done", "failed") if self.phase in ("done", "failed") else ()
            lines = [line for i, line in enumerate(lines) if mine is None or i != mine and not (i > mine and line[2] in ended)]
        done = [line for line in lines if line[2] in MARKS]
        if over and done:
            y, lines = self.write(self.asked, self.word("done"), 15, x, y, wide, ink="soft"), done
        if not lines:
            if not over and not text and self.state == "listening" and not self.request:
                self.write(self.body, self.word("example"), 16, x, y + px(20), wide, middle=True, most=low - y - px(20))
            return
        if low - y < 2 * look.row(15)[0]:
            return
        talk = self.talk
        talk.looked_at()
        talk.from_top = over
        talk.fill(lines)
        whole = sum(talk.tall(line, wide) + px(8) for line in lines)
        room = min(whole, talk.fits(lines, wide, low - y))
        talk.bar(whole > room)
        talk.view.set_right_margin(px(20) - px(BAR) - 1 if whole > room else 0)     # beside the bar the rows are as long as without it
        self.put(talk.place, x, y if over else low - room, wide + (px(20) if whole > room else 1), room)     # 1: a view keeps that for its caret

    def lay_question(self, x, y, wide, low, alone):
        """The question, all of what it is about, and the answers. Returns where they end."""
        look, px, buttons = self.look, self.look.px, self.row.get_children()
        detail = self.detail.buffer.get_text(*self.detail.buffer.get_bounds(), False)
        gap, tall, count = px(10), px(44), len(buttons)
        own = self.writing and self.calling and not self.small and count        # the answer is written instead of pressed
        low -= px(48) if own else 0
        each = (wide - (count - 1) * gap) // max(1, count)
        beside = all(look.long(button.text, 15, True) + px(32) <= each for button in buttons)
        needs, hint = tall if beside else count * (tall + px(6)), px(24) if self.calling and self.state != "changing" else 0
        most = low - y - hint - px(14)
        room = min(needs, most * 2 // 5 if detail.strip() else most * 2 // 3)
        most -= room
        if self.request and self.calling:               # what it is about: the owner may have looked elsewhere for a while
            y = self.write(self.about, f"“{self.request}”", 12.5, x, y, wide, ink="soft", middle=alone, most=look.row(12.5)[0]) + px(4)
        y = self.write(self.asked, words(self.question.get("text")), 16 if alone else 17, x, y, wide, bold=not alone, middle=alone,
                       most=most // 2 if detail.strip() else most) + px(12)
        if detail.strip():
            pad = px(10)
            whole, free = look.tall(detail, 14, wide - 2 * pad - 1) + 2, max(px(20), low - hint - room - px(14) - y - 2 * pad)
            between = look.row(14)[1]
            self.detail.view.set_pixels_above_lines(between // 2)
            self.detail.view.set_pixels_below_lines(between - between // 2)
            self.detail.view.set_pixels_inside_wrap(between)
            self.detail.bar(whole > free)
            self.put(self.under, x, y, wide, min(whole, free) + 2 * pad)
            y += min(whole, free) + 2 * pad + px(14)
        if not buttons:
            self.put(self.field, x, y, wide, px(40))
            y += px(44)
        else:
            full, at = wide - (px(BAR) + px(4) if needs > room else 0), 0
            for button in buttons:
                self.row.move(button, *((at, 0) if beside else (0, at)))
                button.set_size_request(each if beside else full, tall)
                at += each + gap if beside else tall + px(6)
            self.answers.set_policy(Gtk.PolicyType.EXTERNAL, Gtk.PolicyType.AUTOMATIC if needs > room else Gtk.PolicyType.EXTERNAL)
            y = max(y, low - room) if alone else y
            self.put(self.answers, x, y, wide, room)
            y += room + px(4)
        if own:
            self.put(self.field, x, y, wide, px(40))
            y += px(48)
        return self.write(self.more, self.word("say it"), 12.5, x, y, wide, ink="soft", middle=True) + px(4) if hint else y

    def paint(self, window, pen):
        """What lies under the parts: the paper with its edge, and how far a download has come."""
        look, (wide, tall), round_ = self.look, self.size, self.board.see_through()
        if round_:
            pen.set_operator(cairo.OPERATOR_SOURCE)
            pen.set_source_rgba(0, 0, 0, 0)
            pen.paint()
            pen.set_operator(cairo.OPERATOR_OVER)
        for colour, act in (("ground", pen.fill), ("edge", pen.stroke)):
            box(pen, 0.5, 0.5, wide - 1, tall - 1, look.px(8) if round_ else 0)
            pen.set_source_rgba(*look.colours[colour], 1)
            pen.set_line_width(1)
            act()
        if self.progress:
            x, y, w, h = self.progress
            for colour, part in (("edge", w), ("fill", max(h, w * self.share))):
                box(pen, x, y, part, h, h)
                pen.set_source_rgba(*look.colours[colour], 1)
                pen.fill()
        return False

    def hint(self, field, pen):
        """What the field is for stands in it until something is written. That of GTK disappears as soon as the field has the keyboard."""
        if not field.get_text():
            look = self.look
            layout = look.lay(self.word("write here"), 15, wide=field.get_allocated_width() - look.px(28), cut=Pango.EllipsizeMode.END)
            look.show(pen, layout, 15, look.px(16), (field.get_allocated_height() - look.high(layout, 15)) / 2, look.colours["soft"])
        return False

    def announce(self):
        """What a screen reader says by itself: only what LAL Air does not say aloud, or everything would be heard twice."""
        state, fresh = self.state, ""
        if self.phase == "done":
            fresh = f"{self.word('finished')}. {'' if self.tells in self.heard else self.tells}".strip()
        elif state == "working" and self.doing:
            fresh = self.doing
        elif state == "trouble" or state == "loading" and self.share is None:
            fresh = f"{self.word(state)}. {self.caption}".strip()
        elif state in ("ready", "muted", "ended"):
            fresh = self.word(state)
        elif self.unclear():
            fresh = self.word("thinking")
        elif state == "listening" and self.caption and not self.phase:
            fresh = self.caption                # that it waits for its name
        elif self.muted:
            return
        if fresh != self.told_:
            self.told_ = fresh                  # when there is none, the same news is told again next time
            if self.phase in ("", "thinking") and state != "speaking":
                self.heard = ""
            self.tell_reader(fresh)
        self.pass_on()

    def tell_reader(self, text):
        """One after the other, and never into the voice of LAL Air. Of news that were replaced meanwhile only the last few are worth it."""
        text = text.strip()
        if text and text not in self.coming[-1:]:
            self.coming = [*self.coming, text][-3:]
            self.pass_on()

    def pass_on(self):
        if not self.here or not self.coming or self.state == "speaking" or self.passing:
            return
        if (rest := 0.9 - (time.monotonic() - self.news_at)) > 0:
            self.passing = GLib.timeout_add(int(1000 * rest) + 10, self.go_on_telling)
            return
        self.news, self.news_at = self.coming.pop(0), time.monotonic()
        if way_ := next((name for name in ALOUD if GObject.signal_lookup(name, Atk.Object)), None):
            self.window.get_accessible().emit(way_, self.news, *((1,) if way_ == "notification" else ()))       # 1: after what is being said
        self.pass_on()

    def go_on_telling(self):
        self.passing = 0
        self.pass_on()
        return False

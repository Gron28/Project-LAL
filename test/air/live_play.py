"""The bare hands of Windows (play.cs) on a desktop that nobody sees: real windows, the real helper, a pretended mouse and keyboard.

    python test/air/live_play.py [part ...]         parts: mouse names keys text silent late long ends call random. Together two minutes.

Nothing here can reach the screen, the mouse or the keyboard of the owner. What the pretended keyboard cannot show is how a real driver and a real
browser behave; for that there is live_hands.py.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import queue
import random
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
from air.core import gestures  # noqa: E402
from air.canvas import scene  # noqa: E402
from air.desktop import windows  # noqa: E402
from practice import unseen  # noqa: E402

PARTS = ("mouse", "glide", "names", "keys", "text", "silent", "late", "long", "ends", "call", "reminder", "random")
failed = []


def check(what, good, more=""):
    print(("  ok    " if good else "  WRONG ") + what + (f": {more}" if more and not good else ""))
    if not good:
        failed.append(what)


class Helper:
    def __init__(self, folder):
        self.folder, self.number, self.answers, self.told = folder, 0, queue.Queue(), []
        self.program = unseen.build(folder, hands=True)
        unseen.order(folder)
        self.process = subprocess.Popen([str(self.program)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        self.strokes = self.program.parent / "strokes.txt"
        self.seen = self.strokes.stat().st_size if self.strokes.exists() else 0
        threading.Thread(target=self._listen, daemon=True).start()
        time.sleep(0.5)

    def _listen(self):
        for line in self.process.stdout:
            said = json.loads(line)
            if "n" in said:
                self.answers.put(said)
            else:
                self.told.append(said)

    def send(self, do, **more):
        self.number += 1
        self.process.stdin.write(json.dumps({"n": self.number, "do": do, **more}).encode() + b"\n")
        self.process.stdin.flush()
        return self.number

    def wait(self, number, seconds=60):
        end = time.monotonic() + seconds
        while True:
            answer = self.answers.get(timeout=max(0.01, end - time.monotonic()))
            if answer["n"] == number:
                return answer

    def play(self, events, keys_to=None, over=(), wait=True):
        self.mark()
        number = self.send("play", events=events, keys_to=str(keys_to) if keys_to else None, over=[[n, str(w), name] for n, w, name in over])
        return self.wait(number) if wait else number

    def mark(self):
        self.seen = self.strokes.stat().st_size if self.strokes.exists() else 0

    def sent(self):
        """What went out since the last list began: [[milliseconds, what, x, y, a, b, flags], ...]"""
        with open(self.strokes, "rb") as file:
            file.seek(self.seen)
            return [json.loads(line) for line in file.read().decode().splitlines()]

    def pressed(self):
        return any(what.startswith("down") for _, what, *_ in self.sent())


class Program:
    """The window practice/hands/window.cs, with its whims."""
    made = None

    def __init__(self, folder, **whims):
        if Program.made is None:
            Program.made = Path(folder) / "window.exe"
            compiler = next(path for path in windows.compilers() if path.exists())
            out = subprocess.run([str(compiler), "-nologo", "-target:winexe", "-codepage:65001", "-r:System.Windows.Forms.dll",
                                  "-r:System.Drawing.dll", f"-out:{Program.made}", str(HERE / "practice" / "hands" / "window.cs")],
                                 capture_output=True)
            if out.returncode:
                raise RuntimeError(out.stdout.decode(errors="replace"))
        self.folder = Path(tempfile.mkdtemp(dir=folder))
        self.process = subprocess.Popen([str(Program.made), str(self.folder), *(f"{name}={value}" for name, value in whims.items())])
        until(lambda: any(what[1:3] == ["form", "window"] for what in self.events()), "the practice window did not come")
        self.windows = {name: number for _, name, what, number, _ in self.events() if what == "window"}
        self.form = self.windows["form"]
        time.sleep(0.15)

    def events(self):
        try:
            return [json.loads(line) for line in (self.folder / "events.txt").read_text(encoding="utf-8").splitlines() if line.endswith("]")]
        except FileNotFoundError:
            return []

    def box(self, name):
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(self.windows[name]), ctypes.byref(rect))
        return rect.left, rect.top, rect.right, rect.bottom

    def middle(self, name):
        left, top, right, bottom = self.box(name)
        return (left + right) // 2, (top + bottom) // 2

    def text(self, name):
        window = wintypes.HWND(self.windows[name])
        size = ctypes.windll.user32.SendMessageW(window, 0x0E, 0, 0) + 1
        found = ctypes.create_unicode_buffer(size)
        ctypes.windll.user32.SendMessageW(window, 0x0D, size, found)
        return found.value.replace("\r\n", "\n")

    def fill(self, name, text=""):
        window = wintypes.HWND(self.windows[name])
        ctypes.windll.user32.SendMessageW(window, 0x0C, 0, ctypes.c_wchar_p(text))
        ctypes.windll.user32.SendMessageW(window, 0xB1, len(text), len(text))

    def end(self):
        self.process.kill()
        self.process.wait()


def until(what, complaint, seconds=8):
    end = time.monotonic() + seconds
    while not (got := what()):
        if time.monotonic() > end:
            raise RuntimeError(complaint)
        time.sleep(0.02)
    return got


def click(at, window, *more, **options):
    """A click, and what must lie under its places."""
    events = gestures.click(at, *more, **options)
    return events, over(events, window)


def over(events, window, name=""):
    found, moved = [], False
    for number, event in enumerate(events):
        moved |= event[0] == "move"
        if event[0] in ("down", "wheel") or event[0] == "up" and moved:
            found.append((number, window, name))
    return found


def even(sent):
    """Whether everything that went down came up again."""
    down = set()
    for _, what, _, _, code, _, _ in sent:
        kind, _, way = what.partition(" ")
        name = (kind, code) if kind in ("key", "sign") else (way, 0)
        if kind == "down" or way == "down":
            down.add(name)
        elif kind == "up" or way == "up":
            down.discard(name)
    return not down


# The parts -----------------------------------------------------------------------------------------------------------------------------


def mouse(helper, folder):
    program = Program(folder)
    x, y = program.middle("canvas")
    for button, times, seen in (("left", 1, ["left down", "left up"]), ("left", 2, ["left down", "left up", "left twice", "left up"]),
                                ("right", 1, ["right down", "right up"]), ("middle", 1, ["middle down", "middle up"]),
                                ("back", 1, ["side down 1", "side up 1"]), ("forward", 1, ["side down 2", "side up 2"])):
        before = len(program.events())
        time.sleep(0.5)
        events, place = click((x, y), program.form, button, times)
        said = helper.play(events, over=place)
        time.sleep(0.1)
        got = [what for _, who, what, a, b in program.events()[before:] if who == "canvas" and "move" not in what and [a, b] == [x, y]]
        check(f"{button} {times}", said["done"] == len(events) and said["why"] == "" and got == seen, (said, got))

    unseen.order(folder, swapped=1)
    before = len(program.events())
    events, place = click((x + 40, y), program.form)
    helper.play(events, over=place)
    time.sleep(0.1)
    got = [what for _, who, what, *_ in program.events()[before:] if who == "canvas" and "move" not in what]
    check("a left click stays one when the owner has exchanged the buttons", got == ["left down", "left up"], got)
    unseen.order(folder)

    before = len(program.events())
    places = [(x - 100, y - 60), (x + 60, y - 60), (x + 60, y + 50)]
    events = gestures.drag(places)
    said = helper.play(events, over=over(events, program.form))
    time.sleep(0.1)
    got = [(what, a, b) for _, who, what, a, b in program.events()[before:] if who == "canvas"]
    way = [(a, b) for what, a, b in got[[what for what, *_ in got].index("left down"):] if what == "move"]
    check("a drag begins and ends at its places", ("left down", *places[0]) in got and got[-1] == ("left up", *places[2]) and said["why"] == "",
          (said, got[-2:]))
    widest = max(abs(a - c) + abs(b - d) for (a, b), (c, d) in zip(way, way[1:]))
    check("it goes over its corner in small steps", places[1] in way and widest <= 12 and len(way) > 25, (len(way), widest))

    before = len(program.events())
    events = [["move", x, y, 0], ["wheel", 0, 3], ["wheel", 0, -1.5], ["wheel", 2, 0]]
    said = helper.play(events, over=over(events, program.form))
    time.sleep(0.1)
    got = [what for _, who, what, *_ in program.events()[before:] if who == "canvas" and what != "move"]
    check("the wheel turns by notches and halves", got == ["wheel -120"] * 3 + ["wheel 120", "wheel 60"] + ["tilt 120"] * 2, (said, got))

    # The mouse trembles by up to 6 pixels all the time: the work goes on, and a press goes to its place.
    unseen.order(folder, tremor=6)
    before, good = len(program.events()), True
    for i in range(10):
        events, place = click((x - 50 + 10 * i, y + 20), program.form)
        good &= helper.play(events, over=place)["why"] == ""
    time.sleep(0.1)
    got = [(a, b) for _, who, what, a, b in program.events()[before:] if what in ("left down", "left twice")]
    check("a trembling mouse stops nothing and moves no press", good and got == [(x - 50 + 10 * i, y + 20) for i in range(10)], got)
    unseen.order(folder)

    left, top, *_ = program.box("canvas")
    helper.play([["move", left + 40, top + 40, 0]])
    unseen.order(folder, cage=f"{left + 20},{top + 20},40,40")
    events, place = click((x + 60, y + 60), program.form)
    said = helper.play(events, over=place)
    check("a program that holds the pointer is noticed before the press", said["why"] == "refused" and not helper.pressed(), said)
    before = len(program.events())
    said = helper.play([["push", 300, 0, 0.1]])
    pushed = sum(s[4] for s in helper.sent() if s[1] == "push")
    check("relative movements add up", said["why"] == "" and pushed == 300, (said, pushed))
    unseen.order(folder)

    other = Program(folder, title="Second")
    events, place = click(program.middle("canvas"), program.form)
    said = helper.play(events, over=place)
    check("nothing is pressed when another window lies there", said["why"] == "moved" and said["done"] == 2 and not helper.pressed(), said)
    ctypes.windll.user32.MoveWindow(wintypes.HWND(other.form), 950, 120, 700, 560, True)
    time.sleep(0.2)
    places = [program.middle("canvas"), other.middle("canvas")]
    events = gestures.drag(places, seconds=0.3)
    said = helper.play(events, over=[(n, program.form if e[0] == "down" else other.form, "") for n, e in enumerate(events) if e[0] in ("down", "up")])
    check("a drag into another window", said["why"] == "", said)
    said = helper.play(events, over=[(n, program.form if e[0] == "down" else 1, "") for n, e in enumerate(events) if e[0] in ("down", "up")])
    time.sleep(0.1)
    last = [e for e in program.events() if e[2] == "left up"][-1]
    check("a drag that would end in a wrong window goes back", said["why"] == "moved" and tuple(last[3:]) == places[0], (said, last))
    other.end()

    events, _ = click(program.middle("send"), program.form)
    said = helper.play(events, over=over(events, program.form, "Send"))
    check("a press for a control with this name", said["why"] == "", said)
    said = helper.play(events, over=over(events, program.form, "Delete"))
    check("no press when the control has another name", said["why"] == "moved" and said["done"] < 3, said)
    program.end()


def glide(helper, folder):
    program = Program(folder)
    x, y = program.middle("canvas")
    for far in (60, 250, 2000):
        at = max(10, x - far), y
        far = x - at[0]
        helper.play([["move", *at, 0.05]])
        time.sleep(0.2)
        events, place = click((x, y), program.form)
        said = helper.play(events, over=place)
        sent = helper.sent()
        way = [(when, a) for when, what, a, *_ in sent[:next(n for n, one in enumerate(sent) if one[1].startswith("down"))]]
        steps, took = [b - a for a, b in zip([at[0]] + [a for _, a in way], [a for _, a in way])], way[-1][0] - way[0][0]
        meant = min(200, 80 + 0.06 * far)
        check(f"the pointer glides over {far} pixels in {took:.0f} ms, slowly at both ends", said["why"] == "" and meant - 15 < took < meant + 60
              and way[-1][1] == x and min(steps) >= 0 and max(steps[:2] + steps[-2:]) < max(steps) and len(way) > 8, (way, meant))
    # While a press is being checked the companion sets off already, and the pointer joins it, so that part of the way costs no time.
    for early, most in ((0.09, 130), (0.4, 15)):
        helper.play([["move", x - 600, y, 0.05]])
        time.sleep(0.4)
        events, place = click((x, y), program.form)
        helper.send("aim", x=x, y=y)
        time.sleep(early)
        sent = (helper.play(events, over=place), helper.sent())[1]
        way = [(when, a) for when, what, a, *_ in sent[:next(n for n, one in enumerate(sent) if one[1].startswith("down"))]]
        check(f"set off {1000 * early:.0f} ms before, it takes {way[-1][0] - way[0][0]:.0f} ms more", way[-1][0] - way[0][0] < most
              and way[-1][1] == x and [a for _, a in way] == sorted(a for _, a in way), way)
    helper.play([["move", x + 5, y, 0]])
    check("a few pixels are no way", len(helper.sent()) == 1, helper.sent())

    # The canvas of this window shows nothing of a press, so the next one waits as long as it may, and a key after a press as well.
    helper.wait(helper.send("stir", change=0, still=0, most=0))
    helper.wait(helper.send("stir", change=0, still=0, most=0))
    events, _ = click((x, y), program.form)
    more, _ = click((x + 60, y), program.form)
    helper.play(events + more, over=over(events + more, program.form))
    sent = [(when, what) for when, what, *_ in helper.sent() if not what.startswith("move")]
    gap = sent[2][0] - sent[1][0]
    check(f"a press that shows nothing is waited for, but not for long: {gap:.0f} ms", 240 < gap < 600, sent)
    events += [["wait", 0.03], *gestures.press("a"), ["wait", 0.03], *gestures.press("b")]
    into(helper, program, "canvas")
    helper.play(events, program.form, over(events, program.form))
    sent = [(when, what) for when, what, *_ in helper.sent() if not what.startswith("move")]
    first, second = sent[2][0] - sent[1][0], sent[4][0] - sent[3][0]
    check(f"a key after a press waits as well ({first:.0f} ms), and a key after a key goes at its time ({second:.0f} ms)",
          first > 240 and 25 < second < 90, sent)
    program.end()


def names(helper, folder):
    """A control goes by the name that the eyes have told, wherever they have it from."""
    program = Program(folder, named=1)
    spot = lambda at: helper.wait(helper.send("spot", x=at[0], y=at[1]))["element"]["name"]
    until(lambda: spot(program.middle("icon")), "the practice window does not say what it holds")
    for control, times, wanted in (("labelled", 2, "Name"), ("icon", 1, "Delete the message"), ("line", 2, "Line")):
        name = spot(program.middle(control))
        before = len(program.events())
        events = gestures.click(program.middle(control), times=times)
        said = helper.play(events, over=over(events, program.form, name))
        time.sleep(0.6)
        done = control != "icon" or any(who == "icon" for _, who, *_ in program.events()[before:])
        check(f"{name}: pressed under the name that was told", name == wanted and said["why"] == "" and done, (name, said))

    before = len(program.events())
    events = gestures.click(program.middle("next"), times=2)
    said = helper.play(events, over=over(events, program.form, "Next"))
    pressed = [who for _, who, what, *_ in program.events()[before:] if who == "next" and what == "click"]
    check("a button that has become another one is not pressed again", said["why"] == "moved" and len(pressed) == 1, (said, pressed))
    program.end()

    # A program that takes a part of a second to say what lies there: the two presses still come as one double click.
    program = Program(folder, hold=25, holds=1000)
    events = gestures.click(program.middle("scribe"), times=2)
    said = helper.play(events, over=over(events, program.form, "Scribe"))
    downs = [when for when, what, *_ in helper.sent() if what == "down left"]
    check("a double click stays one in a slow program", len(downs) == 2 and downs[1] - downs[0] < 350 and said["took"] > 0.6, (said, downs))
    program.end()


def keys(helper, folder):
    program = Program(folder)
    events, place = click(program.middle("canvas"), program.form)
    helper.play(events, over=place)

    def pressed(events, to=program.form, **more):
        before = len(program.events())
        said = helper.play(events, to, **more)
        time.sleep(0.1)
        return said, [(what[4:], a, b) for _, who, what, a, b in program.events()[before:] if who == "canvas" and what.startswith("key")]

    said, got = pressed(gestures.press("ctrl+shift+s"))
    names = " ".join(f"{way} {code}" for way, code, _ in got)
    check("a combination, held keys first", names == "down 17 down 16 down 83 up 83 up 16 up 17", (said, got))
    said, got = pressed(gestures.press("Right Delete"))
    check("the arrow and Delete are the wide ones", [g[1:] for g in got if g[0] == "down"] == [(39, 0x14D), (46, 0x153)], got)
    said, got = pressed(gestures.press("w", 1))
    check("a letter has its place on the keyboard", [g for g in got if g[0] == "down"] == [("down", 87, 0x11)], (said, got))

    began = time.monotonic()
    said, got = pressed(gestures.hold("w", 1.2))
    downs = [s[0] for s in helper.sent() if s[1] == "key down"]
    gaps = [b - a for a, b in zip(downs, downs[1:])]
    good = len(downs) > 8 and gaps[0] > 230 and max(gaps[1:]) < 60 and 1.2 <= time.monotonic() - began < 1.6
    check("a held key repeats after the delay of the owner", good, (said, gaps[:4]))
    said, got = pressed([["press", "w"], ["wait", 0.3], ["press", "space"], ["wait", 0.1], ["release", "space"], ["wait", 0.3], ["release", "w"]])
    ups = [g[1] for g in got if g[0] == "up"]
    check("two keys at once", said["why"] == "" and ups == [32, 87], got)

    times = [0.05, 0.2, 0.11, 0.4, 0.05, 0.3]
    events = [e for t in times for e in (["press", "d"], ["wait", 0.03], ["release", "d"], ["wait", t - 0.03])]
    said, got = pressed(events)
    downs = [s[0] for s in helper.sent() if s[1] == "key down"]
    off = [abs((b - downs[0]) / 1000 - sum(times[:i])) for i, b in enumerate(downs)]
    check("a rhythm is kept to a few milliseconds", len(off) == 6 and max(off) < 0.006, off)

    other = Program(folder, title="Second")
    said, got = pressed(gestures.press("a"))
    check("no key goes to another window", said["why"] == "moved" and said["done"] == 0 and not helper.sent(), said)
    said, got = pressed([["press", "playpause"], ["wait", 0.02], ["release", "playpause"]], None)
    check("a key for the music needs no window", said["why"] == "", said)
    ctypes.windll.user32.MoveWindow(wintypes.HWND(other.form), 950, 120, 700, 560, True)
    time.sleep(0.2)
    events, place = click(program.middle("canvas"), program.form, held="ctrl")
    said, _ = pressed(events, None, over=place)
    seen = [s[1] for s in helper.sent() if "move" not in s[1]]
    check("ctrl held for a click in the window behind", said["why"] == "" and seen == ["key down", "down left", "up left", "key up"], (said, seen))
    other.end()

    # Another window comes while a key is held.
    number = helper.play(gestures.hold("w", 5), program.form, wait=False)
    time.sleep(0.6)
    other = Program(folder, title="Second")
    said = helper.wait(number)
    check("a held key is let go when another window comes", said["why"] == "moved" and even(helper.sent()) and said["took"] < 4, said)
    other.end()

    unseen.order(folder, holding=17)
    began = time.monotonic()
    said, _ = pressed(gestures.press("a"))
    check("a key that the owner holds stops the list", said["why"] == "owner" and 1.9 < time.monotonic() - began < 3 and not helper.sent(), said)
    unseen.order(folder)

    for events, words in (([["jump", 1, 2]], "no event"), ([["press", "ctrl"], ["text", "x"]], "while ctrl is held"), ([["press", "€€"]], "no key"),
                          ([["release", "a"]], "not down"), ([["move", 99999, 5, 0]], "no screen"), ([["text", "a\x07"]], "control character"),
                          ([["wait", -1]], "between 0 and"), ([["press", "ctrl"], ["press", "alt"], ["press", "delete"]], "only the owner"),
                          ([["press", "a"], ["press", "a"]], "down already"), ([["down", "left"]], "which window")):
        said = helper.play(events, program.form)
        good = (said["why"], said["done"]) == ("refused", 0) and words in said["text"] and not helper.sent()
        check(f"a wrong list is refused as a whole ({words})", good, said)
    program.end()


TEXT = "Dear Ana, the 3 boxes (all of them!) cost 12.50 each. Shall I ORDER more? Yes/No\nBest wishes - B."
SPANISH = "¿Cómo está, señor Núñez? Año 2026: 50 % más «rápido»; ñandú, pingüino, €20, a@b.com {x} [y] \\ ~ ^ `."


def into(helper, program, name):
    events, place = click(program.middle(name), program.form)
    said = helper.play(events, over=place)
    if said["why"]:
        raise RuntimeError(said)
    time.sleep(0.05)


def text(helper, folder):
    program = Program(folder)
    into(helper, program, "text")
    for words in (TEXT, SPANISH, "👍 fine 👩‍👩‍👧 and 漢字 end", "a\r\nb\rc\nd"):
        program.fill("text")
        said = helper.play([["text", words]], program.form)
        wanted = words.replace("\r\n", "\n").replace("\r", "\n")
        check(f"“{words[:20]!r}”", program.text("text") == wanted and said["done"] == 1 and said["heard"] == "same" and even(helper.sent()),
              (said, program.text("text")))
    program.fill("text", "abcd")
    ctypes.windll.user32.SendMessageW(wintypes.HWND(program.windows["text"]), 0xB1, 0, 4)
    said = helper.wait(helper.send("type", text="wxyz", window=str(program.form)))
    check("“type” does not write a text twice when it is as long as the selected one", program.text("text") == "wxyz",
          (said, program.text("text")))
    into(helper, program, "line")
    said = helper.play([["text", "one"], ["press", "tab"], ["wait", 0.05], ["release", "tab"], ["text", "two"]], program.form)
    check("no text goes into a field for a password that a tab led to", said["why"] == "refused" and said["done"] == 4 and "password" in said["text"]
          and program.text("line") == "one" and program.text("secret") == "", (said, program.text("secret")))
    said = helper.play(gestures.press("x"), program.form)
    check("nor a single letter", said["why"] == "refused" and program.text("secret") == "", (said, program.text("secret")))
    program.fill("line")
    time.sleep(0.5)                 # or it would be a double click
    into(helper, program, "line")
    said = helper.play([["text", "one\ttwo"]], program.form)
    check("nor the rest of a text with a tab", said["why"] == "refused" and said["part"] == 4 and program.text("secret") == "",
          (said, program.text("secret")))
    program.end()

    # Layouts with dead keys and AltGr, as a stand-in: the settings of the owner are not touched.
    for layout in sorted({f"{number & 0xFFFFFFFF:08X}" for number in installed()}):
        program = Program(folder, layout=layout, stall=2)
        unseen.order(folder, layout=layout, altgr=0 if layout.endswith("0409") else 1)
        into(helper, program, "scribe")
        said = helper.play([["text", SPANISH + " " + TEXT]], program.form)
        check(f"with the layout {layout}", program.text("scribe") == SPANISH + " " + TEXT and said["why"] == "", (said, program.text("scribe")))
        program.end()
    unseen.order(folder)

    program = Program(folder, popup=6)
    into(helper, program, "text")
    said = helper.play([["text", "secret words for one window"]], program.form)
    time.sleep(0.2)
    program.windows.update({who: a for _, who, what, a, _ in program.events() if what == "window"})
    check("letters stop when another window comes", said["why"] == "moved" and 6 <= said["part"] <= 8 and len(program.text("other")) <= 1,
          (said, program.text("text"), program.text("other")))
    program.end()

    # Programs that change what is typed. None of this is an error.
    for whims, name, typed, shown in (
            ({"number": 1}, "text", "first thing\nsecond thing\nthird thing", "first thing\n2. second thing\n3. third thing"),
            ({"group": 1}, "line", "1234567", "1,234,567"), ({"capital": 1}, "text", "hello there", "Hello there"),
            ({"correct": 1}, "text", "the colour of it", "the color of it")):
        program = Program(folder, **whims)
        into(helper, program, name)
        said = helper.play([["text", typed]], program.form)
        check(f"a program that writes “{shown[:24]!r}”", program.text(name) == shown and said["why"] == ""
              and said["heard"] in ("same", "unknown"), (said, program.text(name)))
        program.end()
    program = Program(folder, eat=9)
    into(helper, program, "text")
    typed = "the quick brown fox jumps over the lazy dog again and again\nand this goes out"
    said = helper.play([["text", typed]], program.form)
    check("a program that loses letters is noticed before Enter", said["why"] == "text" and said["heard"] == "other"
          and "\n" not in program.text("text") and "shows" in said["text"], (said, program.text("text")))
    print("       ", said["text"])
    program.end()


def installed():
    user = ctypes.WinDLL("user32")
    found = (ctypes.c_void_p * 20)()
    return [found[i] for i in range(user.GetKeyboardLayoutList(20, found))]


def silent(helper, folder):
    """Nobody knows whether a field is for a password while its program does not answer: nothing is typed, and it is asked again for a while."""
    program = Program(folder, hold=1200, holds=1)
    events, place = click(program.middle("scribe"), program.form)
    helper.play(events, over=place)
    said = helper.play([["text", "at last"]], program.form)
    time.sleep(0.2)
    check("a program that is late once gets its text", program.text("scribe") == "at last", (said, program.text("scribe")))
    program.end()
    program = Program(folder, hold=3500, holds=1000)
    events, place = click(program.middle("scribe"), program.form)
    helper.play(events, over=place)
    said = helper.play([["text", "secret"]], program.form)
    good = said["why"] == "refused" and "password" in said["text"] and "again in a moment" in said["text"] and said["took"] < 6
    check("one that is always late gets none, and the reason", good and program.text("scribe") == "", said)
    program.end()


def late(helper, folder):
    """Programs that need long for a letter, or are always busy."""
    words = "Ünïcödé “quotes” — and ñ Ñ ÑÑ Hello WORLD"
    program = Program(folder, stall=60)
    into(helper, program, "scribe")
    began = time.monotonic()
    said = helper.play([["text", words]], program.form)
    until(lambda: len(program.text("scribe")) >= len(words), "it never ends")
    check(f"a program that needs 60 ms for each letter gets each of them ({time.monotonic() - began:.1f} s)",
          program.text("scribe") == words and said["why"] == "", (said, program.text("scribe")))
    program.end()
    program = Program(folder, busy=120)
    into(helper, program, "scribe")
    typed = " ".join(["Busy pages take their Time (always)."] * 16)
    said = helper.play([["text", typed]], program.form)
    until(lambda: len(program.text("scribe")) >= len(typed), "it never ends", 30)
    check(f"{len(typed)} letters for a program that is always busy, in {said['took']} s",
          program.text("scribe") == typed and said["why"] == "" and said["took"] < 14, (said, program.text("scribe")[:200]))
    program.end()


def long(helper, folder):
    program = Program(folder)
    into(helper, program, "text")
    typed = "\n".join(["The quick brown fox jumps over 13 lazy dogs, and nobody asks Why (or how)."] * 27)
    said = helper.play([["text", typed]], program.form)
    check(f"{len(typed)} letters in {said['took']} s",
          program.text("text") == typed and said["why"] == "" and said["heard"] == "same" and said["took"] < 15, said)
    program.fill("text")
    lines = [f"line {i}: what comes here, and more" for i in range(40)]
    events = [event for line in lines for event in ([["text", line], *gestures.press("enter")])]
    said = helper.play(events, program.form)
    check(f"40 lines, each with its Enter, in {said['took']} s",
          program.text("text") == "\n".join(lines) + "\n" and said["why"] == "" and said["took"] < 20, said)
    program.end()


def ends(helper, folder):
    program = Program(folder)
    x, y = program.middle("canvas")
    drag = gestures.drag([(x - 100, y), (x + 100, y)], seconds=3)
    into(helper, program, "canvas")
    for how in ("cut", "stop", "owner"):
        there_and_back = [["move", x + 600 * (n % 2), y, 0] for n in range(20)] + gestures.click((x, y))
        for what, events in (("a drag", drag), ("a held key", gestures.hold("w", 3)), ("a wait", [["wait", 3]]), ("a glide", there_and_back)):
            time.sleep(0.4)
            number = helper.play(events, program.form, over(events, program.form), wait=False)
            time.sleep(0.6)
            began = time.monotonic()
            if how == "owner":
                unseen.order(folder, touch=began)
            else:
                helper.send(how)
            said = helper.wait(number, 5)
            took = time.monotonic() - began
            good = said.get("kind") == "stopped" if how == "stop" else said.get("why") == how
            if how == "stop":
                helper.send("go")
            check(f"{what} ends by “{how}” in {took * 1000:.0f} ms", good and took < 0.15 and even(helper.sent()), said)
            if what == "a glide":
                check("  and nothing was pressed", not helper.pressed(), helper.sent()[-3:])
            if what == "a drag":
                time.sleep(0.1)
                last = [e for e in program.events() if e[2] == "left up"][-1]
                check("  and goes back to where it began", tuple(last[3:]) == (x - 100, y), last)
    program.end()


def call(helper, folder):
    """The window of the call, and the one of a card that waits for a yes, lie over the work. Each lets the hands through as long as their pointer
    rests there, and is solid for the owner's."""
    helper.wait(helper.send("call", on=True, lang="en", keys="", words={"card head": "waiting"}))
    lies_over(helper, folder, "the window of the call", "LAL Air", 1)
    helper.wait(helper.send("call cards", card={"number": 1, "at": 1, "of": 1, "title": "A card", "foot": "ask"}))
    lies_over(helper, folder, "the window of a card", "LAL Air: waiting", 2)
    helper.wait(helper.send("call cards"))
    helper.wait(helper.send("call", on=False))


def lies_over(helper, folder, name, title_is, turn):
    user = ctypes.WinDLL("user32")

    def phone():
        found = []

        def look(window, _):
            owner, title = wintypes.DWORD(), ctypes.create_unicode_buffer(60)
            user.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(owner))
            user.GetWindowTextW(wintypes.HWND(window), title, 60)
            if owner.value == helper.process.pid and user.IsWindowVisible(wintypes.HWND(window)) and title.value == title_is:
                found.append(window)
            return True
        user.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, wintypes.LPARAM)(look), 0)
        return found and found[0]
    window = until(phone, f"{name} did not come")
    time.sleep(0.6)
    rect = wintypes.RECT()
    user.GetWindowRect(wintypes.HWND(window), ctypes.byref(rect))
    program = Program(folder)
    left, top, right, bottom = program.box("form")
    x, y = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
    canvas = program.middle("canvas")
    user.MoveWindow(wintypes.HWND(program.form), left + x - canvas[0], top + y - canvas[1], right - left, bottom - top, True)
    time.sleep(0.2)
    through = lambda: bool(user.GetWindowLongW(wintypes.HWND(window), -20) & 0x20)
    time.sleep(0.5)
    before = len(program.events())
    events, place = click((x, y), program.form, "right")
    said = helper.play(events, over=place)
    time.sleep(0.1)
    got = [what for _, who, what, *_ in program.events()[before:] if who == "canvas" and "right" in what]
    check(f"a press goes through {name}", said["why"] == "" and got == ["right down", "right up"], (said, got))
    time.sleep(2.2)
    check("it stays open for the pointer that rests there", through())
    unseen.order(folder, touch=turn)
    until(lambda: not through(), "it does not become solid")
    check("and is solid as soon as the owner comes", True)
    time.sleep(0.5)
    helper.play([["move", x, y, 0]])
    there = through()
    helper.play([["move", rect.left - 80, y, 0]])
    time.sleep(0.2)
    check("or when the pointer leaves", there and not through(), (there, through()))
    program.end()


def reminder(helper, folder):
    """Its button lies over the work. The hands press what is behind it, and only its owner presses the button."""
    user = ctypes.WinDLL("user32")
    user.WindowFromPoint.restype, user.WindowFromPoint.argtypes = ctypes.c_void_p, [wintypes.POINT]
    program = Program(folder)
    x, y = program.middle("canvas")
    measure = lambda texts: [(len(text["text"]) * text["size"] * 0.55, text["size"] * 1.35) for text in texts]
    shapes = scene.reminder([("17:17", "Drink water")], "Reminder", measure, {"box": (0, 0, 1920, 1080), "scale": 1})
    button = next(shape for shape in shapes if shape.get("close"))
    shapes = scene.shapes.moved(shapes, x - button["x"] - button["w"] // 2, y - button["y"] - button["h"] // 2)

    def there():
        owner, window = wintypes.DWORD(), user.WindowFromPoint(wintypes.POINT(x, y))
        user.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(owner))
        return window if owner.value == helper.process.pid else None
    helper.wait(helper.send("draw", layer="reminder", shapes=shapes, seconds=0))
    until(there, "the button did not come")
    before = len(program.events())
    events, place = click((x, y), program.form)
    said = helper.play(events, over=place)
    time.sleep(0.1)
    got = [what for _, who, what, *_ in program.events()[before:] if who == "canvas" and "left" in what]
    check("a press goes through the button of a reminder", said["why"] == "" and got == ["left down", "left up"], (said, got))
    helper.play([["move", x - 300, y, 0]])
    check("and leaves it there", bool(there()) and not [one for one in helper.told if one.get("event") == "closed"], helper.told[-3:])
    helper.wait(helper.send("draw", layer="card", shapes=[{"kind": "box", "x": 5, "y": 5, "w": 9, "h": 9, "fill": "#ff0000"}], seconds=0))
    helper.wait(helper.send("wipe", layer=""))
    check("it stays when everything else is wiped", bool(there()))
    user.PostMessageW(wintypes.HWND(there()), 0x202, 0, 0)
    until(lambda: not there(), "the button does nothing")
    check("its owner takes it away, and Air hears of it", {"event": "closed", "layer": "reminder"} in helper.told, helper.told[-3:])
    helper.wait(helper.send("draw", layer="reminder", shapes=shapes, seconds=0))
    until(there, "it did not come again")
    helper.wait(helper.send("wipe", layer="reminder"))
    until(lambda: not there(), "it does not go by its name")
    check("and by its name it can be wiped", True)
    program.end()


def random_(helper, folder):
    """Lists made by chance, ended by chance: whatever happens, nothing stays down."""
    dice, program = random.Random(20), Program(folder)
    x, y = program.middle("canvas")
    time.sleep(0.4)
    into(helper, program, "canvas")
    bad, ways = [], {}
    end = time.monotonic() + 40
    for turn in range(300):
        if time.monotonic() > end:
            break
        events = []
        for _ in range(dice.randint(1, 4)):
            one = dice.randrange(6)
            spot = (x + dice.randint(-120, 120), y + dice.randint(-100, 100))
            held = dice.choice([None, None, "ctrl", "shift+ctrl"])
            if one == 0:
                events += gestures.click(spot, dice.choice(gestures.BUTTONS), dice.randint(1, 3), held)
            elif one == 1:
                events += gestures.drag([spot, (x, y)], 0.08, held=held)
            elif one == 2:
                events += gestures.press(dice.choice(["a", "ctrl+z", "alt+F1", "Right", "shift+Tab", "F5"]))
            elif one == 3:
                events += gestures.hold("shift+w", 0.05)
            elif one == 4:
                events += gestures.wheel(spot, 0, dice.randint(-3, 3) or 1, held)
            else:
                events += [["push", 10, -4, 0.02], ["wait", 0.02]]
        number = helper.play(events, program.form, over(events, program.form), wait=False)
        how = dice.choice(["", "cut", "stop", "owner"])
        time.sleep(dice.uniform(0, 0.12))
        if how == "owner":
            unseen.order(folder, touch=turn)
        elif how:
            helper.send(how)
        said = helper.wait(number, 20)
        if how == "stop":
            helper.send("go")
        ways[said.get("why", said.get("kind"))] = ways.get(said.get("why", said.get("kind")), 0) + 1
        if not even(helper.sent()):
            bad.append((turn, how, said))
        if how == "owner":
            time.sleep(0.31)
    check(f"{turn + 1} lists by chance leave nothing down {ways}", not bad and turn > 60, bad[:3])
    program.end()


def inside(parts, folder):
    ctypes.windll.user32.SetProcessDPIAware()
    helper = Helper(folder)
    try:
        for part in parts:
            print(part)
            began = time.monotonic()
            {"random": random_}.get(part, globals()[part])(helper, folder)
            print(f"  ({time.monotonic() - began:.0f} s)")
    finally:
        subprocess.run(["taskkill", "/PID", str(helper.process.pid), "/F"], capture_output=True)
    print(f"{len(failed)} wrong" + "".join(f"\n  {what}" for what in failed))
    return 1 if failed else 0


def main():
    work = sys.argv[sys.argv.index("--work") + 1] if "--work" in sys.argv else None
    parts = [part for part in sys.argv[1:] if part in PARTS] or list(PARTS)
    if unseen.here():
        sys.exit(inside(parts, Path(work)))
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as folder:
        os.environ["LAL_AIR_HOME"] = str(Path(folder) / "home")
        text_, status = unseen.run([Path(sys.argv[0]).resolve(), *parts, "--work", folder], 200, folder)
    sys.stdout.reconfigure(encoding="utf-8")
    print(text_)
    sys.exit(status)


if __name__ == "__main__":
    main()

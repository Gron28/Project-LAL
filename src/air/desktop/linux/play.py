"""The bare hands: input exactly as told, event after event, with one clock. See desktop/port.py. Nothing in here chooses, repeats or corrects, and
nothing says that something worked. Whatever ends a list, every key and button that it pressed is let go. As windows/play.cs, with what X11 does by
itself left out: the server repeats a held key, and it tells a program of every letter with its key and with Shift.
"""
from collections import deque
import itertools
import math
import queue
import threading
import time

import act
import board
import bus
import desk
from base import Refused, inside, log, short
from keys import MEDIA, portions
import letters
from letters import Written
import see
import watch
from x11 import Locks, here, x

BUTTONS = {"left": 1, "middle": 2, "right": 3, "back": 8, "forward": 9}
MODIFIERS = ("ctrl", "rightctrl", "alt", "altgr", "shift", "rightshift", "super")
FOR_MOUSE = tuple(name for name in MODIFIERS if name != "super")
LEADING = "tab", "enter", "numpadenter", "escape"       # keys that can bring the keyboard into another field
VALUES = {"move": 3, "push": 3, "wheel": 2, "down": 1, "up": 1, "press": 1, "release": 1, "text": 1, "wait": 1}
TICK, NOTCH = 0.005, 0.02       # seconds between two places of a way, and between two notches of the wheel
NEAR = 12                       # pixels: farther than a hand trembles
STEADY = 20                     # so often a mouse tells within a moment that it moves, when a hand leads it
AHEAD, MOST = 64, 2000          # letters between two looks whether the program still answers; letters that are read back
SECRECY = 4.0                   # seconds that a program may take to say whether a field is for a password
TWICE = 0.5                     # seconds between two presses that are one double click
now_ = None                     # the list that runs
questions = queue.SimpleQueue() # which control lies at a place, or has the keyboard


class Ended(Exception):
    """Why a list ended before its last event. The kinds are those of Sent.why."""

    def __init__(self, why, text):
        super().__init__(text)
        self.why, self.text = why, text


def events(q):
    global now_
    run = now_ = Run(q)
    watch.stirs.clear()
    watch.busy.set()
    try:
        return run.do()
    finally:
        now_ = None
        watch.busy.clear()


def cut():
    """Ends the list that runs. Called on the thread that reads the requests."""
    if run := now_:
        run.ending.set()
        act.let_go()


def release(q):
    """Lets go of keys and buttons that a helper before this one may have left down, when it was ended while it pressed them."""
    d, layout = here(), act.layout()
    down, count = d.held(), 0
    for name in q.get("keys") or ():
        for code in reversed(layout.named(str(name)) or ()):
            if code in down:
                d.key(code, False)
                count += 1
    for name in q.get("buttons") or ():
        number = BUTTONS.get(name)
        if number and (number > 5 or number in d.pointer()[2]):        # the server does not tell of the others
            d.button(number, False)
            count += 1
    d.flush()
    return {"released": count}


def no(text):
    return Ended("refused", text)


def number(value, where):
    try:
        found = float(value)
    except (TypeError, ValueError):
        raise no(where + "this is no number.") from None
    if not abs(found) <= 1_000_000:
        raise no(where + "this is no number to work with.")
    return found


def seconds(value, where):
    found = number(value, where)
    if not 0 <= found <= 600:
        raise no(where + "a time is between 0 and 600 seconds.")
    return found


def is_popup(one, of):
    """A menu or a list, which has no title, belongs to its window. A dialog is a window of its own, also one that has just come up."""
    return not desk.title_of(one) and not here().says(one, "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DIALOG") and desk.belongs(one, of)


def owner_holds():
    """Whether they hold a key such as Ctrl, or a mouse button."""
    locks = Locks()
    x.XkbGetState(here().at, 0x100, locks)
    return bool(locks.base_mods & ~2) or bool(here().pointer()[2] & {1, 2, 3})


class Run:
    """One list, from its first event to its last one."""

    def __init__(self, q):
        self.q, self.ending, self.began = q, threading.Event(), time.monotonic()
        self.due, self.limit = self.began, math.inf         # when the next event is, and when all must be over
        self.told = self.seen = None            # where the pointer was sent, and where it was seen last
        self.pushed = deque()                   # what the owner's hand has added since
        self.keys, self.buttons = {}, set()     # what is down for each name
        self.start, self.grabbed, self.moved = None, 0, False       # where a button went down, on which window, and whether the pointer moved since
        self.pointed, self.clicked = -math.inf, None    # when a button was pressed last, and which one, where, on what
        self.at = self.part = 0                 # the event that is being done, and the letters of it that went out
        self.heard, self.layout = "", None
        self.focus, self.printing = None, False     # the question for the control with the keyboard; it is no field for a password
        self.hasty = False                      # the program was late with saying so, and a series of keys does not wait for it again
        self.spent = 0.0                        # seconds on reading what the program shows, in all

    def do(self):
        why = text = ""
        theirs = None
        try:
            self.read()
            self.prepare()
            for self.at in range(len(self.events)):
                self.part = 0
                self.one(*self.events[self.at])
            self.at = len(self.events)
        except Ended as error:
            why, text = error.why, error.text
        except Refused as error:
            if error.kind == "stopped":
                raise
            why, text = "moved" if error.kind == "moved" else "refused", error.text
        finally:
            if why == "owner" and act.grip:
                theirs = here().pointer()[:2]
            act.let_go()
            if theirs:              # the end of a drag took the pointer away from the hand that has just come in
                here().move(*theirs)
                here().flush()
        return {"done": self.at, "why": why, "text": text, "took": round(time.monotonic() - self.began, 3), "part": self.part, "heard": self.heard}

    # Reading the list ----------------------------------------------------------------------------------------------------------

    def read(self):
        """All of it before the first event: half a list is worse than none."""
        self.over = {int(entry[0]): (int(entry[1]), str((*entry, "")[2] or "")) for entry in self.q.get("over") or ()}
        self.window, monitors = act.number(self.q, "keys_to"), [box for box, _ in here().monitors()]
        self.events, down, dragged, total = [], set(), False, 0.0
        for i, event in enumerate(self.q.get("events") or ()):
            where, (what, *more) = f"Event {i + 1}: ", event
            if what not in VALUES:
                raise no(f"{where}there is no event “{what}”.")
            if len(more) != VALUES[what]:
                raise no(f"{where}“{what}” needs {VALUES[what]} value{'s' * (VALUES[what] > 1)}.")
            bound = what in ("down", "wheel")
            if what in ("move", "push"):
                more = [round(number(more[0], where)), round(number(more[1], where)), seconds(more[2], where)]
                total += more[2]
                if what == "move":
                    if not any(inside(more[:2], box) for box in monitors):
                        raise no(where + "this place is on no screen.")
                    dragged = dragged or any(name in down for name in BUTTONS)
            elif what == "wheel":
                more = [number(value, where) for value in more]
                if sum(map(abs, more)) > 1000:
                    raise no(where + "the wheel cannot turn that far at once.")
                total += 0.03 * sum(map(abs, more))
            elif what == "wait":
                more = [seconds(more[0], where)]
                total += more[0]
            elif what == "text":
                more = [str(more[0])]
                if led := next((name for name in MODIFIERS if "key " + name in down), None):
                    raise no(f"{where}a text cannot be typed while {led} is held.")
                if any(ord(c) < 32 and c not in "\n\r\t" or 127 <= ord(c) < 160 for c in more[0]):
                    raise no(where + "the text has a control character, which is no letter.")
                if any(0xd800 <= ord(c) < 0xe000 for c in more[0]):
                    raise no(where + "the text has half of a letter.")
                self.layout = self.layout or act.layout()
                try:
                    portions(one_break(more[0]), self.layout)
                except Refused as error:
                    raise no(where + error.text) from None
                total += 0.04 * len(more[0])
            elif what in ("down", "up"):
                name = more[0]
                if name not in BUTTONS:
                    raise no(f"{where}the mouse has no button “{name}”.")
                if (name in down) == (what == "down"):
                    raise no(f"{where}this button is {'down already' if what == 'down' else 'not down'}.")
                (down.add if what == "down" else down.discard)(name)
                bound = bound or dragged
                dragged = dragged and any(name in down for name in BUTTONS)
            else:
                name = str(more[0])
                if ("key " + name in down) == (what == "press"):
                    raise no(f"{where}the key “{name}” is {'down already' if what == 'press' else 'not down'}.")
                (down.add if what == "press" else down.discard)("key " + name)
                if what == "press" and self.codes(name) is None:
                    raise no(f"{where}there is no key “{short(name, 20)}” on this keyboard. A letter can be typed as a text.")
                if name == "delete" and what == "press" and {"key alt"} < down and down & {"key ctrl", "key rightctrl"}:
                    raise no(where + "only the owner can press Ctrl+Alt+Delete.")
            if bound and i not in self.over:
                raise no(where + "“over” does not say which window must lie there.")
            self.events.append((what, *more))
        self.free = {i for i, (what, *more) in enumerate(self.events) if what == "press" and self.is_for_mouse(i, more[0])}
        for i, (what, *more) in enumerate(self.events):
            if not self.window and (what == "text" or what == "press" and i not in self.free and more[0] not in MEDIA):
                raise no(f"Event {i + 1}: “keys_to” does not say which window the keys are for.")
        self.total = total + 10

    def codes(self, name, led=False):
        """The keys for a name, those to hold first, or None."""
        self.layout = self.layout or act.layout()
        found = self.layout.named(name, led)
        if found is None and len(name) == 1 and name.isascii() and name.isalnum():
            # With another alphabet the letters of commands are on the keys where a second layout has them.
            code = latin(name.lower())
            found = [code] if code else None
        return found

    def is_for_mouse(self, i, name):
        """Whether ctrl, shift or alt is down only for what the mouse does: a click may bring another window to the front meanwhile."""
        used = False
        for what, *more in self.events[i + 1:] if name in FOR_MOUSE else ():
            if what == "release" and more[0] == name:
                return used
            if what == "text" or what == "press" and more[0] not in FOR_MOUSE:
                return False
            used = used or what in ("down", "wheel", "push")
        return used

    # Before the first event ----------------------------------------------------------------------------------------------------

    def prepare(self):
        act.check()
        if watch.used and time.monotonic() - watch.used < 0.3:
            raise self.their_hand()
        until = time.monotonic() + 2
        while owner_holds():
            if time.monotonic() > until:
                raise Ended("owner", "The owner is holding a key or a mouse button.")
            time.sleep(0.03)
            self.check()
        if self.window:
            self.allowed(self.window)
        first = next(((i, what, *more) for i, (what, *more) in enumerate(self.events)
                      if what in ("text", "down", "wheel") or what == "press" and i not in self.free), None)
        if first and first[1] in ("text", "press") and first[2] not in MEDIA:
            self.front()
        if any(what == "text" or what == "press" and len(more[0]) == 1 for what, *more in self.events):
            self.ask_focus()
        self.due = time.monotonic()
        self.limit = self.due + self.total

    @staticmethod
    def allowed(window):
        if window == desk.own or desk.is_ours(window):
            raise no("This is a window of LAL Air itself.")
        act.allowed(window)

    @staticmethod
    def their_hand():
        return Ended("owner", "The owner has used the mouse or the keyboard themselves.")

    # Time ----------------------------------------------------------------------------------------------------------------------

    def check(self):
        """What ends everything: looked at before each event, and while nothing happens."""
        act.check()
        now = time.monotonic()
        if self.ending.is_set():
            raise Ended("cut", "This was ended before the rest was sent.")
        if watch.used and watch.used > self.began:
            raise self.their_hand()
        if now > self.limit:
            raise no("This took much longer than it should, so the rest was not sent.")
        # Their mouse. What a program does with the pointer is not their hand, so the mouse itself must have told of a movement too.
        stirring = watch.stirring(now)
        if self.seen:
            left, top, _ = here().pointer()
            if stirring:
                self.pushed.append((now, left - self.seen[0], top - self.seen[1]))
            self.seen = left, top
            while self.pushed and now - self.pushed[0][0] > watch.MOMENT:
                self.pushed.popleft()
            ways = itertools.accumulate(complex(*push[1:]) for push in reversed(self.pushed))
            far = any(abs(way) >= watch.REACH for way in ways)
        else:
            far = stirring >= STEADY
        if far:
            watch.theirs("mouse", now)
            raise self.their_hand()

    def go(self, duration):
        """Lets so much time go by, counted from when the last event was due, so that small delays do not add up."""
        self.due = max(self.due, time.monotonic() - 0.02) + duration
        looked = 0
        self.check()
        while (left := self.due - time.monotonic()) > 0.0002:
            time.sleep(min(left, TICK))
            self.check()
            if self.keys and time.monotonic() - looked > 0.02:
                looked = time.monotonic()
                self.keep(left)

    def keep(self, left):
        """A held key does not go on in a window that has come between."""
        pressed = {more[0]: i for i, (what, *more) in enumerate(self.events[:self.at]) if what == "press"}
        if all(pressed.get(name) in self.free or name in MEDIA for name in self.keys):
            return
        front = self.holder()
        if self.is_right(front):
            return
        # What only waits to be let go has done its work: ctrl+s has opened its window.
        more = any(what not in ("release", "up", "wait") for what, *_ in self.events[self.at + 1:])
        if front and (more or left > 0.15):
            raise self.elsewhere(front)

    # The mouse -----------------------------------------------------------------------------------------------------------------

    def one(self, what, *more):
        self.go(0)
        getattr(self, {"move": "move", "push": "push", "down": "down", "up": "up", "wheel": "wheel", "press": "press", "release": "release",
                       "text": "type", "wait": "go"}[what])(*more)

    def lead(self, to):
        with act.holding:
            self.check()
            if self.buttons:
                act.grip = self.start
            here().move(*to)
            here().flush()
            self.told = self.seen = to

    def move(self, across, down, duration):
        start, steps = self.told or here().pointer()[:2], max(1, round(duration / TICK))
        for i in range(1, steps + 1):
            to = (across, down) if i == steps else tuple(round(a + (b - a) * i / steps) for a, b in zip(start, (across, down)))
            if i == steps:
                board.follow(*to)
            self.moved = self.moved or self.start is not None
            self.lead(to)
            self.go(duration / steps)

    def push(self, across, down, duration):
        """The mouse itself, for programs that hide the pointer. Where the pointer is after that, nobody knows."""
        self.told = self.seen = None
        self.pushed.clear()
        steps, gone = max(1, round(duration / TICK)), (0, 0)
        for i in range(1, steps + 1):
            to = round(across * i / steps), round(down * i / steps)
            if to != gone:
                with act.holding:
                    self.check()
                    here().push(to[0] - gone[0], to[1] - gone[1])
                    here().flush()
            gone = to
            self.go(duration / steps)

    def away(self):
        """How far the pointer is from where it was sent."""
        return max(abs(a - b) for a, b in zip(here().pointer(), self.told)) if self.told else 0

    def under(self, window, other=0):
        """The pointer is where it was sent, and the right window lies under it. Returns the place."""
        for i in range(9):
            if (far := self.away()) <= 2:
                break
            if i == 8:
                if far <= NEAR:         # a tremor of the mouse is no reason to stop: the press itself goes to the right place
                    break
                raise no("The pointer does not go there: a program holds it, or hides it to turn a view. "
                         "Such a program is steered with relative movements.")
            if i == 4:
                self.lead(self.told)
            time.sleep(TICK)
            self.check()
        at = self.told or here().pointer()[:2]
        board.follow(*at)
        if desk.is_ours_at(*at):
            raise no("A window of LAL Air covers this place.")
        found = desk.at(*at)
        if found != window and not (other and found == other):
            title = "" if not found or desk.is_private(found) else short(desk.name_of(found), 60)
            raise Ended("moved", f"“{title}” lies at this place now." if title else "Another window lies at this place now." if found
                        else "Nothing lies at this place any more.")
        self.allowed(found)
        return at

    def button(self, what, name):
        """To the place in the same moment, so that no hand on the mouse, however much it trembles, comes between the two."""
        with act.holding:
            self.check()
            if self.away():
                here().move(*self.told)
                self.seen = self.told
            if what == "down":
                act.down("button", BUTTONS[name])
            else:
                self.lift("button", BUTTONS[name])

    def down(self, name):
        window, called = self.over[self.at]
        at = self.under(window)
        press = name, window, called, at
        if called:
            self.called(window, at, called, press == self.clicked and time.monotonic() - self.pointed < TWICE)
        if act.show and time.monotonic() - self.pointed > 0.5:
            board.mark(*at)
        self.button("down", name)
        if not self.buttons:
            self.start, self.grabbed, self.moved = at, window, False
        self.buttons.add(name)
        self.pointed, self.clicked = time.monotonic(), press
        self.unsure()

    def called(self, window, at, name, again):
        """The owner said yes to this control, or it is pressed more than once, so it is asked for its name once more. `again`: this is the second
        press of a double click. A program that needs longer for its answer than between two of these gets it without: it knew the first one."""
        until, name_ = time.monotonic() + (0.1 if again else 1.5), short(name, 60)
        thing, late = self.answered(lambda: ask(window, at), until)
        if late and not again:
            raise no(f"The program has not said in time whether “{name_}” is still there, so it was not pressed. Try again in a moment.")
        if not late and not thing:
            raise Ended("moved", f"The program does not say whether “{name_}” is still there.")
        if not late and plain(thing.name) != plain(name):
            raise Ended("moved", f"“{name_}” is not at this place any more.")
        self.check()

    def answered(self, begin, until, question=None):
        """(the control, whether nobody knows it, because the program was late). It is asked again for as long as there is time."""
        while True:
            question = question or begin()
            while not (done := question["done"].wait(TICK)) and time.monotonic() < until:
                self.check()
            if done and not question["late"]:
                return question["thing"], False
            if time.monotonic() >= until:
                return None, True
            question = None
            time.sleep(TICK)
            self.check()

    def up(self, name):
        if self.moved:
            self.under(self.over[self.at][0] if self.at in self.over else self.grabbed, self.grabbed)
        self.button("up", name)
        self.buttons.discard(name)
        if not self.buttons:
            self.start, self.moved = None, False
            act.grip = None
        self.pointed = time.monotonic()

    def wheel(self, across, down):
        for amount, (back, forth) in ((down, (4, 5)), (across, (6, 7))):
            for _ in range(max(1, round(abs(amount))) if amount else 0):
                self.under(self.over[self.at][0])
                with act.holding:
                    self.check()
                    act.down("button", forth if amount > 0 else back)
                    self.lift("button", forth if amount > 0 else back)
                self.go(NOTCH)

    # Keys ----------------------------------------------------------------------------------------------------------------------

    def is_right(self, front):
        """Whether what has the keyboard is what the keys are for."""
        return bool(front) and (front == self.window or is_popup(front, self.window) or here().shown(self.window) and is_popup(self.window, front))

    def holder(self):
        """The window that has the keyboard. The desktop has it while no window has, and here only when the keys are for it: else no window is
        a moment between two of them."""
        return desk.active() or (self.window if self.window and here().says(self.window, "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DESKTOP") else 0)

    @staticmethod
    def elsewhere(front):
        return Ended("moved", act.moved(front).text if front else "No window has the keyboard.")

    def front(self):
        """The right window has the keyboard. After a press of the mouse it may need a moment to get it."""
        now = time.monotonic()
        until = now + (0.8 if now - self.pointed < 1 else 0)
        while not self.is_right(front := self.holder()):
            if time.monotonic() >= (until if front else max(until, now + 0.5)):
                raise self.elsewhere(front)
            time.sleep(0.01)
            self.check()
        if desk.is_private(front):          # a page may have become private since the list began
            raise desk.left_alone()
        return front

    @staticmethod
    def lift(kind, code):
        """Lets go of one thing, if nothing has let go of it already."""
        with act.holding:
            if (kind, code) in act.held:
                act.held.remove((kind, code))
                (here().key if kind == "key" else here().button)(code, False)
                here().flush()

    def press(self, name):
        led = any(held in MODIFIERS and held not in ("shift", "rightshift") for held in self.keys)
        if self.at not in self.free and name not in MEDIA:
            self.front()
        if len(name) == 1 and not led and not self.printing:
            # A series for a game must not wait for this. A text can.
            self.printing, self.hasty = not self.not_secret(0 if self.hasty else 0.1)[1], True
        codes, down = self.codes(name, led), {code for held in self.keys.values() for code in held}
        if codes is None:
            raise no(f"There is no key “{short(name, 20)}” on this keyboard.")
        self.keys[name] = []
        for code in codes:
            if code in down:
                continue
            with act.holding:
                self.check()
                act.down("key", code)
            self.keys[name].append(code)
        if led or name in LEADING:
            self.unsure()

    def release(self, name):
        for code in reversed(self.keys.pop(name, ())):
            self.lift("key", code)

    # Which control has the keyboard --------------------------------------------------------------------------------------------

    def unsure(self):
        self.printing, self.hasty, self.focus = False, False, None

    def ask_focus(self):
        self.focus = ask()
        return self.focus

    def not_secret(self, most):
        """Only the hands can notice that the keyboard has moved into a field for a password meanwhile. Returns the control, or None, and whether
        nobody knows it, because the program has not answered in time. One that says nothing about its controls at all has answered."""
        late = self.focus and self.focus["done"].is_set() and self.focus["late"]
        thing, late = self.answered(self.ask_focus, time.monotonic() + most, None if late else self.focus)
        if thing and thing.role == "password":
            raise no("This is a field for a password. Only the owner types there.")
        return thing, late

    def field(self):
        """What can be read of the control that has the keyboard, which must be none for a password. While nobody knows that, nothing is typed."""
        self.unsure()
        thing, late = self.not_secret(SECRECY)
        if late:
            raise no(f"The program has not said yet whether this is a field for a password, so {'the rest' if self.part else 'this'} was not typed. "
                     "Try again in a moment.")
        return thing and (thing.edit or thing.node)

    # Texts ---------------------------------------------------------------------------------------------------------------------

    def type(self, text):
        if not text:
            return
        self.layout = act.layout()              # Caps Lock may have changed
        self.settle()
        # The control may be another one than a moment ago: a click or a key before this may have led there.
        node = self.field()
        before, begun, count, letters_ = self.written(node, len(text)), 0, 0, one_break(text)
        pid, front, spent = here().number(self.window, "_NET_WM_PID"), self.holder(), 0.0
        for borrowed, portion in portions(letters_, self.layout):
            if borrowed:
                act.lend(borrowed.items())
                self.still(0.2)                 # until every program has heard of the new keys
            try:
                for c in portion:
                    if (now := self.holder()) != front:
                        self.front()
                        front = now
                    if c in "\n\t":
                        self.compare(node, before, letters_[begun:count])         # before it is sent off
                    held, code = ([], borrowed[c]) if c in borrowed else self.layout.stroke(c)
                    try:
                        for one in (*held, code):
                            with act.holding:
                                self.check()
                                act.down("key", one)
                        count += 1
                        self.part += 1 + text.startswith("\r\n", self.part)
                    finally:
                        for one in (code, *reversed(held)):
                            self.lift("key", one)
                    self.still(0.004)
                    if count % AHEAD == 0 and spent < 5:        # after a stop a program would still write what waits in its line
                        asked = time.monotonic()
                        bus.replies(pid, 0.5)
                        spent += time.monotonic() - asked
                    if c not in "\n\t":
                        continue
                    # What it sets off has to be over before the next letter, and a tab may have led into another field.
                    begun = count
                    bus.replies(pid, 0.3)
                    self.still(0.03)
                    if count < len(letters_):
                        if c == "\t":
                            node = self.field()
                        before = self.written(node, len(text))
            finally:
                if borrowed:
                    bus.replies(pid, 1.0)
                    time.sleep(0.2)     # a program that is still busy with the last letters looks up their keys only then
                    act.lend(("", code) for code in borrowed.values())
        self.at += 1                    # all of it is out, whatever the program shows
        self.part = 0
        self.compare(node, before, letters_[begun:])
        self.at -= 1

    def still(self, duration):
        """A time between two letters. It is not made up for: a program needs the pause, not the pace."""
        self.due = time.monotonic()
        self.go(duration)

    def settle(self):
        """The first letters of a text get lost where the keyboard is still on its way. So the window has to be the same for a moment."""
        until, front, since = time.monotonic() + 1, self.front(), time.monotonic()
        while time.monotonic() - since < 0.05 and time.monotonic() < until:
            time.sleep(0.01)
            self.check()
            if (now := self.front()) != front:
                front, since = now, time.monotonic()

    @staticmethod
    def written(node, length):
        """What stands before the caret of this control, or None when it does not say."""
        if not node:
            return None
        most = min(length, MOST) + 400
        caret, = bus.ask(bus.tells(node, "Text", "CaretOffset"), seconds=0.4)
        if caret is None or caret < 0:
            return None
        text, = bus.ask(bus.asks(node, "Text", "GetText", "(ii)", max(0, caret - most), caret), seconds=0.4)
        return Written((node.bus, node.path), text, caret <= most)

    def compare(self, node, before, typed):
        """Compares a piece of the text with what the program shows. Another text ends the list: nothing is typed twice, and no Enter sends it off."""
        if not typed.strip():
            return
        typed, began, seen, first = typed[-MOST:], time.monotonic(), None, 0.0
        verdict = letters.UNKNOWN
        while node and self.spent < 3:
            after = self.written(node, len(typed))
            if not after or after.text is None:
                verdict = letters.UNKNOWN
                break
            verdict, shown = letters.compare(before, after, typed, self.layout.bare)
            now = time.monotonic()
            if verdict == letters.SAME or verdict == letters.OTHER and seen == shown and now - first >= 0.25:
                break                   # a page that tells of its text late is not taken for a wrong one
            if verdict != letters.OTHER:
                seen = None
            elif seen != shown:
                seen, first = shown, now
            if now - began > (0.2 if verdict == letters.UNKNOWN else 0.8):
                verdict = letters.UNKNOWN
                break
            time.sleep(0.04)
            self.check()
        self.spent += time.monotonic() - began
        what = verdict if verdict in (letters.SAME, letters.OTHER) else letters.UNKNOWN
        if what != letters.SAME or not self.heard:
            self.heard = what
        if what == letters.OTHER:
            shown, typed = letters.part(shown, typed)
            raise Ended("text", f"The program shows “{shown}” where “{typed}” was typed.")


def ask(window=0, place=None):
    """Which control lies at a place of a window; without them: which has the keyboard. Asked on another thread, because a program can take long to
    say it. `late` in the answer: it did not say it in time, so nobody knows."""
    question = {"window": window, "place": place, "done": threading.Event(), "thing": None, "late": False}
    if not any(thread.name == "focus" for thread in threading.enumerate()):
        threading.Thread(target=answer, daemon=True, name="focus").start()
    questions.put(question)
    return question


def answer():
    """One thread for all these questions, because each thread has a connection to the X server of its own, and that takes only so many."""
    while True:
        question = questions.get()
        try:
            panes = desk.panes()
            window = question["window"] or desk.keyboard(panes)
            pane = next((pane for pane in panes if pane.window == window), None)
            if pane and not pane.private:
                question["thing"], question["late"] = see.control(pane, question["place"])
        except Exception as error:          # the window has just gone, for example
            log(f"which control this is: {error!r}")
        question["done"].set()


def one_break(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def plain(name):
    return " ".join((name or "").lower().split()).rstrip("….").strip()


def latin(c):
    """The key of a letter in any of the layouts that the owner can change to, or 0."""
    d = here()
    return next((code for group in range(4) for code in range(8, 256) if x.XkbKeycodeToKeysym(d.at, code, group, 0) == ord(c)), 0)

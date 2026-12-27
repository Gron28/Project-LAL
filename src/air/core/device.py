"""The screen, the mouse and the keyboard as the model has them.

The model sees pictures and speaks in their pixels. Here is the only place where a pixel of a picture becomes a place of the desktop, where a picture
gets its size, and where input waits until it may go out. Nothing in here judges: what is told are facts of this computer.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
import math
import threading
import time

from ..basics import Trouble
from ..brain import Stopped
from ..desktop.port import Refused
from .kinds import Sent, Shot, Stir

# A model counts a picture in patches of 28 × 28 pixels and makes a larger one smaller without a word; its places then mean another picture. 1568
# pixels and 1568 patches are kept as they are by every model that is used here, newer ones take more:
# platform.claude.com/docs/en/build-with-claude/vision
PATCH, EDGE, PATCHES = 28, 1568, 1400
QUIET, PATIENCE = 0.8, 20       # seconds: how long the owner's hand must rest before ours moves, and how long that is waited for
JUST = 0.5                      # seconds after a rest() in which the screen is not looked at once more before something is sent
CUT = "cut", "This was ended before anything was sent."
CHANGED = "The owner has used the computer since the last picture, and the screen has changed. Take a new picture."
BUSY = "The owner is using the mouse or the keyboard themselves."
# A clock changes once a second and is none of the owner's doing. So long is looked for what changes by itself, and so long is that remembered.
WATCH, ALIVE = 1.2, 120.0
# A picture of only what has changed: so many pixels of the last whole picture are shown around it, because a change without its surroundings tells
# little; no side is shorter than eight patches, because the documentation warns of pictures below 200 pixels; and when it costs more than this share
# of a whole picture, the whole one is worth more.
ROOM, LEAST, SHARE = 56, 8 * PATCH, 0.4
# What covers no more than this share of the monitor, some 180 x 45 pixels of a usual one, and changes by itself, is told but not shown: a clock. By
# itself: so many times at one place while nobody had done anything. Of more than so many places nobody keeps track, and the whole picture comes.
SMALL, TIMES, PLACES = 0.004, 3, 3
# How long a program may take to show the first thing after an event, by the kind of the last one.
REACTS = {"down": 0.7, "up": 0.7, "press": 0.5, "release": 0.5, "text": 0.5, "wheel": 0.4, "move": 0.3, "push": 0.3}


def patches(width, height):
    """What a picture costs a model that sees."""
    return math.ceil(width / PATCH) * math.ceil(height / PATCH)


def fits(width, height, edge=EDGE, most=PATCHES):
    return math.ceil(max(width, height) / PATCH) * PATCH <= edge and patches(width, height) <= most


def fit(width, height, edge=EDGE, most=PATCHES):
    """The largest size with these proportions that a model sees as it is. The rule is the published one, so that nobody makes it smaller again."""
    if fits(width, height, edge, most):
        return width, height
    if height > width:
        return fit(height, width, edge, most)[::-1]
    good, bad = 1, width
    while good + 1 < bad:
        wide = (good + bad) // 2
        good, bad = (wide, bad) if fits(wide, max(1, round(wide * height / width)), edge, most) else (good, wide)
    return good, max(1, round(good * height / width))


class Device:
    """`held`, an event: while it is set nothing is sent, and whoever wants to send waits. The stop and cut() end the waiting."""

    def __init__(self, desk, stop, edge=EDGE, most=PATCHES):
        self.desk, self.stop, self.edge, self.most = desk, stop, edge, most
        self.shot, self.screens = None, []      # the picture that the places of the model belong to; the monitors at that moment
        self.held, self.quiet, self.patience = threading.Event(), QUIET, PATIENCE
        self.chosen, self.known, self.last = None, 0.0, ""      # a monitor that was asked for, and what was in front then; when we last saw it
        self.turn, self.small = threading.RLock(), threading.Lock()         # one thing at a time; and what cut() needs while one is running
        self.run, self.runs, self.cutting, self.stale = 0, 0, False, False      # `stale`: the owner changed what the last picture shows
        self.doubt, self.alive = [], []         # boxes of what has changed and may be the owner's doing; (box, when) of what changes by itself
        # A box around everything that has changed since the model saw it; () for nothing, None when nobody knows. `shown`: patches of the pictures of
        # parts since the last whole one. `minor`: places of small things that were left out. `ticks`: (box, when) of small things that have changed
        # while nobody did anything. These decide only about pictures; what counts for the hand of the owner is above.
        self.unseen, self.shown, self.minor, self.ticks = None, 0, [], []
        self.rested = -1e9                      # when the last rest() was over
        self.calm, self.sent, self.at = True, False, None       # whether the last rest() ended in one; whether input went out since; our pointer

    def warm(self):
        """The first question about controls takes a moment. Asked when a call begins, nobody waits for it later."""
        try:
            self.desk.spot()
        except (Trouble, Stopped):
            pass

    # Seeing ------------------------------------------------------------------------------------------------------------

    def look(self, box=None, longest=None, screen=None):
        """A Shot of the whole monitor. It is remembered: from now on all places are pixels of this picture. Without `screen` it is the monitor that
        was asked for last, until another window comes to the front, and then the one with that window. `longest` can make the picture smaller; 0
        makes none. `box`, (x, y, width, height) in pixels of the remembered picture, is looked at closer; that changes nothing for the places.
        There is always a Shot: without a picture it says why."""
        why = ""
        for _ in range(2):              # a helper that has just died is started again with the next question
            with self.turn:
                try:
                    return self._closer(box, longest) if box else self._whole(longest, screen)
                except Refused as refused:
                    return Shot(why=str(refused))
                except Trouble as trouble:
                    why = str(trouble)
        return Shot(why=why)

    def _whole(self, longest, screen):
        self.screens, since = self.desk.screens(), time.monotonic()
        many = len(self.screens)
        if screen is not None and not 0 <= screen < many:
            return Shot(why=f"There is no such screen. This computer has {many}." if many else "This computer has no screen.")
        asked = screen is not None
        if screen is None and many > 1:
            now = self.desk.shot(longest=0)
            screen = self.chosen[0] if self.chosen and self.chosen[1] == now.front and self.chosen[0] < many else now.screen
        elif screen is None:
            screen = 0 if many else None
        if longest == 0:
            return self.desk.shot(screen=screen, longest=0)
        edge = min(self.edge, longest or self.edge)
        size = tuple(self.screens[screen]["box"][2:]) if screen is not None else (edge, edge)
        side = max(fit(*size, edge, self.most))
        for _ in range(5):
            shot = self.desk.shot(screen=screen, longest=side)
            if not shot.picture or fits(*shot.size, edge, self.most):
                break
            if tuple(shot.area[2:]) == size:
                side = max(shot.size) - 1       # it rounds the shorter side in another way than we do
            else:
                size = tuple(shot.area[2:])     # the monitor has another size since a moment ago
                side = max(fit(*size, edge, self.most))
        else:
            return replace(shot, picture=b"", size=(0, 0), why="The screen changes its size all the time.")
        if shot.picture:
            if tuple(shot.area) not in self._areas():
                self.screens = self.desk.screens()
            self.shot, self.known, self.stale, self.doubt = shot, since, False, []
            self.unseen, self.shown, self.minor, self.calm = (), 0, [], True
            if asked:
                self.chosen = screen, shot.front
        return shot

    def _closer(self, box, longest):
        if not self.shot:
            return Shot(why="There is no picture yet. Take one of the whole screen first.")
        (left, top, width, height), (wide, high) = self.shot.area, self.shot.size
        x, y, across, down = (float(n) for n in box)
        a, b = max(0, math.floor(x * width / wide)), max(0, math.floor(y * height / high))
        c, d = min(width, math.ceil((x + across) * width / wide)), min(height, math.ceil((y + down) * height / high))
        if across <= 0 or down <= 0 or a >= c or b >= d:
            return Shot(why=f"This part lies outside of the picture, which is {wide}x{high}.")
        long = max(c - a, d - b)
        grown = 2.0 if long >= 400 else min(4.0, 800 / long)        # small letters are read better when they are larger
        size = fit(max(1, round((c - a) * grown)), max(1, round((d - b) * grown)), min(self.edge, longest or self.edge), self.most)
        return self.desk.shot(box=(left + a, top + b, c - a, d - b), longest=max(size))

    # Only what is new -----------------------------------------------------------------------------------------------------

    def news(self):
        """For a model that keeps every picture that it got: (a Shot, its place). It shows only what the model has not seen yet. The place is a box in
        the last whole picture, as sharp as there, and all places go on belonging to that one; () when there is nothing to show; None when this is a
        whole picture, because much has changed, another window came, or nobody knows."""
        with self.turn:
            try:
                place = self._place()
                if place is not None:
                    shot = self._part(place) if place else self._whole(0, None)
                    good = shot.picture if place else not shot.why and tuple(shot.area) == tuple(self.shot.area)
                    if good and shot.front == self.shot.front and _windows(shot) == _windows(self.shot):
                        if place:
                            self.unseen, self.shown = (), self.shown + patches(*shot.size)
                            self.minor = [box for box in self.minor if not _inside(box, shot.area)]
                        return shot, place
            except Trouble:
                pass                            # the whole look meets the same, and tells why
            return self.look(), None

    def _place(self):
        """Where in the last whole picture everything lies that the model has not seen, with room around it. () for nowhere, None for “all”."""
        if not self.shot or not self.shot.picture or self.unseen is None or self.stale or self.doubt:
            return None
        if not self.calm or len(self.minor) > PLACES:
            return None
        if not self.unseen:
            return ()
        (left, top, width, height), (wide, high), (x, y, across, down) = self.shot.area, self.shot.size, self.unseen
        if x < left or y < top or x + across > left + width or y + down > top + height:
            return None                         # on another monitor
        a, across = _roomy((x - left) * wide / width, (x + across - left) * wide / width, wide)
        b, down = _roomy((y - top) * high / height, (y + down - top) * high / height, high)
        whole, part = patches(wide, high), patches(across, down)
        # After many parts nobody has the whole in mind any more. So together they never cost more than one whole picture, and then that one comes.
        return (a, b, across, down) if part <= SHARE * whole and self.shown + part <= whole else None

    def _part(self, place):
        (left, top, width, height), (wide, high), (x, y, across, down) = self.shot.area, self.shot.size, place
        a, b = math.floor(x * width / wide), math.floor(y * height / high)
        c, d = min(width, math.ceil((x + across) * width / wide)), min(height, math.ceil((y + down) * height / high))
        return self.desk.shot(box=(left + a, top + b, c - a, d - b), longest=max(across, down))

    def _notice(self, stir, since):
        """Keeps what has changed until the model has seen it. `since`: when anybody looked last before that."""
        if stir.changed and not (stir.parts or stir.box):
            self.unseen = None                  # something, and nobody knows what
        if self.unseen is None or not self.shot:
            return
        for box in (stir.parts or (stir.box,)) if stir.changed else ():
            if self._is_small(box) and (self._ticks(box) or self._in_bar(box)) and not self._acted(since):
                self.minor = [one for one in self.minor if not _near(one, box)] + [tuple(box)]
            else:
                self.unseen = _around([self.unseen, box])
        # A film or a game that is played inside of a window looks different each time. A turning wheel does so, too, and only its place is told.
        if stir.restless and not self._is_small(stir.restless):
            self.unseen = _around([self.unseen, stir.restless])

    def _is_small(self, box):
        return box[2] * box[3] <= SMALL * self.shot.area[2] * self.shot.area[3]

    def _ticks(self, box):
        """Whether something small has changed there again and again while neither the owner nor we did anything."""
        return sum(_near(box, one) and _near(one, box) for one, when in self.ticks if time.monotonic() - when < ALIVE) >= TIMES

    def _in_bar(self, box):
        """Whether it lies in the taskbar, where a clock and the signs of other programs change, and our pointer was not there."""
        bars = [pane.window.box for pane in self.shot.panes if pane.kind == "taskbar" and _inside(box, pane.window.box)]
        return bool(bars) and not (self.at and any(_inside((*self.at, 1, 1), bar) for bar in bars))

    def by_itself(self, box):
        """Whether something was seen to change there without anybody's doing."""
        return self._lives(box) or self._ticks(box)

    def rest(self, change=None, most=None, still=0.25):
        """A Stir: whether the screen has reacted to what was sent last, and whether it is still. Without numbers the kind of the last event decides
        how long a reaction is waited for."""
        change = REACTS.get(self.last, 0.0) if change is None else change
        with self.turn, self._running():
            since = time.monotonic()
            try:
                stir = self.desk.stir(change=change, still=still, most=3.0 if most is None else most)
            except Trouble:
                self.unseen = None
                return Stir(True, False)        # nobody knows, and the next picture shows it
            self._notice(stir, self.known)
            self.known, self.calm, self.sent, self.rested = since, stir.still, False, time.monotonic()
            return stir

    def spot(self, x=None, y=None):
        """A Spot: what lies at a place of the desktop, or without a place what has the keyboard."""
        with self.turn:
            return self.desk.spot(x, y)

    def place(self, x, y):
        """A pixel of the remembered picture as a place of the desktop."""
        if not self.shot:
            raise Refused("There is no picture yet. Take one of the whole screen first.", "gone")
        return self.shot.desktop(x, y)

    # Acting ------------------------------------------------------------------------------------------------------------

    def go(self):
        """Opens the way that the owner's hand has closed. The helper does nothing after a click of theirs until it hears this, so it comes right
        before whatever is asked of `desk` directly: open, open_place, bring, shut, arrange. After a stop of the owner it raises Stopped."""
        if self.stop.is_set():
            raise Stopped()
        self.desk.go()
        # Looked at again after "go": a stop that came before it is seen here, and one that comes later closes the way again.
        if self.stop.is_set():
            self.desk.stop()
            raise Stopped()

    def aim(self, events):
        """These are being checked and may be sent next. When they begin with a way of the pointer, what shows it sets off now."""
        if events and events[0][0] == "move" and not events[0][3] and not self.held.is_set() and not self.stop.is_set():
            self.desk.aim(*events[0][1:3])

    def play(self, events, keys_to="", over=()):
        """Sends input, see desktop/port.py, and tells what was sent: a Sent. Places are those of the desktop. It waits until the owner lets it and
        their hand rests. Nothing is sent when they have changed the screen since we last knew it, or when the monitor is another one."""
        events = [list(event) for event in events]
        with self.turn, self._running():
            try:
                why, text, before = self._ready()
            except Trouble as trouble:      # the helper has just ended: whatever it was asked, nothing of this list went out
                why, text, before = "refused", str(trouble), None
            if not why:
                self.go()
                if self.cutting:
                    why, text = CUT
            if why:
                return Sent(0, len(events), why, text, before=before)
            self.last = next((event[0] for event in reversed(events) if event[0] in REACTS), "")
            self.sent, self.at = True, next((tuple(event[1:3]) for event in reversed(events) if event[0] == "move"), self.at)
            try:
                sent = self.desk.play(events, keys_to, over)
            except Refused as refused:
                sent = Sent(0, len(events), {"moved": "moved", "stopped": "stopped"}.get(refused.kind, "refused"), str(refused))
            except Trouble as trouble:
                sent = Sent(0, len(events), "unknown", str(trouble))
            if sent.why == "stopped":
                if self.stop.is_set():
                    raise Stopped()
                sent = replace(sent, why="owner")       # without the event it was the owner's hand that ended it
            return replace(sent, before=before)

    def _ready(self):
        """Waits until something may be sent. Returns ("", "", what has changed on the screen meanwhile), or why nothing may be sent.
        The owner's clicks, wheel and keys count, and only when something has changed that does not change by itself. A mouse that was only moved is
        waited for, and refuses nothing."""
        until, before, rounds = time.monotonic() + self.patience, None, 0
        while True:
            if self.stop.is_set():
                raise Stopped()
            if self.cutting:
                return *CUT, None
            if self.held.is_set():
                until = time.monotonic() + self.patience
                self.stop.wait(0.05)
                continue
            idle = self.desk.idle() if "watch" in self.desk.able else math.inf
            if idle < self.quiet and time.monotonic() <= until:
                self.stop.wait(min(0.1, self.quiet - idle))
                continue
            if idle < self.quiet and self.desk.acted() < self.quiet:
                return "owner", BUSY, None
            if self.stale:
                return "owner", CHANGED, None
            if not self.shot:
                return "", "", None
            self.screens = self.desk.screens()
            if tuple(self.shot.area) not in self._areas():
                return "screen", "The screen of the last picture is another one now. Take a new picture.", None
            # Right after a rest() the same question would get the same answer, as long as the owner has not touched anything since.
            if not self.doubt and "watch" in self.desk.able and time.monotonic() - self.rested < JUST and not self._acted(self.known):
                return "", "", before
            try:
                known, stir = self.known, self._compare(0)
                before = _around([before, *stir.parts])
                if self._acted(known):
                    self.doubt += stir.parts
                elif not self.sent:             # nobody did anything, and yet it has changed
                    self.ticks = [*self.ticks, *((box, time.monotonic()) for box in stir.parts if self._is_small(box))][-60:]
                self.doubt = [box for box in self.doubt if not self._lives(box)]
                if not self.doubt:
                    return "", "", before
                since, stir = time.monotonic(), self._compare(WATCH)
            except Refused:
                return "", "", before           # play() finds the same reason, and says it better
            before = _around([before, *stir.parts])
            if self._acted(since):              # and now it may be their doing again
                self.doubt += stir.parts
                continue
            # What has changed at the same place again lives by itself. Anything else may be what their click has led to, such as a page that is late.
            again = [box for box in stir.parts if any(_near(box, other) and _near(other, box) for other in self.doubt)]
            self.alive = [(box, when) for box, when in self.alive if since - when < ALIVE]
            self.alive += [(tuple(box), since) for box in (*again, stir.restless) if box]
            late, rounds = [box for box in stir.parts if not self._lives(box)], rounds + 1
            self.stale = bool(late) and rounds > 1 or not all(map(self._lives, self.doubt))
            self.doubt += late

    def _acted(self, since):
        return "watch" in self.desk.able and self.desk.acted() < time.monotonic() - since

    def _compare(self, seconds):
        """A Stir with the parts that are different from when anybody looked last. With `seconds` the screen is watched for so long."""
        since = time.monotonic()
        stir = self.desk.stir(change=seconds, still=seconds, most=seconds)
        self._notice(stir, self.known)
        self.known = since
        return replace(stir, parts=(stir.parts or (stir.box or tuple(self.shot.area),)) if stir.changed else ())

    def _lives(self, box):
        """Whether something was seen to change there by itself."""
        return any(_near(box, other) and time.monotonic() - when < ALIVE for other, when in self.alive)

    def _areas(self):
        return [tuple(screen["box"]) for screen in self.screens]

    @contextmanager
    def _running(self):
        with self.small:
            self.runs += 1
            self.run, self.cutting = self.runs, False
        try:
            yield
        finally:
            with self.small:
                self.run = 0

    def cut(self):
        """Ends a play() or a rest() that is running, from any thread and without waiting for it. The next one works at once."""
        with self.small:
            if not self.run or self.cutting:
                return
            self.cutting = True
            run = self.run
            self.desk.cut()
        threading.Thread(target=self._insist, args=(run,), daemon=True).start()

    def _insist(self, run):
        """The first message may have been faster than the request that it is meant for."""
        for _ in range(100):
            time.sleep(0.05)
            with self.small:
                if self.run != run:
                    return
                self.desk.cut()


def _around(boxes):
    boxes = [box for box in boxes if box]
    if not boxes:
        return None
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    return left, top, max(box[0] + box[2] for box in boxes) - left, max(box[1] + box[3] for box in boxes) - top


def _roomy(start, end, most):
    """One direction of a part of a picture: (where it begins, how long it is). Whole patches cost the same as begun ones, so they are filled; two
    pixels stay free, because the helper rounds in its own way."""
    start, end = max(0, math.floor(start) - ROOM), min(most, math.ceil(end) + ROOM)
    long = min(most, max(LEAST, math.ceil((end - start) / PATCH) * PATCH) - 2)
    return min(max(0, start - (long - (end - start)) // 2), most - long), long


def _inside(box, other):
    return other[0] <= box[0] and other[1] <= box[1] and box[0] + box[2] <= other[0] + other[2] and box[1] + box[3] <= other[1] + other[3]


def _windows(shot):
    """The windows that lie on the screen. Menus and hints are none of them: they come and go, and a picture of the part has them."""
    return {pane.window.id for pane in shot.panes if pane.kind in ("window", "terminal") and not pane.away}


def _near(box, other):
    """Whether it lies where the other one is, or a little beside it, like the hand of a clock. What is much larger is something else."""
    (x, y, width, height), (left, top, wide, high) = box, other
    across, down = min(120, max(48, wide)), min(120, max(48, high))
    return left - across <= x and top - down <= y and x + width <= left + wide + across and y + height <= top + high + down

"""Noticing the owner's own mouse and keyboard, so that they always come first. Which keys they press is neither kept nor told.

The X server tells of every input before any window gets it, together with the device that it comes from. What this helper makes itself comes from
a device of its own, whose name contains XTEST.
"""
from collections import deque
import threading
import time

from base import say
import board
import desk
from x11 import Display, here, x

REACH, MOMENT = 8, 0.25                     # pixels within seconds that count as a movement
KEY, KEY_UP, BUTTON, MOTION = 13, 14, 15, 17
ESCAPE = 0xff1b
on = False                                  # whether to tell what is noticed
used, pressed = None, None                  # when the owner last used mouse or keyboard; where they last pressed a button, and when
hand = None                                 # when they last pressed a button or a key or turned the wheel; a mouse that was only moved does not count
told = {}
busy = threading.Event()                    # while the helper leads the pointer itself, act.Hand or play.Run notices the owner's hand on the mouse
stirs = deque(maxlen=64)                    # when their mouse moved meanwhile, however little


def start():
    """"" when it works, or why not."""
    ready, problem = threading.Event(), []

    def run():
        try:
            d = Display()
            if not d.listen():
                problem.append("LAL Air cannot notice when you use the mouse or the keyboard yourself, because this X server does not tell of it.")
        finally:
            ready.set()
        if not problem:
            Watcher(d).run()
    threading.Thread(target=run, daemon=True, name="watch").start()
    ready.wait(5)
    return problem[0] if problem else ""


class Watcher:
    def __init__(self, d):
        self.d, self.devices, self.trail, self.escape_down, self.escaped = d, {}, deque(), False, 0
        self.rest = d.pointer()[:2]

    def run(self):
        for event in self.d.events(lambda: False):
            if event:
                self.take(*event)

    def take(self, kind, device, detail):
        now = time.monotonic()
        if device not in self.devices:
            self.devices[device] = "XTEST" in self.d.device(device)
        if self.devices[device]:
            if kind == MOTION:
                self.trail.clear()
                self.rest = self.d.pointer()[:2]
        elif kind in (KEY, KEY_UP):
            self.key(kind == KEY, x.XkbKeycodeToKeysym(self.d.at, detail, 0, 0) == ESCAPE, now)
        elif kind == MOTION:
            left, top, _ = self.d.pointer()
            if busy.is_set():
                self.trail.clear()
                stirs.append(now)
            elif self.moved((left, top), now) and not is_ours(left, top):
                theirs("mouse", now, act=False)
            self.rest = left, top
        elif kind == BUTTON:
            left, top, _ = self.d.pointer()
            if not is_ours(left, top):
                if detail < 4:
                    global pressed
                    pressed = left, top, now
                theirs("click" if detail < 4 else "mouse", now)

    def key(self, down, escape, now):
        front = desk.active()
        if down and front != desk.own and not desk.is_ours(front):
            theirs("keys", now)
        if escape:
            if down and not self.escape_down:
                twice = bool(self.escaped) and now - self.escaped < 1
                self.escaped = 0 if twice else now
                tell("escape twice" if twice else "escape", now, 0)
            self.escape_down = down
        elif down:
            self.escaped = 0

    def moved(self, at, now):
        """More than a table that is being shaken."""
        while self.trail and now - self.trail[0][0] > MOMENT:
            self.trail.popleft()
        if not self.trail:
            self.trail.append((now, self.rest))
        far = any((x_ - at[0]) ** 2 + (y - at[1]) ** 2 >= REACH ** 2 for _, (x_, y) in self.trail)
        if far:
            self.trail.clear()
        else:
            self.trail.append((now, at))
        return far


def is_ours(left, top):
    """Whether our own terminal or anything else of ours lies there."""
    d = here()
    return desk.is_ours_at(left, top) or desk.own > 0 and d.at_place(left, top) == d.top(desk.own)


def theirs(what, now, act=True):
    global used, hand
    used = now
    if act:
        hand = now
    board.leave()           # the next press there is theirs, perhaps on “Stop”
    tell(what, now, 0.25)


def stirring(now):
    """How often their mouse has moved within the last moment."""
    return sum(now - when < MOMENT for when in list(stirs))


def tell(what, now, pause):
    if on and now - told.get(what, -9) >= pause:
        told[what] = now
        say({"event": "owner", "what": what})


def idle():
    """Seconds since the owner's own last input outside our terminal, and where they last pressed a mouse button."""
    now = time.monotonic()
    return {"seconds": round(now - used, 2) if used else 1000, "clicked": [*pressed[:2], round(now - pressed[2], 2)] if pressed else None}


def acted():
    """Seconds since their last click, turn of the wheel or key outside our terminal."""
    return round(time.monotonic() - hand, 2) if hand else 1000


def pointer():
    """Where the mouse rests, or None over our own windows."""
    left, top, _ = here().pointer()
    return None if is_ours(left, top) else [left, top]

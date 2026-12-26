"""What Air itself writes over the screen: the small line that tells what it does, and the card of a reminder. What Claude draws is core/board.py.

Everything here is also told in words, so nothing is lost when it goes away, and a terminal without a screen gets the same.
"""
from __future__ import annotations

import threading
import time

from .basics import Stopped, Trouble
from .canvas import scene
from .desktop.port import Refused

CALLS = 8                       # so many times a reminder changes its frame, before it only stands there


class Guide:
    def __init__(self, desk):
        self.desk = desk
        self.shown = set()          # the layers that stay on the screen until somebody takes them away
        self.due, self.rings = [], threading.Lock()     # the reminders that nobody has taken away yet

    @property
    def draws(self):
        return "draw" in self.desk.able

    def screen(self):
        """The monitor on which something is written."""
        return (self.desk.screens() or [{"box": (0, 0, 1280, 720), "scale": 1.0, "main": True}])[0]

    def remind(self, text, say):
        """A reminder in the middle of the screen. It stays until its owner presses its button or says that they have seen it. Those that come
        meanwhile stand with it. For the first seconds it calls, because whoever looks at something else sees what changes."""
        if not self.draws:
            return False
        label, at = say("timer rings", what="").strip(" :"), time.strftime("%H:%M")
        with self.rings:
            self.due += [(at, line.removeprefix(f"{label}:").strip()) for line in text.split("\n") if line.strip()]
            number = len(self.due)
            self.shown.add("reminder")
        screen = self.screen()

        def draw(bright):
            with self.rings:
                if "reminder" not in self.shown or len(self.due) != number:
                    return False
                try:
                    self.desk.draw("reminder", scene.reminder(self.due, label, self.desk.measure, screen, bright), 0)
                except (Trouble, Stopped):
                    return False
                return True

        def call():
            for turn in range(CALLS):
                time.sleep(0.45)
                if not draw(turn % 2 == 1 and turn < CALLS - 1):
                    return
        if not draw(True):
            return False
        threading.Thread(target=call, daemon=True, name="reminder").start()
        return True

    def pill(self, text, layer="work", seconds=0):
        """A small line at the top of the monitor, so that nobody wonders who is moving the pointer."""
        if not self.draws:
            return
        screen = self.screen()
        scale, (x, y, width, _) = screen.get("scale") or 1, screen["box"]
        size = round(13 * scale)
        try:
            (wide, tall), = self.desk.measure([{"text": text, "size": size}])
            left, high, shapes = x + (width - wide) / 2, tall + 12 * scale, scene.shapes
            back = shapes.box(left - 16 * scale, y + 8 * scale, wide + 32 * scale, high, r=high / 2, fill="#1f2937", line="#ffffff55", width=scale)
            self.desk.draw(layer, [back, shapes.text(left, y + 14 * scale, text, size=size, color="#ffffff")], seconds)
        except Refused:
            pass

    def wipe(self, layer=""):
        """Take one layer away, or everything but a reminder: nobody may have seen it yet."""
        with self.rings:
            if layer:
                self.shown.discard(layer)
            else:
                self.shown &= {"reminder"}
            if layer == "reminder":
                self.due = []
        try:
            self.desk.wipe(layer)
        except Refused:
            pass

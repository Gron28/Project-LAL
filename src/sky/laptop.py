"""Another computer's screen, programs and files, reached over the connection that computer opened to this one.

The other side runs clients/windows/sky.ps1. Each request is one JSON line {"type": "do", "n": 7, "op": "click", ...} and is
answered with {"cmd": "did", "n": 7, "ok": true, ...}. Thinking and scripts stay here; the screen and the programs are there.
"""
import base64
import hashlib
import json
from pathlib import Path, PurePosixPath
import queue
import re
import sys
import threading
import time

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

from . import sandbox
from .apps import ROOT, Apps, words
from .model import Stopped
from .screen import Element, Observation, Screen

LARGEST = 40_000_000  # bytes of one shared file
OUT = threading.Lock()


def say(message):
    line = json.dumps(message, ensure_ascii=False).encode("utf-8", "replace").decode()
    with OUT:
        print(line, flush=True)


class Window:
    def __init__(self, data):
        self.data = data

    def get_xid(self):
        return self.data["id"]

    def get_name(self):
        return self.data["title"]

    def get_class_group_name(self):
        return self.data.get("class", "")

    def get_class_instance_name(self):
        return self.data.get("program", "")


class Link:
    """Requests to the other computer. Also reports how long its owner has not touched it."""

    def __init__(self, stop):
        self.stop, self.answers, self.number, self.known, self.here = stop, queue.Queue(), 0, {}, {}
        self.paused = threading.Event()

    def call(self, op, timeout=30, stoppable=True, **data):
        self.number += 1
        say({"type": "do", "n": self.number, "op": op, **data})
        left = timeout / 0.05
        while left > 0:
            if stoppable and self.stop.is_set():
                raise Stopped()
            try:
                reply = self.answers.get(timeout=0.05)
            except queue.Empty:
                left -= not self.paused.is_set()  # a paused action is answered when its owner continues
                continue
            if reply is None:
                raise RuntimeError("The connection to the other computer was closed")
            if reply.get("n") != self.number:
                continue  # an answer to something that was stopped
            if not reply.get("ok"):
                raise RuntimeError(f"The other computer could not do this ({op}): {str(reply.get('error'))[:300]}")
            return reply
        raise RuntimeError(f"The other computer did not answer within {timeout} seconds ({op})")

    # What Takeover offers for a local desktop.
    def idle(self):
        return self.call("idle", stoppable=False, timeout=10)["seconds"]

    def close(self):
        pass

    # Files: one folder is shared, nothing else of the other computer is read or written.

    def pull(self, workspace):
        listing = self.call("list")["files"]
        for name, state in listing.items():
            path = PurePosixPath(name)
            if self.known.get(name) == state or state[0] > LARGEST or path.is_absolute() or ".." in path.parts or name.startswith("."):
                continue
            sandbox.put(workspace, name, base64.b64decode(self.call("get", path=name, timeout=120)["data"]))
            self.known[name] = state
            self.here[name] = sandbox.files(workspace).get(name)

    def push(self, workspace):
        for name, state in sandbox.files(workspace).items():
            if self.here.get(name) == state or state[0] > LARGEST:
                continue
            data = base64.b64encode(sandbox.take(workspace, name)).decode()
            self.known[name] = self.call("put", path=name, data=data, timeout=120)["state"]
            self.here[name] = state


class LaptopScreen:
    difference = staticmethod(Screen.difference)

    def __init__(self, link):
        self.link, self.stop, self.revision, self.front = link, None, 0, None
        self.aim, self.stuck = None, False

    def windows(self):
        reply = self.link.call("windows")
        self.front = next((Window(w) for w in reply["windows"] if w["id"] == reply["active"]), None)
        return [Window(w) for w in reply["windows"]]

    def active(self):
        return self.front

    def observe(self):
        self.revision += 1
        reply = self.link.call("observe", timeout=40)
        loader = GdkPixbuf.PixbufLoader()
        try:
            loader.write(base64.b64decode(reply["image"]))
        finally:
            loader.close()
        image = loader.get_pixbuf()
        self.front = next((Window(w) for w in reply["windows"] if w["id"] == reply["active"]), None)
        self.stuck = bool(reply.get("stuck"))
        elements = [Element(0, e["role"], " ".join(e["name"].split())[:300], tuple(e["box"]), e.get("value", "")[:400], tuple(e["states"]),
                            node=e["key"], single=bool(e.get("single"))) for e in reply["elements"]]
        passive = {"label", "status bar", "icon"}
        elements.sort(key=lambda e: (e.role in passive, e.box[1] // 12, e.box[0]))
        for number, element in enumerate(elements, 1):
            element.id = number
        title = self.front.get_name() if self.front else ""
        summary = repr([(e.role, e.name, e.value, e.box, e.states) for e in elements])
        return Observation(self.revision, (image.get_width(), image.get_height()), title, self.front.get_xid() if self.front else 0,
                           [w["title"] for w in reply["windows"]], elements, image, Screen.thumbprint(image),
                           hashlib.sha256((title + summary).encode()).hexdigest())

    def settle(self, minimum=0.25, maximum=2.5):
        self.link.call("settle", minimum=minimum, maximum=maximum, timeout=maximum + 15)

    def current(self, element):
        place = self.link.call("current", key=element.node, name=element.name).get("place")
        self.aim = (tuple(place), element.node) if place else None
        return tuple(place) if place else None

    def activate(self, element):
        return False  # the other side decides how to press it

    def click(self, x, y, button=1, count=1):
        # With the control named, Windows can press it without borrowing its owner's mouse.
        key = self.aim[1] if self.aim and self.aim[0] == (x, y) else ""
        self.aim = None
        self.link.call("click", x=x, y=y, button=button, count=count, key=key)

    def drag(self, start, end):
        self.link.call("drag", x1=start[0], y1=start[1], x2=end[0], y2=end[1])

    def type(self, text):
        for start in range(0, len(text), 60):
            yield self.link.call("type", text=text[start:start + 60])

    def keys(self, combination):
        self.link.call("keys", keys=combination)

    def scroll(self, x, y, direction, amount=4):
        self.link.call("scroll", x=x, y=y, direction=direction, amount=amount)

    def focus(self, title, number=0):
        return self.link.call("focus", title=title, id=number).get("title")


class Program:
    def __init__(self, name, key):
        self.name, self.key = name, key

    def get_display_name(self):
        return self.name


class LaptopApps(Apps):
    """Programs of the other computer; run_script channels stay on this one."""

    def __init__(self, link):
        self.private, self.elsewhere, self.names = False, {}, {}
        self.installed = {p["name"]: Program(p["name"], p["key"]) for p in link.call("apps", timeout=60)["apps"]}
        self.channels = Apps.scripts()

    def is_terminal(self, *classes):
        return any(re.search(r"console|cascadia|terminal|powershell|pwsh|cmd|mintty|wsl|bash", name or "", re.I) for name in classes)

    def exact(self, query):
        found = [p for name, p in self.installed.items() if name.casefold() == query.strip().casefold()]
        return found[0] if len(found) == 1 else None

    def find(self, query, elsewhere=False):
        if elsewhere:
            return None
        if named := self.exact(query):
            return named
        wanted, best, high = words(query), None, 0
        for name, program in self.installed.items():
            title = words(name)
            score = sum(6 if word in title else -2 for word in wanted) - len(title) * 0.1
            if score > high:
                best, high = program, score
        return best

    def command(self, info, document=None):
        return [info.key]

    def summary(self, limit=120):
        # The Start menu also lists manuals and web pages; they would push real programs off the list.
        extra = re.compile(r"documentation|manuals?\b|release notes|website|faqs?\b|module docs|license|read ?me|private browsing", re.I)
        return ", ".join(sorted((name for name in self.installed if not extra.search(name)), key=str.casefold)[:limit])

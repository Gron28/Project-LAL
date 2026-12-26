"""The window: pages from web/, served to this computer only, and shown by a browser that is here already, without its bars.

Every web page that is open in a browser can reach 127.0.0.1. So each question needs the key that only
our own window was given, and the right host name."""
from __future__ import annotations

import http.client
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import select
import shutil
import socket
import socketserver
import sys
import threading
import time
import webbrowser

from . import door, engine, here, talks
from .here import Trouble
from .jobs import JOBS

WEB = Path(__file__).with_name("web")
FILES = {p.name: p for p in WEB.iterdir() if p.is_file()}
KINDS = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".txt": "text/plain", ".png": "image/png", ".ico": "image/x-icon",
         ".woff2": "font/woff2"}
IDLE = 180              # seconds without a sign of life from the window, then LAL ends; the window speaks up every 30
MOST = 64 << 20         # bytes of a question; pictures are large
LINE = 20               # seconds between two signs on the line that a window holds open
ASLEEP = 30             # seconds between two looks at the clock that mean: the computer slept
POLICY = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; " \
         "form-action 'none'"
SAFE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Security-Policy": POLICY,
        "Cross-Origin-Resource-Policy": "same-origin"}


def _flaw(error):
    """A flaw of ours, in a sentence. Without an answer the window would think that LAL has ended."""
    return {"trouble": str(error) if isinstance(error, Trouble) else f"Something went wrong inside LAL ({type(error).__name__})."}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version, sys_version = "LAL", ""
    timeout = 60                        # seconds that a connection may say nothing in the middle of a question, or take nothing of an answer
    disable_nagle_algorithm = True      # each word goes out at once
    wbufsize = -1                       # and what belongs together goes out together

    def log_message(self, *_):
        pass

    def _mine(self):
        """A name other than ours in the address means that some other page has pointed its own name at this computer."""
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def _start(self, code, kind, **more):
        self.send_response(code)
        for name, value in {"Content-Type": f"{kind}; charset=utf-8", **SAFE, **more}.items():
            self.send_header(name, value)
        self.end_headers()

    def _say(self, code, body, kind="application/json"):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
        self._start(code, kind, **{"Content-Length": str(len(body))})
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        name = self.path.partition("?")[0].lstrip("/") or "index.html"
        if name == "lal.ico":
            name = f"lal{here.ground()}.ico"
        try:
            if not self._mine():
                raise KeyError(name)
            body = FILES[name].read_bytes()
        except (KeyError, OSError):
            return self._say(404, b"Not here.", "text/plain")
        if name == "index.html" and here.settings()["dark"]:        # in the page itself, so that it does not flash white first
            body = body.replace(b"<html ", b"<html data-dark ", 1)
        self._say(200, body, KINDS.get(FILES[name].suffix, "application/octet-stream"))

    def _body(self, known):
        """The question, or None when it is no good. It is read to its end before any answer: a connection that is closed with something unread is
        cut, and the answer is lost with it. Of what a stranger sends only the beginning is read, and nothing is kept."""
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if known and 0 <= size <= MOST:
            return self.rfile.read(size)
        left = size if known else min(size, 1 << 20)
        while left > 0 and (piece := self.rfile.read(min(left, 1 << 16))):
            left -= len(piece)
        return None

    def do_POST(self):  # noqa: N802
        known = self._mine() and secrets.compare_digest(self.headers.get("X-LAL", "").encode("latin-1", "replace"), self.server.key.encode())
        body = self._body(known)
        if not known:
            return self._say(403, {"trouble": "This window is not LAL's."})
        if not self.server.alive():
            return self._say(503, {"trouble": "LAL has ended. Open it again."})
        try:
            if body is None:
                raise ValueError
            what = json.loads(body or b"{}").get("what", "")
        except (ValueError, AttributeError, RecursionError):
            return self._say(400, {"trouble": "LAL could not read that. Perhaps it was too much at once."})
        way, _, name = self.path.lstrip("/").partition("/")
        if way == "flow":
            return self._line() if name == "line" else self._flow(name, what)
        if way != "door":
            return self._say(404, {"trouble": "LAL has no such door."})
        try:
            own = {"alive": lambda: "LAL", "end": self.server.end}.get(name)
            answer = {"answer": own() if own else door.ask(name, what)}
        except Exception as error:
            answer = _flaw(error)
        self._say(200, answer)

    def _line(self):
        """A line that stays open as long as the window does, also when the browser has put the window to sleep and no clock runs in it."""
        self._start(200, "application/x-ndjson")
        try:
            while self.server.alive():
                self.wfile.write(b"{}\n")
                self.wfile.flush()
                if select.select([self.connection], [], [], LINE)[0]:       # a window has nothing more to say here: it was closed
                    return
        except (OSError, ValueError):
            pass

    def _flow(self, name, what):
        """An answer in pieces, one line of JSON for each. When the window goes away in the middle, the model stops."""
        self._start(200, "application/x-ndjson")
        pieces, over = _told(door.flow(name, what)), threading.Event()
        try:
            for piece in pieces:
                if "talk" in piece:
                    threading.Thread(target=self._watch, args=(piece["talk"], over), daemon=True).start()
                self.wfile.write(json.dumps(piece, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
                self.wfile.flush()
                self.server.alive()
        except OSError:
            pass
        finally:
            over.set()
            pieces.close()

    def _watch(self, id_, over):
        """Looks whether the window is still there as long as the model says nothing, which can be minutes: it has to be loaded, and to read."""
        while not over.wait(.5):
            try:
                gone = select.select([self.connection], [], [], 0)[0] and not self.connection.recv(1, socket.MSG_PEEK)
            except (OSError, ValueError):
                gone = True
            if gone and not over.is_set():      # or it could stop the next answer in the same conversation
                return door.stop(id_)


def _told(pieces):
    """The same pieces, and what went wrong as the last one."""
    try:
        yield from pieces
    except Exception as error:
        yield _flaw(error)


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False         # on Windows it would let another program take the same port
    request_queue_size = 64

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.key, self.seen, self.over, self.lock = secrets.token_urlsafe(24), time.monotonic(), False, threading.Lock()
        self.address = f"http://127.0.0.1:{self.server_port}/#{self.key}"       # what follows # is never sent and stands in no log

    def server_bind(self):
        socketserver.TCPServer.server_bind(self)        # that of HTTPServer asks the network for the name of this computer, which can take seconds
        self.server_name, self.server_port = self.server_address

    def handle_error(self, *_):
        """A window that was closed while it was still being answered is no news for the terminal."""

    def alive(self):
        """The window has spoken up. False when it is too late."""
        with self.lock:
            self.seen = self.seen if self.over else time.monotonic()
            return not self.over

    def end(self):
        """For the installer, which puts another version in place. Not while something is being fetched or tested: that would be lost."""
        if JOBS.busy():
            return False
        self.over = True
        return True

    def wanted(self, idle):
        """Whether to go on. Once it has said no it stays so, and a LAL that is started now knows that it has to be a new one."""
        with self.lock:
            self.over = self.over or not JOBS.busy() and time.monotonic() - self.seen >= idle
            return not self.over


def browser():
    """A browser that can show a page as a window of its own."""
    if sys.platform == "win32":
        roots = [os.environ.get(n) for n in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        names = ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
        places = [Path(root, name) for name in names for root in roots if root]
        return next((str(p) for p in places if p.is_file()), None)
    names = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "microsoft-edge-stable", "brave-browser")
    return next(filter(None, map(shutil.which, names)), None)


def show(address):
    try:
        if not (found := browser()):
            raise Trouble("There is no browser that can do it.")
        here.launch([found, f"--app={address}", "--window-size=1240,820"])
    except Trouble:
        if not webbrowser.open(address):
            print(f"Open this address in a browser: {address}")


def _say_to_running(name):
    """What the LAL that runs answers, and its address. (None, "") without one: what stands in the file may be old, and its port may belong to another
    program by now."""
    address = here.read(here.home() / "open.json", {}).get("address")
    if not (found := re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/#([\w-]+)", str(address), re.ASCII)) or int(found[1]) > 65535:
        return None, ""
    link = http.client.HTTPConnection("127.0.0.1", int(found[1]), timeout=.3)
    try:
        link.connect()
        link.sock.settimeout(3)
        link.request("POST", f"/door/{name}", "{}", {"X-LAL": found[2]})
        return json.loads(link.getresponse().read(1000)).get("answer"), address
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return None, ""
    finally:
        link.close()


def _open_already():
    said, address = _say_to_running("alive")
    return address if said == "LAL" else ""


def end_running():
    """Ends the LAL that runs, if there is one, and says whether none is left. One that is busy goes on."""
    if not _open_already():
        return True
    if _say_to_running("end")[0] is not True:
        return False
    for _ in range(50):
        if not _open_already() and not (here.home() / "open.json").exists():
            return True
        time.sleep(.1)
    return False


def _get_ready():
    """Asks for what takes longest while the browser opens, so that the window finds it here."""
    here.sweep()
    here.icon()                                 # Windows may have become light or dark since the last time
    talks.names()
    try:
        engine.models()
    except Trouble:
        pass                                    # the window will hear the same, and say it


def run(show=show, idle=IDLE):
    with here.alone("start"):                   # two quick clicks on the shortcut: the second one waits and finds the first
        address, server, file = _open_already(), None, here.home() / "open.json"
        if not address:
            server = Server()
            address = server.address
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                here.write(file, {"address": address})
            except Trouble as error:            # a full disk is no reason not to open
                print(error)
    if server:
        threading.Thread(target=_get_ready, daemon=True).start()
    show(address)
    if not server:                              # one LAL, one more window
        return 0
    print("LAL is open. Close its window, or press Ctrl+C here, to end it.")
    last = time.monotonic()
    try:
        while server.wanted(idle):
            time.sleep(min(1, idle / 4))
            now = time.monotonic()
            if now - last > ASLEEP:
                server.alive()                  # the window slept as well and could not speak up
            last = now
    finally:
        if here.read(file, {}).get("address") == address:       # by now it may be that of a newer one
            here.delete(file)
        server.shutdown()
        server.server_close()
    return 0

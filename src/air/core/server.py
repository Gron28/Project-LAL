"""The tools of Air for a program on this computer that speaks MCP, over HTTP on 127.0.0.1 with a secret word of its own for every start.

Only what the protocol asks of a server with tools is here (revisions 2025-03-26 to 2025-11-25; modelcontextprotocol.io/specification, transports).
What is particular to it:

A call may take very long, because the owner may be asked something in the middle of it. So its answer is a stream that begins at once and gives a
sign of life every few seconds, and whoever waits never takes silence for a failure.

The same request that comes twice is done once. An act on the screen must not be repeated because a connection broke.

`listed` is set when somebody with the secret word has asked for the tools. Nothing else proves that the other side has really found them.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import socket
import socketserver
import sys
import threading
import time

REVISIONS = ("2025-03-26", "2025-06-18", "2025-11-25")
BEAT = 10.0             # seconds between two signs of life; whoever waits gives up after 60 at the earliest
LARGEST = 16 * 2 ** 20  # bytes of a request
KEPT = 12               # answers that are remembered for a request that comes again; each may hold pictures


def picture_kind(picture):
    return "image/jpeg" if picture[:2] == b"\xff\xd8" else "image/webp" if picture[8:12] == b"WEBP" else "image/png"


def as_content(answer):
    """An Answer as the protocol writes it. An error is told as one only when there is no picture in it: Claude Code hands on nothing but the text of
    an error, and a picture is worth more than the mark."""
    parts = [{"type": "text", "text": part} if isinstance(part, str) else
             {"type": "image", "data": base64.b64encode(part).decode(), "mimeType": picture_kind(part)} for part in answer.parts]
    wrong = not answer.ok and all(part["type"] == "text" for part in parts)
    return {"content": parts or [{"type": "text", "text": "(nothing)"}], **({"isError": True} if wrong else {})}


class Job:
    """One call of a tool. It runs on a thread of its own and ends whether or not somebody still waits for it."""

    def __init__(self, work):
        self.done, self.result, self.cancelled = threading.Event(), None, False
        threading.Thread(target=self._run, args=(work,), daemon=True, name="core tool").start()

    def _run(self, work):
        try:
            self.result = work()
        finally:
            self.done.set()


class Server:
    def __init__(self, tools, call, instructions="", on_cancel=None, log=None, beat=BEAT):
        """`tools()` -> [{"name", "description", "inputSchema"}]; `call(name, arguments)` -> Answer, and never raises. `on_cancel()` is called when
        the other side does not want the answer any more. `log(text)` gets one line for each request, without its content and without the secret
        word."""
        self.tools, self.call, self.instructions, self.on_cancel, self.beat = tools, call, instructions, on_cancel, beat
        self.log = log or (lambda text: None)
        self.token, self.listed = secrets.token_urlsafe(32), threading.Event()
        self.path = f"/mcp-{secrets.token_hex(6)}"      # never twice the same: Claude Code may remember the tools of an address and not ask again
        self.refused = 0                # requests without the right word: tells a wrong set-up from a missing one
        self.asked = 0                  # requests with it
        self.jobs, self.lock, self.round, self.seen = OrderedDict(), threading.Lock(), 0, set()
        self.http = None

    @property
    def port(self):
        return self.http.server_address[1] if self.http else 0

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}{self.path}"

    def start(self):
        if not self.http:
            self.http = _Listener(self)
            threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True, name="core server").start()
        return self

    def close(self):
        http, self.http = self.http, None
        if http:
            http.shutdown()
            http.server_close()

    # The protocol ------------------------------------------------------------------------------------------------------

    def answer(self, asked):
        """The answer to a request that needs no waiting, or None for a call of a tool, which job() makes."""
        method, number, given = asked.get("method"), asked.get("id"), asked.get("params") or {}
        if method == "initialize":
            wanted = given.get("protocolVersion")
            with self.lock:
                self.round += 1         # the numbers of the requests begin again
            told = {"protocolVersion": wanted if wanted in REVISIONS else REVISIONS[-1], "capabilities": {"tools": {}},
                    "serverInfo": {"name": "air", "version": "1"}, **({"instructions": self.instructions} if self.instructions else {})}
        elif method == "ping":
            told = {}
        elif method == "tools/list":
            told = {"tools": self.tools()}
        elif method == "tools/call":
            if isinstance(given.get("name"), str) and isinstance(given.get("arguments") or {}, dict):
                return None
            return {"jsonrpc": "2.0", "id": number, "error": {"code": -32602, "message": "A name and arguments are needed."}}
        else:
            return {"jsonrpc": "2.0", "id": number, "error": {"code": -32601, "message": f"There is no method {str(method)[:80]} here."}}
        return {"jsonrpc": "2.0", "id": number, "result": told}

    def job(self, asked, body):
        """The call that this request stands for: a new one, or the one that is already there for it."""
        given = asked["params"]
        with self.lock:
            key = self.round, json.dumps(asked["id"]), hashlib.sha256(body).digest()
            if key not in self.jobs:
                self.jobs[key] = Job(lambda: self.call(given["name"], given.get("arguments") or {}))
                while len(self.jobs) > KEPT:
                    oldest = next(iter(self.jobs))
                    if not self.jobs[oldest].done.is_set():
                        break
                    del self.jobs[oldest]
            return self.jobs[key]

    def told(self, notice):
        """A message that wants no answer."""
        if notice.get("method") != "notifications/cancelled":
            return
        number = json.dumps((notice.get("params") or {}).get("requestId"))
        with self.lock:
            hit = [job for key, job in self.jobs.items() if key[0] == self.round and key[1] == number and not job.done.is_set()]
            for job in hit:
                job.cancelled = True
        if hit:
            self.log("cancelled by the other side")
            if self.on_cancel:
                self.on_cancel()


class _Listener(socketserver.ThreadingMixIn, HTTPServer):
    daemon_threads, block_on_close = True, False
    # On Windows “reuse” means that another program may take the same port at the same time and get what was meant for us.
    allow_reuse_address = sys.platform != "win32"
    request_queue_size = 32

    def __init__(self, server):
        self.owner = server
        super().__init__(("127.0.0.1", 0), _Handler)

    def server_bind(self):
        """Without the question for the name of this computer, which HTTPServer asks and which can take seconds."""
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address):
        """A connection that broke is told in the log, and never on the terminal of the owner."""
        self.owner.log(f"a connection broke: {sys.exc_info()[0].__name__}")


class _Handler(BaseHTTPRequestHandler):
    # One connection for each request. A kept one can be closed by us in the very moment in which the other side writes into it.
    protocol_version = "HTTP/1.1"
    timeout = 60        # for reading a request, never for an answer

    def log_message(self, form, *parts):
        pass

    def do_GET(self):
        self._plain(405 if self.path == self.server.owner.path else 404, allow=True)

    do_DELETE = do_PUT = do_HEAD = do_OPTIONS = do_GET

    def do_POST(self):
        server, began = self.server.owner, time.monotonic()
        if self.path != server.path:
            return self._plain(404)
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > LARGEST:
            return self._plain(413 if size.isdigit() else 411)
        body = self.rfile.read(int(size))
        # A page in a browser may try every port of this computer. It can neither send our word nor hide where it comes from.
        if self.headers.get("Origin") or self.headers.get("Host", "") not in (f"127.0.0.1:{server.port}", f"localhost:{server.port}"):
            return self._plain(403)
        if not hmac.compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {server.token}".encode()):
            server.refused += 1             # it had not the right word
            return self._plain(401)
        server.asked += 1
        try:
            asked = json.loads(body)
        except ValueError:
            asked = None
        if not isinstance(asked, dict) or not isinstance(asked.get("params") or {}, dict):
            return self._plain(400)
        method = asked.get("method")
        # Newer programs first try a later revision, which has no “initialize”. A plain 400 tells them to begin in the way of this one.
        if method != "initialize" and self.headers.get("MCP-Protocol-Version", REVISIONS[0]) not in REVISIONS:
            server.log(f"{method}: asked in revision {self.headers['MCP-Protocol-Version'][:20]}, which is not spoken here")
            return self._plain(400)
        if not method or asked.get("id") is None:
            server.told(asked)
            return self._plain(202)
        answer = server.answer(asked)
        if answer is not None:
            self._json(answer)
            by = f" from {str((asked.get('params') or {}).get('clientInfo') or '')[:80]}" if method == "initialize" else ""
            server.log(str(method)[:40] + by)
            if method == "tools/list":
                server.listed.set()     # only now: the answer is on its way
            return
        job = server.job(asked, body)
        if "text/event-stream" in self.headers.get("Accept", ""):
            sent = self._stream(asked, job, server.beat)
        else:
            job.done.wait()
            sent = not job.cancelled and self._json(self._result(asked, job))
        server.log(f"{asked['params']['name']}: {time.monotonic() - began:.1f} s" + ("" if sent else ", and nobody waited for the answer any more"))

    @staticmethod
    def _result(asked, job):
        if job.result is None:
            return {"jsonrpc": "2.0", "id": asked["id"], "error": {"code": -32603, "message": "The tool broke down."}}
        return {"jsonrpc": "2.0", "id": asked["id"], "result": as_content(job.result)}

    def _stream(self, asked, job, beat):
        self.send_response(200)
        for name, value in (("Content-Type", "text/event-stream"), ("Cache-Control", "no-cache"), ("Connection", "close")):
            self.send_header(name, value)
        self.close_connection = True
        mark = ((asked.get("params") or {}).get("_meta") or {}).get("progressToken")
        try:
            self.end_headers()
            self.wfile.write(b": the work has begun\n\n")
            count = 0
            while not job.done.wait(beat):
                count += 1
                self.wfile.write(b": still at it\n\n")
                if mark is not None:
                    self._event({"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": mark, "progress": count}})
            if job.cancelled:
                return False
            self._event(self._result(asked, job))
            return True
        except OSError:
            return False                # the answer is kept: the same request may come again

    def _event(self, message):
        self.wfile.write(b"event: message\ndata: " + json.dumps(message, ensure_ascii=False).encode("utf-8", "replace") + b"\n\n")

    def _json(self, answer):
        body = json.dumps(answer, ensure_ascii=False).encode("utf-8", "replace")
        try:
            self.send_response(200)
            self._ends(("Content-Type", "application/json"), ("Content-Length", str(len(body))))
            self.wfile.write(body)
            return True
        except OSError:
            return False

    def _plain(self, status, allow=False):
        server = self.server.owner
        if status >= 400 and (self.command, status) not in server.seen:         # each kind once: it tells why a program does not find the tools
            server.seen.add((self.command, status))
            server.log(f"{self.command[:10]} was answered with {status}")
        try:
            self.send_response(status)
            self._ends(("Content-Length", "0"), *((("Allow", "POST"),) if allow else ()))
        except OSError:
            pass

    def _ends(self, *headers):
        for name, value in (*headers, ("Connection", "close")):
            self.send_header(name, value)
        self.close_connection = True
        self.end_headers()

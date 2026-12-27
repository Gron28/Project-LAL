"""A pretend Ollama and a clean home for each test. Nothing real is asked, opened, started or fetched."""
import http.server
import json
import os
from pathlib import Path
import select
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from lal import air, engine, here, shop  # noqa: E402

KEPT = [{"name": "small:latest", "size": 2_500_000_000}, {"name": "gone:1b", "size": 1_000_000_000}, {"name": "hf.co/someone/Big-9B-GGUF:Q4", "size": 9_300_000_000}]
BUILT = {"general.architecture": "new", "general.parameter_count": 4_700_000_000, "general.license": "mit", "new.block_count": 32, "new.full_attention_interval": 4,
         "new.attention.head_count_kv": None, "new.attention.key_length": 256, "new.context_length": 262144}


class Ollama(http.server.BaseHTTPRequestHandler):
    """Answers with what was asked last, word by word. “forever” never ends, “loading” says nothing for a long time, “dies” ends in the middle without
    a word, “nonsense” is no answer at all, and “full” finds no memory for the model."""
    asked, kept, cut = [], [], threading.Event()

    def log_message(self, *_):
        pass

    def _say(self, what, code=200):
        body = json.dumps(what).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _lines(self, lines):
        """Like the real one, it says nothing at all before the first line."""
        try:
            for at, line in enumerate(lines):
                if not at:
                    self.send_response(200)
                    self.end_headers()
                self.wfile.write(json.dumps(line).encode() + b"\n")
                self.wfile.flush()
        except OSError:
            self.cut.set()

    def _body(self):
        return json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def do_GET(self):  # noqa: N802
        self.asked.append((self.path, None))
        self._say({"version": "9.9"} if self.path == "/api/version" else {"models": self.kept})

    def do_DELETE(self):  # noqa: N802
        name = self._body()["model"]
        there = [m for m in self.kept if m["name"].removesuffix(":latest") == name]
        for one in there:
            self.kept.remove(one)
        self._say({}, 200 if there else 404)

    def do_POST(self):  # noqa: N802
        what = self._body()
        self.asked.append((self.path, what))
        if self.path == "/api/show":
            if what["model"] == "gone:1b":
                return self._say({"error": "not found"}, 404)
            if what["model"] == "numbers":
                return self._say({"capabilities": ["embedding"]})
            return self._say({"capabilities": ["completion", "tools", "thinking", "something new"], "model_info": BUILT if what["model"].startswith("small") else {}})
        if self.path == "/api/pull":
            return self._lines(self._pull(what["model"]))
        self._lines(self._chat(what))

    def _pull(self, name):
        if name == "nothing":
            yield {"error": "pull model manifest: file does not exist"}
            return
        yield {"status": "pulling manifest"}
        if name == "loading":
            self._wait()
        for done in range(0, 101, 10) if name != "slow" else range(100000):
            yield {"status": "pulling abc", "digest": "abc", "total": 100, "completed": min(done, 100)}
            time.sleep(.002)
            if name == "half" and done == 50:
                return
        self.kept.append({"name": name, "size": 100_000_000})
        yield {"status": "success"}

    def _wait(self):
        """As when a large model is loaded: nothing comes, for ten seconds or until nobody waits for it any more."""
        if select.select([self.connection], [], [], 10)[0] and not self.connection.recv(1, socket.MSG_PEEK):
            self.cut.set()

    def _chat(self, what):
        last = what["messages"][-1]["content"]
        if "loading" in last:
            self._wait()
        if "nonsense" in last:
            yield 5
        if "full" in last or what["model"].startswith("full"):
            yield {"error": "model requires more system memory (9.9 GiB) than is available (1.2 GiB)"}
            return
        if "stubborn" in last and "think" in what:
            yield {"error": f"{what['model']} does not support thinking"}
            return
        if what.get("think"):
            yield {"message": {"thinking": "Let me see."}}
        for word in iter(lambda: "again ", None) if "forever" in last else last.split(" "):
            yield {"message": {"content": word if word == "again " else word + " "}}
            time.sleep(.001)
            if word == "dies":
                return
        yield {"message": {"content": ""}, "done": True, "done_reason": "stop", "eval_count": 40, "eval_duration": 2_000_000_000, "prompt_eval_count": 60}


def _nothing(*_):
    raise AssertionError("a test tried to do something real")


class Case(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.home = Path(box.name)
        with mock.patch.object(http.server.ThreadingHTTPServer, "request_queue_size", 64):        # many may ask at once, as with the real one
            pretend = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
        threading.Thread(target=pretend.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(pretend.server_close)
        self.addCleanup(pretend.shutdown)
        Ollama.asked.clear()
        Ollama.kept[:] = [dict(one) for one in KEPT]
        Ollama.cut.clear()
        engine.FACTS.clear()
        engine.LAST.clear()
        for change in (mock.patch.dict(os.environ, {"LAL_HOME": box.name}), mock.patch.object(engine, "OLLAMA", f"http://127.0.0.1:{pretend.server_port}"),
                       mock.patch.object(here, "room", lambda: 16), mock.patch.object(here, "launch", _nothing), mock.patch.object(here, "desktop", lambda: self.home / "desktop"),
                       mock.patch.object(shop, "KNOWN", []), mock.patch.object(air, "_program", lambda: self.home / "air" / "src")):
            change.start()
            self.addCleanup(change.stop)

    def until(self, what, seconds=5):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, "waited too long")
            time.sleep(.005)

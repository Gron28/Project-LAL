"""A model on this computer: the line to its server, Ollama or one that speaks as OpenAI does, such as llama-server.

What is installed there and what it can do, the first start, the model in the memory and out of it, one answer as it comes, and what went wrong in
words that help. This file stands alone: it needs only the standard library, and nothing of the program around it. Whoever uses it gives it `say` for
sentences in another language, `emit` for what is to be told meanwhile, and `stopped` for the exception that ends a stopped call.

Only a server on this computer is accepted, so nothing leaves it. One on another computer of the owner is reached through a tunnel.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

USUAL = "http://127.0.0.1:11434"                # where Ollama answers
SERVICE = Path("/etc/systemd/system/ollama.service")
STARTING = threading.Lock()                     # two parts of a program may need the server at the same moment

# What can be wrong, by name. `say(name, **parts)` gives the sentence.
ENGLISH = {
    "starting": "Starting Ollama, the program that runs the model …",
    "no server": "The language model does not answer at {server}. Start the program Ollama, which runs it: ollama.com/download",
    "strange server": "The server at {server} is neither Ollama nor compatible with OpenAI.",
    "no model at all": "No model is installed yet. Get one with: ollama pull qwen3.5:4b",
    "model missing": "The model {name} is not installed. Get it with: ollama pull {name}\nInstalled now: {others}.",
    "model elsewhere": "The model {name} runs on somebody else's computer, and everything it is asked would go there. Choose one that runs here.",
    "cannot run": "The model cannot work now: {problem}\nClose other programs and ask again, or choose a smaller model.",
    "not ready": "The model server is still starting, or it is busy: {problem}\nAsk again in a moment.",
    "does not fit": "The question does not fit in the model: {problem}",
    "server refused": "The model server refused: {problem}",
    "too slow": "The model did not answer in time. Close other programs and ask again. If that does not help, choose a smaller model.",
    "broke off": "The model broke off in the middle of its answer. Please ask again.",
}

# Model files carry their own sampling defaults, and a server applies them silently. qwen3.5 ships a presence penalty of 1.5: the
# model may then not repeat what is in the question, picks the wrong letter and breaks JSON and code. So every value is always sent.
STEADY = {"temperature": 0.0, "top_k": 40, "top_p": 1.0, "min_p": 0.0, "presence_penalty": 0.0, "frequency_penalty": 0.0,
          "repeat_penalty": 1.0, "seed": 7}

# Models that suit this work, the ones that were tried first. One of them is used when the owner has not chosen any.
KNOWN = ["qwen3.5:4b", "qwen3.5:9b", "qwen3-vl:4b-instruct", "qwen3-vl:8b-instruct", "qwen3-vl:4b", "qwen3-vl:8b", "qwen3.5:2b", "gemma4:e4b",
         "ministral-3:8b"]

# Ollama also offers models that run in a data centre, and passes on everything they are asked. They are never used.
CLOUD = re.compile(r"[:-]cloud$", re.I)

# What servers say when a model does not fit into the memory or died of it, and when a question is too long. The first goes before the second:
# “failed to initialize the context: failed to allocate buffer” has nothing to do with the question, nor has “context deadline exceeded”.
MEMORY = re.compile(r"memory|allocat|terminated|no longer running|timed out|deadline", re.I)
LENGTH = re.compile(r"context (?:length|size|window)|available context|too (?:long|large)|shorter input", re.I)


class Stopped(Exception):
    """The call was stopped by `stop`."""


class ModelError(RuntimeError):
    """The model could not answer. The text says why, and what the owner can do about it."""


class NotReady(ModelError):
    """There is no server, or the model is not installed. The owner can repair it."""


class TooLong(ModelError):
    """The question does not fit in the model's memory; the caller should send less."""


@dataclass
class Reply:
    text: str = ""
    reason: str = "stop"                         # "stop", or "length" when it was cut off
    read: int = 0
    wrote: int = 0


@dataclass
class Settings:
    url: str = USUAL
    mind: str = "qwen3.5:4b"        # its name; empty: the best one that is installed
    context: int = 16384            # one size for every call: a changed size makes the server load the model again
    keep: str = "10m"               # how long the model stays in memory after the last question


def tokens(text):
    """A careful estimate. Mixed code and prose is about three characters a token."""
    return len(text) // 3 + 1


def shorten(text, limit):
    """Keep the beginning and the end, which carry the most, and say what was left out."""
    if len(text) <= limit:
        return text
    head = max(0, limit * 2 // 3)
    tail = max(0, limit - head)
    return f"{text[:head]}\n[… {len(text) - head - tail} characters left out …]\n{text[len(text) - tail:] if tail else ''}"


def looping(text):
    """A small model can fall into repeating itself for ever. The length of the piece that fills the end of the text again and again, or 0."""
    for long in (600, 3000):
        end = text[-long:]
        size = next((size for size in range(1, long // 4 + 1) if end[size:] == end[:-size]), 0) if len(end) == long else 0
        # The cells of a board, the rows of a map, a table and a rule of dashes repeat on purpose, but not for ever.
        if size and (long > 600 or re.search(r"[^\W\d_]", end[:size]) and not re.search(r"[<>{}\[\]();=|\"]", end[:size])):
            return size
    return 0


def english(name, /, **parts):
    return ENGLISH[name].format(**parts)


def room():
    """How much memory this computer has, in bytes; 0 when it does not say."""
    if sys.platform != "win32":
        with suppress(ValueError, OSError):
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        return 0
    import ctypes
    told = (ctypes.c_uint64 * 8)(64)            # a MEMORYSTATUSEX: its own size and the load in the first eight bytes, then the whole memory
    return told[1] if ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(told) else 0


def ollama():
    """The program, or "". Right after its installation it is not in the search path of what was open before."""
    there = Path(os.environ.get("LOCALAPPDATA") or ".") / "Programs/Ollama/ollama.exe"
    return shutil.which("ollama") or (str(there) if sys.platform == "win32" and there.exists() else "")


class Server:
    """The model that the settings name, on the server that they name. There is one queue to it, and every call can be stopped at once by `stop`, also
    before the first word."""
    patience = 300                     # seconds without a word from the model
    stopped = Stopped                  # what is raised then

    def __init__(self, settings=None, stop=None, emit=None):
        self.settings = settings or Settings()
        self.stop = stop or threading.Event()
        self.emit = emit or (lambda *args, **data: None)
        try:
            address = urlsplit(str(self.settings.url).strip())
            scheme, host, port = address.scheme, address.hostname, address.port
        except ValueError:                      # a port that is none
            scheme = host = port = None
        if scheme != "http" or host not in ("127.0.0.1", "localhost", "::1"):
            raise ModelError("The model server must be on this computer (http://127.0.0.1:PORT). For a server on another computer "
                             "of yours, open a tunnel: ssh -L 11434:127.0.0.1:11434 NAME@COMPUTER")
        # Not by its name: Windows would try ::1 first, which takes two seconds for every question, and a name can be given to any computer.
        self.host, self.port = "127.0.0.1" if host == "localhost" else host, port or 80
        self.say = english             # the owner reads what goes wrong here, so it can be said in their language
        self.kind, self.sees, self.thinks = "", {}, {}
        self.sizes = {}                 # bytes of each model, when the server tells them
        self.turn = threading.Lock()   # one graphics card, one question at a time
        self.starts = False            # whether it may start Ollama when that only rests; whoever has a session for the owner says so

    # Finding the server ------------------------------------------------------------------------------------------------

    @contextmanager
    def _line(self, timeout, question=False):
        """A connection to the server. A stop cuts it at once, also while nothing has come back yet, and that ends the work on the server, too.
        Whatever goes wrong with it is an OSError or a ValueError."""
        import http.client      # a sum or a date needs no model, and should not wait for this
        connection, finished, cut = http.client.HTTPConnection(self.host, self.port, timeout=timeout), threading.Event(), threading.Event()
        earlier = self.stop.is_set() and not question       # a stop that came before /model or the end of a session was meant for something else

        def watch():
            while not finished.wait(0.03):
                if self.stop.is_set():
                    cut.set()
                    with suppress(OSError):
                        line.shutdown(socket.SHUT_RDWR)
                    if sys.platform == "win32":
                        with suppress(OSError):
                            socket.close(line.detach())     # there, whoever waits for an answer does not notice the shutdown
                    return

        try:
            connection.connect()
            line = connection.sock          # the connection forgets it as soon as the server says that it will close
            if not earlier:
                threading.Thread(target=watch, daemon=True).start()
            yield connection
        except (OSError, ValueError, http.client.HTTPException) as error:
            if cut.is_set():
                raise self.stopped() from error
            if isinstance(error, http.client.HTTPException):
                raise OSError(f"{type(error).__name__} {error}".strip()) from error
            raise
        finally:
            finished.set()
            connection.close()

    def _json(self, method, path, body=None, timeout=20):
        try:
            with self._line(timeout) as connection:
                connection.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
                response = connection.getresponse()
                return response.status, _object(response.read())
        except TimeoutError as error:
            raise ModelError(self.say("too slow")) from error
        except (OSError, ValueError) as error:
            raise self._silent() from error

    def _silent(self):
        self.kind = ""                  # so the next question looks again at what is there
        return NotReady(self.say("no server", server=f"{self.host}:{self.port}"))

    def start(self, seconds=30):
        """Starts Ollama when it is on this computer and only rests: without a window, and without an end when this program ends. Whether it answers
        now. A server at another address, or a service of the system, is its owner's to start."""
        if self.settings.url != USUAL or SERVICE.exists() or not ollama():
            return False
        end, first = time.monotonic() + seconds, not STARTING.locked()
        with STARTING:
            if first:
                self.emit("note", self.say("starting"))
                apart = {"creationflags": 0x08000000 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
                # Left to itself it keeps what it has read for earlier questions in the ordinary memory, up to 8 GB beside the model.
                surroundings = {"LLAMA_ARG_CACHE_RAM": "512", **os.environ}
                try:
                    started = subprocess.Popen([ollama(), "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                               env=surroundings, **apart)
                except OSError:
                    return False
            while not self.stop.is_set():
                with suppress(ModelError):
                    self._json("GET", "/api/version")
                    return True
                if first and started.poll() is not None:            # it could not, or another one is about to answer in its place
                    end = min(end, time.monotonic() + 5)
                if time.monotonic() > end:
                    break
                self.stop.wait(0.3)
        return False

    def installed(self):
        """Names of the models that can be used now."""
        try:
            status, data = self._json("GET", "/api/tags")
        except NotReady:
            if not self.starts or not self.start():
                raise
            status, data = self._json("GET", "/api/tags")
        # Older versions of llama-server answer here too, in the words of both, but they understand only the questions of the other kind.
        if status == 200 and "models" in data and "data" not in data:
            self.kind = "ollama"
            self.sizes = {item["name"]: item.get("size") or 0 for item in data["models"] or []}
            return list(self.sizes)
        status, data = self._json("GET", "/v1/models")
        if status == 200 and "data" in data:
            self.kind = "openai"
            return [item["id"] for item in data["data"] or []]
        raise NotReady(self.say("strange server", server=f"{self.host}:{self.port}"))

    def about(self, name):
        """What a model can do: a set such as {"vision", "tools", "thinking"}; {"elsewhere"} for one that runs on somebody else's computer."""
        if self.kind != "ollama":
            return {"vision"}   # such servers do not say; a picture that is refused is reported when it happens
        status, data = self._json("POST", "/api/show", {"model": name})
        if CLOUD.search(name) or data.get("remote_host") or data.get("remote_model"):
            return {"elsewhere"}
        return set(data.get("capabilities") or []) if status == 200 else set()

    def known(self):
        """Whether the server and the chosen model were looked at. Another thread may be in the middle of it."""
        return bool(self.kind) and self.settings.mind in self.thinks

    def ready(self):
        """Looks at the server and the model. Raises ModelError with the way to repair it."""
        names = self.installed()
        if not self.settings.mind:
            self.settings.mind = self.best(names)
        name = self.settings.mind
        able = self.about(name)
        if "elsewhere" in able:
            raise NotReady(self.say("model elsewhere", name=name))
        # A server lists "name:latest" for a model asked for as "name".
        if name not in names and f"{name}:latest" not in names and self.kind == "ollama":
            raise NotReady(self.say("model missing", name=name, others=", ".join(names) or "–"))
        self.sees[name], self.thinks[name] = "vision" in able, "thinking" in able
        return self

    def best(self, names):
        """The model to use when the owner has not chosen one."""
        usable = [name for name in names if not re.search(r"embed|bge|rerank", name) and "elsewhere" not in self.about(name)]
        if not usable:
            raise NotReady(self.say("no model at all"))
        return next((name for name in KNOWN if name in usable), None) or next((name for name in usable if "vision" in self.about(name)), usable[0])

    def can_see(self):
        if not self.known():
            self.ready()
        return self.sees.get(self.settings.mind, False)

    def warm(self):
        """Load the model while nobody waits for it yet."""
        if not self.known():
            self.ready()
        if self.kind == "ollama" and self.turn.acquire(blocking=False):
            try:
                status, data = self._json("POST", "/api/generate", {"model": self.settings.mind, "keep_alive": self.settings.keep,
                                                                    "options": {"num_ctx": self.settings.context}}, timeout=300)
            finally:
                self.turn.release()
            if status != 200:
                raise self._failed(data.get("error"), status)

    def rest(self):
        """Give the memory back to the computer."""
        if self.kind == "ollama":
            with suppress(ModelError):
                self._json("POST", "/api/generate", {"model": self.settings.mind, "keep_alive": 0})

    # One answer --------------------------------------------------------------------------------------------------------

    def stream(self, path, body, on_text):
        """The whole answer to a question in the form of this server (`kind`); `on_text` gets it piece by piece."""
        reply, pieces, written, ended = Reply(), [], 0, False
        try:
            with self._line(self.patience, question=True) as connection:
                connection.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
                response = connection.getresponse()
                if response.status != 200:
                    raise self._failed(_object(response.read()).get("error"), response.status)
                for line in response:
                    if self.stop.is_set():
                        raise self.stopped()
                    line = line.strip()
                    if line.startswith(b"data:"):
                        line = line[5:].strip()
                    if line == b"[DONE]":
                        ended = True
                    if not line or line == b"[DONE]" or line.startswith((b":", b"event:")):
                        continue
                    part = _object(line)
                    if not part:                # a web page, or a line that was cut in two
                        raise ModelError(self.say("broke off") if pieces else self.say("strange server", server=f"{self.host}:{self.port}"))
                    text, ended = self.part(part, reply, ended)
                    if text:
                        pieces.append(text)
                        written += len(text)
                        if on_text:
                            on_text(text)
                        if written >= 600 and (size := looping("".join(pieces[-3000:]))):
                            whole = "".join(pieces)
                            while whole.endswith(whole[-size:] * 2):
                                whole = whole[:-size]
                            pieces, reply.reason, ended = [whole], "length", True
                            break
        except TimeoutError as error:
            raise ModelError(self.say("too slow")) from error
        except ConnectionRefusedError as error:
            raise self._silent() from error
        except OSError as error:
            raise ModelError(self.say("broke off")) from error
        if self.stop.is_set():
            raise self.stopped()
        if not ended:
            # The server was closed, or ran out of memory. Half an answer looks finished, so nobody may take it for a whole one.
            raise ModelError(self.say("broke off"))
        reply.text = "".join(pieces)
        return reply

    def _failed(self, problem, status=200):
        """The error for what the server said instead of an answer, with what the owner can do about it."""
        if status == 404:           # the model was removed, or another server has taken the place of the first
            try:
                self.ready()
            except ModelError as error:
                return error
        problem = problem.get("message", problem) if isinstance(problem, dict) else problem
        problem = " ".join(str(problem or f"status {status}").split())
        if status == 503:
            return NotReady(self.say("not ready", problem=problem))
        if MEMORY.search(problem):
            return ModelError(self.say("cannot run", problem=problem))
        if LENGTH.search(problem):
            return TooLong(self.say("does not fit", problem=problem))
        return ModelError(self.say("server refused", problem=problem))

    def part(self, part, reply, ended):
        """Reads one line of either protocol. Returns the new text and whether the reply is complete."""
        if part.get("error"):
            raise self._failed(part["error"])
        if self.kind == "ollama":
            said = part.get("message") or {}
            if part.get("done"):
                ended = True
                reply.reason = "length" if part.get("done_reason") == "length" else "stop"
                reply.read, reply.wrote = part.get("prompt_eval_count", 0), part.get("eval_count", 0)
        else:
            choice = (part.get("choices") or [{}])[0]
            said = choice.get("delta") or {}
            if choice.get("finish_reason"):
                ended = True
                reply.reason = "length" if choice["finish_reason"] == "length" else "stop"
            if part.get("usage"):
                reply.read, reply.wrote = part["usage"].get("prompt_tokens", 0), part["usage"].get("completion_tokens", 0)
        return said.get("content") or "", ended


def _object(raw):
    """What a server said, as a dictionary; an empty one when it is none, such as a web page. One broken letter does not spoil the rest."""
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}

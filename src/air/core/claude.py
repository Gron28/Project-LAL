"""The owner's own Claude Code as a program that stays open during a call: how it is started, what is written into it, what it says, and what its
failures mean.

It is spoken to over its standard input and output, one JSON object in a line, as its documentation describes it (code.claude.com/docs/en/headless and
/agent-sdk/typescript; the order of the switches follows github.com/anthropics/claude-agent-sdk-python, MIT). It finds our tools at the address in a
small file, see server.py. As in air/claude.py no sign-in, key or token of the owner is read here.

Nothing in here knows what a conversation is; that is talk.py.
"""
from __future__ import annotations

import base64
from collections import deque
from contextlib import suppress
from dataclasses import dataclass, field
import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from .. import claude as before
from .kinds import Answer
from .profiles import profile_of
from .server import Server, picture_kind
from .words import prompt

LISTS = 30                      # seconds in which it should have asked for our tools
# Every wait in it that would end a long call or a long question, and everything that would bring something of the owner's into this conversation.
SURROUNDINGS = {
    "ENABLE_TOOL_SEARCH": "false", "MCP_PROTOCOL_NEGOTIATION": "legacy", "MCP_CONNECTION_NONBLOCKING": "0", "MCP_CONNECT_TIMEOUT_MS": "30000",
    "MCP_TOOL_TIMEOUT": "21600000", "CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT": "0", "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0",
    "MAX_MCP_OUTPUT_TOKENS": "100000", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "CLAUDE_CODE_DISABLE_ARTIFACT": "1",
    "CLAUDE_CODE_EMIT_SESSION_STATE_EVENTS": "1", "CLAUDE_CODE_STARTUP_FAILURE_RESULTS": "1", "CLAUDE_CODE_DISABLE_TERMINAL_TITLE": "1",
    "CLAUDE_CODE_MAX_RETRIES": "5", "DISABLE_AUTOUPDATER": "1",
    # Nothing is asked of the model by itself: no guess at what the owner says next, no account of the talk after a pause.
    "CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false", "CLAUDE_CODE_ENABLE_AWAY_SUMMARY": "0"}
KNOWN = {"assistant", "user", "system", "result", "stream_event", "rate_limit_event", "tool_progress", "control_request", "control_response",
         "control_cancel_request", "keep_alive", "auth_status", "tool_use_summary", "prompt_suggestion"}


# Starting it ---------------------------------------------------------------------------------------------------------------

def surroundings():
    given = {**before.surroundings(), **SURROUNDINGS}
    for name in ("NO_PROXY", "no_proxy"):           # the way to our own server never goes through a proxy
        given[name] = ",".join(filter(None, [given.get(name, ""), "127.0.0.1", "localhost"]))
    return given


_helps, _asking = {}, threading.Lock()


def switches(program, run=subprocess.run, log=lambda text: None):
    """The switches that this version lists in its help, or None when it does not say. `program` is a list, its first entry the file."""
    try:
        file = Path(program[-1])
        stamp = tuple(program), file.stat().st_mtime_ns, file.stat().st_size
    except OSError:
        return None
    with _asking:
        if stamp not in _helps:
            try:
                done = run([*program, "--help"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
                           env=surroundings(), encoding="utf-8", errors="replace", **before.Claude._hidden())
                found = set(re.findall(r"(?<![\w-])--[a-zA-Z][\w-]+", done.stdout or ""))
            except (OSError, subprocess.SubprocessError) as problem:
                log(f"claude --help: {type(problem).__name__}")
                return None
            if "--output-format" not in found:
                log("claude --help lists no switches that are known here, so all of them are tried")
                return None
            _helps[stamp] = found
        return _helps[stamp]


# What nobody can do without: without --tools it would have tools of its own, which nobody asks the owner about.
NEEDED = {"--input-format", "--output-format", "--tools", "--system-prompt", "--permission-mode", "--model"}
EXTRAS = {"--permission-prompts", "--disable-slash-commands", "--no-chrome", "--effort", "--autocompact"}


def command(model, prompt, *, file="", effort="", compact=0, online=False, known=None, without=()):
    """(the switches, those that were left out). `file` tells where our tools are; `known` are the switches that this version has; `without` are those
    that did it no good."""
    own = [*(["mcp__air"] if file else []), *(["WebSearch"] if online else [])]
    wanted = [("--output-format", "stream-json"), ("--input-format", "stream-json"), ("--verbose", None), ("--include-partial-messages", None),
              ("--setting-sources", ""), ("--strict-mcp-config", None), *([("--mcp-config", file)] if file else []),
              ("--tools", "WebSearch" if online else ""), *([("--allowedTools", ",".join(own))] if own else []),
              ("--permission-mode", "dontAsk"), ("--permission-prompts", "none"), ("--disable-slash-commands", None), ("--no-chrome", None),
              ("--no-session-persistence", None), ("--model", model), *([("--effort", effort)] if effort else []),
              *([("--autocompact", f"{compact // 1000}k")] if compact else []), ("--system-prompt", prompt)]
    made, left = ["-p"], []
    for name, value in wanted:
        if known is not None and name not in known or name in without:
            left.append(name)
        elif name == "--mcp-config":
            made += [name, value]
        else:
            made.append(name if value is None else f"{name}={value}")
    return made, left


# Speaking to it ------------------------------------------------------------------------------------------------------------

def user_line(content, name=""):
    """A message of the owner. "next": when it arrives in the middle of a turn, it is read as soon as the running tool has answered. `client_composed`
    keeps a “/” or “@” at its beginning a plain sign."""
    parts = [{"type": "text", "text": part} if isinstance(part, str) else
             {"type": "image", "source": {"type": "base64", "media_type": picture_kind(part), "data": base64.b64encode(part).decode()}}
             for part in content]
    return {"type": "user", "message": {"role": "user", "content": parts}, "parent_tool_use_id": None, "session_id": "",
        "uuid": name or str(uuid.uuid4()),
            "origin": {"kind": "human"}, "client_composed": True, "priority": "next"}


class Program:
    """One running Claude Code. Nobody waits here: what it says stands in `events`, what is written goes out on a thread of its own. The last event is
    {"type": "ended"}, however it ended."""

    def __init__(self, arguments, folder, log, secret="", start=subprocess.Popen):
        self.log, self.secret, self.events, self.out = log, secret, queue.Queue(), queue.Queue()
        self.given, self.searches = None, set()         # what is called with each address that its own search found; the searches
        self.errors, self.strange, self.answers, self.answered = deque(maxlen=12), set(), {}, threading.Condition()
        self.written, self.waits, self.heard, self.born, self.closed = 0, 0, time.monotonic(), time.monotonic(), False
        self.works = start(arguments, cwd=folder, env=surroundings(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           **before.Claude._hidden())
        self.threads = [threading.Thread(target=does, daemon=True, name=f"claude {does.__name__}")
                        for does in (self._read, self._write, self._complain)]
        for thread in self.threads:
            thread.start()

    @property
    def alive(self):
        return not self.closed and self.works.poll() is None

    def write(self, line):
        with self.answered:
            self.waits += 1
        self.out.put(json.dumps(line, ensure_ascii=False).encode("utf-8", "replace") + b"\n")

    def written_out(self, most):
        """Whether everything has left this program, waiting for it a moment."""
        with self.answered:
            return self.answered.wait_for(lambda: not self.waits, most)

    def order(self, subtype, **more):
        """An order to the program itself, not to the model. Returns its number."""
        name = f"air-{uuid.uuid4().hex[:12]}"
        self.write({"type": "control_request", "request_id": name, "request": {"subtype": subtype, **more}})
        return name

    def told(self, name, most):
        """The answer to an order: {"subtype": "success" or "error", …}, or None when there is none in this time."""
        with self.answered:
            self.answered.wait_for(lambda: name in self.answers or self.closed, most)
            return self.answers.get(name)

    def close(self):
        """Ends it. It is our own process, known by its handle."""
        with self.answered:
            self.closed = True
            self.answered.notify_all()
        self.out.put(None)
        if self.works.poll() is None:
            self.works.kill()

    def safe(self, text):
        """A line of it for the log: without our secret word, and not longer than a line."""
        text = " ".join(str(text).split())
        return (text.replace(self.secret, "…") if self.secret else text)[:300]

    # The threads

    def _write(self):
        while (line := self.out.get()) is not None:
            try:
                self.works.stdin.write(line)
                self.works.stdin.flush()
            except (OSError, ValueError):       # it has ended; the reader tells that
                line = b""
            with self.answered:
                self.waits, self.written = self.waits - 1, self.written + len(line)
                self.answered.notify_all()
        try:
            self.works.stdin.close()
        except (OSError, ValueError):
            pass

    def _complain(self):
        with self.works.stderr as complaints:
            for line in complaints:
                if text := self.safe(line.decode("utf-8", "replace")):
                    self.errors.append(text)

    def _read(self):
        try:
            with self.works.stdout as said:
                for line in said:
                    self.heard = time.monotonic()
                    if line.strip():
                        self._line(line)
        except (OSError, ValueError):
            pass
        try:
            code = self.works.wait(3)
        except subprocess.TimeoutExpired:       # it closed its mouth and goes on running: nobody can talk with it
            self.works.kill()
            code = self.works.wait()
        self.threads[2].join(1)
        with self.answered:
            self.waits = 0
            self.answered.notify_all()
        self.events.put({"type": "ended", "code": code, "words": self.errors[-1] if self.errors else "", "wanted": self.closed})

    def _line(self, line):
        try:
            part = json.loads(line)
        except ValueError:
            part = None
        kind = part.get("type") if isinstance(part, dict) else None
        if kind not in KNOWN:
            # A later version may say things that nobody here knows. They are left out, and the log has their name once.
            name = kind if isinstance(kind, str) else "no JSON"
            if name not in self.strange and len(self.strange) < 20:
                self.strange.add(name)
                self.log(f"claude said something unknown: {self.safe(name)[:60]}")
            return
        if kind == "control_request":           # it asks us something, and would wait for the answer for ever
            asked = (part.get("request") or {}).get("subtype", "")
            self.log(f"claude asked for {self.safe(asked)[:60]} and got a no")
            self.write({"type": "control_response", "response": {"subtype": "error", "request_id": part.get("request_id"),
                "error": "Not available here."}})
        elif kind == "control_response":
            answer = part.get("response") or {}
            with self.answered:
                self.answers[answer.get("request_id")] = answer
                self.answered.notify_all()
            self.events.put({"type": "answered", "name": answer.get("request_id"), "answer": answer})
        elif kind == "user":                    # the answers of our own tools come back here with their pictures; nobody needs them twice
            self._found(part)
        else:
            if kind == "assistant":
                self.searches |= {use["id"] for use in _parts(part, "tool_use") if use.get("name") == "WebSearch" and use.get("id")
                                  and "links:" not in json.dumps(use.get("input")).lower()}
            self.events.put(part)

    def _found(self, part):
        """The addresses that its own search found, which nobody else here sees. Only the list counts: around it stand the words that it looked up."""
        for answer in _parts(part, "tool_result"):
            if self.given and answer.get("tool_use_id") in self.searches:
                content = answer.get("content")
                texts = [content] if isinstance(content, str) else [piece.get("text") for piece in content or () if isinstance(piece, dict)]
                for found in re.findall(r"^Links: (\[.*\])$", "\n".join(filter(None, texts)), re.M):
                    with suppress(ValueError, AttributeError):
                        for link in json.loads(found):
                            self.given(str(link.get("url")))


def _parts(event, kind):
    """The pieces of this kind in a message."""
    content = (event.get("message") or {}).get("content")
    return [piece for piece in content if isinstance(piece, dict) and piece.get("type") == kind] if isinstance(content, list) else []


# What its failures mean ----------------------------------------------------------------------------------------------------

@dataclass
class Failure:
    """`sentence` and `parts` are for Speech. `cure`: "" nothing helps before the owner does something or speaks again, "new" a new program that goes
    on with an account of what was said, "way" another way of starting it."""
    sentence: str
    parts: dict = field(default_factory=dict)
    cure: str = ""
    why: str = ""               # for the log


SIGN_IN = re.compile(r"not logged in|login expired|/login|please (?:log|sign) ?in|oauth token|invalid authentication|authentication_error", re.I)
# The server holds everybody back for a moment: “temporarily limiting requests (not your usage limit)”. That has nothing to do with the owner's plan.
HELD_BACK = re.compile(r"not your usage limit|temporarily limit|too many requests|\b429\b|\brate limit", re.I)
USED_UP = re.compile(r"(?:hit|reached) your .*limit|usage limit|limit reached|out of (?:extra )?usage|credits? (?:balance|required)", re.I)
TOO_LONG = re.compile(r"prompt is too long|context (?:window|length|limit)|too many (?:tokens|images)|request too large|exceeds? the maximum|"
                      r"conversation is too long", re.I)
OFFLINE = re.compile(r"unable to connect|connection (?:error|refused|reset|closed)|ENOTFOUND|ECONN|EAI_AGAIN|ETIMEDOUT|network|fetch failed|"
                     r"timed? ?out|getaddrinfo|certificate", re.I)
BUSY = re.compile(r"overloaded|\b5\d\d\b|internal server error|temporarily unavailable", re.I)
MODEL = re.compile(r"issue with the selected model|model.*(?:not found|not exist|not available|no access)", re.I)


def when(limits):
    """At what time the plan is there again, as the owner reads a clock, or ""."""
    at = limits.get("resetsAt")
    if not isinstance(at, (int, float)):
        return ""
    at = at / 1000 if at > 1e11 else at
    if not 0 < at - time.time() < 40 * 86400:
        return ""
    moment = time.localtime(at)
    return time.strftime("%H:%M" if at - time.time() < 20 * 3600 else "%d/%m %H:%M", moment)


def failure(kind="", text="", limits=None, reason=""):
    """What went wrong, from the name of the error, the words of the program, the last news about the limits and the reason for not starting."""
    text, limits = " ".join(str(text).split()), limits or {}
    kind = str(kind or "")
    why = f"{kind or reason or 'error'}: {text[:200]}"
    if kind in ("authentication_failed", "oauth_org_not_allowed", "authentication_error") or SIGN_IN.search(text):
        return Failure("claude signed out", why=why)
    if TOO_LONG.search(text):
        return Failure("claude too long", cure="new", why=why)
    used = limits.get("status") == "rejected"           # otherwise the news are about a limit that is far from used up, and so is their time
    if not HELD_BACK.search(text) and (kind == "rate_limit" and used or USED_UP.search(text)):
        until = re.search(r"\bresets?\s+(?:at\s+)?([^·.|(]{2,40})", text)
        at = used and when(limits) or (until[1].strip() if until else "")
        return Failure("claude used up until" if at else "claude used up", {"when": at} if at else {}, why=why)
    if kind == "model_not_found" or MODEL.search(text):
        return Failure("claude no model", why=why)
    if reason == "cli_version_too_old":
        return Failure("claude too old", why=why)
    if OFFLINE.search(text):
        return Failure("claude offline", why=why)
    if kind in ("overloaded", "server_error", "rate_limit") or BUSY.search(text) or HELD_BACK.search(text):
        return Failure("claude busy", why=why)
    problem = (text or (kind or reason).replace("_", " ") or "no reason was given").rstrip(".")[:160]
    return Failure("claude refused", {"problem": problem + "."}, why=why)


def of_result(result, kind="", limits=None):
    """The same for the result of a turn. `is_error` alone decides: its subtype may say "success" beside it."""
    texts = [result.get("result"), *(result.get("errors") or ())]
    text = next((str(one) for one in texts if one), "")
    return failure(kind, text or str(result.get("subtype") or ""), limits, str(result.get("startup_failure_reason") or ""))


# A program with our tools --------------------------------------------------------------------------------------------------

class Way:
    """The ways to start it, the best one first: with all switches, without those that are only good to have, and without our tools, so that it writes
    its calls as text. When one does not work the next one is taken, and never the one before it again."""
    FULL, PLAIN, WRITTEN = range(3)


class Claude:
    """Starts programs for one conversation and keeps what is known about them: which way works, how much of the plan is used."""

    def __init__(self, model, effort="", compact=0, online=False, log=None, program=None, start=subprocess.Popen, run=subprocess.run):
        """`program` is a list and stands in for the installed one in tests."""
        self.model, self.effort, self.compact, self.online, self.log = model, effort, compact, online, log or (lambda text: None)
        self.given, self.start, self.run, self.way = program, start, run, Way.FULL
        self.used, self.limits, self.signed, self.without = {}, {}, False, set()

    def worse(self, why, second=False):
        """The next way, after this one has failed. When the program itself names a switch that it does not take, only that one is left out."""
        named = set(re.findall(r"--[a-zA-Z][\w-]+", why)) - NEEDED - self.without
        if second or named & {"--mcp-config", "--allowedTools"} or self.way == Way.PLAIN and not named:
            self.way = Way.WRITTEN
        elif named:
            self.without |= named
        else:
            self.way, self.without = self.way + 1, self.without | EXTRAS
        without = f", without {', '.join(sorted(self.without))}" if self.without else ""
        self.log(f"claude: way {self.way + 1} of 3 from now on{without}, because {why}")

    def path(self):
        return self.given or [before.program()]

    def missing(self):
        """Asked before every start: it can be taken off the computer, or be in the middle of an update, while the call goes on."""
        return not self.path()[-1] or not Path(self.path()[-1]).exists()

    def problem(self):
        """Why nothing can be started at all, as the name of a sentence, or "". Asks the program once whether the owner is signed in with their
        plan."""
        if self.missing():
            return "claude missing"
        if self.signed:
            return ""
        try:
            done = self.run([*self.path(), "auth", "status"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30,
                            env=surroundings(), encoding="utf-8", errors="replace", **before.Claude._hidden())
            told = json.loads(done.stdout)
        except (OSError, ValueError, subprocess.SubprocessError) as problem:
            self.log(f"claude auth status: {type(problem).__name__}")
            return "claude silent"
        self.signed = isinstance(told, dict) and told.get("loggedIn") is True and told.get("authMethod") == "claude.ai"
        return "" if self.signed else "claude signed out"

    def open(self, prompt, tools=None, call=None, on_cancel=None):
        """(Program, Server, folder). With the third way there is no server. Raises OSError when the file cannot be started, and Failed when this
        version lacks what is needed."""
        if self.missing():
            raise Failed(Failure("claude missing", why="there is no program"))
        known = switches(self.path(), self.run, self.log)
        if known is not None and NEEDED - known:
            raise Failed(Failure("claude too old", why=f"it has no {', '.join(sorted(NEEDED - known))}"))
        if self.way < Way.WRITTEN and known is not None and {"--mcp-config", "--allowedTools"} - known:
            self.log("claude: this version cannot be given tools from outside")
            self.way = Way.WRITTEN
        folder = Path(tempfile.mkdtemp(prefix="lal-air-claude-"))
        server, file = None, ""
        try:
            if self.way < Way.WRITTEN:
                server = Server(tools, call, on_cancel=on_cancel, log=lambda text: self.log(f"server: {text}")).start()
                file = folder / "tools.json"
                file.write_text(json.dumps({"mcpServers": {"air": {
                    "type": "http", "url": server.url, "headers": {"Authorization": f"Bearer {server.token}"}, "alwaysLoad": True,
                    "timeout": 21600000}}}),
                    encoding="utf-8")
            made, left = command(self.model, prompt, file=str(file), effort=self.effort, compact=self.compact, online=self.online, known=known,
                                 without=self.without)
            if missing := [name for name in left if name not in self.without]:
                self.log(f"claude: left out {', '.join(missing)}, which this version does not have")
            program = Program([*self.path(), *made], folder, self.log, server.token if server else "", self.start)
        except BaseException:
            tidy(None, server, folder)
            raise
        self.log(f"claude: started, way {self.way + 1} of 3, {self.model}")
        program.first = program.order("initialize", hooks=None)
        return program, server, folder

    def news(self, event):
        """Remembers what the program says about the plan of the owner."""
        info = event.get("rate_limit_info") or {}
        self.limits = info
        windows = info.get("unifiedWindows") or {}
        self.used.update({name: one["utilization"] for name, one in windows.items() if isinstance(one, dict) and "utilization" in one})
        if info.get("status") not in ("allowed", None):
            self.log(f"claude: the plan says {info.get('status')}, {when(info) or 'no time given'}")


def size(event):
    """The tokens of the whole conversation as the model has just read it, or 0 when this event does not tell."""
    message = (event.get("event") or event).get("message")
    usage = message.get("usage") if isinstance(message, dict) and not event.get("parent_tool_use_id") else None
    return sum(value for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
               if isinstance(value := usage.get(name), int)) if isinstance(usage, dict) else 0


class Turn:
    """What a program says during one turn, taken apart: pieces of text for `piece`, the end of a block for `end`, and errors, which are no speech."""

    def __init__(self, piece, end):
        self.piece, self.end, self.told, self.error, self.fault, self.began = piece, end, "", "", "", 0.0

    def take(self, event):
        if event.get("parent_tool_use_id"):
            return
        if event["type"] == "stream_event":
            inner = event.get("event") or {}
            what, delta = inner.get("type"), inner.get("delta") or {}
            if what == "message_start":
                self.began = time.monotonic()
            elif what == "content_block_delta" and delta.get("type") == "text_delta" and delta.get("text"):
                self.told += delta["text"]
                self.piece(delta["text"])
            elif what == "content_block_stop":
                self.end()
            return
        message = event.get("message") or {}
        blocks = message.get("content") if isinstance(message.get("content"), list) else []
        texts = [str(block.get("text") or "") for block in blocks if isinstance(block, dict) and block.get("type") == "text"]
        if event.get("error") or message.get("model") == "<synthetic>":
            self.error, self.fault = str(event.get("error") or self.error), " ".join(texts) or self.fault
            return
        self.began = self.began or time.monotonic()
        for text in texts:                      # the whole block once more; it is new only when nothing was told piece by piece
            if text.strip() and text.strip() not in self.told:
                self.told += text
                self.piece(text)
                self.end()


class Failed(Exception):
    def __init__(self, failure):
        super().__init__(failure.why)
        self.failure = failure


def tidy(program, server, folder):
    """Nothing is left behind: no process, no open port, no file with the secret word in it."""
    if program:
        program.close()
        try:
            program.works.wait(3)
        except subprocess.TimeoutExpired:
            pass
    if server:
        server.close()
    if folder:
        shutil.rmtree(folder, ignore_errors=True)
        if Path(folder).exists():
            time.sleep(0.3)                 # Windows lets go of the folder of a process a moment after it
            shutil.rmtree(folder, ignore_errors=True)
            if (file := Path(folder) / "tools.json").exists():
                try:
                    file.write_text("{}", encoding="utf-8")
                except OSError:
                    pass


# A look without a question --------------------------------------------------------------------------------------------------

def check(say, tools=None, *, model="haiku", wait=40, log=None, program=None, start=subprocess.Popen, run=subprocess.run):
    """Whether Claude Code can be used with our tools, without a question to a model: it costs nothing of the plan. It is started as for a call and
    ended as soon as it has asked for the tools. Returns [(whether this is good, a sentence for the owner)], the last one being the result.

    `say` is a Speech, `tools` the list of a Toolbox; without it the tools for the screen are taken. No tool is run: whoever calls one here gets that
    as its answer."""
    lines, told, profile = log or (lambda text: None), [], profile_of(model, claude=True)
    claude = Claude(model, profile.effort, profile.compact, log=lines, program=program, start=start, run=run)
    if problem := claude.problem():
        return [(False, say(problem))]
    told.append((True, say("check signed in")))
    if not tools:
        from .tools import Toolbox
        tools = Toolbox(None, None, None, threading.Event()).list()
    while claude.way < Way.WRITTEN:
        try:
            works, server, folder = claude.open(prompt(), lambda: tools, lambda name, arguments: Answer(["Only a check."], ok=False))
        except Failed as failed:
            return [*told, (False, say(failed.failure.sentence, **failed.failure.parts))]
        except OSError as problem:
            return [*told, (False, say("claude refused", problem=f"{type(problem).__name__}."))]
        if server is None:
            tidy(works, server, folder)
            break
        try:
            until, ended, wrong = time.monotonic() + wait, None, None
            while time.monotonic() < until and not server.listed.is_set() and ended is None:
                try:
                    event = works.events.get(timeout=0.1)
                except queue.Empty:
                    continue
                if event["type"] == "ended":
                    ended = event
                elif event["type"] == "result" and event.get("is_error"):
                    wrong = of_result(event)
            if server.listed.is_set():
                seconds = max(1, round(time.monotonic() - works.born))
                lines(f"check: the tools were asked for after {seconds} s")
                return [*told, (True, say("check tools", count=len(tools), seconds=seconds))]
            if ended is None:
                spoke = works.told(works.first, 0) is not None
                state = works.told(works.order("mcp_status"), 5) or {}
                servers = (state.get("response") or {}).get("mcpServers") or [{}]
                lines(f"check: {'answers' if spoke else 'says nothing'}, tools {servers[0].get('status')}, {server.asked} requests, "
                      f"{server.refused} refused")
                if server.listed.is_set():
                    return [*told, (True, say("check tools", count=len(tools), seconds=wait))]
                return [*told, (spoke, say("check later" if spoke else "claude silent"))]
            if wrong and wrong.sentence != "claude refused":
                return [*told, (False, say(wrong.sentence, **wrong.parts))]
            lines(f"check: way {claude.way + 1} ended with {ended['code']}: {ended['words']}")
            words = ended["words"] or (wrong.parts.get("problem", "") if wrong else "")
        finally:
            tidy(works, server, folder)
        claude.worse(words)
        told.append((False, say("check ended", problem=words or "no reason was given")))
    return [*told, (False, say("check second"))]


def main():
    """The same from a terminal: python -m air.core.claude"""
    from ..speech import Speech
    found = check(Speech(), log=lambda line: print(f"  {line}", file=sys.stderr))
    for good, sentence in found:
        print(f"{'ok  ' if good else 'NOT '} {sentence}")
    return 0 if found[-1][0] else 1


if __name__ == "__main__":
    sys.exit(main())

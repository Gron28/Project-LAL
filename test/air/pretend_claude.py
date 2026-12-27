"""Plays Claude Code for the tests: a real process that speaks the documented lines, and a real client of our server for tools. No model is in it.

What it does stands in the JSON file that the variable PRETEND_CLAUDE names:
  help      switches that its --help does not list          auth      whether “auth status” says signed in
  refuses   switches at which it ends at once               connects  "first" (before any words), "late" (only with the first words), "failed",
  "never"
  lazy      seconds between taking a message off the queue and the beginning of its turn
  stray     a turn that was taken back at the last moment ends with a result after all, "named" or "nameless"
  receipt   false: an order to stop is answered without the list of the messages that it took back
  turns     what it does in each turn, a list of steps; when there are none left it answers with the words that it got
  record    the file in which it writes down everything that it was given, one JSON object in a line
Steps: ["say", text] ["call", name, arguments] ["wait", seconds] ["crash", code] ["hang"] ["error", kind, text] ["odd"] ["retry"] ["whole", text]
       ["denied", tool] its own rules refuse a call: the server never hears of it.
       ["quiet"] ends the turn without a word and without tokens.

It shows what the documentation says, and nothing about whether the real one does the same.
"""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

SWITCHES = ("--print --input-format --output-format --verbose --include-partial-messages --setting-sources --strict-mcp-config --mcp-config --tools "
            "--allowedTools --permission-mode --permission-prompts --disable-slash-commands --no-chrome --no-session-persistence --model --effort "
            "--autocompact --system-prompt").split()


class Client:
    """The other end of server.py, as the protocol asks for it."""

    def __init__(self, entry):
        self.address, self.headers, self.count, self.session = urlsplit(entry["url"]), entry["headers"], 0, {}
        self.tools = []

    def ask(self, method, given=None, notice=False):
        self.count += 1
        body = {"jsonrpc": "2.0", "method": method, **({} if notice else {"id": self.count}), **({"params": given} if given is not None else {})}
        line = http.client.HTTPConnection(self.address.hostname, self.address.port, timeout=60)
        line.request("POST", self.address.path, json.dumps(body), {**self.headers, **self.session, "Content-Type": "application/json",
                                                                   "Accept": "application/json, text/event-stream"})
        response = line.getresponse()
        if response.status == 202:
            return None
        if response.status != 200:
            raise OSError(f"status {response.status}")
        if response.getheader("Content-Type") == "application/json":
            return json.loads(response.read())
        for part in response:
            if part.startswith(b"data: "):
                found = json.loads(part[6:])
                if found.get("id") == body.get("id"):
                    return found
        raise OSError("the stream ended without an answer")

    def connect(self):
        began = self.ask("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pretend", "version": "1"}})
        self.session = {"MCP-Protocol-Version": began["result"]["protocolVersion"]}
        self.ask("notifications/initialized", {}, notice=True)
        self.tools = [tool["name"] for tool in self.ask("tools/list", {})["result"]["tools"]]


class Pretend:
    def __init__(self, plan, given):
        self.plan, self.given, self.turns = plan, given, list(plan.get("turns") or [])
        self.waiting, self.aborted, self.writing, self.client, self.running = queue.Queue(), threading.Event(), threading.Lock(), None, False
        self.status, self.first = "pending", True
        self.queued, self.coming, self.cancelled = threading.Condition(), None, set()       # `coming`: taken off the queue, and its turn not begun

    def note(self, kind, **data):
        with self.writing, open(self.plan["record"], "a", encoding="utf-8") as file:
            file.write(json.dumps({"kind": kind, **data}) + "\n")

    def tell(self, **line):
        with self.writing:
            sys.stdout.buffer.write(json.dumps({**line, "session_id": "s", "uuid": str(uuid.uuid4())}).encode() + b"\n")
            sys.stdout.buffer.flush()

    def connect(self):
        try:
            entry = json.loads(Path(self.given["--mcp-config"]).read_text(encoding="utf-8"))["mcpServers"]["air"]
            if self.plan.get("connects") == "failed":
                entry["headers"] = {"Authorization": "Bearer wrong"}
            self.client = Client(entry)
            self.client.connect()
            self.status = "connected"
        except (OSError, KeyError) as problem:
            self.note("no tools", why=str(problem))
            self.status = "failed"

    def ears(self):
        for line in sys.stdin.buffer:
            part = json.loads(line)
            if part["type"] == "user":
                self.note("user", content=[block.get("text", f"({block['type']})") for block in part["message"]["content"]], name=part["uuid"],
                          priority=part.get("priority"), origin=part.get("origin"))
                with self.queued:
                    self.waiting.put(part)
                    self.queued.notify_all()
            elif part["type"] == "control_request":
                asked = part["request"]["subtype"]
                self.note("order", asked=asked, request=part["request"])
                if self.plan.get("deaf") and asked == "interrupt":
                    continue
                answer = {"mcpServers": [{"name": "air", "status": self.status}]} if asked == "mcp_status" else {}
                with self.queued:
                    if asked == "interrupt" and part["request"].get("cancel_queued"):
                        taken = self.take_back()
                        answer = {"still_queued": [], "cancelled": taken} if self.plan.get("receipt", True) else {}
                    self.tell(type="control_response", response={"subtype": "success", "request_id": part["request_id"], "response": answer})
                    if asked == "interrupt" and self.running:
                        self.aborted.set()
            else:
                self.note("other", line=part)
        with self.queued:
            self.waiting.put(None)
            self.queued.notify_all()

    def take_back(self):
        """The messages that wait, and the one whose turn is just about to begin. None of them runs. Under the lock."""
        names = []
        while not self.waiting.empty():
            names.append(self.waiting.get()["uuid"])
        if self.coming:
            names.append(self.coming["uuid"])
            self.cancelled.add(self.coming["uuid"])
        return names

    def next(self):
        with self.queued:
            self.queued.wait_for(lambda: not self.waiting.empty())
            self.coming = self.waiting.get()
            return self.coming

    def run(self):
        threading.Thread(target=self.ears, daemon=True).start()
        if self.plan.get("asks"):
            self.tell(type="control_request", request_id="q1", request={"subtype": "can_use_tool", "tool_name": "x", "input": {}})
        if self.plan.get("connects", "first") in ("first", "failed") and "--mcp-config" in self.given:
            self.connect()
        while (message := self.next()) is not None:
            time.sleep(self.plan.get("lazy", 0))
            self.turn(message)
        self.note("closed")

    def init(self):
        if self.plan.get("connects") == "late" and self.first and "--mcp-config" in self.given:
            self.connect()
        servers = [{"name": "air", "status": self.status}] if "--mcp-config" in self.given else []
        tools = [f"mcp__air__{name}" for name in self.client.tools] if self.client else []
        self.tell(type="system", subtype="init", claude_code_version="2.1.354", mcp_servers=servers, tools=tools, model="pretend")
        self.first = False

    def turn(self, message):
        names = [message["uuid"]]
        with self.queued:
            self.coming = None
            if names[0] in self.cancelled:
                if self.plan.get("stray"):
                    self.tell(type="result", subtype="error_during_execution", is_error=True, terminal_reason="aborted_streaming",
                              **({"user_message_uuids": names} if self.plan["stray"] == "named" else {}))
                    self.tell(type="system", subtype="session_state_changed", state="idle")
                return
            self.running = True
            self.aborted.clear()
        self.tell(type="system", subtype="session_state_changed", state="running")
        self.init()
        words, fresh, spoken, calls = [block.get("text", f"({block['type']})") for block in message["message"]["content"]], True, "", 0
        if self.turns and (self.plan.get("persists") or not self.plan.get("used")):
            steps = self.turns.pop(0)
        else:
            steps = [["say", "Heard: " + words[-1]]]
        ended, wrote, denied = {"subtype": "success", "is_error": False, "terminal_reason": "completed"}, 0, []
        for step in [*steps, None]:
            if self.aborted.is_set():
                break
            if step is None:
                break
            what, *more = step
            echo = {"user_message_uuids": list(names), "user_message_uuid": names[-1]} if fresh and self.plan.get("names", True) else {}
            if what in ("say", "whole", "call"):
                wrote += 5
                fresh = False
            if what == "say":
                self.stream({"type": "message_start", "message": {"id": "m", **self.long()}}, **echo)
                self.stream({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})
                for at in range(0, len(more[0]), 7):
                    self.stream({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": more[0][at:at + 7]}})
                    time.sleep(self.plan.get("pace", 0))
                    if self.aborted.is_set():
                        break
                self.stream({"type": "content_block_stop", "index": 0})
                self.tell(type="assistant", message={"id": "m", "role": "assistant", "content": [{"type": "text", "text": more[0]}]},
                    parent_tool_use_id=None)
                spoken = more[0]
            elif what == "whole":
                self.tell(type="assistant", message={"id": "w", "role": "assistant", "content": [{"type": "text", "text": more[0]}]},
                    parent_tool_use_id=None,
                          **echo)
                spoken = more[0]
            elif what == "call":
                self.stream({"type": "message_start", "message": {"id": "c", **self.long()}}, **echo)
                self.stream({"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "name": more[0]}})
                self.stream({"type": "content_block_stop", "index": 0})
                answer = self.tool(*more)
                calls += 1
                self.note("answer", name=more[0], texts=[part.get("text", f"({part['type']} {part.get('mimeType')} {len(part.get('data', ''))})")
                                                         for part in answer["content"]], wrong=bool(answer.get("isError")), at=time.time())
                self.tell(type="user", message={"role": "user", "content": answer["content"]})
                # Words that came meanwhile are read together with the answer of the tool.
                while not self.waiting.empty():
                    more_words = self.waiting.get()
                    if more_words is None:
                        self.waiting.put(None)
                        break
                    names.append(more_words["uuid"])
                    fresh = True
                    self.note("taken up", content=[block.get("text", "") for block in more_words["message"]["content"]])
            elif what == "wait":
                self.aborted.wait(more[0])
            elif what == "crash":
                sys.stdout.buffer.flush()
                sys.stderr.write("Something terrible happened\n")
                sys.stderr.flush()
                os._exit(more[0])
            elif what == "hang":
                time.sleep(600)
            elif what == "error":
                self.tell(type="assistant", message={"id": "e", "model": "<synthetic>", "content": [{"type": "text", "text": more[1]}]},
                    error=more[0],
                          parent_tool_use_id=None)
                ended, spoken = {"subtype": "success", "is_error": True, "terminal_reason": "model_error"}, more[1]
                break
            elif what == "limit":
                self.tell(type="rate_limit_event", rate_limit_info=more[0])
            elif what == "retry":
                self.tell(type="system", subtype="api_retry", attempt=1, max_retries=5, retry_delay_ms=100, error="overloaded", error_status=529)
            elif what == "compacts":
                self.tell(type="system", subtype="status", status="compacting")
                self.tell(type="system", subtype="compact_boundary")
            elif what == "denied":
                self.tell(type="system", subtype="permission_denied", tool_name=more[0], tool_input={"actions": "a private word"})
                denied.append({"tool_name": more[0], "tool_use_id": "t", "tool_input": {"actions": "a private word"}})
            elif what == "odd":
                with self.writing:
                    sys.stdout.buffer.write(b"this is no JSON\n[1, 2]\n\n{\"type\": \"brand_new_thing\", \"x\": 1}\n{\"no\": \"type\"}\n\xff\xfe\n")
                    sys.stdout.buffer.flush()
        if self.aborted.is_set():
            ended, spoken = {"subtype": "error_during_execution", "is_error": True, "terminal_reason": "aborted_streaming"}, ""
        if self.plan.get("lags"):               # words that come between the last word and the result
            time.sleep(self.plan["lags"])
        answered = {"user_message_uuids": names, "user_message_uuid": names[-1]} if self.plan.get("names", True) else {}
        self.running = False
        self.tell(type="result", result=spoken, **ended, **answered, num_turns=calls + 1, queued_turn_count=self.waiting.qsize(),
                  permission_denials=denied, total_cost_usd=0.25,
                  usage={"input_tokens": 10, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 5, "output_tokens": wrote})
        if self.waiting.empty():
            self.tell(type="system", subtype="session_state_changed", state="idle")

    def long(self):
        """How long the conversation is by now, when the plan says it."""
        tokens = self.plan.get("tokens")
        return {"usage": {"input_tokens": 3, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": tokens - 1003}} if tokens else {}

    def stream(self, event, **more):
        self.tell(type="stream_event", event=event, parent_tool_use_id=None, **more)

    def tool(self, name, arguments):
        try:
            answer = self.client.ask("tools/call", {"name": name, "arguments": arguments, "_meta": {"progressToken": 5}})
            return answer.get("result") or {"content": [{"type": "text", "text": json.dumps(answer.get("error"))}], "isError": True}
        except (OSError, AttributeError) as problem:
            return {"content": [{"type": "text", "text": f"no connection: {problem}"}], "isError": True}


def main():
    plan = json.loads(Path(os.environ["PRETEND_CLAUDE"]).read_text(encoding="utf-8"))
    given = sys.argv[1:]
    if given == ["--help"]:
        print("Usage: claude [options]\n" + "\n".join(f"  {name} <x>   text" for name in SWITCHES if name not in plan.get("help", ())))
        return 0
    if given == ["auth", "status"]:
        print(json.dumps({"loggedIn": plan.get("auth", True), "authMethod": "claude.ai" if plan.get("auth", True) else "none"}))
        return 0 if plan.get("auth", True) else 1
    names, at = {}, 0
    while at < len(given):
        name, _, value = given[at].partition("=")
        if name == "--mcp-config" and not value:
            at, value = at + 1, given[at + 1]
        names[name] = value
        at += 1
    pretend = Pretend(plan, names)
    with open(plan["record"], "a", encoding="utf-8") as file:
        file.write(json.dumps({"kind": "started", "given": given, "names": names, "folder": os.getcwd(), "id": os.getpid(),
                               "surroundings": {name: value for name, value in os.environ.items()
                                   if name.upper().startswith(("CLAUDE", "ANTHROPIC", "MCP", "NO_"))
                                                or "MCP" in name or "TOOL" in name}}) + "\n")
    starts = sum('"kind": "started"' in line for line in Path(plan["record"]).read_text(encoding="utf-8").splitlines())
    if starts > 1 and "later" in plan:                  # what the second and every later program does
        plan.update(plan["later"])
        pretend.turns = list(plan.get("turns") or [])
    for name in plan.get("refuses", ()):
        if name in names:
            sys.stderr.write(f"error: unknown option '{name}'\n")
            return 1
    if plan.get("startup"):
        pretend.tell(type="result", subtype="error_during_execution", is_error=True, errors=[plan["startup"][1]],
            startup_failure_reason=plan["startup"][0])
        return 1
    if plan.get("dumb"):
        time.sleep(600)
    pretend.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""A model on the owner's own computers with the same tools as Claude, through the servers that localmodel.py knows: Ollama, and those that speak as
OpenAI does.

It keeps the conversation itself, because these servers remember nothing. A small model has little room: only the last pictures stay, then the long
texts of older answers give way, and when that is not enough the conversation begins anew with an account of it. What a tool has just answered always
arrives. How a model writes places and calls stands in profiles.py.
"""
from __future__ import annotations

import base64
import json
import math
import re

from ..basics import Stopped
from ..brain import BrainError, NotReady
from ..localmodel import STEADY, Server, TooLong, looping, shorten, tokens
from .claude import Failure
from .profiles import profile_of
from .server import picture_kind
from .talk import Reply
from .words import prompt

ANSWER = 3000           # tokens of one answer; a call that writes a file needs many
PICTURE = 1500          # tokens that a picture is counted with
FULL = 0.9              # how much of the room is used: the tokens are only estimated, and that estimate is a careful one
LONG, SHORTER = 900, 600        # letters: a text of an older answer that is longer than the first is cut to the second
LEAST = 2500            # tokens beside the prompt and the answer without which nothing can be done: a picture, a request, an answer of a tool
GONE = "(an older picture of the screen, not kept)"


class _Line:
    """The connection of the brain, which also keeps the calls that the server has read out of the answer."""
    stream = Server.stream

    def __init__(self, brain):
        self.brain, self.calls = brain, {}

    def __getattr__(self, name):
        return getattr(self.brain, name)

    def part(self, part, reply, ended):
        said = part.get("message") or {} if self.brain.kind == "ollama" else (part.get("choices") or [{}])[0].get("delta") or {}
        for number, call in enumerate(said.get("tool_calls") or ()):
            wanted = call.get("function") or {}
            # One server sends whole calls, one after the other; the others send them in pieces, with a number.
            at = call.get("index", number) if self.brain.kind != "ollama" else len(self.calls)
            name, text = self.calls.get(at, ("", ""))
            given = wanted.get("arguments")
            whole = given if isinstance(given, dict) else (text if isinstance(text, str) else "") + (given or "")
            self.calls[at] = name or wanted.get("name") or "", whole
        return Server.part(self.brain, part, reply, ended)


class LocalMind:
    brief = 2400            # letters of the account that a new conversation begins with

    def __init__(self, brain, tools, log=None, on_model=None):
        """`tools()` gives the list of them. `on_model(profile)` is called when another model begins, because it may write places in another way."""
        self.brain, self.tools, self.log, self.on_model = brain, tools, log or (lambda text: None), on_model or (lambda profile: None)
        self.messages, self.native, self.begun = [], None, ""        # `begun`: the model that this conversation is with
        self.limit = 0                      # tokens of a whole request, once a server has found one too long that should have fitted

    @property
    def fresh(self):
        return not self.messages

    def ready(self):
        """A Failure when there is no server or no model that sees."""
        try:
            self.brain.ready()
            if not self.brain.can_see():
                return Failure("model blind", {"name": self.brain.settings.mind})
            name, room = self.brain.settings.mind, self.brain.settings.context
            if (needed := self._prompt(name) + ANSWER + LEAST) > room:
                return Failure("talk room", {"name": name, "room": room, "needed": needed})
            if room < profile_of(name).room:
                self.log(f"local: a room of {room} tokens is small for this")
        except NotReady as problem:
            return Failure("talk not ready", {"problem": str(problem)}, why=str(problem))
        except BrainError as problem:
            return Failure("talk local", {"problem": str(problem)}, why=str(problem))
        return None

    def close(self):
        self.messages = []

    def reply(self, content, heard, stopped):
        """See Talk._written. Everything that a server can do wrong ends in a Failure."""
        try:
            return self._reply(content, heard)
        except Stopped:
            return Reply()
        except TooLong as problem:
            needed = self._prompt(self.begun)
            self.limit, self.messages = max(needed + LEAST, int(0.8 * (needed + self._size()))), []
            return Reply(failure=Failure("claude too long", cure="new", why=str(problem)))
        except NotReady as problem:
            self.messages = []
            return Reply(failure=Failure("talk not ready", {"problem": str(problem)}, why=str(problem)))
        except BrainError as problem:
            self.messages = []          # what it knew of this is in the account
            return Reply(failure=Failure("talk local", {"problem": str(problem)}, cure="new", why=str(problem)))

    def _reply(self, content, heard):
        brain = self.brain
        if not brain.known():
            brain.ready()
        name = brain.settings.mind
        if not self.messages or name != self.begun:
            if self.messages:           # the other computer went away in the middle: another model reads the same words
                self.log(f"local: {name} goes on for {self.begun}")
            if name != self.begun:
                self.limit = 0
            self.begun, self.native = name, profile_of(name).calls == "native"
            self.on_model(profile_of(name))
        profile = profile_of(name)
        kept = len(self.messages)
        self._add(content)
        self._prune(profile.pictures)
        while True:
            line, line_heard, reply = _Line(brain), [], None
            path, body = self._body(name, profile)
            while not brain.turn.acquire(timeout=0.05):
                if brain.stop.is_set():
                    raise Stopped()
            try:
                reply = line.stream(path, body, lambda text: (line_heard.append(1), heard(text)))
            except BrainError as problem:
                if self.native and not line_heard and re.search(r"\btools?\b|template|jinja", str(problem), re.I):
                    self.log(f"local: this server cannot give {name} tools, so it writes its calls as text")
                    self.native = False
                    continue
                if not getattr(brain, "away", False) or line_heard or isinstance(problem, TooLong):
                    raise
                self.log(f"local: the other computer does not answer, {str(problem)[:120]}")
            finally:
                brain.turn.release()
            if reply:
                break
            brain._home()                   # the model of this computer gets the same words
            brain.ready()
            del self.messages[kept:]
            return self._reply(content, heard)
        calls = [self._read(call) for _, call in sorted(line.calls.items())]
        self._keep(reply.text, calls)
        return Reply(calls=calls, read=reply.read, wrote=reply.wrote, cut=reply.reason == "length" and not looping(reply.text[-3000:]))

    @staticmethod
    def _read(call):
        name, given = call
        if isinstance(given, str):
            try:
                given = json.loads(given or "{}", strict=False)
            except ValueError:
                given = {"unreadable": given[:200]}         # the tool answers that it does not know this, with the names that it does
        return name, given if isinstance(given, dict) else {}

    # The conversation --------------------------------------------------------------------------------------------------

    def _add(self, content):
        """Texts and pictures as one message. When the last word was a call in the server's own form, its answer goes first, in the form for that."""
        content = list(content)
        if self.messages and (asked := self.messages[-1].get("calls")):
            at = next((n for n, part in enumerate(content) if isinstance(part, str) and part.startswith("The answer of ")), None)
            text = "\n".join(part for part in content[at + 1:] if isinstance(part, str)) if at is not None else "This was not done."
            self.messages.append({"role": "tool", "name": asked[0][0], "content": [text]})
            content = [part for n, part in enumerate(content) if at is None or n < at or isinstance(part, bytes)]
        if self.messages and self.messages[-1]["role"] == "user":       # it was stopped before it answered; some models take no two messages in a row
            self.messages[-1]["content"] += content
        elif content:
            self.messages.append({"role": "user", "content": content})

    def _keep(self, text, calls):
        self.messages.append({"role": "assistant", "content": [text], **({"calls": calls[:1]} if calls else {})})

    def make_room(self, coming):
        """Called before `coming` goes in, the texts and pictures of the next message. What is older gives way to it, one kind after the other, and in
        the end all of it. Returns `coming`, cut where even that is not enough."""
        name = self.brain.settings.mind
        whole = min(FULL * (self.brain.settings.context - ANSWER), self.limit or math.inf) - self._prompt(name)
        needed, pictures = weight(coming), profile_of(name).pictures
        for give_way in (lambda: self._prune(pictures, now=True), self._shorten, lambda: self._prune(1, now=True)):
            if self._size() + needed <= whole:
                return coming
            give_way()
        if self._size() + needed <= whole:
            return coming
        if self.messages:
            self.log("local: the room is nearly full, so the conversation begins anew with an account")
            self.messages = []
        most = max(300, int(3 * (whole - self.brief / 3 - sum(PICTURE for part in coming if isinstance(part, bytes)))))
        return [f"{part[:most]}\n(The other {len(part) - most} letters did not fit into what you can remember. Ask for less at once.)"
                if isinstance(part, str) and len(part) > most else part for part in coming]

    def _shorten(self):
        """Long texts of older answers and calls keep only their beginning and their end."""
        for message in self.messages:
            message["content"] = [shorten(part, SHORTER) if isinstance(part, str) and len(part) > LONG else part for part in message["content"]]
            if message.get("calls"):
                message["calls"] = [(name, lighter(given)) for name, given in message["calls"]]

    def _prune(self, most, now=False):
        """Only the last pictures stay. They are taken out several at a time, because each time the server has to read everything after them again;
        `now`: the room is needed at once."""
        places = [(message, n) for message in self.messages for n, part in enumerate(message["content"]) if isinstance(part, bytes)]
        if most and len(places) >= (most + 1 if now else 2 * most):
            for message, n in places[:-most]:
                message["content"][n] = GONE

    def _size(self):
        """Tokens of the conversation without the prompt."""
        return sum(weight(message["content"]) + sum(tokens(json.dumps(given)) for _, given in message.get("calls", ())) for message in self.messages)

    def _prompt(self, name):
        """Tokens of what stands before every conversation. The tools take the same room in both forms."""
        native = self.native if name == self.begun else profile_of(name).calls == "native"
        return tokens(prompt() + json.dumps(self._listed())) if native else tokens(prompt(self.tools()))

    def _system(self):
        return prompt() if self.native else prompt(self.tools())

    def _listed(self):
        """The tools in the form of these servers."""
        return [{"type": "function", "function": {"name": tool["name"], "description": tool["description"], "parameters": tool["inputSchema"]}}
                for tool in self.tools()]

    def _body(self, name, profile):
        """The whole conversation in the form of this server. Every value of the sampling is sent, because models bring their own."""
        brain, ollama = self.brain, self.brain.kind == "ollama"
        messages, number = [{"role": "system", "content": self._system()}], 0
        for message in self.messages:
            texts = [part for part in message["content"] if isinstance(part, str)]
            pictures = [part for part in message["content"] if isinstance(part, bytes)]
            made = {"role": message["role"], "content": "\n".join(texts)}
            if message["role"] == "tool":
                made.update({"tool_name": message["name"]} if ollama else {"tool_call_id": f"call_{number}"})
            elif calls := message.get("calls"):
                number += 1
                (called, given), = calls
                made["tool_calls"] = [{"function": {"name": called, "arguments": given}} if ollama else
                                      {"id": f"call_{number}", "type": "function", "function": {"name": called, "arguments": json.dumps(given)}}]
            elif pictures and ollama:
                made["images"] = [base64.b64encode(picture).decode() for picture in pictures]
            elif pictures:
                made["content"] = [{"type": "text", "text": part} if isinstance(part, str) else {"type": "image_url", "image_url": {
                    "url": f"data:{picture_kind(part)};base64,{base64.b64encode(part).decode()}"}} for part in message["content"]]
            messages.append(made)
        tools = {"tools": self._listed()} if self.native else {}
        sampling, stop = {**STEADY, "temperature": profile.temperature}, [] if self.native else ["</call>"]
        if ollama:
            body = {"model": name, "stream": True, "keep_alive": brain.settings.keep, "truncate": False, "messages": messages, **tools,
                    "options": {**sampling, "num_ctx": brain.settings.context, "num_predict": ANSWER, **({"stop": stop} if stop else {})}}
            if brain.thinks.get(name):
                body["think"] = profile.think
            return "/api/chat", body
        return "/v1/chat/completions", {"model": name, "stream": True, "stream_options": {"include_usage": True}, "max_tokens": ANSWER,
                                        **sampling, **tools, "messages": messages, "chat_template_kwargs": {"enable_thinking": profile.think},
                                        **({"stop": stop} if stop else {})}


def weight(parts):
    """Tokens of texts and pictures."""
    return sum(PICTURE if isinstance(part, bytes) else tokens(part) for part in parts)


def lighter(value):
    """The arguments of a call without its long texts, such as a file that it wrote."""
    if isinstance(value, dict):
        return {key: lighter(one) for key, one in value.items()}
    if isinstance(value, list):
        return [lighter(one) for one in value]
    return shorten(value, SHORTER) if isinstance(value, str) and len(value) > LONG else value

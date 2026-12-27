"""LAL Air in a terminal: an ordinary scrolling record, with one live part at its end where the owner can always type.

What is finished is printed once and stays in the scrollback. Below it lies the live part, which is redrawn as a whole: the sentence that is being
written right now, what is going on, a question, and the input line. Only the main thread draws. The others put what they have to say into a queue.

`Simple` is the same conversation without a live part, `Plain` and `Lines` are for pipes and for other programs.
"""
from __future__ import annotations

from bisect import bisect_right
from collections import deque
import json
import os
import queue
import re
import sys
import threading
import time

from .basics import Result, plain
from .brain import Stopped
from .console import Keys, forget_typed, somebody_at
from .owner import Owner
from .prose import Prose, bald, clean, cut, inline, rows_of, wide, width, wrap
from .speech import Speech

OPTIONS = {"yes": "sí", "no": "no", "always": "siempre", "go on": "seguir", "stop": "parar"}       # the usual answers in Spanish
SIGN = {"done": ("done", "good"), "partial": ("partial", "warn"), "failed": ("failed", "bad"), "declined": ("stopped", "warn"),
        "stopped": ("stopped", "warn")}
CALM = 0.7              # seconds without a key before a question may take over the input line, so that nobody answers it by accident
HISTORY = 500
AT_ONCE = ("help", "clear", "stats")        # commands that do not wait for the end of a request
YES = re.compile(r"(?:y|yes|yep|yeah|yup|ok|okay|sure|of course|go ahead|do it|please do|s|si|dale|claro|adelante|hacelo|hazlo)"
                 r"(?:[ ,.!]+(?:please|thanks|thank you|go ahead|do it|sure|por favor|gracias|dale|claro|hacelo|hazlo))*[ .!]*")
NO = re.compile(r"(?:n|no|nope|nah|never|cancel|better not|do not|don't|mejor no|nunca|cancela|no lo hagas)"
                r"(?:[ ,.!]+(?:please|thanks|thank you|do not|don't|por favor|gracias|no))*[ .!]*")
LEAVE = re.compile(r"(?:quit|exit|q|:q|bye|goodbye|salir|chau|adios)[ .!]*")
# Other names that people try. The Spanish ones are the ones that are easy to guess.
SAME = {"exit": "quit", "q": "quit", "bye": "quit", "salir": "quit", "h": "help", "ayuda": "help", "commands": "help", "comandos": "help",
        "reset": "new", "nuevo": "new", "nueva": "new", "deshacer": "undo", "limpiar": "clear", "borrar": "clear", "parar": "stop", "cancel": "stop",
        "cancelar": "stop", "modelo": "model", "models": "model", "carpeta": "folder", "cd": "folder", "archivos": "files", "copiar": "copy",
        "recordar": "remember", "memory": "remember", "olvidar": "forget", "evitar": "avoid", "pantalla": "screen",
        "atajo": "shortcut"}


def command(text):
    """(name, argument) of a command such as /help; the name is empty when this is a request. A path at the beginning is no command."""
    text = text.strip()
    if LEAVE.fullmatch(plain(text)):
        return "quit", ""
    if text in ("?", "/", "/?"):
        return "help", ""
    if own := re.fullmatch(r"air (setup|doctor|voice)", plain(text)):       # what an answer has just told them to write
        return own[1], ""
    found = re.fullmatch(r"/([A-Za-z]+)(?:\s+(.*))?", text, re.S)
    return (SAME.get(found.group(1).lower(), found.group(1).lower()), (found.group(2) or "").strip()) if found else ("", text)


def earlier(file):
    """The inputs of earlier sessions. Only the end of a large file is read, and a line that was cut off is left out."""
    said = []
    try:
        with file.open("rb") as lines:
            lines.seek(max(0, os.fstat(lines.fileno()).st_size - 1_000_000))
            rows = lines.read().decode("utf-8", "replace").split("\n")
    except OSError:
        return []
    for row in rows:
        try:
            said.append(json.loads(row))
        except ValueError:
            pass
    return [line for line in said if isinstance(line, str)][-HISTORY:]


def keep(file, text):
    """Adds an input to the earlier ones. The file is never written anew, because another session may be using it too."""
    try:
        with file.open("a", encoding="utf-8", newline="\n") as lines:
            lines.write(json.dumps(text, ensure_ascii=False) + "\n")
    except OSError:
        pass                                # a convenience; the request itself matters more


class Draft:
    """The text that is being typed, with a cursor and the earlier inputs."""

    def __init__(self, history=()):
        self.text, self.at, self.history, self.place, self.kept = "", 0, list(history), None, ""
        self.gone, self.sought, self.laid = "", None, None      # what was deleted last; (words, place) of a search; the rows of the text

    def insert(self, text):
        self.text = self.text[:self.at] + text + self.text[self.at:]
        self.at += len(text)
        self.sought = None

    def take(self):
        text = self.text
        self.text, self.at, self.place, self.sought = "", 0, None, None
        if text.strip() and not text.startswith(" ") and self.history[-1:] != [text]:
            self.history.append(text)
        return text

    def key(self, name):
        text, at = self.text, self.at
        if name == "search":
            self._search()
            return
        self.sought = None
        start, end = at, at             # what a key goes over; with “delete” in its name it takes that away
        if name in ("left", "backspace"):
            start = max(0, at - 1)
        elif name in ("right", "delete", "ctrl+d"):
            end = min(len(text), at + 1)
        elif name in ("word left", "delete word"):
            start = re.search(r"\w*\W*$", text[:at]).start()
        elif name in ("word right", "delete next word"):
            end = at + re.match(r"\W*\w*", text[at:]).end()
        elif name in ("home", "delete to start"):
            start = text.rfind("\n", 0, at) + 1
        elif name in ("end", "delete to end"):
            end = text.find("\n", at) if "\n" in text[at:] else len(text)
        elif name == "new line":
            self.insert("\n")
        elif name == "put back":
            self.insert(self.gone)
        elif name in ("up", "down"):
            self._up_or_down(-1 if name == "up" else 1)
        if start == end:
            return
        if name in ("backspace", "ctrl+d") or name.startswith("delete"):
            self.text, self.at = text[:start] + text[end:], start
            self.gone = text[start:end] if end - start > 1 else self.gone
        else:
            self.at = start if start < at else end

    def _search(self):
        """The last earlier input that contains what was typed, and with the same key again the one before it."""
        words, place = self.sought or (self.text, len(self.history))
        found = next((i for i in range(place - 1, -1, -1) if words.lower() in self.history[i].lower()), None)
        if found is not None:
            self.sought, self.text = (words, found), self.history[found]
            self.at = len(self.text)

    def _up_or_down(self, way):
        """Between the lines of a long text first, then through the earlier inputs. What was being typed is kept."""
        lines, row = self.text.split("\n"), self.text.count("\n", 0, self.at)
        if 0 <= row + way < len(lines):
            column = self.at - self.text.rfind("\n", 0, self.at) - 1
            self.at = sum(len(line) + 1 for line in lines[:row + way]) + min(column, len(lines[row + way]))
            return
        place = len(self.history) if self.place is None else self.place
        if not 0 <= place + way <= len(self.history):
            return
        if self.place is None:
            self.kept = self.text
        self.place = place + way
        self.text = self.kept if self.place == len(self.history) else self.history[self.place]
        self.at = len(self.text)
        if self.place == len(self.history):
            self.place = None

    def rows(self, limit):
        """The text on rows of this width, and the (row, column) of the cursor."""
        if self.laid is None or self.laid[0] != (self.text, limit):
            self.laid = (self.text, limit), laid_out(self.text, limit)
        starts, rows = self.laid[1]
        y = bisect_right(starts, self.at) - 1
        x = width(self.text[starts[y]:self.at].replace("\t", " "))
        if x >= limit and self.at == len(self.text):
            return [*rows, ""], (y + 1, 0)
        return rows, (y, x)


def laid_out(text, limit):
    """([where each row begins in the text], [the rows]). Every letter stays where it is, so nothing is wrapped by words."""
    starts, rows, start = [], [], 0
    for line in text.split("\n"):
        shown = line.replace("\t", " ")
        at = 0
        while True:
            end = at + limit
            if not shown.isascii():
                end, used = at, 0
                while end < len(shown) and used + wide(shown[end]) <= limit:
                    used += wide(shown[end])
                    end += 1
                end = max(end, at + 1)
            starts.append(start + at)
            rows.append(shown[at:end])
            at = end
            if at >= len(shown):
                break
        start += len(line) + 1
    return starts, rows


class Question:
    def __init__(self, text, options, default, detail):
        self.text, self.options, self.default, self.detail = clean(text), tuple(options or ()), default, clean(detail)
        self.answer, self.given = None, threading.Event()
        spanish = Speech(text).column == 1
        self.names = {option: OPTIONS.get(option, clean(option)) if spanish else clean(option) for option in self.options}

    def understand(self, said):
        """The option that is meant, or None. A number, the beginning of an option, or the whole of it."""
        said = plain(said)
        if not said:
            return self.default
        for meant, words in (("yes", YES), ("no", NO)):
            if meant in self.options and words.fullmatch(said):
                return meant
        if said.isdigit() and 0 < int(said) <= len(self.options):
            return self.options[int(said) - 1]
        for fits in (lambda name: plain(name) == said, lambda name: plain(name).startswith(said)):
            found = [option for option, name in self.names.items() if fits(name) or fits(option)]
            if len(found) == 1 or "yes" in found:
                return "yes" if "yes" in found else found[0]        # “s” is sí and not siempre: the one that allows less
        return None


class Record(Owner):
    """What a conversation leaves behind: finished rows, in the order in which things were told. Whoever shows them empties `out`."""

    def __init__(self, style, say=None):
        self.style, self.say = style, say or Speech("")
        self.out, self.prose, self.told = [], None, ""      # finished rows; the answer that is being written, and its text so far
        self.agent, self.last, self.status = None, None, ""

    def _limit(self):
        """Long lines are hard to read, however wide the window is."""
        raise NotImplementedError

    def _record(self, kind, text, data):
        if kind == "say":
            if not self.prose:
                self.prose = Prose(self.style, self._limit())
            self.told, self.status = self.told + clean(text), ""
            self.out += self.prose.push(text)
        elif kind == "act":
            self._line("done" if data.get("ok") else "failed", text, "good" if data.get("ok") else "bad")
        elif kind == "note":
            self._line("note", text, "warn" if data.get("bell") else "dim")
        elif kind == "draw":
            self._finish_prose()
            self.told = clean(text)
            self._text(text)
        elif kind == "result":
            self._result(data["result"])

    def _result(self, result):
        self._finish_prose()
        text, seen = clean(result.text).strip(), " ".join(self.told.split())
        if not (text or seen or result.files):
            text = self.say("no answer")
        if seen and result.outcome in ("answered", "done") and " ".join(text.split()).startswith(seen):
            # It was read while it was written. Only what came after it is new.
            words = len(seen.split())
            text = "".join(re.findall(r"\s*\S+", text)[words:]).strip("\n")
        if text and result.outcome == "answered":
            self._text(text)
        elif text:
            first, _, rest = text.partition("\n")
            self._line(*SIGN[result.outcome][:1], first, SIGN[result.outcome][1])
            if rest.strip():
                self._text(rest, "    ")
        for file in result.files:
            if str(file) not in result.text:
                self.out.append(f"  {self.style(self.style.sign('file'), 'dim')} {self.style.file(file)}")
        if self.out[-1:] != [""]:
            self.out.append("")
        self.told = ""

    def _text(self, text, margin="  "):
        self.out += rows_of(text, self.style, self._limit(), margin)

    def _line(self, sign, text, colour):
        """One finished row with its sign, or several when it is long."""
        self._finish_prose()
        first = f"  {self.style.sign(sign)} "
        rows = wrap(inline(text), self._limit(), self.style, first, " " * width(first))
        rows[0] = first.replace(first.strip(), self.style(first.strip(), colour)) + rows[0][len(first):]
        self.out += rows

    def _detail(self, text):
        """What a question is about, such as the text that would be sent."""
        for line in clean(text).strip("\n").splitlines()[:200]:
            self.out += [f"    {self.style(self.style.sign('quote'), 'dim')} {row}" for row in wrap([(line, ())], self._limit() - 6, self.style)]

    def _finish_prose(self):
        if self.prose:
            self.out += self.prose.end()
            self.prose = None

    def _language(self, text):
        """The language of the last request that was more than a number or a name."""
        if len(re.findall(r"[^\W\d_]", text)) > 3:
            self.say = Speech(text)

    def _unknown(self, name, names):
        import difflib
        near = difflib.get_close_matches(name, names, 3, 0.5) or [other for other in names if other[0] == name[0]] or names
        self._text(self.say("no command", name=name, near=" ".join("/" + other for other in near)))


class Terminal(Record):
    def __init__(self, console, style, stop, commands=None, history=None, say=None, keeps=None):
        """`commands`: {name: ((what it does, the same in Spanish), function(argument) -> text)}. `history` is a file for the earlier inputs.
        `keeps()` tells what would go with the program when it ended now, see `cli.keeps`."""
        super().__init__(style, say)
        self.console, self.stop, self.commands, self.history, self.keeps = console, stop, commands or {}, history, keeps or (lambda: ())
        self.queue, self.work = queue.Queue(), queue.Queue()
        self.keys, self.reply, self.draft = Keys(), Draft(), Draft(earlier(history) if history else ())
        self.drawn, self.row, self.shown = [], 0, None                    # widths of the live rows; the cursor's row in them; what was drawn last
        self.running, self.since, self.waiting = False, 0.0, deque()
        self.questions, self.asking = deque(), None
        self.hint, self.typed, self.heard, self.escaped, self.interrupted, self.leaving = ("", 0.0), 0.0, 0.0, 0.0, 0.0, False
        self.once, self.kept, self.problem = False, (), None

    # From other threads --------------------------------------------------------------------------------------------------

    def tell(self, kind, text="", **data):
        self.queue.put(("told", kind, text, data))

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        if self.stop.is_set():
            raise Stopped()             # who has just stopped it is asked nothing more
        one = Question(question, options, default, detail)
        self.queue.put(("ask", one))
        while not one.given.wait(0.1):
            if self.stop.is_set():
                self.queue.put(("withdraw", one))
                raise Stopped()
        return one.answer

    def _listen(self):
        while text := self.console.read():
            self.queue.put(("typed", text))
        self.queue.put(("typed", ""))

    def _work(self, load):
        try:
            self.agent = load()
        except Exception as problem:        # whoever started the session knows what to say about it
            self.queue.put(("broken", problem))
            return
        while True:
            job, words = self.work.get()
            try:
                result = job(words)
            except Stopped:
                result = Result("stopped", "")
                self.tell("result", result=Result("stopped", self.say("stopped")))
            except Exception as error:      # a command that fails must not end the session
                result = f"{type(error).__name__}: {error}"
            self.queue.put(("over", result))

    def _handle(self, text):
        if self.stop.is_set():
            raise Stopped()                 # before the agent was there
        return self.agent.handle(text)

    # The session ---------------------------------------------------------------------------------------------------------

    def run(self, load, first="", greeting="", once=False):
        """Until the owner leaves, or with `once` until the first request is over. Returns the last Result. `load()` gives the agent; it is called
        behind the greeting, because it takes a moment. What it raises is raised here."""
        self.once = once
        with self.console:
            if greeting:
                self.out += [*rows_of(greeting, self.style, self._limit()), ""]
            if first:
                self._begin(first)
            self._draw()
            threading.Thread(target=self._listen, daemon=True).start()
            threading.Thread(target=self._work, args=(load,), daemon=True).start()
            while not self.leaving and not self._finished():
                try:
                    self._next()
                except KeyboardInterrupt:
                    self._interrupt()
            self._draw(last=True)
        if self.problem:
            raise self.problem
        return self.last

    def _finished(self):
        """With a single request, whether all is over. A drawing or a reminder would go with the program, so it waits for them."""
        if not self.once or self.running or self.questions:
            return False
        before, self.kept = self.kept, self.keeps()
        if self.kept and self.kept != before:
            self._line("note", self.say(self.kept[0]), "bold")
        return not self.kept

    def _next(self):
        """Everything that has happened since the last time, and then one drawing."""
        now = time.monotonic()
        wait = 0.04 if self.keys.rest else 0.1 if self.questions or now < self.hint[1] else 0.25
        try:
            event = self.queue.get(timeout=wait)
        except queue.Empty:
            event = None
        while event:
            getattr(self, "_" + event[0])(*event[1:])
            try:
                event = self.queue.get_nowait()
            except queue.Empty:
                event = None
        if self.keys.rest and time.monotonic() - self.heard > 0.03:
            for key in self.keys.flush():       # nothing followed the Esc, so it was the key and not the beginning of another one
                self._key(*key)
        if self.questions and not self.asking and time.monotonic() - self.typed > CALM:
            self._open(self.questions.popleft())
        self._draw()

    def _broken(self, problem):
        self.problem, self.leaving = problem, True

    def _begin(self, text):
        self.running, self.since, self.status, self.told = True, time.monotonic(), "", ""
        self.stop.clear()
        self._language(text)
        self.work.put((self._handle, text))

    def _over(self, result):
        self.running, self.status = False, ""
        self._finish_prose()
        if isinstance(result, str):                 # a command
            self._text(result)
            self.out.append("")
        elif result:
            self.last = result
        while self.questions:
            self._withdraw(self.questions.popleft())
        if self.waiting and not self.leaving:
            self._submit(self.waiting.popleft())

    def _told(self, kind, text, data):
        if kind in ("status", "step"):
            self.status = clean(text)
            return
        self._record(kind, text, data)
        if data.get("bell"):
            self.console.write("\a")

    # Questions -----------------------------------------------------------------------------------------------------------

    def _ask(self, question):
        self.questions.append(question)

    def _open(self, question):
        self._finish_prose()
        self.asking, self.reply = question, Draft()
        self._line("ask", question.text, "warn")
        self._detail(question.detail)
        self.console.write("\a")

    def _withdraw(self, question):
        if question in self.questions:
            self.questions.remove(question)
        if self.asking is question:
            self.asking = None
        question.given.set()

    def _answer(self, answer, said=""):
        question, self.asking = self.asking, None
        shown = said or question.names.get(answer, answer) or "–"
        self.out.append(f"    {self.style(self.style.sign('prompt'), 'dim')} {self.style(cut(shown, self._limit() - 8), 'bold')}")
        question.answer = answer
        question.given.set()

    # The keyboard --------------------------------------------------------------------------------------------------------

    def _typed(self, text):
        self.heard = time.monotonic()
        if not text:
            self.leaving = True             # the terminal was closed
            return
        for kind, value in self.keys.feed(text):
            self._key(kind, value)

    def _key(self, kind, value):
        self.typed = time.monotonic()
        draft = self.reply if self.asking else self.draft
        if kind != "key":
            draft.insert(value)
        elif value == "ctrl+c":
            self._interrupt()
        elif value == "escape":
            self._escape()
        elif value == "ctrl+d" and not draft.text:
            self.leaving = not self.running
        elif value == "ctrl+l":
            self.console.write("\x1b[2J\x1b[H")
            self.drawn, self.row, self.shown = [], 0, None
        elif value == "tab":
            self._complete()
        elif value == "enter" and self.asking:
            self._reply()
        elif value == "enter":
            self._send()
        else:
            draft.key(value)

    def _escape(self):
        now = time.monotonic()
        if self.asking:
            self._answer(self.asking.default)
        elif self.running and now - self.escaped < 1:
            self._halt()
            return
        self.escaped = now
        if self.running:
            self.hint = (self.say("escape again"), now + 1)

    def _interrupt(self):
        """Ctrl+C: stops the work, or empties the line, or leaves."""
        now = time.monotonic()
        if self.running:
            self._halt()
        elif self.draft.text:
            self.draft.text, self.draft.at = "", 0
        elif now - self.interrupted < 2:
            self.leaving = True
        else:
            self.interrupted = now
            self.hint = (self.say("leave again"), now + 2)

    def _halt(self):
        self.waiting.clear()
        if self.agent:
            self.agent.halt()
        else:
            self.stop.set()
        self.status, self.escaped, self.hint = self.say("stopping"), 0.0, ("", 0.0)

    def _reply(self):
        said = self.reply.take().strip()
        if not self.asking.options:
            self._answer(said)
            return
        answer = self.asking.understand(said)
        if answer is not None:
            self._answer(answer)
            return
        # Something else was said, such as “to Ana instead”. That is no permission, and it is a correction for what follows, which must not end before.
        self.agent.steer(said)
        self._answer(self.asking.default, said)

    def _send(self):
        known = len(self.draft.history)
        text = self.draft.take()
        if text.strip():
            if self.history and len(self.draft.history) > known:
                keep(self.history, text)
            self._submit(text)
        elif self.kept and self.kept[1] and not self.running:
            self.leaving = True

    def _submit(self, text):
        name, words = command(text)
        if self.running and self._waits(name, words):
            self.waiting.append(text)       # it is shown below what is going on, and printed when its turn comes
            return
        self._finish_prose()
        rows = text.strip().splitlines()
        shown = [row for line in rows[:8] for row in wrap([(line, ("bold",))], self._limit(), self.style)][:12]
        self.out += [f"{self.style(self.style.sign('prompt'), 'code') if i == 0 else ' '} {row}" for i, row in enumerate(shown)]
        if len(rows) > 8:
            self.out.append(f"  {self.style.sign('more')} {len(rows) - 8}")
        if name == "quit":
            if self.running:
                self._halt()
            self.leaving = True
        elif name == "stop":
            self._halt() if self.running else self.out.append("  " + self.say("nothing runs"))
        elif name:
            self._command(name, words)
        elif not self.running:
            self._begin(words)
        elif not self.stop.is_set():
            self._line("note", self.say("noted"), "dim")

    def _waits(self, name, words):
        """Whether this has to wait for the end of what is running. A correction does not, nor does a command that only looks something up."""
        if name:
            return name in self.commands and not (self.agent and name in AT_ONCE)
        return not (self.agent and self.agent.steer(words))

    def _command(self, name, argument):
        if name not in self.commands:
            self._unknown(name, self._commands())
        elif self.running:
            self._text(self.commands[name][1](argument))
            self.out.append("")
        else:
            self.running, self.since, self.status = True, time.monotonic(), ""
            self.work.put((self.commands[name][1], argument))

    def _complete(self):
        """Tab: the rest of a command, as far as it is clear."""
        text = self.draft.text
        if self.asking or not text.startswith("/") or " " in text:
            return
        fitting = [name for name in self._commands() if name.startswith(text[1:])]
        if fitting:
            common = fitting[0]
            while not all(name.startswith(common) for name in fitting):
                common = common[:-1]
            self.draft.text = "/" + common + (" " if len(fitting) == 1 else "")
            self.draft.at = len(self.draft.text)

    def _commands(self):
        return [*self.commands, "stop", "quit"]

    # Drawing -------------------------------------------------------------------------------------------------------------

    def _limit(self):
        return min(110, self.console.size()[0] - 1)

    def _live(self, columns, height):
        """The rows of the live part, and where the cursor stands in them."""
        style, rows, now = self.style, [], time.monotonic()
        draft, sign = (self.reply, "ask") if self.asking else (self.draft, "prompt")
        typed, (y, x) = draft.rows(columns - 2)
        most = max(1, min(8, height - 4))
        top = max(0, min(y - most + 1, len(typed) - most)) if len(typed) > most else 0
        typed, y = typed[top:top + most], y - top
        if self.prose:
            rows += self.prose.open_rows()[-max(1, height - len(typed) - 3):]
        if self.asking:
            rows += self._choices(columns, max(1, height - len(rows) - len(typed)))
        elif self.running:
            seconds = int(now - self.since)
            hint, warned = (self.hint[0], True) if now < self.hint[1] else (self.say("stop hint"), False)
            doing = self.status or ("" if self.prose else self.say("thinking"))
            state = f"{style.sign('busy')} " + " · ".join(part for part in (doing, f"{seconds} s" if seconds else "") if part)
            state, hint = cut(state, max(12, columns - width(hint) - 5)), cut(hint, columns - 2)
            shown = "  " + style(state, "dim"), style(hint, "bold" if warned else "dim")
            rows += ["   ".join(shown)] if width(state) + width(hint) + 5 <= columns else [shown[0], "  " + shown[1]]
        elif now < self.hint[1]:
            rows.append("  " + style(cut(self.hint[0], columns - 2), "bold"))
        if not self.asking:
            rows += ["  " + style(cut(self.say("next", what=text), columns - 2), "dim") for text in list(self.waiting)[:3]]
        start = len(rows)
        rows += [(style(style.sign(sign), "code") if i == 0 and top == 0 else " ") + " " + row for i, row in enumerate(typed)]
        if draft.text.startswith("/") and " " not in draft.text and not self.asking:
            fitting = [name for name in self._commands() if name.startswith(draft.text[1:].lower())][:max(0, height - len(rows) - 1)]
            for name in fitting:
                about = self.commands[name][0][self.say.column] if name in self.commands else self.say("/" + name)
                rows.append(f"  /{name:9} " + style(cut(about, columns - 13), "dim") if columns > 40 else f"  /{name}")
        above = max(0, len(rows) - height)      # what has no room in a low window; nothing could be drawn over it any more
        return rows[above:], (start + y - above, x + 2)

    def _choices(self, columns, height):
        """The answers to a question: side by side when they are few and short, otherwise one below the other with a number."""
        names, style = list(self.asking.names.values()), self.style
        default = self.asking.names.get(self.asking.default, "")
        if not names:
            return []
        enter = f"(Enter: {default})" if default else ""
        if len(names) < 4 and sum(width(name) + 3 for name in names) + width(enter) + 4 <= columns:
            return ["    " + "   ".join(style(name[:1], "bold") + name[1:] for name in names) + (f"   {style(enter, 'dim')}" if enter else "")]
        rows = [f"    {style(str(i), 'bold')} {cut(name, columns - 7)}" for i, name in enumerate(names, 1)]
        if default and width(default) < columns - 16:
            rows[names.index(default)] += style(" (Enter)", "dim")
        return rows[:height]

    def _draw(self, last=False):
        columns, height = self.console.size()
        rows, (y, x) = ([], (0, 0)) if last else self._live(columns - 1, height - 1)
        state = (rows, y, x, columns)
        if not self.out and state == self.shown:
            return
        # A terminal that became narrower has broken the old rows in two.
        above = sum(max(1, -(-size // columns)) for size in self.drawn[:self.row])
        text = "\x1b[?25l" + (f"\x1b[{above}A" if above else "") + "\r\x1b[J" + "".join(row + "\n" for row in self.out) + "\n".join(rows)
        below = len(rows) - 1 - y
        if rows:
            text += (f"\x1b[{below}A" if below > 0 else "") + "\r" + (f"\x1b[{x}C" if x else "")
        self.console.write(text + "\x1b[?25h")
        self.out, self.drawn, self.row, self.shown = [], [width(bald(row)) for row in rows], y, state


class Simple(Record):
    """The same conversation line by line, where nothing changes that was shown before: for screen readers, and for consoles that can only print."""
    WORDS = {"failed": ("Not done:", "No se hizo:"), "partial": ("Only partly:", "Solo en parte:"), "ask": ("Question:", "Pregunta:"),
             "note": ("Note:", "Nota:"), "done": ("", ""), "stopped": ("", "")}

    def __init__(self, style, stop, commands=None, say=None, keeps=None, out=None, read=None):
        super().__init__(style, say)
        self.stop, self.commands, self.keeps, self.screen = stop, commands or {}, keeps or (lambda: ()), out or sys.stdout
        self.read, self.lock = read or (lambda: sys.stdin.readline()), threading.RLock()

    def _limit(self):
        try:
            return max(20, min(110, os.get_terminal_size(self.screen.fileno()).columns - 1))
        except (OSError, ValueError):
            return 80

    def _show(self):
        """Prints what is finished."""
        rows, self.out = self.out, []
        if rows:
            print("\n".join(rows), file=self.screen, flush=True)

    def _line(self, sign, text, colour):
        self._finish_prose()
        word = self.WORDS[sign][self.say.column]
        self._text(f"{word} {text}".strip())

    # The session ---------------------------------------------------------------------------------------------------------

    def run(self, load, first="", greeting="", once=False):
        """As Terminal.run."""
        self._text(greeting)
        self._show()
        self.agent = load()
        text = first
        while True:
            if text is None:
                break
            name, words = command(text)
            if name == "quit":
                break
            if name:
                self._command(name, words)
            elif words:
                self._language(words)
                self.told, self.status = "", ""
                self.last = finish(lambda words=words: self.agent.handle(words), self.agent.halt)
            if once and not self._kept():
                break
            text = self._line_of("> ")
        return self.last

    def _kept(self):
        """Whether a drawing or a reminder would be lost by leaving now. It is told once."""
        kept = self.keeps()
        if kept:
            self._line("note", self.say(kept[0]), "")
            self._show()
        return bool(kept)

    def _line_of(self, prompt):
        """What the owner writes, or None when they leave."""
        print(prompt, end="", file=self.screen, flush=True)
        try:
            line = self.read()
        except KeyboardInterrupt:
            line = ""
        if not line:
            print(file=self.screen)
        return line.strip() if line else None

    def _command(self, name, argument):
        if name in self.commands:
            self._text(finish(lambda: self.commands[name][1](argument), self.agent.halt) or "")
        elif name == "stop":
            self._text(self.say("nothing runs"))
        else:
            self._unknown(name, [*self.commands, "quit"])
        self.out.append("")
        self._show()

    # What is told, from any thread ----------------------------------------------------------------------------------------

    def tell(self, kind, text="", **data):
        with self.lock:
            if kind == "status" and text != self.status:
                self.status = text
                self._text(text)
            else:
                self._record(kind, text, data)
            if data.get("bell"):
                self.screen.write("\a")
            self._show()

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        if self.stop.is_set():
            raise Stopped()
        one = Question(question, options, default, detail)
        forget_typed(sys.stdin)
        with self.lock:
            self._line("ask", question, "")
            self._detail(detail)
            for i, name in enumerate(one.names.values(), 1):
                self._text(f"{i}. {name}" + (" (Enter)" if name == one.names.get(default) else ""))
            self._show()
        while True:
            said = self._line_of("? ")
            if self.stop.is_set():
                raise Stopped()
            if said is None or not one.options:
                return said or default
            answer = one.understand(said)
            if answer is not None:
                return answer
            self.agent.steer(said)          # no permission, but a correction for what follows
            return default


def finish(job, halt):
    """Does this in a thread of its own, so that Ctrl+C arrives here at once and can stop it. Returns what comes out, or raises it."""
    found, failed = [], []

    def run():
        try:
            found.append(job())
        except Stopped:
            pass
        except Exception as error:
            failed.append(error)
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    while worker.is_alive():
        try:
            worker.join(0.2)
        except KeyboardInterrupt:
            halt()
    if failed:
        raise failed[0]
    return found[0] if found else None


class Plain(Owner):
    """For a pipe: the answer goes to standard output, everything else to standard error."""

    def __init__(self, style, quiet=False, out=None, err=None):
        self.style, self.quiet = style, quiet
        self.out, self.err = out or sys.stdout, err or sys.stderr
        self.status, self.lock = "", threading.Lock()

    def _write(self, text, stream):
        with self.lock:
            try:
                print(clean(text), file=stream, flush=True)
            except (OSError, ValueError):
                pass                        # whoever read it has gone, as “air … | head -1” does

    def _aside(self, text):
        if not self.quiet:
            self._write(text, self.err)

    def tell(self, kind, text="", **data):
        if kind == "act":
            self._aside(f"  {self.style.sign('done' if data.get('ok') else 'failed')} {text}")
        elif kind == "note":
            self._aside(f"  {self.style.sign('note')} {text}")
        elif kind == "status" and text != self.status:
            self.status = text
            self._aside(f"  {self.style.sign('busy')} {text}")
        elif kind == "result":
            result = data["result"]
            shown = result.text + "".join(f"\n{file}" for file in result.files if str(file) not in result.text)
            self._write(shown, self.out if result.outcome in ("answered", "done", "partial") else self.err)

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        """Somebody can only answer when both ends are a terminal. Otherwise nothing is allowed that needs a yes."""
        one = Question(question, options, default, detail)
        person = somebody_at(sys.stdin) and somebody_at(self.err)
        words = f"  {self.style.sign('ask')} {question}" + "".join(f"\n    {line}" for line in detail.splitlines())
        if not person:
            self._aside(f"{words}\n    ({one.names.get(default, default) or '–'})")
            return default
        forget_typed(sys.stdin)
        self._write(words, self.err)        # also when only the answer was wanted: somebody has to reply
        while True:
            print(f"    {' / '.join(one.names.values())} > ", end="", file=self.err, flush=True)
            said = sys.stdin.readline()
            if not said or not one.options:
                return said.strip() or default
            answer = one.understand(said)
            if answer is not None:
                return answer


class Lines(Owner):
    """For other programs: every event as one line of JSON. Questions take their default, which never allows anything."""

    def __init__(self, out=None):
        self.out, self.status, self.lock = out or sys.stdout, "", threading.Lock()

    def tell(self, kind, text="", **data):
        if kind == "status":
            self.status = text
        if "result" in data:
            result = data.pop("result")
            data = {"outcome": result.outcome, "proof": result.proof, "files": [str(file) for file in result.files], "path": result.path,
                    "seconds": result.data.get("seconds")}
        with self.lock:
            try:
                print(json.dumps({"kind": kind, "text": text, **data}, ensure_ascii=False, default=str), file=self.out, flush=True)
            except (OSError, ValueError):
                pass                        # nobody reads any more

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        self.tell("question", question, options=list(options or ()), detail=detail, answer=default)
        return default

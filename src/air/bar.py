"""The request bar: LAL Air over any program, without the terminal.

A shortcut opens one line over whatever is in front. What is written there goes to the same Agent as in the terminal, which does it in the
program that was in front. The windows belong to the screen helper (desktop/port.py, “The request bar”). Here is what they say, and when. The
terminal in which the bar was started keeps a record.
"""
from __future__ import annotations

import json
from pathlib import Path
import queue
import re
import shutil
import threading
import time
import traceback

from . import cli, console, filemap
from .basics import Result, Stopped, Trouble
from .brain import BrainError
from .desktop.port import Refused
from .prose import FENCE, HEADING, ITEM, RULE, Style, cut, inline, rows_of
from .term import OPTIONS, Question, Record, command, earlier

SHORT = 90              # letters that a pill at the top of the screen can hold
OFTEN = 0.15            # seconds between two views of an answer that is being written
REASONS = {"blocked": "keys taken", "already": "bar is there", "failed": "keys unfit", "unsupported": "no bar"}
# What a program shows and does not run. Of everything else only the folder is opened.
SHOWN = {".docx", ".xlsx", ".pptx", ".pdf", ".html", ".csv", ".txt", ".md", ".png", ".jpg", ".jpeg", ".svg"}


def looks(text):
    """One line of light Markdown as [(words, look)]."""
    return [(words, next((look for look in ("code", "bold") if look in kinds), "")) for words, kinds in inline(text)]


def lines_of(text):
    """Light Markdown as the window for answers takes it. An empty list is an empty line, and there are never two of them in a row."""
    lines, table, code = [], [], False
    for row in [*text.replace("\r", "").strip("\n").split("\n"), ""]:
        if row.lstrip().startswith("|") and not code:
            table.append(row)
            continue
        if table:
            lines += [[(line, "code")] if line else [] for line in rows_of("\n".join(table), Style(False), 64, "")]
            table = []
        if FENCE.match(row):
            code = not code
        elif code:
            lines.append([(row, "code")] if row.strip() else [])
        elif not row.strip() or RULE.match(row):
            lines.append([])
        elif found := HEADING.match(row):
            lines += [[], [(found.group(1).replace("**", ""), "bold")]]
        elif found := ITEM.match(row):
            indent, _, number, words = found.groups()
            lines.append([(f"{indent}{f'{number}.' if number else '•'}\t", "item"), *looks(words)])
        else:
            lines.append([(row.strip(" >"), "dim")] if row.lstrip().startswith(">") else looks(row))
    lines = [line for i, line in enumerate(lines) if line or i and lines[i - 1]]
    return lines if not lines or lines[-1] else lines[:-1]


class Bar(Record):
    """The owner, seen through the bar. What is told is shown by one thread, and requests are done by another, one after the other."""

    def __init__(self, store, stop):
        self.file = store.data() / "history.jsonl"
        self.said = earlier(self.file)
        super().__init__(Style(*console.looks()), cli.usual(self.said, store["language"]))
        self.store, self.stop, self.leaving, self.problem = store, stop, threading.Event(), None
        self.requests, self.telling, self.busy = queue.Queue(), queue.Queue(), False
        self.writing = self.resting = False                 # the bar is open; the hands wait because of it
        self.asked, self.asks = None, 0
        # What the thread that shows things knows of the request that it is showing:
        self.shows, self.number, self.title, self.written, self.notes, self.drew, self.offered = False, 0, "", "", [], False, set()

    def run(self, agent):
        """Until “quit” is written in the bar, or Ctrl+C is pressed in the terminal."""
        self.agent = agent
        threads = [threading.Thread(target=job, daemon=True) for job in (self.show, self.work)]
        try:
            self.begin()
            self.tell("note", self.say("bar runs", keys=pretty(self.store["shortcut"])))
            if left := agent.greeting():
                self.tell("note", left)
            for thread in threads:
                thread.start()
            self._ahead(agent.brain.ready)
            filemap.start(self.store)
            while not self.leaving.wait(0.5):
                if not self.busy and self.telling.empty():
                    self.tell("alive")
        except KeyboardInterrupt:
            pass
        finally:
            agent.halt()
            for thread, box in zip(threads, (self.telling, self.requests)):
                box.put(None)
                if thread.is_alive():
                    thread.join(3)
            agent.close()
        if self.problem:
            raise self.problem
        return 0

    def begin(self):
        """Starts the helper and takes the shortcut. Raises Trouble with what the owner can do about it."""
        keys = self.store["shortcut"]
        if not keys:
            raise Trouble(self.say("no keys"))
        desk = self.agent.screen()
        if not desk:
            raise self.agent.no_desk
        desk.start(self.owner_did)
        try:
            desk.listen(keys, self.happened, self.say("bar hint"), self.said)
        except Refused as problem:
            if problem.kind not in REASONS:
                raise
            raise Trouble(self.say(REASONS[problem.kind], keys=pretty(keys))) from problem

    # What the owner does -----------------------------------------------------------------------------------------------

    def happened(self, what, text="", number=0):
        """Something in the windows of the bar. This comes from a thread of the helper, and the next thing waits until it is over."""
        if what == "opened":
            self.writing = True
            if self.busy:                                   # or its letters would go into this line, and the owner's into the other program
                self.agent.conversation.hold(True, "the bar is open")
                self.resting = True
        elif what == "closed":
            self.writing = False
            if self.resting:
                self.resting = False
                self.agent.conversation.hold(False, "the bar is open")
        elif what == "said":
            self.request(text)
        elif what == "answered":
            asked = self.asked
            if asked and asked.number == number:
                self._reply(asked, text or asked.default)
        elif what == "open":
            self._open(text)

    def owner_did(self, what):
        """As Agent.owner_did. Nothing may wait in here."""
        if what == "escape twice":
            self._forget_waiting()
        if what.startswith("escape") and not self.busy and not self.writing:
            self.telling.put(("hide", "", {}))
        self.agent.owner_did(what)

    def request(self, text):
        """What was written in the bar: a request, a command such as /help, or something about the request that runs."""
        (name, words), asked = command(text), self.asked
        if name == "quit":
            self.leaving.set()
        elif name == "stop" and self.busy:
            self._forget_waiting()
            self.agent.halt()
        elif asked and not name:
            answer = asked.understand(words) if asked.options else words
            if answer is None:
                self.agent.steer(words)                 # no permission, but a correction for what follows; the work must not end before it is there
            self._reply(asked, asked.default if answer is None else answer)
        elif text.strip():
            self._remember(text)
            if self.busy and not name and self.agent.steer(words):
                self.telling.put(("hint", self.say("noted"), {}))
                return
            if self.busy:
                self.telling.put(("hint", self.say("afterwards"), {}))
            self.busy = True
            self.requests.put(text)

    def _reply(self, asked, answer):
        asked.answer = answer
        asked.given.set()

    def _forget_waiting(self):
        while not self.requests.empty():
            self.requests.get()

    def _remember(self, text):
        try:
            with open(self.file, "a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(text, ensure_ascii=False) + "\n")
        except OSError:
            pass                                            # a convenience; the request itself matters more

    def _ahead(self, prepare):
        def job():
            try:
                prepare()
            except BrainError:
                pass                                        # a request that needs the model will say so
        threading.Thread(target=job, daemon=True).start()

    def _open(self, address):
        """A file of the answer, its folder, or an address in the text."""
        if address not in self.offered and not re.match(r"https?://", address):
            return
        desk = self.agent.desk
        if not self.busy:
            self.stop.clear()
            desk.go()
        try:
            desk.open_place(address)
        except (Trouble, Stopped) as problem:
            self.telling.put(("hint", str(problem), {}))

    # The work ----------------------------------------------------------------------------------------------------------

    def work(self):
        commands = cli.commands(self.store, self)
        while (text := self.requests.get()) is not None:
            self.busy = True
            name, words = command(text)
            self._language(words)
            self.telling.put(("begin", text, {}))
            try:
                if name:
                    self.tell("result", result=self._command(name, words, commands))
                else:
                    self.agent.handle(words)
            except Stopped:
                self.tell("result", result=Result("stopped", self.say("stopped")))
            except (Trouble, BrainError) as problem:        # the helper can end in the middle of a request
                self.tell("result", result=Result("failed", cli.told(problem)))
            except Exception as error:                      # a flaw of ours must not end the bar
                self.tell("result", result=Result("failed", cli.flaw(self.store, self.say, error)))
            self.busy = not self.requests.empty()

    def _command(self, name, words, commands):
        if name not in commands:
            return Result("answered", self.say("nothing runs") if name == "stop" else self.say("no command", name=name, near="/help"))
        return Result("done", commands[name][1](words) or "")

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        if self.stop.is_set():
            raise Stopped()
        asked = Question(question, options, default, detail)
        self.asks += 1
        asked.number = self.asks
        # The usual answers begin with a capital letter on a button. The name of a file stays as it is.
        labels = [asked.names[option].capitalize() if option in OPTIONS else option for option in asked.options]
        self.asked = asked
        try:
            self.agent.desk.question(asked.number, question, asked.options, labels, default, detail)
            while not asked.given.wait(0.05):
                if self.stop.is_set():
                    raise Stopped()
        finally:
            self.asked = None
            self.agent.desk.unask()
        return asked.answer

    # What the owner sees -----------------------------------------------------------------------------------------------

    def tell(self, kind, text="", **data):
        if kind == "status":
            self.status = text
        self.telling.put((kind, text, data))

    def show(self):
        """Shows everything that is told, in its order. An answer that is being written is drawn anew only now and then."""
        fresh, after = False, 0.0
        while True:
            try:
                told = self.telling.get(timeout=max(0, after - time.monotonic()) if fresh else None)
            except queue.Empty:
                told, fresh, after = ("answer", "", {}), False, time.monotonic() + OFTEN
            if told is None:
                return
            kind, text, data = told
            if kind == "say" or kind == "act" and self.title.startswith("/"):
                self.written += text if kind == "say" else f"- {text}\n"
                fresh = True
            try:
                self._print(kind, text, data)
                self._show(kind, text, data)
            except Stopped:
                pass
            except Trouble as problem:
                if kind == "alive":
                    self.problem = problem                  # without the helper nobody can open the bar any more
                    self.leaving.set()
            except Exception:                               # a flaw of ours must not leave the owner without any answer from now on
                self.store.write_down("flaw", trace=traceback.format_exc())

    def _show(self, kind, text, data):
        desk, guide = self.agent.desk, self.agent.guide
        if not desk:                                        # it was switched off or on with /screen
            if kind == "alive":
                self.begin()
        elif kind == "alive":
            desk.start()                                    # nothing happens as long as the helper runs
        elif kind == "begin":
            self.shows, self.number, self.title, self.written, self.notes, self.drew = True, self.number + 1, text, "", [], False
            desk.answer()                                   # the answer to the request before it has been read
            guide.wipe("said")
            guide.pill(self.status or self.say("working"))
        elif kind in ("status", "step") and self.shows and text:
            guide.pill(f"{cut(text, SHORT)} · {self.say('stop hint')}")
        elif kind == "say" and self.written == text:
            guide.wipe("work")                              # from here on the answer itself shows that something happens
        elif kind == "answer":
            self._answer(self.written, more=True)
        elif kind == "note" and self.shows and not data.get("bell"):     # a reminder has a card of its own
            self.notes.append(text)
        elif kind == "draw":
            self.drew = True
        elif kind == "hint":
            guide.pill(cut(text, SHORT), *(["work"] if self.shows else ["said", 4]))       # both are at the same place
        elif kind == "hide":
            desk.answer()
            guide.wipe("said")
        elif kind == "result":
            guide.wipe("work")
            self._over(data["result"], guide)

    def _over(self, result, guide):
        text, self.status, self.shows = result.text.strip(), "", False
        if not " ".join(text.split()).startswith(" ".join(self.written.split())):
            text = f"{self.written.strip()}\n\n{text}"      # what was read already is not taken away
        short = len(text) <= SHORT and "\n" not in text and not (self.written or self.notes or result.files)
        if short and (result.outcome in ("done", "declined", "stopped") or self.drew and guide.shown):
            if text:
                guide.pill(text, "said", max(5, 1.5 + 0.35 * len(text.split())))
        elif text and not (self.drew and guide.shown and not self.written):     # a window with the same words could cover the drawing
            self._answer(text, files=result.files)

    def _answer(self, text, more=False, files=()):
        lines = lines_of(text)
        if self.notes and not more:
            lines += [[], *([(note, "dim")] for note in self.notes)]
        buttons = []
        for file in list(files)[:1]:
            path = Path(file)
            if len(files) == 1 and path.suffix.lower() in SHOWN:
                buttons.append((self.say("button open", name=cut(path.name, 30)), str(path)))
            buttons.append((self.say("button folder"), str(path if path.is_dir() else path.parent)))
        self.offered = {path for _, path in buttons}
        words = [self.say(f"button {name}") for name in ("copy", "copied", "close")]
        self.agent.desk.answer(self.number, cut(self.title, SHORT), lines, more, buttons, words)

    # The record --------------------------------------------------------------------------------------------------------

    def _limit(self):
        return min(110, shutil.get_terminal_size((100, 30)).columns - 1)

    def _print(self, kind, text, data):
        if kind == "begin":
            self.out.append(f"{self.style(self.style.sign('prompt'), 'code')} {self.style(text.strip(), 'bold')}".replace("\n", "\n  "))
        else:
            self._record(kind, text, data)
        try:
            print("\n".join(self.out), end="\n" if self.out else "", flush=True)
        except (OSError, ValueError):
            pass                                            # the terminal has gone; the windows are still there
        self.out.clear()


def pretty(keys):
    """ctrl+shift+space as Ctrl+Shift+Space"""
    return "+".join(key.capitalize() for key in keys.split("+"))


def run(store):
    """“air bar”. Returns the exit code."""
    stop = threading.Event()
    bar = Bar(store, stop)
    agent = cli.session(bar, store, stop)
    agent.lasts = True
    agent.at_terminal = False                               # the program in front is the one to work in, whichever it is
    agent.part("quick").remind.begin()                      # what was missed is told now, and what is due later in time
    return bar.run(agent)

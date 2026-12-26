"""One session: it holds together what the model needs while it works, and brings every request to an honest end. The model is Claude, or one of the
owner's own when they chose it.

Nothing in here judges the words of the owner. They go to the model as they are (core/conversation.py), and it has the computer in its own hands
through the tools of core/. Here is what lies around that: the screen, the voice, the parts that are loaded when they are first needed, stopping, and
the few commands of the terminal.
"""
from __future__ import annotations

from collections import deque
from contextlib import suppress
from pathlib import Path
import threading
import time
import traceback

from . import clip, filemap
from .basics import Result, Stopped, Trouble, plain, quoted
from .brain import BrainError, NotReady
from .core.conversation import Conversation
from .far import brain_for
from .heed import meant
from .owner import Noted
from .players import here
from .speech import Speech
from .switches import Switches


class Agent:
    def __init__(self, owner, store, stop, desktop=None, brain=None, folder=None, switches=None, players=None):
        self.owner, self.store, self.stop = Noted(owner, store), store, stop
        self.folder = Path(folder or ".").resolve()
        self.brain = brain or brain_for(store, stop)
        self.brain.emit = lambda kind, text="", **data: owner.tell(kind, text, **data)
        self.switches = switches or Switches(None if desktop is None else [])       # a pretend desktop has none of the real ones
        self.players = players or (here if desktop is None else None)               # and the music of the owner is none of its business
        self.given, self.desk, self.no_desk, self.guide = desktop, None, None, None
        self.running, self.piece = "", ""       # "core" while a request is at work, and its words
        self.busy = False                       # from the first to the last moment of a request
        self.turns = deque(maxlen=8)            # (request, answer, kind); no answer when it failed
        self.lang = "en"                        # of the request that was made last
        self.parts = {}                         # the large parts that were needed so far
        self.may_read_web = None                # what the owner answered in this session
        self.starting = threading.Lock()
        self.mouths = {}                        # the voices that read answers aloud, by language
        self.lasts = False                      # the session goes on after a request, so there is time to read an answer aloud
        self.at_terminal = True                 # requests are typed in a window of this computer, which is then no window to work in
        self.conversation = Conversation(self)
        self.left = store.unfinished()          # (the request that broke off in the session before this one, what was done of it)
        self.heeded = store["screen"], list(store["avoid"])

    # The screen --------------------------------------------------------------------------------------------------------

    def screen(self):
        """The desktop, started when it is first needed. None when this computer has none that can be used; self.no_desk says why."""
        with self.starting:
            if self.desk or self.no_desk:
                return self.desk
            try:
                if self.given is None:
                    if self.store["screen"] == "no":
                        raise Trouble("The use of the screen is switched off in the settings.", "To switch it on, write: /screen yes")
                    from . import desktop
                    self.given = desktop.choose(self.store, self.stop)
                self.given.start(self.owner_did)
            except Trouble as problem:
                self.no_desk = problem
                return None
            from .desktop.link import in_spanish
            from .guide import Guide
            self.desk = self.given
            self.guide = Guide(self.desk)
            for note in self.desk.notes:
                self.owner.tell("note", in_spanish(note) if self.lang == "es" else note)
            return self.desk

    def forget_screen(self):
        """The screen is started again when it is next needed, as the settings are then."""
        desk, self.desk, self.given, self.no_desk, self.guide = self.desk, None, None, None, None
        self.conversation.renew()
        if desk:
            desk.close()

    def follow_settings(self):
        """The owner, or another window of LAL Air, may have changed a setting since the last request."""
        self.store.refresh()
        heeded, self.heeded = self.heeded, (self.store["screen"], list(self.store["avoid"]))
        if self.heeded[0] != heeded[0]:
            self.forget_screen()
        elif self.heeded != heeded and self.desk:
            self.desk.leave_alone(self.heeded[1])

    def prepare(self):
        """Starts what takes a moment while the owner still reads or types. What does not work is told at once, with the way to repair it."""
        filemap.start(self.store)
        if not self.screen() and self.store["screen"] != "no":
            self.owner.tell("note", f"{self.no_desk} {self.no_desk.fix}".strip())
        try:
            self.brain.warm()
        except BrainError as problem:
            self.owner.tell("note", str(problem))
        except Stopped:
            pass

    def owner_did(self, what):
        """Called from the helper's thread, when the owner uses the mouse or the keyboard."""
        if what == "escape twice":
            self.halt()
        elif what.startswith("closed "):
            self.wipe(what[7:])
        elif what == "escape" and self.running == "core":
            # The hands rest while the owner makes up their mind. A second Esc within this second stops everything.
            guide = self.guide
            self.conversation.hold(True, "escape")
            with suppress(Trouble, Stopped):        # the helper may just have died; the hands must not rest for ever then
                guide.pill(self._speech(self.piece)("escape again"), "hint", 1)
            self.stop.wait(1)
            self.conversation.hold(False, "escape")     # and a “wait” from before still holds
        elif what in ("keys", "click") and self.running == "core" and self.conversation.sends:
            # Two hands on one keyboard mix their letters. The running action ends at once; the hands go on when the owner has finished.
            self.desk.stop()

    def halt(self):
        """Stops everything. Safe from any thread, at any time."""
        self.stop.set()
        if self.desk:
            self.desk.stop()            # first, because a voice that is just starting can take seconds to end, and by then the next request runs
        self.conversation.halt()
        self.hush()

    # A request ---------------------------------------------------------------------------------------------------------

    def handle(self, text, material=""):
        """One request from beginning to end. Always returns a Result. `material` is text that came with it, such as a file from a pipe."""
        text = text.strip()
        self.busy = True
        self.stop.clear()
        self.conversation.let_go()      # a new request means that the hands may go on
        if self.lasts:
            self.hush()                 # a call decides itself when it is silent: the next request can begin while an answer is being read
        started, self.running, self.piece = time.monotonic(), "core", text
        say = self._speak(text)

        def begin():
            self.follow_settings()
            self.store.write_down("request", text=text)
            if self.at_terminal and self.desk:
                self.desk.mine()                # the window in which the owner types is not one to work in
            if material:
                self.conversation.know(f"This text came with the next words, from a file or a program:\n{material}")
            return self.conversation.handle(text) if text else Result("answered", "")
        result = self._ended(begin, say)
        result.text = result.text or (say("stopped") if result.outcome == "stopped" else "")
        result.data.setdefault("seconds", round(time.monotonic() - started, 1))
        # What was answered can come from the owner's screen or papers, so the journal only knows how long it was.
        self.store.write_down("result", outcome=result.outcome, text=f"({len(result.text)} letters)" if result.outcome == "answered" else result.text,
                              path=result.path)
        self.running = ""
        if result.outcome == "answered":
            self.turns.append((text, result.text, "talk"))
        self.owner.tell("result", result.text, result=result)
        if self.lasts and self.store["aloud"] == "yes":
            try:
                self.mouth(self.lang).say(result.text)
            except Trouble as problem:
                self.store.for_now("aloud", "no")
                self.owner.tell("note", str(problem))
        self.busy = False
        return result

    def _speak(self, text):
        """The sentences in the language of this request."""
        self.brain.say = say = self._speech(text)
        self.lang = say.lang
        return say

    def _speech(self, text):
        """One that shows no language, such as “Paint”, is in the language of the request before."""
        return Speech(text, before="hola" if self.lang == "es" else "hello" if self.turns else "")

    def wipe(self, *layers):
        """Takes drawings off the screen, or all of them. The helper may have died; what comes after this must happen all the same."""
        for layer in layers or ("",):
            if self.guide:
                with suppress(Trouble, Stopped):
                    self.guide.wipe(layer)
            if not layer:
                self.conversation.tidy()        # or it would bring its own ones back with the next thing it draws

    def _ended(self, job, say):
        """The result of a request, also when it broke off."""
        left = getattr(self.stop, "left", bool)
        try:
            try:
                return job()
            finally:
                if left():                      # a fresh worker of the call is at the next request already, and nothing of that is touched
                    raise Stopped()
        except Stopped:
            if left():
                raise
            result = Result("stopped", say("stopped"))
        except (Trouble, BrainError) as problem:
            result = Result("failed", " ".join(part for part in (str(problem), getattr(problem, "fix", "")) if part),
                            data={"setup": isinstance(problem, NotReady), "model": isinstance(problem, BrainError)})
        except Exception as error:             # a flaw of ours, or a full disk, must not take the session with it
            self.store.write_down("flaw", trace=traceback.format_exc())
            result = Result("failed", say("not possible", why=error) if isinstance(error, OSError) else
                            say("flaw", error=f"{type(error).__name__}: {error}"))
        self.turns.append((self.piece, "", self.running))
        return result

    def greeting(self):
        """What the owner should know when a session begins, or ""."""
        if not self.left:
            return ""
        text, done = self.left
        return Speech(text)("left over", what=quoted(text, 120), last=done[-1] if done else "–")

    def steer(self, text):
        """Words that arrive while a request runs. True when they were used; otherwise the caller keeps them for afterwards."""
        sense = meant(text, self.lang)
        if sense == "stop":
            self.halt()
            return True
        if not self.running:
            return False
        if sense == "wait" or self.conversation.held and sense in ("go on", "yes"):
            self.conversation.hold(sense == "wait")
            return True
        self.conversation.hold(False)
        return self.conversation.hear(text)

    def plays(self):
        """Whether music or a video plays now, so that what a microphone hears can be a song."""
        try:
            system = self.players and self.players()
            if not system:
                return False
            try:
                return any(one.state == "playing" for _, one in system.sessions())
            finally:
                system.close()
        except (OSError, Trouble):
            return False

    def close(self):
        """Ends the session."""
        self.halt()
        self.wipe()
        if quick := self.parts.get("quick"):
            quick.close()                       # the bell of the reminders
        self._end_parts()
        self.conversation.close()
        self.brain.close()                      # the line to the other computer
        for mouth in list(self.mouths.values()):
            mouth.close()
        if self.desk:
            self.desk.close()

    # Speaking ----------------------------------------------------------------------------------------------------------

    def mouth(self, lang):
        """The voice for this language."""
        mouths = self.mouths                    # new_voices() may exchange them meanwhile
        if lang not in mouths:
            from .voice import Mouth
            # Two threads can come here at once; hush() must reach the voice that speaks.
            mouths.setdefault(lang, Mouth(lang, folder=self.store.data("voice")))
        return mouths[lang]

    def new_voices(self):
        """More voices were fetched: the next sentence is said by a mouth that knows them."""
        before, self.mouths = self.mouths, {}
        for mouth in list(before.values()):
            mouth.close()

    def hush(self):
        for mouth in list(self.mouths.values()):        # another thread may just add one
            mouth.hush()

    # The large parts ---------------------------------------------------------------------------------------------------

    def part(self, kind):
        """Loaded when needed. Each lives in a package of its own and knows nothing of the others; core/abilities.py makes tools of them."""
        if kind not in self.parts:
            if kind == "quick":                 # reminders and switches
                from .quick import Quick
                self.parts[kind] = Quick(self.owner, self.store, self.screen, lambda: self.guide, self.switches)
            elif kind == "web":                 # searching it and reading its pages
                from .study.fetch import Fetcher
                from .study.sources import Sources
                place = self.store.data("study")
                self.parts[kind] = Sources(Fetcher(self.stop, place), self.stop, place, self.store.values.get("searxng", ""))
            elif kind == "make":                # documents, spreadsheets and presentations
                from .maker.maker import Maker
                self.parts[kind] = Maker(self.stop, self.store.outbox(), self.desk.paint if self.screen() else None)
            elif kind == "files":
                from .clerk import Clerk
                self.parts[kind] = Clerk(self.owner, self.store, self.stop, self.folder)
        return self.parts[kind]

    def _end_parts(self):
        """All but the reminders, which go on."""
        for kind in [kind for kind in self.parts if kind != "quick"]:
            del self.parts[kind]

    def is_project(self):
        """Whether the folder holds a software project. The home folder is none, whatever lies in it."""
        if self.folder == Path.home() or self.folder == Path(self.folder.anchor):
            return False
        if any((self.folder / name).exists() for name in (".git", "package.json", "pyproject.toml", "Cargo.toml", "go.mod", "pom.xml", "Makefile",
                                                          "CMakeLists.txt")):
            return True
        return any(next(self.folder.glob(form), None) for form in ("*.py", "*.js", "*.ts", "*.go", "*.rs", "*.java", "*.c", "*.cs", "*.sln", "src/*"))

    def online(self, words=""):
        """Whether public web pages may be read. A yes holds for this session, a no for this question only. `words` are what would leave the
        computer."""
        if self.store["online"] in ("yes", "no"):
            return self.store["online"] == "yes"
        if not self.may_read_web:
            say = Speech(lang=self.lang)
            answer = self.owner.ask(say("may read web", words=words[:80]) if words else say("may read web at all"), ("yes", "always", "no"), "no",
                                    say("may read web, detail"))
            if answer == "always":
                self.store.set("online", "yes")
            self.may_read_web = answer in ("yes", "always")
        return self.may_read_web

    # Commands of the terminal ------------------------------------------------------------------------------------------

    def command(self, name, argument="", say=None):
        """A command such as /undo. Returns what to show, or None when there is no such command here."""
        method = getattr(self, f"command_{name}", None)
        return method(argument.strip(), say or Speech(self.turns[-1][0] if self.turns else argument)) if method else None

    def command_clear(self, _, say):
        self.wipe("", "reminder")
        return say("cleared")

    def command_new(self, _, say):
        self._forget()
        self.wipe()
        return say("new talk")

    def _forget(self):
        """Nothing that was said or done before counts any more. Reminders go on."""
        self.turns.clear()
        self.left = None
        self._end_parts()
        self.conversation.anew()

    def command_copy(self, _, say):
        last = self.turns[-1][1] if self.turns else ""
        return say("copied") if last and clip.copy(last) else say("no clipboard") if last else say("nothing to copy")

    def command_undo(self, _, say):
        """What the tools for files changed last. They keep a list of their own, so it works in a new session as well."""
        from .core.abilities import Abilities
        return Abilities(self).take_back(say) or say("nothing to undo")

    def command_remember(self, text, say):
        if text:
            self.store.remember(text)
        lines = self.store["instructions"]
        return say("always wanted", what="\n".join(f"- {line}" for line in lines)) if lines else say("nothing wanted")

    def command_forget(self, text, say):
        if plain(text) in ("history", "historial"):
            self._forget()
            self.store.forget_past()
            return say("past forgotten")
        gone = self.store.forget(text) if text else []
        return say("forgotten", what="; ".join(quoted(line, 100) for line in gone)) if gone else say("no such wish")

    def command_folder(self, text, say):
        if text:
            folder = Path(text.strip("\"'“”")).expanduser().resolve()
            if not folder.is_dir():
                return say("no folder", name=folder)
            self.folder = folder
            self.parts.pop("files", None)
        return say("working in project" if self.is_project() else "working in", name=self.folder)


__all__ = ["Agent"]

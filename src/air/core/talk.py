"""The conversation with one model, which goes on for as long as the owner wants. It gets their words as they said them, and it alone decides what to
do with them: speak, use a tool, or both.

`ask` is one turn: from words of the owner to the moment in which the model has nothing more to say or do. `hear` brings it more words while it works.
Whatever ends badly ends in one sentence for the owner and in a line of the log, never in silence.

There are two ways. ClaudeTalk keeps the owner's own Claude Code open; that program calls our tools by itself, through server.py. WrittenTalk is a
loop for everything else: the model writes a call as text, it is done here, and the answer is the next message. When Claude Code cannot be given our
tools, ClaudeTalk goes over to that second way by itself, and says so.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import queue
import re
import subprocess
import threading
import time
import uuid

from ..basics import Result, Stopped
from ..speech import Speech
from . import claude as cc
from .claude import Failed, Failure, Turn, Way, of_result, tidy, user_line
from .kinds import Answer
from .profiles import profile_of
from .words import prompt

HANGS = 180             # seconds without a sign of life, while no tool works, after which a model is given up
SLOW = 8                # seconds without a word of an answer, while no tool works, after which the owner hears that it takes longer
FIRST = 75              # the same for the very first sign; the program itself may wait 30 seconds for our tools
ENDS = 5                # seconds that a stop may take before the program is ended
EARLY = 1.5             # the same while it has neither said nor done anything: then little is lost with it
GRACE = 4               # seconds that words may lie in an idle program before they are sent once more
MOST = 6000             # letters of an account
WHOLE = 30_000          # the same for Claude: nearly every word of an hour, and still less to read than eight pictures
LATELY = 30             # of the newest lines of an account, those that tell about a mere click or key; of older ones nobody needs that
LARGE = 8_000_000       # bytes after which the second way takes a new program: the documentation names a limit of 10 MB for its input
BADLY = 3               # calls in a row that cannot be read
REPAIRS = "claude missing", "claude signed out", "claude too old", "talk not ready"     # what only the owner can put right, before anything works
LEFT = 3                # seconds that a call may take to end when the program that made it is gone


@dataclass
class Message:
    """Words of the owner, and what Air itself has to tell beside them."""
    words: str
    known: str = ""
    name: str = field(default_factory=lambda: str(uuid.uuid4()))
    sent: float = 0.0
    tries: int = 0
    before: tuple = ()          # names of others that went into this one
    first: bool = False         # the first one of a program: the account went with it

    @property
    def names(self):
        return {self.name, *self.before}


class Talk:
    """What both ways have in common. The lock `state` guards the messages and whether a turn runs; nothing slow is ever done under it."""

    def __init__(self, toolbox, say, tell, stop, *, account="", log=None, record=None):
        """`say` are the sentences for the owner (Speech), `tell(kind, text, **data)` returns at once, `stop` is the event of the owner's stop, and
        `account` is what account() of an earlier Talk gave."""
        self.toolbox, self.say, self.tell, self.stop, self.earlier = toolbox, say or Speech("", "en"), tell, stop, account
        self.log, self.record = log or (lambda text: None), record
        self.state, self.busy, self.halted, self.closed = threading.Condition(), False, False, False
        self.inbox, self.sent = [], {}              # messages that the model has not got yet, and those that it has got and not answered
        self.taking = False                         # whether a turn is so far that new words go straight to the program
        self.unheard = []                           # messages of a stopped turn that the model never got; the next words tell of them
        self.history = []                           # (who, text, name of the message) for the account
        self.line, self.current, self.last, self.calls = 0, None, "", 0
        self.spent = {"read": 0, "wrote": 0, "turns": 0}

    # What the call uses ------------------------------------------------------------------------------------------------

    def ready(self):
        """Why this model cannot be used now, as a sentence for the owner, or ""."""
        return ""

    def start(self):
        """Gets everything ready, so that the first answer comes quickly. It may take a while and is called on a thread of its own. Returns a sentence
        when it is clear already that nothing will work."""
        return self.ready()

    def ask(self, words, known=""):
        """One turn. Returns a Result: answered, stopped or failed. What the model says is told meanwhile, piece by piece; a failure has its sentence
        in `text`, and that was not told yet."""
        with self.state:
            if not self.state.wait_for(lambda: not self.busy, ENDS * 2):
                self.log("talk: the turn before has not ended")
                return Result("failed", self.say("talk busy"), path="model")
            self.busy, self.halted, self.last, self.calls = True, False, "", 0
            self.inbox, self.sent, self.taking, message = [], {}, False, Message(words, known)
            self.inbox.append(message)
        self._remember("Owner", words, message.name)
        began = time.monotonic()
        try:
            result = self._run()
        except Stopped:
            result = Result("stopped", "", path="model")
            with self.state:
                self._lost(self.inbox)
        except Failed as failed:
            result = Result("failed", self.say(failed.failure.sentence, **failed.failure.parts), path="model",
                            data={"setup": failed.failure.sentence in REPAIRS})
            self.log(f"talk: failed, {failed.failure.why}")
        except Exception as error:              # a mistake in here must not end the call
            result = Result("failed", self.say("talk broke"), path="model")
            self.log(f"talk: broke down, {type(error).__name__}: {str(error)[:300]}")
        finally:
            self._end()
            with self.state:
                self.busy, self.inbox, self.sent = False, [], {}
                self.state.notify_all()
        self.spent["turns"] += 1
        self.log(f"talk: {result.outcome} after {time.monotonic() - began:.1f} s, {self.calls} calls, {len(self.last)} letters said last")
        result.data.setdefault("calls", self.calls)
        return result

    def hear(self, words, known="", cut=True):
        """More words while a turn runs. False: none runs, so these words are a new request. It returns at once. With `cut` the running series of
        actions ends here; a mere "mm-hmm" lets it go on."""
        with self.state:
            if not self.busy or self._stopped():
                return False
            message = Message(words, known)
            self.inbox.append(message)
        self._remember("Owner", words, message.name)
        self.toolbox.brake.more(words)
        if cut:
            self.toolbox.cut()
        self._post()
        return True

    def halt(self):
        """The owner's stop, from any thread; it does not wait. It counts only for a turn whose stop is still set: one that comes late must not end
        the next request."""
        with self.state:
            if self.busy and self.stop.is_set():
                self.halted = True

    def close(self):
        self.closed = True

    def account(self, most=MOST, without=()):
        """What happened so far, for a new program or another model: the words of both sides and a line for each call. The newest counts most."""
        lines, size = [], 0
        with self.state:
            entries = [entry for entry in self.history if entry[2] not in without or not entry[2]]
        for at, (who, text, _) in enumerate(reversed(entries)):
            if at >= LATELY and who == "Done" and text.startswith("computer: "):
                continue
            line = f"{who}: {text}"
            if size + len(line) > most:
                break
            lines.append(line)
            size += len(line) + 1
        else:
            if self.earlier and size < most:
                lines.append(self.earlier[-(most - size):])
        return "\n".join(reversed(lines))

    # What both ways need ------------------------------------------------------------------------------------------------

    def _run(self):
        raise NotImplementedError

    def _post(self):
        """Hands over what waits, when the model can take it in the middle of its work."""

    def _stopped(self):
        return self.halted or self.closed or self.stop.is_set()

    def _over(self):
        """Whether everything was answered. If so, the turn ends in this very moment, and whatever is said from now on is a new request."""
        with self.state:
            if self.inbox or self.sent:
                return False
            self.busy = False
            self.state.notify_all()
            return True

    def _lost(self, messages):
        """A stop came before the model had them. Without them it would not understand “no, to the other one”."""
        self.unheard = [*self.unheard, *messages][-5:]

    def _remember(self, who, text, name=""):
        with self.state:
            self.history.append((who, " ".join(str(text).split())[:700], name))
            del self.history[:-2000]
        try:
            if self.record:
                self.record.step("words", who=who, text=str(text))
        except Exception as error:              # a full disk never stops the talk
            self.log(f"record: {type(error).__name__}")

    def _piece(self, text):
        """A piece of what the model says. Every block of its text is a line of its own."""
        if self.current is None:
            text = text.lstrip()
            if not text:
                return
            self.line, self.current = self.line + 1, ""
        self.current += text
        self.tell("say", text, line=self.line)

    def _end(self):
        """The end of a block: what was said of it can be read aloud to the last word."""
        if self.current is not None:
            said, self.current = self.current.strip(), None
            self.last = said or self.last
            self.tell("said", "", line=self.line)
            self._remember("Air", said)

    def _call(self, name, arguments):
        """One call of a tool, which the account remembers in one line."""
        answer = self.toolbox.call(name, arguments)
        self.calls += 1
        first = next((line for part in answer.parts if isinstance(part, str) for line in part.split("\n") if line.strip()), "")
        self._remember("Done", f"{name}: {first[:200]}")
        return answer

    def _content(self, messages, fresh, broke=None, most=MOST):
        """The messages as the model gets them. What does not come from the owner stands in marks that they cannot say. `fresh`: it remembers
        nothing. `broke`: its program ended in the middle of the work; without a word of it that is so whenever something was done already. `most`:
        letters of the account."""
        parts, facts = [], []
        if fresh and (account := self.account(most, without=set().union(*(message.names for message in messages)))):
            facts.append("This conversation began before you came to it. What was said and done until now:\n" + account)
            if "computer" in self.toolbox.tools:
                facts.append("What the screen shows now, you have not seen yet.")
            if self.calls if broke is None else broke:
                facts.append("The program broke off in the middle of the work. Look at the screen first, and do nothing twice.")
        for lost in self.unheard:
            facts.append(lost.known)
            if not fresh:                       # else it stands in the account
                facts.append("The owner said this, and stopped it before it reached you. Do it only if they ask for it again:\n" + lost.words[:700])
        self.unheard = []
        facts = list(filter(None, [*facts, *(message.known for message in messages)]))
        if facts:
            parts.append("<air>\n" + re.sub(r"</?air>", "", "\n\n".join(facts)) + "\n</air>")
        return [*parts, *(message.words for message in messages)]

    # The second way ----------------------------------------------------------------------------------------------------

    def _written(self, mind):
        """The loop for a model that writes its calls. `mind.fresh`: it remembers nothing of the conversation. `mind.reply(content, heard, stopped)`
        -> Reply; `heard` gets its text piece by piece. `mind.make_room(content)` returns it as it fits, and may forget everything before it."""
        result, unread, broken, broke, asked = [], 0, 0, self.calls > 0, ""         # `asked`: its last call, for a model that has forgotten it
        while True:
            if self._stopped():
                raise Stopped()
            with self.state:
                messages, self.inbox = self.inbox, []
            if messages:
                self.toolbox.informed()
            if hasattr(mind, "make_room"):
                room = mind.make_room([*(message.known + message.words for message in messages), *result])
                result = room[len(room) - len(result):]
            fresh = mind.fresh
            if fresh:
                self.toolbox.whole = True           # it has not seen the picture that a smaller one would belong to
            words = self._content(messages, fresh, broke, getattr(mind, "brief", MOST)) if messages or fresh else []
            if fresh and result and asked:          # an answer means nothing to a model that does not know its question
                words.append(f"Your last call was {asked}.")
            listener = Listener(self._piece)
            reply = mind.reply([*(["The owner says:"] if messages and result else []), *words, *result], listener.feed, self._stopped)
            listener.close()
            self._end()
            self.spent["read"] += reply.read
            self.spent["wrote"] += reply.wrote
            self.tell("tokens", "", counts=(reply.read, 0, reply.wrote, 0.0), program=0)
            if self._stopped():
                raise Stopped()
            if reply.failure:
                broken += 1
                if reply.failure.cure != "new" or broken > 2:
                    raise Failed(reply.failure)
                broke = self.calls > 0
                self.log(f"talk: a new start, {reply.failure.why}")
                self.tell("step", self.say("claude too long" if reply.failure.sentence == "claude too long" else "talk again"))
                with self.state:                    # nobody has answered these yet
                    self.inbox = messages + self.inbox
                continue
            broke = False
            call, wrong, several = (reply.calls[0] if reply.calls else listener.call), listener.wrong, len(reply.calls) > 1 or listener.several
            if reply.cut and not call:
                wrong = "it was too long and broke off. Write long texts in parts"
            if call is None and not wrong:
                if not listener.heard and not self.calls and not reply.wrote:
                    raise Failed(Failure("talk nothing", why="an empty answer"))
                if self._over():
                    return Result("answered", self.last, path="model")
                result = []
                continue
            if wrong:
                unread += 1
                self.log(f"talk: a call could not be read, {wrong[:120]}")
                if unread > BADLY:
                    raise Failed(Failure("talk lost", why="calls that nobody can read"))
                result = [f"This call was not done: {wrong}. Write it once more, as one line of JSON between <call> and </call>."]
                continue
            unread = 0
            name, arguments = call
            asked = f"{name} {json.dumps(arguments, ensure_ascii=False)[:300]}"
            answer = self._call(name, arguments)
            result = [f"The answer of {name}:", *answer.parts]
            if several:
                result.append("Only the first call was done. Write one call in one message and wait for its answer.")


# A call that a model writes as text ----------------------------------------------------------------------------------------

class Listener:
    """Takes the text of a model as it comes. What stands before the first call is passed on at once; the call itself and what follows are not."""
    OPENS, CLOSES = ("<call>", "<tool_call>"), re.compile(r"</(?:call|tool_call)>")

    def __init__(self, tell):
        self.tell, self.held, self.body, self.heard = tell, "", None, False
        self.call, self.wrong, self.several = None, "", False

    def feed(self, piece):
        if self.body is not None:
            self.body += piece
            return
        self.held += piece
        at = min((found for mark in self.OPENS if (found := self.held.find(mark)) >= 0), default=-1)
        if at < 0 and not self.heard and re.match(r"\s*(?:```(?:json)?\s*)?\{\s*\"(?:name|tool|function)\"", self.held):
            at = 0                                  # some write the bare object and nothing around it
        if at >= 0:
            self._pass(self.held[:at])
            self.body, self.held = self.held[at:], ""
            return
        # The end may be the beginning of a mark, and the beginning may become a bare call.
        keep = max((n for mark in self.OPENS for n in range(1, len(mark)) if self.held.endswith(mark[:n])), default=0)
        if not self.heard and re.match(r"\s*(?:$|\{|`)", self.held) and len(self.held) < 40:
            return
        self._pass(self.held[:len(self.held) - keep])
        self.held = self.held[len(self.held) - keep:]

    def _pass(self, text):
        if text.strip() or self.heard and text:
            self.heard = True
            self.tell(text)

    def close(self):
        """The message is over."""
        if self.body is None:
            self._pass(self.held)
            self.held = ""
            return
        self.several = len(re.findall(r"<(?:call|tool_call)>", self.body)) > 1
        try:
            self.call = read_call(self.CLOSES.split(self.body)[0] if "<function=" in self.body else self.body)
        except ValueError as problem:
            self.wrong = str(problem)


def read_call(text):
    """(name, arguments) of a call as models write it: our own form, the one that some were trained on, or one with tags instead of JSON."""
    text = re.sub(r"^\s*<(?:call|tool_call)>", "", text).strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    if tagged := re.search(r"<function=([\w.-]+)>(.*)", text, re.S):
        arguments = {}
        for name, value in re.findall(r"<parameter=([\w.-]+)>\n?(.*?)\n?</parameter>", tagged[2], re.S):
            try:
                arguments[name] = json.loads(value)
            except ValueError:
                arguments[name] = value
        return tagged[1], arguments
    start = text.find("{")
    if start < 0:
        raise ValueError("there is no JSON object in it")
    try:
        found, _ = json.JSONDecoder(strict=False).raw_decode(text, start)
    except ValueError as problem:
        raise ValueError(f"it is no valid JSON ({str(problem)[:80]})") from None
    found = found.get("function") if isinstance(found.get("function"), dict) else found
    name = found.get("name") or found.get("tool") or found.get("function")
    arguments = next((found[key] for key in ("arguments", "parameters", "input") if key in found), {})
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments, strict=False)
        except ValueError:
            raise ValueError("its arguments are no JSON object") from None
    if not isinstance(name, str) or not isinstance(arguments, dict):
        raise ValueError("it needs a name and an object of arguments")
    return name, arguments


@dataclass
class Reply:
    """What a mind gave back; its text was heard already. `cut`: it ended because there was no more room."""
    calls: list = field(default_factory=list)
    failure: Failure | None = None
    read: int = 0
    wrote: int = 0
    cut: bool = False


# Claude Code -----------------------------------------------------------------------------------------------------------------

def _tokens(result):
    """Of one turn, as Claude Code counts it: what it read for the first time, what it read once more, which costs a small part of that, what it
    wrote, and what all turns since its start would cost at the prices for programmers. On a plan nobody pays that; it only shows how much it was."""
    usage = result.get("usage") or {}
    count = lambda *names: sum(value for name in names if isinstance(value := usage.get(name), int))
    worth = result.get("total_cost_usd")
    return (count("input_tokens", "cache_creation_input_tokens"), count("cache_read_input_tokens"), count("output_tokens"),
            float(worth) if isinstance(worth, (int, float)) else 0.0)


def _spent(result):
    usage = result.get("usage") or {}
    return (sum(usage.get(name) or 0 for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            usage.get("output_tokens") or 0)


def _names_cancelled(answer):
    told = answer.get("response")
    return set(map(str, (told.get("cancelled") if isinstance(told, dict) else None) or ()))


def _patience(ways, begun):
    """How long a stop may take. `begun`: the model has said or done something, and to end the program would cost it what it remembers."""
    return ways["ends"] if begun else min(ways["early"], ways["ends"])


class ClaudeTalk(Talk):
    """One Claude Code that stays open. It is started anew when it ends or hangs, and gets the account then."""

    def __init__(self, toolbox, say, tell, stop, *, model="haiku", online=False, quick=False, account="", log=None, record=None,
                 program=None, start=subprocess.Popen, run=subprocess.run):
        """`online`: whether it may search the web by itself. `quick`: whether it thinks less, to answer sooner. `program`, `start` and `run` are for
        tests."""
        super().__init__(toolbox, say, tell, stop, account=account, log=log, record=record)
        profile = profile_of(model, claude=True)
        self.claude = cc.Claude(model, "low" if quick else profile.effort, profile.compact, online, self.log, program, start, run)
        self.works, self.server, self.folder, self.mind = None, None, None, None
        self.starting = threading.RLock()       # one start at a time
        self.first = self.proven = False        # whether it has heard nothing yet; whether it has our tools
        self.running, self.rested = 0, time.monotonic()         # calls of tools under way, and when the last one ended
        self.ways = {"hangs": HANGS, "first": FIRST, "ends": ENDS, "early": EARLY, "grace": GRACE, "slow": SLOW}
        self.replied, self.waited = 0.0, False                  # when the last piece of an answer came; whether the owner knows that it takes long
        self.denied = set()                     # tools that its own rules refuse
        self.size, self.anew, self.leaving = 0, profile.anew, None              # tokens of the last question, and a thread, see _leaves

    @property
    def used(self):
        """How much of the owner's plan is used, from 0 to 1: {"five_hour", "seven_day"}; known after the first answer."""
        return self.claude.used

    def ready(self):
        problem = self.claude.problem()
        return self.say(problem) if problem else ""

    def start(self):
        """Starts the program and waits until it has asked for our tools. When that does not happen nothing is said yet: some versions begin with it
        only at the first words."""
        if reason := self.ready():
            self.log("claude: cannot be used, " + reason)
            return reason
        while not self.closed and self.claude.way < Way.WRITTEN:
            try:
                self._open()
            except (Failed, OSError) as problem:
                failure = self._no_start(problem)
                return self.say(failure.sentence, **failure.parts)
            works, server, began = self.works, self.server, time.monotonic()
            if not server:
                break
            while time.monotonic() - began < cc.LISTS and works.alive and not server.listed.is_set() and not self.busy and not self.closed:
                time.sleep(0.05)
            if server.listed.is_set():
                self.log(f"claude: asked for the tools {time.monotonic() - works.born:.1f} s after its start")
            elif not self.busy and not works.alive and not self.closed:
                with self.starting:             # it ended without a word from anybody: the next way is tried before the owner speaks
                    if self.works is works and not self.busy:
                        failure = self._ended_early(works, None)
                        self._shut()
                        if failure.cure != "way":
                            return self.say(failure.sentence, **failure.parts)
                        self.claude.worse(failure.why)
                        continue
            elif not self.busy and works.alive:
                self.log(f"claude: runs, but has not asked for the tools after {cc.LISTS} s. The first words will show whether it does")
            break
        return ""

    def close(self):
        super().close()
        with self.starting:
            self._shut()
            if self.mind:
                self.mind.close()
        if self.leaving:
            self.leaving.join(5)                # nothing of the one before may be left behind, either

    # A new start

    def ask(self, words, known=""):
        result = super().ask(words, known)
        if self.anew and self.size >= self.anew and result.outcome == "answered" and not self.closed:
            self._leaves()
        return result

    def _leaves(self):
        """The conversation has become long, mostly by pictures of screens that are gone, and every step reads all of it again. The next request goes
        to a new program, which gets the words that were said. It is started now, so that nobody waits for it. This runs on the thread that asks, so
        no request can come in between."""
        with self.starting:
            old, self.works, self.server, self.folder = (self.works, self.server, self.folder), None, None, None
        self.log(f"claude: {self.size} tokens long, so the talk goes on with a new program")
        self.size = 0

        def change():
            try:
                self._open()
            except (Failed, OSError, Stopped) as problem:       # the next words try it again, and tell why it does not go
                self.log(f"claude: no new program yet, {type(problem).__name__}")
            finally:
                tidy(*old)
        self.leaving = threading.Thread(target=change, daemon=True, name="core new program")
        self.leaving.start()

    # One turn

    def _run(self):
        starts, self.waited = 0, False
        while self.claude.way < Way.WRITTEN:
            try:
                self._open()
            except (Failed, OSError) as problem:
                raise Failed(self._no_start(problem)) from None
            if not self.server:                 # this version cannot be given tools
                self._shut()
                break
            outcome = self._turn()
            if isinstance(outcome, Result):
                return outcome
            self._end()
            if outcome.cure or outcome.sentence == "claude signed out":
                with self.starting:
                    self._shut()
                # What it had begun would go on without anybody who knows of it, and beside what the next one does.
                self.toolbox.drop()
                with self.state:
                    self.state.wait_for(lambda: not self.running or self._stopped(), LEFT)
            if outcome.cure in ("way", "second"):
                self.claude.worse(outcome.why, second=outcome.cure == "second")
            elif outcome.cure == "new":
                starts += 1
                self.log(f"claude: a new start, {outcome.why}")
                if starts > 2:
                    raise Failed(Failure("claude gave up", why=outcome.why))
                self.tell("step", self.say("claude too long" if outcome.sentence == "claude too long" else "claude again"))
            else:
                raise Failed(outcome)
        if not self.mind:
            self.tell("step", self.say("claude second way"))
            self.mind = ClaudeMind(self.claude, self.toolbox.list(), self.ways, self._slow)
        return self._written(self.mind)

    def _no_start(self, problem):
        failure = problem.failure if isinstance(problem, Failed) else Failure("claude refused", {"problem": f"{type(problem).__name__}."},
            why=str(problem))
        self.log(f"claude: no start, {failure.why}")
        return failure

    def _slow(self):
        """Nothing comes, because of the network or because the program asks again and again. Whoever cannot see the window must hear that, once in a
        request."""
        if not self.waited:
            self.waited = True
            self.log("claude: no answer yet")
            self.tell("step", self.say("claude slow"), aloud=True)

    def _refused(self, tool):
        """Its own rules refuse a call of the model. It never reaches us, so nothing else would tell why the work does not go on."""
        tool = str(tool or "?")[:80]
        if tool in self.denied:
            return
        if tool.startswith("mcp__air__") and not any(name.startswith("mcp__air__") for name in self.denied):
            self.tell("note", self.say("claude denied"))
        self.denied.add(tool)
        self.log(f"claude: its own rules refused {tool}")

    def _open(self):
        """Has a program running. One that ended while nobody spoke is replaced here."""
        with self.starting:
            if self.closed:
                raise Stopped()
            if self.works and self.works.alive:
                return
            if self.works and self.proven:
                self.log("claude: it had ended meanwhile and is started again")
            self._shut()
            self.works, self.server, self.folder = self.claude.open(prompt(), self.toolbox.list, self._call, self.toolbox.drop)
            self.works.given = lambda text: self.tell("links", text)
            self.first, self.proven, self.size = True, False, 0
            self.toolbox.unseen()

    def _shut(self):
        """Ends the program, and takes back what it has not answered."""
        works, server, folder, self.works, self.server, self.folder = self.works, self.server, self.folder, None, None, None
        with self.state:
            self.inbox, self.sent, self.taking = [*self.sent.values(), *self.inbox] if self.busy else [], {}, False
        if works:
            tidy(works, server, folder)

    def _post(self):
        with self.state:
            works = self.works
            if not works or not self.inbox or not self.taking:
                return
            messages, self.inbox, fresh, self.first = self.inbox, [], self.first, False
            if fresh and len(messages) > 1:     # a new program gets all that waits as its first message, together with the account
                messages = [Message("\n".join(one.words for one in messages), "\n".join(one.known for one in messages if one.known),
                                    before=tuple(set().union(*(one.names for one in messages))))]
            for message in messages:            # they are only put into a queue, so this may stand under the lock, and the order stays
                self.sent[message.name], message.sent, message.first = message, time.monotonic(), fresh
                works.write(user_line(self._content([message], fresh, most=WHOLE), message.name))

    def _call(self, name, arguments):
        """A call that came through the server, on a thread of that."""
        with self.state:
            if not self.busy or self._stopped():
                self.log(f"claude: called {name[:40]} although no turn runs, and nothing was done")
                return Answer(["Nothing was done: the owner is not waiting for anything now."])
            self.running += 1
        try:
            return super()._call(name, arguments)
        finally:
            with self.state:
                works = self.works
            if works:                           # words of the owner go in before the answer, so that both are read together
                works.written_out(1.0)
            with self.state:
                self.running, self.rested = self.running - 1, time.monotonic()
                self.state.notify_all()

    def _turn(self):
        """From handing over the words to the end of the turn: a Result, or a Failure that says what helps."""
        works, server, turn, left = self.works, self.server, Turn(self._piece, self._end), None
        while True:                             # what is left of a turn before this one
            try:
                event = works.events.get_nowait()
            except queue.Empty:
                break
            if event["type"] == "ended":
                return self._ended_early(works, event, left) if not self.proven else Failure("claude gave up", cure="new", why="it had just ended")
            left = event if event["type"] == "result" and event.get("is_error") else left
            if event["type"] == "rate_limit_event":
                self.claude.news(event)
        with self.state:
            if self._stopped():                 # while it was started
                raise Stopped()
            self.taking = True
        self._post()
        if not self.sent:
            return Failure("talk nothing", why="there were no words for it")
        interrupted, order = 0.0, ""
        pending = idle = 0.0
        began, retried, spoke = time.monotonic(), False, False
        self.replied = began
        while True:
            now = time.monotonic()
            if self._stopped() and not interrupted:
                interrupted = now
                self._end()
                order = works.order("interrupt", cancel_queued=True)
            if interrupted and now - interrupted > _patience(self.ways, spoke or self.running or self.calls):
                self.log("claude: did not stop by itself, so it was ended")
                with self.starting:
                    self._shut()
                raise Stopped()
            try:
                event = works.events.get(timeout=0.05)
            except queue.Empty:
                if not interrupted and (failure := self._silent(works, server, began, pending, spoke, idle, now)):
                    if failure == "answered":
                        return Result("answered", self.last, path="model")
                    return failure
                if idle and now - idle > self.ways["grace"]:
                    idle = 0.0                  # they were sent once more
                continue
            kind, sort = event["type"], event.get("subtype")
            if kind == "ended":
                if interrupted:
                    with self.starting:
                        self._shut()
                    raise Stopped()
                if turn.error or turn.fault:
                    return self._mended(cc.failure(turn.error, turn.fault, self.claude.limits))
                if not self.proven and not spoke:
                    return self._ended_early(works, event)
                return Failure("claude gave up", cure="new", why=f"it ended with {event['code']}: {event['words'] or 'no word'}")
            if kind == "rate_limit_event":
                self.claude.news(event)
            elif kind == "system":
                idle = 0.0 if sort == "init" else idle
                if sort == "init" and not self.proven and not interrupted:
                    state = self._connected(event, server)
                    if state == "pending":
                        pending = pending or now
                    elif state:
                        return self._leave(works, Failure("claude second way", cure="second", why=state))
                elif sort == "api_retry":
                    self.log(f"claude: asks again, try {event.get('attempt')} of {event.get('max_retries')}, {event.get('error')} "
                             f"{event.get('error_status')}")
                    if not retried:
                        retried = True
                        self.tell("step", self.say("claude retry"))
                elif sort == "permission_denied":
                    self._refused(event.get("tool_name"))
                elif sort == "session_state_changed":
                    idle = now if event.get("state") == "idle" else 0.0
                    if idle and interrupted:
                        raise Stopped()
                elif sort in ("compact_boundary", "status") and (event.get("status") or sort) != "requesting":
                    self.log(f"claude: {event.get('status') or 'made the conversation shorter'}")
                    self.toolbox.whole = True           # of the pictures before that only words are left, so the next one is a whole one
                    if event.get("status") == "compacting" and not interrupted:
                        self.waited = True              # this takes half a minute, and it is no trouble with the network
                        self.tell("step", self.say("claude compacting"), aloud=True)
            elif interrupted and kind in ("stream_event", "assistant"):
                pass                            # after a stop nothing more is told
            elif kind in ("stream_event", "assistant"):
                self.replied = now
                if not self.proven and not event.get("error"):
                    if not server.listed.is_set():
                        return self._leave(works, Failure("claude second way", cure="second", why="it answered without having asked for the tools"))
                    self.proven = True
                    self.log("claude: tools connected")
                spoke, idle, self.size = spoke or not event.get("error"), 0.0, cc.size(event) or self.size
                self._informed(event)
                turn.take(event)
            elif kind == "result":
                read, wrote = _spent(event)
                self.spent["read"], self.spent["wrote"] = self.spent["read"] + read, self.spent["wrote"] + wrote
                self.tell("tokens", "", counts=_tokens(event), program=id(works))
                for one in event.get("permission_denials") or ():
                    self._refused(one.get("tool_name") if isinstance(one, dict) else one)
                if interrupted:
                    raise Stopped()
                if event.get("is_error") and self._stray(event):
                    self.log("claude: the late end of a turn that was stopped")
                    continue
                if event.get("is_error"):               # what was asked stays under way, for a program that is started anew
                    failure = of_result(event, turn.error, self.claude.limits)
                    if failure.sentence == "claude refused" and not self.proven and not spoke:
                        failure.cure = "way"            # it refused to start, and perhaps because of one of our switches
                    elif self.sent and not failure.cure:
                        works.order("interrupt", cancel_queued=True)        # nobody would hear the answer to what still waits
                    return self._mended(failure)
                self.toolbox.informed()                 # whatever the model does from now on, it does knowing all words
                if not self._answered(event, turn):
                    self.log("claude: a result that belongs to no words of this turn")
                    continue
                text = event.get("result")
                if not turn.told.strip() and isinstance(text, str) and text.strip():
                    self._piece(text)           # a version that tells nothing before the end
                    self._end()
                if not (turn.told or text or self.calls or wrote):
                    return Failure("talk nothing", why="a result without a word, a call or a token")
                if self._over():
                    return Result("answered", self.last, path="model")
                idle = now                      # words that came at the last moment: the program begins with them by itself, or gets them again
            elif kind == "answered" and event["name"] == order and self._cancelled(event["answer"]):
                raise Stopped()                         # no turn had begun with any of them, so none will end
            elif kind == "answered" and event["answer"].get("subtype") == "error":
                self.log(f"claude: refused an order, {works.safe(event['answer'].get('error', ''))}")

    def _cancelled(self, answer):
        """The answer to our interrupt names the messages that waited and now never reach the model. True when that is all of them. Versions before
        2.1.219 do not tell it."""
        names = _names_cancelled(answer)
        with self.state:
            lost = [self.sent.pop(name) for name in list(self.sent) if name in names]
            self._lost(lost)
            self.first = self.first or any(message.first for message in lost)       # the account was lost with it
            return bool(lost) and not self.sent

    def _leave(self, works, failure):
        """The first words went to a program without our tools. It must not go on answering them."""
        works.order("interrupt", cancel_queued=True)
        return failure

    def _mended(self, failure):
        if failure.sentence == "claude signed out":
            self.claude.signed = False          # it is asked again: perhaps the owner has signed in meanwhile
        return failure

    def _connected(self, event, server):
        """What the first message of the program says about our tools: "" they are there, "pending", or why not. Names of others are not written
        down."""
        ours = next((one for one in event.get("mcp_servers") or () if isinstance(one, dict) and one.get("name") == "air"), {})
        status, tools = str(ours.get("status") or "unknown"), event.get("tools")
        seen = sum(str(tool).startswith("mcp__air__") for tool in tools or ())
        self.log(f"claude: version {event.get('claude_code_version', '?')}, tools {status}, asked for them: "
                 f"{'yes' if server.listed.is_set() else 'no'}, {seen} of {len(self.toolbox.tools)} seen")
        there = tools is None or seen > 0       # which of them there are is not its doing: without a screen there is no “computer”
        if (server.listed.is_set() or status == "connected") and there:
            self.proven = True
            return ""
        if status in ("pending", "unknown"):
            return "pending"
        hidden = " but not among its tools" if status == "connected" else ""
        return f"our tools are {status}{hidden}, {server.asked} requests came and {server.refused} were refused"

    def _informed(self, event):
        """The first reply after words were taken up names them. Until then a call of the model does not know of them."""
        names = event.get("user_message_uuids") or [event.get("user_message_uuid")]
        with self.state:
            newest = max(self.sent.values(), key=lambda message: message.sent, default=None)
        if newest and newest.name in names:
            self.toolbox.informed()

    def _stray(self, event):
        """Whether this failure belongs to a turn that the owner stopped: it names only words that are not under way, or it was broken off, which
        nobody has asked for in this turn."""
        names = event.get("user_message_uuids") or list(filter(None, [event.get("user_message_uuid")]))
        with self.state:
            return not any(name in self.sent for name in names) if names else str(event.get("terminal_reason") or "").startswith("aborted")

    def _answered(self, event, turn):
        """Takes from the list what this result answers. False when it answers nothing of it."""
        names = event.get("user_message_uuids") or list(filter(None, [event.get("user_message_uuid")]))
        with self.state:
            if not self.sent:
                return True
            if names:
                ours = [name for name in names if name in self.sent]
            else:                               # an older version: words that came after its last message had begun are not answered yet
                ours = [name for name, message in self.sent.items() if message.sent <= turn.began] or list(self.sent)[:1]
            for name in ours:
                del self.sent[name]
            return bool(ours)

    def _silent(self, works, server, began, pending, spoke, idle, now):
        """What it means that nothing comes: None as long as that is fine."""
        with self.state:
            waiting, running, newest = list(self.sent.values()), self.running, max((message.sent for message in self.sent.values()), default=0.0)
        if works.works.poll() is not None and now - works.heard > 5:
            return Failure("claude gave up", cure="new", why="it ended, and its last words never came")
        if server.listed.is_set() and pending and not self.proven:
            self.proven = True
            self.log("claude: tools connected, later than the first words")
        if pending and not self.proven and now - pending > cc.LISTS:
            return self._leave(works, Failure("claude second way", cure="second", why=f"our tools were still pending after {cc.LISTS} s"))
        if idle and now - idle > self.ways["grace"]:
            if not waiting:
                return "answered" if self._over() else None
            again = [message for message in waiting if not message.tries]
            self.log(f"claude: rests although {len(waiting)} messages are not answered; {len(again)} go out once more")
            with self.state:
                for message in waiting:
                    self.sent.pop(message.name, None)
                for message in again:
                    message.tries, message.before, message.name = 1, tuple(message.names), str(uuid.uuid4())
                self.inbox = again + self.inbox
            self._post()
            if not again and self._over():
                return "answered"
            return None
        if running:
            return None
        if now - max(self.replied, self.rested, newest, began) > self.ways["slow"]:
            self._slow()
        quiet = now - max(works.heard, self.rested, newest, began)
        if not spoke and not self.proven and quiet > self.ways["first"]:
            return Failure("claude silent", cure="way", why=f"no word in {quiet:.0f} s after the start. {'; '.join(works.errors)}")
        if quiet > self.ways["hangs"]:
            return Failure("claude silent", cure="new", why=f"no sign of life for {quiet:.0f} s")
        return None

    def _ended_early(self, works, event, result=None):
        """It ended before it had said anything: a switch that it does not know, a sign-in that is missing, or something of its own."""
        while event is None:                    # it was found dead by somebody who did not read its events
            try:
                one = works.events.get(timeout=4)
            except queue.Empty:
                break
            if one["type"] == "result":
                result = one
            event = one if one["type"] == "ended" else None
        words = (event or {}).get("words") or ""
        known = of_result(result) if result and result.get("is_error") else cc.failure(text=words)
        if known.sentence != "claude refused":
            return self._mended(known)
        self.log(f"claude: ended at its start with {(event or {}).get('code')}: {words or known.why}")
        return Failure("claude refused", known.parts, cure="way", why=words or known.why)


class ClaudeMind:
    """Claude Code without tools, for the second way: it writes its calls as text, and gets the pictures through its input."""

    def __init__(self, claude, tools, ways, slow=lambda: None):
        """`slow()` is called when nothing comes for a while."""
        self.claude, self.tools, self.ways, self.slow, self.works, self.folder = claude, tools, ways, slow, None, None
        self.long = len(prompt(tools)) > 24_000         # Windows takes no longer line of a command than 32,767 letters

    @property
    def fresh(self):
        return not self.works or not self.works.alive or self.works.written > LARGE

    def close(self):
        works, folder, self.works, self.folder = self.works, self.folder, None, None
        if works:
            tidy(works, None, folder)

    def _open(self):
        if not self.fresh:
            return []
        self.close()
        whole = prompt(self.tools)
        self.works, _, self.folder = self.claude.open(prompt() if self.long else whole)
        return ["<air>" + whole[len(prompt()):] + "\n</air>"] if self.long else []

    def reply(self, content, heard, stopped):
        try:
            first = self._open()
        except Failed as failed:
            return Reply(failure=failed.failure)
        except OSError as problem:
            return Reply(failure=Failure("claude refused", {"problem": f"{type(problem).__name__}."}, why=str(problem)))
        works, turn, interrupted, order, name = self.works, Turn(heard, lambda: None), 0.0, "", str(uuid.uuid4())
        works.write(user_line([*first, *content], name))
        began = replied = time.monotonic()
        while True:
            now = time.monotonic()
            if stopped() and not interrupted:
                interrupted = now
                order = works.order("interrupt", cancel_queued=True)
            if interrupted and now - interrupted > _patience(self.ways, turn.told):
                self.close()
                return Reply()
            try:
                event = works.events.get(timeout=0.05)
            except queue.Empty:
                if not interrupted and now - max(works.heard, began) > self.ways["hangs"]:
                    self.close()
                    return Reply(failure=Failure("claude silent", cure="new", why="no sign of life in the second way"))
                if not interrupted and now - replied > self.ways["slow"]:
                    self.slow()
                continue
            if event["type"] == "ended":
                self.close()
                if interrupted:
                    return Reply()
                known = cc.failure(turn.error, turn.fault or event["words"], self.claude.limits)
                if known.sentence == "claude refused":
                    known.cure = "new"
                return Reply(failure=known)
            if event["type"] == "rate_limit_event":
                self.claude.news(event)
            elif event["type"] == "answered" and event["name"] == order and name in _names_cancelled(event["answer"]):
                self.close()                    # no turn had begun with it. The next program gets it with the account
                return Reply()
            elif event["type"] in ("stream_event", "assistant") and not interrupted:
                replied = now
                turn.take(event)
            elif event["type"] == "result":
                names = event.get("user_message_uuids") or list(filter(None, [event.get("user_message_uuid")]))
                if names and name not in names:
                    continue                    # of a turn that was stopped before
                read, wrote = _spent(event)
                if interrupted:
                    return Reply(read=read, wrote=wrote)
                if event.get("is_error"):
                    failure = of_result(event, turn.error, self.claude.limits)
                    if failure.cure or failure.sentence == "claude signed out":
                        self.claude.signed = False
                        self.close()
                    return Reply(failure=failure, read=read, wrote=wrote)
                if not turn.told.strip() and isinstance(event.get("result"), str):
                    heard(event["result"])
                return Reply(read=read, wrote=wrote, cut=event.get("stop_reason") == "max_tokens")


# Any other model -----------------------------------------------------------------------------------------------------------

class WrittenTalk(Talk):
    """A conversation with a model on the owner's own computers; `mind` is a LocalMind (local.py)."""

    def __init__(self, toolbox, say, tell, stop, *, mind, account="", log=None, record=None):
        super().__init__(toolbox, say, tell, stop, account=account, log=log, record=record)
        self.mind = mind

    def ready(self):
        failure = self.mind.ready()
        return self.say(failure.sentence, **failure.parts) if failure else ""

    def _run(self):
        return self._written(self.mind)

    def close(self):
        super().close()
        self.mind.close()


def make_talk(toolbox, say, tell, stop, *, model="haiku", brain=None, online=False, quick=False, account="", log=None, record=None):
    """The Talk for the model that the owner chose. `model` is a short name of claude.NAMES; with `brain` (brain.py, far.py) it is the local model of
    that, which gets the same tools."""
    if brain is None:
        return ClaudeTalk(toolbox, say, tell, stop, model=model, online=online, quick=quick, account=account, log=log, record=record)
    from .local import LocalMind
    mind = LocalMind(brain, toolbox.list, log, on_model=toolbox.suit)
    return WrittenTalk(toolbox, say, tell, stop, mind=mind, account=account, log=log, record=record)


__all__ = ["Answer", "ClaudeTalk", "Talk", "WrittenTalk", "make_talk"]

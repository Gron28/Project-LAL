"""One long conversation between the owner and a model that has this computer in its hands.

Whoever hears the owner (the call, the request bar, a terminal) gives the words here as they are, and nobody in between decides what they mean. This
file only sees to it that every sentence reaches the model exactly once, in its order: words for a turn that is just starting wait for it, words in
the middle of the work go to it at once, and words that come in the very moment in which a turn ends make it go on.

Facts that the owner did not say, such as the time, a reminder that rang or where the voice was cut, travel beside the words and are marked as coming
from Air. The parts themselves are made when they are first needed: Device sends input, Brake asks before what hurts, Toolbox runs the calls, Talk
speaks with the model.
"""
from __future__ import annotations

from datetime import datetime
import json
import re
import threading
import time

from ..basics import Result, Stopped, Trouble
from ..speech import Speech
from .links import Links

TIME_AGAIN = 600            # seconds after which the model is told the time once more
ENDS = 10                   # seconds that the turn before may take to end, before its talk is replaced
AGAIN = 0.05                # seconds between two tries to hand over words that came in a gap
SCREEN = ("computer", "open", "window", "read", "behind")
FOLDERS = ("home", "desktop", "documents", "downloads", "pictures", "music", "videos")


class Turn:
    """One request at work, and what is told about it in the log."""

    def __init__(self):
        self.stopped = self.asked = self.begun = False      # by the owner; whether its words are with the model; whether handle() has it
        self.began, self.first = time.monotonic(), 0.0
        self.tools, self.seconds, self.refused, self.said = 0, 0.0, 0, []       # said: every block of text, for the result


class Conversation:
    """`make` takes the place of talk.make_talk in tests. Lock order: whoever holds the lock of the call may take `lock` here, never the other way
    round. Under `lock` nothing foreign is called but Talk.hear, which only puts words into a queue."""

    def __init__(self, agent, account="", make=None):
        self.agent, self.owner, self.store, self.stop = agent, agent.owner, agent.store, agent.stop
        self.make, self.earlier = make, account
        self.lock, self.making = threading.RLock(), threading.RLock()
        self.turn, self.waiting, self.early, self.bringing = None, 0, [], False     # early: (words, whether they cut) that nobody has given on yet
        self.free = threading.Event()           # no turn runs
        self.free.set()
        self.links, self.overheard = Links(), ""        # the addresses it was given; what was heard in the room, and nobody knows from whom
        self.known, self.told = [], -1e9        # facts for the next words; when the time was told last
        self.knows = None, None                 # the talk, and the program behind it, that was told what holds for the whole conversation
        self.talk = self.toolbox = self.device = self.brake = self.record = self.board = None
        self.born, self.mind, self.holds, self.closed = None, None, frozenset(), False
        self.blocks = {}                        # what was said, by its line, until the block ends
        self.since, self.tokens, self.worth = time.monotonic(), [0, 0, 0], {}       # tokens: new, read again, written; worth: dollars by program

    # What the call uses ------------------------------------------------------------------------------------------------

    def prepare(self):
        """Gets everything ready: the program behind the talk is started, and asks for our tools. Returns why the model cannot be used, in a sentence
        for the owner, or "". That costs nothing of a plan. While a request runs nothing is touched; the next one finds out."""
        if self.turn:
            return ""
        talk = self._ready()
        if self.device:
            self.device.warm()
        return talk.start() or ""

    def warm(self):
        """The same on a thread of its own, so that the first answer comes quickly. What will not work is told at once, and not only when it is
        needed."""
        def run():
            try:
                if (reason := self.prepare()) and not self.closed:
                    self.owner.tell("note", reason, aloud=True)
            except Stopped:
                pass
            except Exception as error:          # the first request meets the same and tells it
                self._log("flaw", f"getting ready: {type(error).__name__}: {error}")
        threading.Thread(target=run, daemon=True, name="core warm").start()

    def coming(self):
        """A request was put into the queue of the worker. From now on hear() keeps words for it."""
        with self.lock:
            self.waiting += 1

    def taken(self):
        """The worker has taken the request and is about to call handle(). From now on a stop is meant for it, and not only for what waits."""
        with self.lock:
            if not self.turn:
                self.turn, self.waiting = Turn(), max(0, self.waiting - 1)
                self.free.clear()

    def hear(self, text, cut=True):
        """Words of the owner while something runs or is about to. True: the model gets them. False: nothing runs, so they are a new request. It
        returns at once. Without `cut` a series of actions goes on, for “mm-hmm” and its like."""
        with self.lock:
            if self.turn and not self.turn.stopped:
                if self.turn.asked and not self.early and self._hand(text, cut):
                    self._log("to the model", f"in the middle of its work{'' if cut else ', without a cut'}: {text}")
                    return True
            elif not self.waiting:
                return False
            self.early.append((text, cut))
            self._log("kept", f"for the turn that is just {'starting' if self.waiting or not self.turn.asked else 'changing'}: {text}")
            if self.turn and self.turn.asked and not self.bringing:
                self.bringing = True
                threading.Thread(target=self._bring, args=(self.turn,), daemon=True, name="core words").start()
            return True

    def know(self, fact):
        """Something that the model should know and that nobody has to answer. It goes along with the next words."""
        with self.lock:
            if fact and fact not in self.known:
                self.known = [*self.known, fact][-12:]

    def halt(self):
        """The owner stopped everything. From any thread, and at once. The event of the stop must be set already."""
        with self.lock:
            if self.turn and not self.turn.stopped:
                self.turn.stopped = True
                self.know("The owner stopped you here. What was running has been ended. Do not go on with it unless they ask for it.")
            self.waiting, self.early = 0, []
            toolbox, talk = self.toolbox, self.talk
        self.let_go()                           # what waited for “go on” ends with the stop
        if toolbox:
            toolbox.halt()
        self.tidy()
        if talk:
            talk.halt()

    def tidy(self):
        """Takes what the model has drawn over the screen away. From any thread, and at once."""
        if board := self.board:
            board.leave()

    def hold(self, on, why="the owner said so"):
        """“Wait”: nothing more is sent to the computer until “go on”. The model may still think and look. The hands rest as long as there is any
        reason: when a window of ours is closed again, or a moment after Esc is over, a “wait” of the owner still holds."""
        with self.lock:
            self.holds = self.holds | {why} if on else self.holds - {why}
            self._rest()

    def let_go(self):
        """No reason counts any more: the owner has stopped the work, or wants something new."""
        with self.lock:
            self.holds = frozenset()
            self._rest()

    def _rest(self):
        if self.device:
            (self.device.held.set if self.holds else self.device.held.clear)()

    @property
    def held(self):
        return bool(self.holds)

    @property
    def runs(self):
        return self.turn is not None

    @property
    def sends(self):
        """Whether a tool is at work just now, so that the hand of the owner may meet ours."""
        return bool(self.toolbox and self.toolbox.running)

    @property
    def asking(self):
        """What a spoken yes must name, while the brake asks (Brake.asking)."""
        return getattr(self.brake, "asking", None)

    def account(self):
        """What happened so far, for another model."""
        return self.talk.account() if self.talk else self.earlier

    def abandon(self):
        """The thread at work does not come back. Its talk is replaced, and can say and do nothing any more."""
        self._log("left behind", "the turn did not end, so everything for it is made anew")
        if self.toolbox:
            self.toolbox.halt()                 # whatever still hangs in there does nothing any more when it wakes up
        self._drop()
        with self.lock:
            if self.turn:
                self.turn.stopped = True
            self.turn = None
            self.free.set()

    def renew(self):
        """The screen or the settings are others now. The talk goes on with fresh parts at the next words."""
        if not self.turn:
            self._drop()

    def anew(self):
        """Nothing that was said before counts any more."""
        self._drop()
        self.earlier, self.known = "", []

    def rest(self):
        """Another model answers from now on, without this. The program behind the talk is not needed meanwhile."""
        if not self.turn:
            self._drop(only_talk=True)

    def close(self):
        self.closed = True
        self.halt()
        if ends := self._drop():
            ends.join(5)                        # the program may be over in a moment, and nothing of this talk may be left behind

    def unheard(self):
        """After a request: what was said for it and reached nobody, because everything broke down before. It is given to the caller again."""
        with self.lock:
            if self.turn and self.turn.begun:
                return []
            left, self.early, self.waiting, self.turn = [text for text, _ in self.early], [], 0, None
            self.free.set()
            return left

    def _drop(self, only_talk=False):
        """Ends the talk; the next one gets the account of it. Whoever hangs while making the parts must not keep this waiting."""
        got = self.making.acquire(timeout=2)
        try:
            old, self.earlier, self.talk, self.born = self.talk, self.account(), None, None
            if not only_talk:
                self.tidy()
                self.toolbox = self.device = self.brake = self.record = self.board = None
        finally:
            if got:
                self.making.release()
        if not old:
            return None
        ends = threading.Thread(target=old.close, daemon=True, name="core close")
        ends.start()
        return ends

    # One turn ----------------------------------------------------------------------------------------------------------

    def handle(self, text):
        """One request from beginning to end, on the thread that works. A Result: answered, stopped or failed."""
        if (not self.turn or self.turn.begun) and not self.free.wait(ENDS):
            self.abandon()
        with self.lock:
            self.taken()
            mine, mine.begun, words = self.turn, True, [text]
            if not mine.stopped:                # otherwise what waits was said after the stop, and is for the request that comes next
                words, self.early = [text, *(said for said, _ in self.early)], []
        try:
            return self._answered(mine, words)
        except Stopped:
            return Result("stopped", "", path="model")
        finally:
            with self.lock:
                if self.turn is mine:
                    self.turn = None
                    self.free.set()
            self._log("turn", f"over after {time.monotonic() - mine.began:.1f} s; first word after "
                      f"{f'{mine.first - mine.began:.1f} s' if mine.first else '–'}; {len(mine.said)} times spoken; {mine.tools} tools, "
                      f"{mine.seconds:.1f} s; {mine.refused} not done{'; stopped' if mine.stopped else ''}")

    def _answered(self, mine, words):
        talk = self._ready()
        with self.lock:
            if mine.stopped:                    # while everything was still getting ready
                raise Stopped()
            self.toolbox.begin()                # under the lock, or it could take back a stop of this moment
        brake, desk = self.brake, self.device.desk
        if desk:
            desk.go()
            if mine.stopped:
                desk.stop()
        # An order can only come from the owner. In what others say to each other, or in a film, nothing counts as one.
        brake.begin("" if self.overheard and words[0] == self.overheard else words[0])
        for more in words[1:]:
            brake.more(more)
        while True:
            with self.lock:
                if mine.stopped:
                    raise Stopped()
                # What was said while everything was getting ready goes along.
                late, self.early = [said for said, _ in self.early], []
                words, facts, mine.asked = [*words, *late], self._facts(talk), True
            for more in late:
                brake.more(more)
            self._log("to the model", " / ".join(words) + (f"  [Air: {facts}]" if facts else ""))
            result = talk.ask("\n".join(words), known=facts)
            if (used := getattr(talk, "used", None)) and (online := getattr(self.agent.brain, "online", None)):
                online.used = dict(used)        # the menu of the models shows it
            with self.lock:
                left = [said for said, _ in self.early]
                if mine.stopped or self.turn is not mine:
                    return Result("stopped", "", path="model")
                if not left or result.outcome != "answered":
                    if left and result.outcome == "failed":
                        self.know(f"The owner also said this, and nobody has answered it: {' / '.join(left)}")
                    self.early, self.turn = [], None        # in the same moment: whatever is said from now on is a new request
                    self.free.set()
                    if result.outcome == "answered":
                        result.text = "\n\n".join(mine.said) or result.text
                    return result
                words, self.early, mine.asked = left, [], False
            for more in words:
                brake.more(more)

    def _hand(self, text, cut):
        """Words for the turn that runs, with the facts that wait. Under the lock. When nobody takes them the facts wait on."""
        talk, kept = self.talk, (self.known, self.told, self.knows)
        if talk and talk.hear(text, known=self._facts(talk), cut=cut):
            return True
        self.known, self.told, self.knows = kept
        return False

    def _bring(self, turn):
        """Hands over words that came in a gap: just before the talk took the first ones, or just after it had ended. In the second case the turn
        itself takes them."""
        while True:
            with self.lock:
                if self.turn is not turn or turn.stopped or not turn.asked or not self.early:
                    self.bringing = False
                    return
                text, cut = self.early[0]
                if self._hand(text, cut):
                    self._log("to the model", f"a moment later: {text}")
                    self.early.pop(0)
                    continue
            time.sleep(AGAIN)

    # What the model gets beside the words --------------------------------------------------------------------------------

    def _facts(self, talk=None):
        """The facts for the next words. Under the lock."""
        now, facts, talk = time.monotonic(), self.known, talk or self.talk
        works, before = getattr(talk, "works", None), self.knows[1]
        # A new talk, or one whose program or memory began anew, knows nothing about the owner.
        if self.knows[0] is not talk or before and works is not before or getattr(getattr(talk, "mind", None), "fresh", False):
            facts, self.told = [*self._standing(), *facts], -1e9
        if now - self.told > TIME_AGAIN:
            facts = [f"Now it is {datetime.now().astimezone():%A %Y-%m-%d %H:%M (UTC%z)}.", *facts]
            self.told = now
        self.knows, self.known = (talk, works), []
        return "\n".join(facts)

    def _standing(self):
        """What holds for the whole conversation."""
        from .. import places
        found = [f"{name} = {folder}" for name in FOLDERS if (folder := places.known_folder(name))]
        lines = [f"The usual folders of the owner: {'; '.join(found)}."]
        if notes := self.store["instructions"]:
            lines.append("What the owner wants to be remembered: " + "; ".join(notes))
        if self.agent.desk is None:
            lines.append("The screen cannot be used now, so the tools for it are missing"
                         + (": the owner has switched its use off." if self.store["screen"] == "no" else f": {self.agent.no_desk}"))
        if self.store["avoid"]:
            lines.append("The owner keeps you out of these programs and windows: " + "; ".join(self.store["avoid"]))
        return lines

    # The parts ---------------------------------------------------------------------------------------------------------

    def _ready(self):
        """The Talk, made when there is none or when the owner chose another model."""
        with self.making:
            if self.closed:
                raise Stopped()
            from .profiles import profile_of
            if not self.toolbox:
                self._parts()
            say = self.toolbox.say = Speech(lang=self.agent.lang)
            mind = self._mind()
            self.toolbox.suit(profile_of(mind[0] or mind[1], claude=bool(mind[0])))
            if not self.device.desk:
                for name in SCREEN:
                    self.toolbox.tools.pop(name, None)
            if self.talk and mind != self.mind:
                old, self.earlier, self.talk = self.talk, self.account(), None
                self._log("model", f"{mind[0] or mind[1]} goes on with the talk")
                threading.Thread(target=old.close, daemon=True, name="core close").start()
            if not self.talk:
                self.mind, self.born = mind, object()
                make = self.make
                if not make:
                    from .talk import make_talk as make
                brain = None if mind[0] else self.agent.brain
                self.talk = make(self.toolbox, say, self._telling(self.born), self.stop, model=mind[0], brain=brain, online=mind[2], quick=mind[3],
                                 account=self.earlier, log=lambda text: self._log("talk", text), record=self.record)
            self.talk.say = say                 # the sentences for the owner in the language that they speak now
            return self.talk

    def _mind(self):
        """What the talk was made for: (the name of a Claude or "", that of a model of the owner's own, whether it searches the web, whether it thinks
        less)"""
        brain = self.agent.brain
        return (brain.online.name if brain.online else "", "" if brain.online else brain.settings.mind, self.store["online"] == "yes",
                bool(brain.online) and self.store["quick"] == "yes")

    def _parts(self):
        from ..guard import Guard
        from .abilities import abilities
        from .behind import BEHIND
        from .board import Board
        from .brake import Brake
        from .device import Device
        from .record import Record
        from .tools import Tool, Toolbox
        desk = self.agent.screen()
        if desk and self.agent.at_terminal:
            desk.mine()                         # the window in which the owner types is not one to work in
        self.device = Device(desk, self.stop) if desk else NoScreen(self.agent.no_desk)
        self._rest()
        self.record = Noting(Record(self.store.data("record")), self)
        self.brake = Brake(desk or self.device, Guard(), self.owner, self.stop, self.store, self.record)
        toolbox = Toolbox(self.device, self.brake, self.owner, self.stop, self.record, say=Speech(lang=self.agent.lang), log=self._said_by_tools)
        for tool in abilities(self.agent):
            toolbox.add(tool)
        if desk and "behind" in desk.able:
            toolbox.add(BEHIND(toolbox))
        if desk and "draw" in desk.able:
            self.board = Board(toolbox)
            toolbox.add(self.board.tool())
        toolbox.add(Tool("this_call", "Facts about this call: its model, how long it runs, how many tokens it has used and where its log is.",
                         {"type": "object", "properties": {}}, self._this_call))
        self.toolbox = toolbox

    # The log -----------------------------------------------------------------------------------------------------------

    def _telling(self, born):
        """`tell` for one Talk. One that was replaced can no longer be heard."""
        def tell(kind, text="", **data):
            if self.born is not born:
                return
            turn = self.turn
            if kind == "tokens":
                self._count(**data)
                return
            if kind == "links":
                self.links.add(text)
                return
            if kind == "say":
                line = data.get("line", 0)
                if turn and not turn.first:
                    turn.first = time.monotonic()
                fresh = line not in self.blocks
                self.blocks[line] = self.blocks.get(line, "") + text
                if fresh and turn and turn.said:
                    text = "\n\n" + text        # a terminal writes everything into one text
            elif kind == "said" and (said := self.blocks.pop(data.get("line", 0), "").strip()):
                if turn:
                    turn.said.append(said)
                self._log("Air says", said)
            self.owner.tell(kind, text, **data)
        return tell

    def _log(self, what, text):
        if self.store.diary:
            self.store.diary(what, text)

    def _count(self, counts, program):
        """What one turn of a model has used, and what the call has used until now."""
        *these, worth = counts
        self.tokens = [so_far + now for so_far, now in zip(self.tokens, these)]
        self.worth[program] = max(worth, self.worth.get(program, 0.0))          # a program counts since its own start
        if any(these):
            self._log("tokens", f"{in_tokens(these)}; the call until now: {self.used_tokens()}")

    def used_tokens(self):
        worth = sum(self.worth.values())
        return in_tokens(self.tokens) + (f"; at the prices for programmers {worth:.2f} dollars, which a plan does not charge" if worth else "")

    def _this_call(self, given):
        minutes = (time.monotonic() - self.since) / 60
        online, near, *_ = self._mind()
        return (f"Model: {online or near or 'unknown'}. This talk runs for {minutes:.0f} minutes. Used until the last answer: {self.used_tokens()}. "
                f"The logs of the calls are in {self.store.data('logs')}.")

    def _said_by_tools(self, text):
        """The Toolbox writes a line for each call, and Noting a better one. Everything else it says is worth keeping."""
        if not re.match(r"[\w-]+: [\d.]+ s, ", text):
            self._log("tools", text)

    def used(self, name, arguments, answer, good, seconds):
        """One call of a tool, in one line."""
        if turn := self.turn:
            turn.tools, turn.seconds, turn.refused = turn.tools + 1, turn.seconds + seconds, turn.refused + (not good)
        told = " / ".join(answer.splitlines())[:300]
        self._log("tool" if good else "tool, not done", f"{seconds:.1f} s  {name} {in_short(arguments)}  →  {told}")


class Noting:
    """The Record, with a line in the log for every call of a tool: after a bad call one can read what was done, how long it took and why not."""

    def __init__(self, record, conversation):
        self.record, self.conversation = record, conversation

    def __getattr__(self, name):
        return getattr(self.record, name)

    def step(self, kind, *given, **data):
        shown = self.record.hidden({**data, "answer": str(data.get("answer") or "")})       # no password gets into the log either
        if kind == "tool":
            self.conversation.used(data["name"], shown["arguments"], shown["answer"], data["ok"], data["seconds"])
        elif kind == "question":
            self.conversation._log("asked", f"{shown.get('text')}  →  {data.get('answer') or 'no answer'}, after {data.get('seconds')} s")
        elif data.get("ok") is False:
            self.conversation._log("not allowed", f"{kind} {data.get('name', '')}: {shown.get('why') or shown.get('text', '')}")
        return self.record.step(kind, *given, **data)


class NoScreen:
    """Stands where the Device would, on a computer without a screen or when the owner has switched its use off."""

    def __init__(self, why):
        self.why, self.held, self.desk, self.shot = why, threading.Event(), None, None

    def cut(self):
        """Nothing is being sent."""

    def warm(self):
        """There is nothing to get ready."""

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        raise Trouble(str(self.why or "The screen cannot be used."), getattr(self.why, "fix", ""))


def in_tokens(counts):
    new, again, wrote = (f"{count:,}" for count in counts)
    return f"{new} tokens read for the first time, {again} read again, {wrote} written"


def in_short(arguments):
    """The arguments of a call for the log. Of what is typed only the length: it can be a letter to somebody."""
    if isinstance(arguments.get("actions"), list):
        shown = []
        for one in arguments["actions"]:
            one = dict(one) if isinstance(one, dict) else {"action": str(one)}
            name = one.pop("action", "?")
            if name == "type":
                one["text"] = f"{len(str(one.get('text', '')))} letters"
            shown.append(f"{name}({', '.join(f'{key} {value}' for key, value in one.items())})")
        return "; ".join(shown)[:600]
    return json.dumps({key: f"{len(value)} letters" if key in ("text", "new", "old") and isinstance(value, str) and len(value) > 60 else value
                       for key, value in arguments.items()}, ensure_ascii=False, default=str)[:400]


__all__ = ["Conversation"]

"""Hearing: from sound to the words that were said, on this computer.

The sound goes through three gates, because small recognisers invent words where there are none: loudness decides what could be speech (turns.py),
a small trained detector looks for a voice in it, and more words than anybody can say in that time are not believed.
"""
from __future__ import annotations

import base64
from contextlib import closing, suppress
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time

from ..basics import Stopped, Trouble
from .kit import Kit
from .microphone import microphone
from .near import nearer
from .own import Own
from .says import Say
from .turns import RATE, Turn

LISTENER = Path(__file__).with_name("listener.py")
NOBODY = 8                      # seconds to wait for the first word, unless the caller decides when it is over
LONG, LONGEST = 10, 20          # seconds of speech after which a line ends at the next short pause, or anyway
PIECE = RATE // 10 * 2          # bytes that are judged at a time: 100 ms
PATIENCE = 30                   # seconds the recogniser may take for its last words
FASTEST = 30                    # letters a second; faster speech was not said by anybody
BLOCKED = re.compile(r"WinError (?:22[56]|455\d|1260)\b")        # an antivirus, Smart App Control, or a rule of a company


class Ended(Trouble):
    """The recogniser is gone. Another one can be started."""


class Ears:
    clean = True        # in a call: hear without what the loudspeaker plays, when Windows can do that

    def __init__(self, folder, lang="en", stop=None):
        """`folder` holds the recogniser and its model, which hears every language. `lang` is the one in which it tells what is wrong."""
        self.lang = "es" if lang == "es" else "en"
        self.stop, self.say = stop or threading.Event(), Say(self.lang)
        self.folder, self.kit = Path(folder), Kit(folder)
        self.log = lambda what, text="": None       # gets a line about everything that is heard or thrown away
        self.complete = lambda text: False              # whether nothing can follow these words, so that the end need not be waited for as long
        self.opened = lambda: None              # is called when the first sound arrives after the microphone was opened
        self.ending = False     # what is being said now is over, whatever else can be heard
        self.levels = 0.0       # how loud the last block was, from 0 to 1
        self.microphone = microphone(self.say)
        self.process, self.events, self.line, self.loaded = None, None, 1, False
        self.muted, self.own = False, Own(self.lang)
        self.before = b""        # the sound of the last sentence of the owner, which helps to understand the next one; it is never written anywhere

    def speak(self, lang):
        """LAL Air speaks this language from now on. What it hears does not depend on that."""
        self.lang = lang
        self.say.speak(lang)
        self.own.speak(lang)

    # Setting up --------------------------------------------------------------------------------------------------------

    def ready(self):
        """"" when it can hear now, otherwise one sentence that says what is missing and how to repair it."""
        return self.missing() or self.microphone.problem()

    @property
    def plain(self):
        """Whether the microphone also brings what the loudspeaker plays, because nothing here takes it out."""
        return not self.microphone.clean

    def missing(self):
        """The same for the recogniser alone, which is all that a sound file needs."""
        if not self.kit.fits:
            return self.say("other computer")
        if missing := self.kit.missing():
            return self.say("missing", size=size_of(missing))
        system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        if sys.platform == "win32" and not all((system / name).exists() for name in ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140_1.dll")):
            return self.say("runtime")
        return ""

    def fetch(self, owner):
        """Gets what is missing or damaged, after asking with its size. False when the owner does not want it."""
        if not self.kit.fits:
            raise Trouble(self.say("other computer"))
        if missing := self.kit.missing(thorough=True):
            total = size_of(missing)
            if not owner.allows(self.say("ask", size=total)):
                return False
            shown = [-1]

            def progress(have):
                if have >> 20 != shown[0]:
                    shown[0] = have >> 20
                    owner.tell("status", self.say("getting", done=round(have / 1e6), size=total))

            try:
                self.kit.fetch(self.stop, progress)
            except OSError as error:
                reason = self.say(str(error)) if str(error) in ("damaged", "unreachable", "full") else error
                raise Trouble(self.say("not got", reason=reason), self.say("go on")) from error
            if self.kit.missing():
                raise Trouble(self.say("removed"), self.say("allow"))
        owner.tell("note", self.say("got"))
        return True

    # Listening ---------------------------------------------------------------------------------------------------------

    def listen(self, done=None, on_part=None, most=60, quiet=1.2, hints=()):
        """Records until done() is true, or until it is quiet for `quiet` seconds after speech. "" when nothing was said."""
        if problem := self.ready():
            raise Trouble(problem)
        turn = Turn()

        def recorded():
            with closing(self.microphone.blocks()) as blocks:
                for block in blocks:
                    yield block         # by the time this goes on, the turn knows the block
                    if done and done() or turn.seconds >= most or turn.spoke and turn.pause >= quiet:
                        return
                    if not (done or turn.spoke) and turn.seconds >= NOBODY and not turn.speaking:
                        return

        with closing(recorded()) as blocks:
            text = self._words(blocks, turn, on_part, hints)
        if not text and turn.dead:
            raise Trouble(self.say("mute"))
        return text

    def hear(self, blocks, on_part=None, hints=()):
        """The words in blocks of 16 kHz mono sound with 16 bits. on_part gets the text so far. `hints` are names that are likely now, such as
        those on the screen."""
        if problem := self.missing():
            raise Trouble(problem)
        return self._words(blocks, Turn(), on_part, hints)

    # Listening as in a call --------------------------------------------------------------------------------------------

    def follow(self, said, part=None, began=None, level=None, hints=None, trouble=None):
        """Listens without a gap until stop is set. said(text) gets every finished utterance, part(text) what was understood so far of the present
        one, began() is called when somebody begins to speak, level(loud) ten times a second; hints() gives the names that are likely now.
        trouble(text) says why nothing comes from the microphone, while the listening goes on, and "" when it hears again. All of them are called
        from this thread and return at once. part("") says that the present one was nothing."""
        from .follow import Follow
        Follow(self, said, part, began, level, hints, trouble).run()

    def mute(self, on):
        """Closes or opens the microphone while follow() runs. What is being said at that moment is forgotten."""
        self.muted = bool(on)

    def finish(self):
        """The owner has said all that they wanted to say, so the end of the sentence is not waited for."""
        self.ending = True

    def through(self, name, alone=False):
        """From the next time it is opened: this microphone, as Windows names it, or the usual one with "". `alone`: its owner has headphones on, so
        it does not hear what the computer plays."""
        self.microphone.wanted, self.microphone.alone = name, alone

    def hears(self, text):
        """What LAL Air itself is saying aloud from now on, "" when it is silent."""
        self.own.hears(text)

    # The words of some sound -------------------------------------------------------------------------------------------

    def _words(self, blocks, turn, on_part, hints):
        if self.stop.is_set():
            raise Stopped()
        self._start()
        names = likely(hints)
        self._send(do="wake")
        given, voice, texts, shown = 0, False, {}, ""       # seconds of the present line, whether it is speech, {number of a line: its words}
        settled = False             # whether it was told about the present pause
        waiting = set()             # numbers of the lines that are over but not written down yet

        def settle():
            """In a pause the recogniser does its work while nobody waits for it yet."""
            nonlocal settled
            if not settled:
                self._send(do="look")
                settled = True

        def over():
            """The present line is over. What was no speech is forgotten."""
            nonlocal given, voice, settled
            if voice:
                settle()
                self._send(do="line")
                waiting.add(self.line)
            else:
                self._send(do="drop")
                texts.pop(self.line, None)
            self.line, given, voice, settled = self.line + 1, 0, False, False
            turn.cut()

        def news(wait=0.0):
            nonlocal shown
            event = self._event(wait)
            if not event or event["line"] != self.line and event["line"] not in waiting:
                return              # late news about a line that was dropped
            texts[event["line"]] = event["text"] if believable(event) else ""
            if event["event"] == "line":
                waiting.discard(event["line"])
            now = " ".join(texts[number] for number in sorted(texts) if texts[number])
            if on_part and now != shown and (voice or event["line"] < self.line):
                shown = now
                on_part(now)

        try:
            for block in (block[at:at + PIECE] for block in blocks for at in range(0, max(1, len(block)), PIECE)):
                if self.stop.is_set():
                    raise Stopped()
                sound = turn.take(block)
                self.levels = turn.level
                if sound:
                    self._send(do="sound", pcm=base64.b64encode(sound).decode())
                    given, settled = given + len(sound) / RATE / 2, False
                    voice = voice or turn.voice
                    if given >= LONGEST or given >= LONG and turn.silence >= 0.2:
                        over()
                elif given and not turn.speaking:
                    settle() if voice else over()
                while not self.events.empty():
                    news()
            if given:
                over()
            end = time.monotonic() + PATIENCE
            while waiting:
                if self.stop.is_set():
                    raise Stopped()
                if time.monotonic() > end:
                    self.close()
                    raise Trouble(self.say("slow"))
                news(0.05)
        except BaseException:
            if given and self.process:
                self._send(do="drop")
                self.line += 1
            raise
        finally:
            self.levels = 0.0
            self.rest()
        return nearer(tidy(" ".join(texts[number] for number in sorted(texts) if texts[number])), names)

    # The recogniser ----------------------------------------------------------------------------------------------------

    def _start(self):
        if self.process and self.process.poll() is None:
            return
        self.close()
        command = [sys.executable, "-I", str(LISTENER), str(self.kit.library), str(self.kit.place)]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=self.folder,
                                        creationflags=0x08008000 if sys.platform == "win32" else 0)     # no window, and a little before others
        self.events, self.line, self.loaded = queue.Queue(), 1, False
        threading.Thread(target=self._read, args=(self.process, self.events), daemon=True).start()

    def rest(self):
        """Nobody listens now. After some minutes the recogniser gives its memory back."""
        if self.process:
            with suppress(Trouble):
                self._send(do="rest")

    @staticmethod
    def _read(process, events):
        for line in process.stdout:
            try:
                events.put(json.loads(line))
            except ValueError:
                continue        # a message of the library itself
        process.stdout.close()
        events.put(None)

    def _send(self, **wish):
        try:
            self.process.stdin.write(json.dumps(wish).encode() + b"\n")
            self.process.stdin.flush()
        except (OSError, ValueError):
            self._ended()

    def _event(self, wait):
        """What the recogniser says next, or None when it says nothing for so long."""
        try:
            event = self.events.get(timeout=wait) if wait else self.events.get_nowait()
        except queue.Empty:
            return None
        if event is None:
            self._ended()
        if event["event"] == "problem":
            self._ended(event["text"])
        self.loaded = True
        return event if event["event"] in ("part", "line") else None

    def _ended(self, why=""):
        try:
            code = self.process.wait(1)
        except subprocess.TimeoutExpired:
            code = 0
        while not why and not self.events.empty():
            event = self.events.get()
            why = event["text"] if event and event["event"] == "problem" else ""
        self.close()
        if BLOCKED.search(why):
            raise Ended(self.say("blocked"), self.say("allow"))
        why = why or (f"code {code & 0xFFFFFFFF:#x}" if code else "")
        raise Ended(self.say("ended", why=f" ({why})" if why else ""), self.say("again"))

    def close(self):
        """Gives the memory back. The next sound starts the recogniser again."""
        process, self.process = self.process, None
        if process:
            process.kill()
            process.wait()
            with suppress(OSError):
                process.stdin.close()


def likely(hints):
    """Names that can be compared with what was heard."""
    return [name for name in dict.fromkeys(" ".join(str(hint).replace(",", " ").split()) for hint in hints) if 1 < len(name) <= 40][:60]


def believable(event):
    """Whether somebody can have said this: a voice was heard, and there was time enough for the words."""
    return event["voice"] >= 0.1 and len(event["text"]) <= FASTEST * (event["voice"] + 0.5)


def tidy(text):
    """As somebody would type it: one sentence alone has no full stop."""
    text = " ".join(text.split())
    return text[:-1] if re.fullmatch(r"[^.?!]+\.", text) else text


def size_of(pieces):
    """In MB, and never “0 MB”."""
    return max(1, round(sum(piece.size for piece in pieces) / 1e6))

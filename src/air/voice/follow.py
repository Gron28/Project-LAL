"""Listening without end, as in a call: one utterance after the other, also while the program works and while it speaks.

One thread does all of it and never waits for the recogniser, so the next sentence is heard while the last one is still being written down.
"""
from __future__ import annotations

import base64
from collections import deque
from contextlib import closing
import math
import re
import time

from ..basics import Trouble, plain
from .ears import Ended, believable, likely, tidy
from .near import nearer
from .own import HALT
from .turns import FRAME, RATE, SECOND, Turn

HALTS = 0.55                    # seconds of silence that end a “stop”
SWIFT = 0.6                     # and an order that is complete as it is
SOON, LATE = 1.0, 1.4           # and one word, and a long sentence. Who thinks for a moment must not be cut: half a sentence is understood far worse
LATER, COMMA, GAPS = 0.8, 0.25, 0.3     # and how many more when it cannot be over yet, after “No, …”, and while its own voice can be heard
APART = 0.2                     # seconds between the last words of its own voice and somebody else
ALONE = 1.0                     # seconds of its voice without a sound from the microphone, after which every sound there is somebody else
BEHIND, LATELY = 12, 500        # so many frames later it is known how loud its voice comes back; and so many loud ones of it are remembered
GAP, WIDE = 0.1, 0.25           # silence after which the recogniser looks: in the first two seconds, where a “stop” has to be quick, and after them
LONG, LONGEST = 12, 20          # seconds after which the recogniser gets a new line at the next short silence, or anyway
BEFORE = 6                      # seconds of the last sentence that the recogniser hears before the next one
LINES = 10                      # so many of them can belong to one utterance: two or three minutes without a pause
FAR, NEAR = 16.0, 15.0          # decibels: who is so much quieter than the owner usually is, is not meant; and what is so much quieter than the
                                # present sentence is no part of it any more
LEFT = 10.0                     # and what is so much quieter than the owner, while its own voice speaks, may be what the cancellation leaves of it
SOFT = 0.4                      # seconds after the last loud moment in which a sentence may still fade out
OVER, JUMP = 5.0, 16.0          # and somebody who begins to speak is so much louder than the echo, or than somebody else who spoke before,
LOUDER = 5                      # in so many of the last ten frames; more would leave out words such as “red” and “dale”
PATIENT = 60                    # seconds without a word from the owner after which it hears a little better, because the owner may have moved away
BESIDE = 0.3                    # seconds from before the first loud moment of somebody who is much louder than what was heard until then
PATIENCE = 8                    # seconds without a microphone before it gives up; a plug takes a while, and Windows changes to the next microphone
GONE, MUTE = 2, 4               # seconds without a microphone, and with nothing but zeros from it, after which the owner is told
ANSWER, LOADING = 15, 60        # seconds without an answer after which the recogniser is started again: usually, and while it still reads its model
OPEN = set("""a an the and or but to of in on at with for from my your his her its our their is are i you we they that which because if when then so
    into by as than can could would should
    el la los las un una unos unas y e o u pero de del a al en con por para que mi tu su sus mis tus es son si cuando porque entonces como""".split())

BEGINS = {"para", "no", "alto"}         # each of them can stop it, but a sentence can begin with them too

# Often more follows after these, with a pause as after a comma.
FIRST = set("""no yes yeah ok okay hey hi hello bye goodbye well so please thank you thanks sorry
    si hola chau adios bueno dale che gracias perdon""".split())


class Heard(str):
    """A finished sentence, with names put right that were nearly understood. `raw` is what the recogniser wrote, for a model that judges that itself."""

    def __new__(cls, text, raw):
        one = super().__new__(cls, text)
        one.raw = raw
        return one


class Utterance:
    """What somebody says without a pause; of a long story one line, which knows the lines before it."""

    def __init__(self, before=None):
        self.before, self.number = before, before.number + 1 if before else 1
        self.goes_on = False                    # this was cut only because of its length
        self.sound, self.length = [], 0         # what the recogniser was given of it, piece by piece, and how many samples that are
        self.begun = 0.0                        # when it became loud
        self.loud = 0                           # its last loud moment, in samples
        self.asked = self.heard = 0             # how far the recogniser was asked to look, and has looked
        self.text, self.shown = "", ""          # what it understood, and what of it was told
        self.whole = ""                         # the words up to the end of this line, when another one follows
        self.voice = False                      # it is speech as far as loudness can tell
        self.known = before.known if before else False          # that somebody speaks was told
        self.again = False                      # a recogniser died while it had this sound, and the next one got it too
        self.level = before.level if before else -99.0          # how loud it was
        self.top = before.top if before else -99.0              # and its loudest stretch, without the last moment
        self.alone = before.alone if before else False          # when it began, the microphone did not hear LAL Air itself
        self.guess = False                      # it may be the echo of LAL Air, and that ends together with its voice
        self.over = False                       # it began much louder than the voice of LAL Air comes back
        self.mine = 0                           # so many loud frames of it were taken for the voice of LAL Air


class Follow:
    def __init__(self, ears, said, part=None, began=None, level=None, hints=None, trouble=None):
        def nothing(*_):
            """Nobody wants to know."""
        self.ears, self.own, self.said = ears, ears.own, said
        self.stop = ears.stop                   # the next call may bring an event of its own before this one has ended
        self.part, self.began, self.level, self.hints = part or nothing, began or nothing, level or nothing, hints or tuple
        self.trouble, self.told = trouble or nothing, ""        # what keeps the microphone from hearing, as it was told the last time
        self.zeros, self.gap, self.gated = 0.0, False, False    # seconds of zeros until now; whether this microphone gives zeros between words
        self.now, self.waiting = Utterance(), {}        # what is being said; {number of its line: what is over but not written down yet}
        self.names, self.deaths = [], deque(maxlen=3)
        self.last = self.due = 0.0              # when there was sound the last time; since when the recogniser owes an answer
        self.usual, self.accepted = None, 0.0   # how loud the owner speaks, and when that was the last time
        self.alone = 0.0                        # for how many seconds it spoke lately without hearing itself
        self.clean = False                      # whether the echo was taken out of the last sound
        self.echo = self.bar = -99.0            # how loud its own voice comes back, and at least when it has fallen silent for nothing
        self.levels, self.mine = deque(), deque(maxlen=LATELY)          # how loud its last frames were, and those that surely are its own
        self.measured = 0                       # so many frames of its voice were heard
        self.lost = getattr(ears.microphone, "lost", 0)

    def run(self):
        ears, shown = self.ears, True
        if problem := ears.ready():
            raise Trouble(problem)
        ears._start()
        self._send(do="wake")        # somebody listens now, so it stays also when nobody speaks for long
        self._remind(self._send)
        ears.microphone.clean, self.last = ears.clean, time.monotonic()
        try:
            while not self.stop.is_set():
                if ears.muted:
                    if shown:
                        self.level(0.0)
                    shown, self.last = False, time.monotonic()
                    self._news()            # what was said before counts now, and not when the microphone is opened again
                    self.stop.wait(0.05)
                    continue
                shown = True
                try:
                    self._listen()
                except Ended:
                    raise
                except Trouble as problem:      # of the microphone; perhaps it only changes to another one
                    self._forget()
                    if (gone := time.monotonic() - self.last) > PATIENCE:
                        raise
                    if gone > GONE:
                        self._deaf(str(problem))
                    self.stop.wait(0.5)
        finally:
            ears.microphone.clean = False
            self.level(0.0)
            ears.rest()

    def _listen(self):
        turn, told, peak, opened = Turn(), 0.0, 0.0, False
        self.ears.ending = False
        cleaned, other = False, None            # which of its two sounds the microphone gives now, and how loud the room was in the other one
        with closing(self.ears.microphone.blocks()) as blocks:
            for block in blocks:
                if self.stop.is_set() or self.ears.muted:
                    return self._forget()
                now, self.ears.microphone.busy = time.monotonic(), bool(self.now.sound)
                if block:
                    seconds = len(block) / 2 / RATE
                    self.last, turn.under = now, self._under()
                    if self.clean != self.ears.microphone.clean:        # what is known of the echo was true for the other sound
                        self.clean, self.alone, self.echo, self.bar, self.measured = not self.clean, 0.0, -99.0, -99.0, 0
                        self.mine.clear()
                    if cleaned != getattr(self.ears.microphone, "cleaned", False):
                        cleaned = not cleaned
                        turn.recent, other = other or turn.recent.copy(), turn.recent
                        self.ears.log("microphone", "without the loudspeaker" if cleaned else "plain")
                    if (lost := getattr(self.ears.microphone, "lost", 0)) != self.lost:
                        self.lost = lost
                        self.ears.log("SOUND LOST", "the computer was too busy to listen for some seconds")
                    self._arrives(any(block), seconds)
                    if not opened and any(block):
                        opened = True
                        self.ears.opened()
                    self._more(turn.take(block), turn, seconds)
                self._news()
                self._judge(turn, self.ears.ending)
                self.ears.ending = False
                peak = max(peak, turn.level)
                if now - told > 0.09:
                    self.level(peak)
                    told, peak = now, 0.0

    # The sound ---------------------------------------------------------------------------------------------------------

    def _arrives(self, sound, seconds):
        """Every microphone hears at least its own noise, so nothing but zeros means that it is muted. Some take the noise away and give zeros between
        the words as well, and are known by that."""
        if sound:
            self.gap, self.zeros = self.gap or 0.2 < self.zeros < MUTE, 0.0
            self._deaf("")
        else:
            self.zeros += seconds
            if self.zeros > MUTE and not self.gated:
                self._deaf(self.ears.say("mute"))

    def _deaf(self, why):
        if why != self.told:
            self.told = why
            self.trouble(why)

    def _more(self, sound, turn, seconds):
        """More sound arrived; `sound` is the part of it that can be speech."""
        one, speaking, alone = self.now, self.own.speaking, self.alone >= ALONE
        if speaking and not turn.speaking:
            self.alone += seconds
        elif 0 < self.alone < ALONE:
            self.alone = 0.0
        self._measure(turn, round(seconds * SECOND), speaking)
        if not sound:
            return
        if not one.sound:
            one.begun, one.alone = self.last - (turn.frames - turn.begun) * FRAME / RATE, alone or one.alone
        one.sound.append(sound)
        one.length += len(sound) // 2
        if turn.silent * FRAME < len(sound) // 2:
            one.loud = one.length - turn.silent * FRAME
        self._send(do="sound", pcm=base64.b64encode(sound).decode())
        if turn.voice:
            one.level = turn.loudest()
            one.top = max(one.top, turn.loudest(without=10))
            if not one.voice:
                one.voice = True
                self.names = likely(self.hints())
            if not speaking or not self.own.within(one.begun):          # otherwise it may be the echo
                self._begin(one)
        if since := self._louder(one, turn):
            self._part_from(one, turn, since)

    def _measure(self, turn, frames, speaking):
        """How loud its own voice comes back. That is taken from what was heard a moment ago, because now it may be somebody else already. The loudest
        tenth does not count: it can be a word of the owner that was not noticed, and must not make it deaf for the next ones."""
        if not speaking or self.now.known:
            self.levels.clear()
            return
        self.levels.extend(list(turn.loud)[-frames:])
        while len(self.levels) > BEHIND:
            level, self.measured = self.levels.popleft(), self.measured + 1
            if level is not None:
                self.mine.append(level)
                self.now.mine += 1
        order = sorted(self.mine)
        self.echo = max(self.bar, order[len(order) * 9 // 10] if order else -99.0)

    def _under(self):
        """Decibels: what is quieter was said by somebody far away, or by a television."""
        if self.now.known:
            return self.now.level - NEAR
        return -99.0 if self.usual is None else self.usual - FAR - min(8.0, 0.1 * max(0.0, time.monotonic() - self.accepted - PATIENT))

    def _louder(self, one, turn):
        """How many samples ago somebody began to speak who is much louder than what was heard before (its own voice, or somebody far away), or 0."""
        if not self.own.speaking:
            over = max(turn.loudest(without=10), one.top) + JUMP if len(turn.levels) > 30 else math.inf
        else:
            over = math.inf if one.known or self.measured < ALONE * SECOND else self.echo + OVER
        louder = [ago for ago, level in enumerate(reversed(turn.loud)) if ago < 10 and level is not None and level > over]
        return (louder[-1] + 1) * FRAME if len(louder) >= LOUDER else 0

    def _part_from(self, before, turn, since):
        """What came before was somebody else, and without it the recogniser understands the present one better."""
        self.ears.log("thrown away", f"somebody much louder speaks now: “{before.text}”")
        if before.known:
            self.part("")
        one = self.now = Utterance()
        one.alone, one.over = before.alone, self.own.speaking
        while before.sound and one.length < since + BESIDE * RATE:
            one.sound.insert(0, before.sound.pop())
            one.length += len(one.sound[0]) // 2
        one.begun, one.voice, one.loud = self.last - since / RATE, True, one.length
        one.level = max(level for level in turn.loud if level is not None)
        turn.cut()
        turn.unspoken = 0
        self.ears.line += 1
        self._send(do="drop")
        self._repeat(one, self._send)
        self._begin(one)

    def _begin(self, one):
        if not one.known:
            one.known, one.guess = True, self.own.within(one.begun) and not self._alone(one)
            self.ears.log("voice", f"begins, {one.level:.0f} dB{', perhaps its own echo' if one.guess else ''}")
            self.began()

    def _judge(self, turn, ending=False):
        """Whether the recogniser should look now, and whether the utterance is over. `ending`: the owner has pressed a button for that."""
        one = self.now
        if self.due and time.monotonic() - self.due > (ANSWER if self.ears.loaded else LOADING):
            self.ears.process.kill()
        if not one.sound:
            if one.before and turn.silence >= self._enough(one.before):         # nothing came after the last line of a long story
                self.now, one = Utterance(), one.before
                one.goes_on = False
                if one not in self.waiting.values():
                    self._finish(one)
            return
        if not one.voice and not one.known and not (ending and one.text):          # a click, a key; but a very short “stop” may be understood already
            if not turn.speaking:
                self._forget(one.before)
            return
        if one.asked < one.loud and turn.silence >= (GAP if one.length < 2 * RATE else WIDE):
            one.asked = one.loud
            self._send(do="look")
        seconds, pause = one.length / RATE, turn.pause if one.voice else turn.silence
        over = ending or pause >= self._enough(one) and turn.silence >= 0.06
        if over or seconds >= LONGEST or seconds >= LONG and turn.silence >= 0.2:
            self._over(one, goes_on=not over and one.number < LINES)
            turn.end()

    def _enough(self, one):
        """Seconds of silence after which it is over. Where two voices meet, the one of the owner has gaps."""
        if self.own.ended and not one.known:
            return APART
        if halts(one.text) and plain(one.text).strip("¡!?. ") not in BEGINS:
            return HALTS + GAPS * self.own.speaking
        if one.text and self.ears.complete(one.text):           # “scroll down”, or the number of a control
            return SWIFT + GAPS * self.own.speaking
        words = re.findall(r"\w+", plain(one.text))
        more = LATER if len(words) > 1 and words[-1] in OPEN - FIRST else COMMA if words and FIRST.issuperset(words) else 0
        if one.guess and not self._stayed(one):         # perhaps its echo, which must not become the beginning of the answer
            return HALTS + 0.45 * min(1.0, one.loud / RATE / 6) + more + GAPS * self.own.speaking
        long = 1.0 if one.before else min(1.0, one.loud / RATE / 6)
        return SOON + (LATE - SOON) * long + more + GAPS * self.own.speaking

    def _over(self, one, goes_on=False):
        one.goes_on = goes_on
        self.now, line = Utterance(one if goes_on else None), self.ears.line
        self.ears.line += 1
        if one.heard >= one.loud:           # everything was written down in the first moment of the silence
            self._send(do="drop")
            self._finish(one)
        else:
            self.waiting[line] = one
            self._send(do="line", loud=one.loud)

    def _forget(self, before=None):
        one, self.now = self.now, Utterance(before)
        if one.sound:
            self.ears.line += 1
            self._send(do="drop")
        if one.known:
            self.part("")

    # The words ---------------------------------------------------------------------------------------------------------

    def _news(self):
        while not self.ears.events.empty():
            try:
                event = self.ears._event(0)
            except Ended as problem:
                self._again(problem)
                continue
            if not event:
                continue
            self.due = 0.0
            one = self.waiting.get(event["line"]) or (self.now if event["line"] == self.ears.line else None)
            if not one:
                continue
            if event["event"] == "part" and one.text and one.heard >= one.loud and event["heard"] > one.loud + SOFT * RATE:
                continue                # everything was written down, and what came since is somebody else in the pause
            one.text, one.heard = event["text"] if believable(event) else "", event["heard"]
            if event["event"] == "line":
                del self.waiting[event["line"]]
                self._finish(one)
            elif one.goes_on:
                continue
            elif not (text := tidy(self._others(one))):
                if not one.known:
                    self._learn(one)
            elif text != one.shown:
                self._begin(one)
                one.shown = text
                self.part(text)

    def _others(self, one):
        """What was said without its own voice, from the first line on."""
        over, stayed = one.begun + one.loud / RATE, self._stayed(one)
        # What the cancellation leaves of its voice sounds like anything. Without it its words are heard well, and others are not its own.
        alone = self._alone(one)
        louder, doubt = alone or stayed or one.over and not self.clean, self.clean and self.alone < 0
        text = one.text if alone and stayed else self.own.others(one.text, one.begun, over, louder, doubt)
        return " ".join(filter(None, (one.before and one.before.whole, text)))

    def _alone(self, one):
        """Whether its own voice cannot be in this sound, because the owner has headphones on. The cancellation can also take all of that voice out
        for seconds, and then leave a little of it again."""
        return one.alone and (not self.clean or self.usual is not None and one.level > self.usual - LEFT)

    def _stayed(self, one):
        """Whether somebody spoke on after it had fallen silent. An echo ends together with its voice."""
        return self.own.gone(one.begun + one.loud / RATE)

    def _finish(self, one):
        if one.goes_on:
            one.whole, one.before, one.sound = self._others(one), None, []
            return
        # A “stop” counts also when the last look at it found nothing any more.
        raw = self._others(one)
        text = tidy(raw) or one.shown * halts(one.shown)
        for _ in range(min(one.mine, len(self.mine)) if text else 0):
            self.mine.pop()                     # that was not its own voice after all
        sure = not self.clean and not self.own.counts(one.begun, one.begun + one.loud / RATE)
        if text and (sure or not one.guess or self._stayed(one) or halts(text)):
            self._begin(one)
            self.usual = one.level if self.usual is None else 0.7 * self.usual + 0.3 * one.level
            self.accepted, self.gated = time.monotonic(), self.gated or self.gap
            self.bar = min(self.bar, one.level - OVER - 1)          # perhaps it was a cough of the owner that made it fall silent
            late = time.monotonic() - one.begun - one.loud / RATE
            self.ears.log("heard", f"“{text}” ({one.length / RATE:.1f} s, {one.level:.0f} dB, ready {late:.1f} s after the end)")
            self.ears.before = b"".join(one.sound)[:(one.loud + RATE // 4) * 2][-BEFORE * RATE * 2:]
            self._remind(self._send)
            self.said(Heard(nearer(text, self.names), " ".join(raw.split()) or text))
            return
        if one.known or one.text:
            self.ears.log("thrown away", f"taken for its own voice or for noise: “{one.text}” ({one.level:.0f} dB)")
        self._learn(one)
        if one.known:
            self.part("")

    def _learn(self, one):
        """Its own voice came back. What made it silent for nothing must not do so again, because it begins the same sentence once more."""
        if one.voice and self.own.within(one.begun):
            if one.known:
                self.bar = max(self.bar, one.level)
            if one.known or one.text and not self.own.others(one.text, one.begun, one.begun + one.loud / RATE, louder=True):
                self.alone = -3.0

    # The recogniser ----------------------------------------------------------------------------------------------------

    def _send(self, **wish):
        if wish["do"] in ("look", "line") and not self.due:
            self.due = time.monotonic()
        try:
            self.ears._send(**wish)
        except Ended as problem:
            self._again(problem)

    def _again(self, problem):
        """The recogniser died. A new one gets everything that was not written down yet, but each sound only once more: it may be the cause."""
        while True:
            now = time.monotonic()
            if len(self.deaths) == 3 and now - self.deaths[0] < 60:
                raise problem
            self.deaths.append(now)
            self.ears.log("recogniser", f"had to be started again: {problem}")
            lost, self.waiting, self.due = [*self.waiting.values(), self.now], {}, 0.0
            if self.now.again:
                self.now = Utterance(self.now.before)
            if any(one.again and one.known for one in lost):
                self.part("")
            try:
                self.ears._start()
                self.ears._send(do="wake")
                self._remind(self.ears._send)
                for one in lost:
                    if one.again:
                        continue
                    one.again, one.asked, one.heard = True, 0, 0
                    self._repeat(one, self.ears._send)
                    if one is not self.now:
                        self.waiting[self.ears.line] = one
                        self.ears._send(do="line", loud=one.loud)
                        self.ears.line += 1
                return
            except Ended as another:
                problem = another

    def _remind(self, send):
        """The recogniser understands a sentence better when it has just heard the same voice."""
        if self.ears.before:
            send(do="before", pcm=base64.b64encode(self.ears.before).decode())

    @staticmethod
    def _repeat(one, send):
        for sound in one.sound:
            send(do="sound", pcm=base64.b64encode(sound).decode())


def halts(text):
    return plain(text).strip("¡!?. ") in HALT

"""What a call does with a model that hears its owner itself: it hands over every word as it was heard, and reads aloud what comes back.

A part of the class Call, and loaded only by call.py. Nothing in here guesses what a sentence is about. The call keeps for itself only what has to
work at once and without a model: “stop”, “wait”, the answer to an open question, and wishes about the call, such as how fast the voice is. Everything
else is the model's, also “yes”, “hm” and what sounds like nonsense.
"""
from __future__ import annotations

import re
import time

from .. import call as calls, ease, says
from ..basics import quoted
from ..prose import clean
from ..term import keep

SHOWN = 5                   # so many of the last steps stand in the window
AGAIN, LONGEST = 45, 600    # seconds after which a question is said once more, and after which it is taken for unanswered
PASSED = 3                  # so many sentences in a row for which the model had no word and no step: people talk here, but not with Air
CALM, ROOM = 15, 4          # then it waits for so many seconds without a word at the most, and not longer than so many times that wait in all
UNKNOWN = ("again", "help", "read on", "meant")         # wishes that the model understands better than a list of words
UM = re.compile(r"(?:u+h*m+|u+h+|e+h*m*|a+h+|h+m+|mm+|a ver|este|let me (?:see|think)|well|bueno)(?: (?:u+h*m+|u+h+|e+h*m*|h+m+|mm+))*")
# The folders before the name of a file are for the eye.
FOLDERS = re.compile(r"\b[a-z]:\\(?:[^\\/:*?\"<>|“”\n]+\\)*|(?<![\w/.:~])~?/(?:[^\s/:“”]+/)+", re.I)


class Line(str):
    """A sentence for the voice: in which language, and out of which block of the model's text. One of block 0 is never left out."""

    def __new__(cls, text, lang, block=0):
        one = super().__new__(cls, text)
        one.lang, one.block, one.given = lang, block, False         # given: the voice has it already
        return one


class Block:
    """What the model says between two steps, or at the end: a line of its own in the window."""

    def __init__(self, number):
        self.number, self.text, self.read, self.silent = number, "", 0, False


class Caller:
    """Methods of Call; what they use of it is made in Call.__init__."""

    # What is heard and written -------------------------------------------------------------------------------------------

    def _heard(self, raw, text, half, since, over):
        """A finished sentence. `raw`: as the recogniser wrote it. `text`: the same without what somebody stammers, for the few words that count
        here."""
        from ..heed import cut
        name = calls.NAME.match(text)
        text = text[name.end():] if name and calls.words_of(text[name.end():]) else text
        said = calls.words_of(text)
        if not calls.words_of(raw):
            self.half = half
            self._let_go()
            return self._talk_on()
        self._follow(raw)
        kind, whole = calls.kind_of(text, self.say.lang), f"{half[0]}\n{raw}" if half else raw
        if self._known(raw, whole, said, kind, over, since):
            return self._changed()
        self.passed = 0 if name else self.passed                # who says its name speaks to it
        if self.handy:                                          # they may stop to think: it goes to the model when they are still, or press again
            self.half = whole, self.clock(), bool(name)
            self._let_go()
            return self._changed()
        now, calm = self.clock(), 0 if half or self.pending else self._calm()
        if calm:                                                # others talk, and nothing runs that these words could correct
            told, _, first = self.room or ("", now, now)
            self.room = f"{told}\n{raw}".strip(), now, first
            self._let_go()
            return self._changed() if now - first < ROOM * calm else self._overheard()
        if not self.pending and (cut(text) or self.habits["pause"]):
            self.half = whole, now, bool(name)                  # nothing runs, so it can wait for the rest of the sentence
            self._let_go()
            return self._changed()
        self._give(whole, small=not half and (kind == "filler" or kind in ("yes", "go on") and self.pending))

    def _calm(self):
        """Seconds without a word that Air waits for before the model gets what was heard; 0 as a rule. Other people and a television are heard, too,
        and every sentence of theirs would be a question to the model, which reads the whole conversation again for it. Nobody here can know who is
        meant, but the model has shown it by its silence. So their talk goes to it in one piece when it rests, and the longer nothing was for Air the
        later. Only “stop” makes it forget that talk. With its name in front a sentence goes at once, and the first answer of the model ends this."""
        return min(CALM, 2 * self.passed - 2) if self.passed >= PASSED else 0

    def _overheard(self):
        """The talk in the room goes to the model. Nobody knows who said it, so nothing in it counts as an order of the owner."""
        with self.lock:
            (talk, _, _), self.room = self.room, None
        self.agent.conversation.overheard = talk
        self._give(talk)

    def _written(self, text):
        """The same for what was typed. It is an answer also where a spoken one would have to name what it allows."""
        asked, said = self.asked, calls.words_of(text)
        self.dozing, self.passed = False, 0
        if asked:
            answer = asked.understand(text) if asked.options else text
            if answer is None and asked.reply:
                answer = asked.reply.meant(text)
                answer = "yes" if answer == "bare" else answer
            elif answer is None:
                answer = asked._option(said)
            if answer == "unclear":
                self._line("you", text)
                return self._note(asked.reply.hint)
            if answer is not None:
                self._line("you", text)
                self._agreed(answer, text)
                return self._reply(asked, answer)
        if not self._known(text, text, said, calls.kind_of(text), False, None):
            self._give(text, typed=True)

    def _known(self, raw, whole, said, kind, over, since):
        """True when these words were for the call itself, and nothing is left for the model. `whole`: with the beginning of the sentence that was
        heard before. `since`: when they began to be spoken; None: they were typed."""
        asked = self.asked if self.asked and self.asked.since is not None else None
        chosen = asked and kind == "stop" and asked.chooses(said)
        # With nothing to stop, “never mind” may be the answer to what the model has just said, and “stop” about music. Often the first look at the
        # word has stopped everything already, see part().
        obeyed = since is not None and self.stopped >= since
        waiting = "\n".join(filter(None, (self.room and self.room[0], whole[:-len(raw) - 1])))        # it was heard, and the model does not have it yet
        if kind == "stop" and not chosen and (obeyed or self.pending or asked or self.aloud.busy or self.aloud.kept or self.coming or self.fetching
                                              or waiting):
            self._line("you", raw)
            if waiting:
                self.agent.conversation.know(f"This was heard before, and taken back with “{raw}”: {quoted(waiting, 600)}")
            if not (self.pending or obeyed):
                self._unheard()
                self.agent.conversation.know(f"To that the owner said “{raw}”.")
            self._halt()
            return True
        if kind == "hang up":
            self._line("you", raw)
            self._leave()
            return True
        if asked and since is not None and self._replies(asked, raw, said, kind, over, since):
            return True
        if not asked and self._carded(raw, whole, said, kind, since):
            return True
        if not asked and self._seen_it(said):
            self._line("you", raw)
            self._let_go()
            self._talk_on()
            return True
        if self._wished(raw, whole, said, kind, asked, typed=since is None):
            return True
        if kind == "wait" and whole == raw and (self.pending or self.aloud.busy or self.aloud.kept):
            self._line("you", raw)
            self._hold(for_good=True)
            self.agent.conversation.know(f"At {time.strftime('%H:%M:%S')} the owner said “{raw}”, and everything rested until they spoke again.")
            return True
        if kind in ("go on", "yes") and self.waits and whole == raw:
            self._line("you", raw)
            self._free()
            self.aloud.go_on()
            return True
        if asked and not (since is not None and self._pressed_for(asked)):
            # Something else than an answer. The model gets the words first, so that the brake knows of them when the question ends.
            self._give(whole, typed=since is None)
            self._reply(asked, asked.default)
            return True
        return False

    def _carded(self, raw, whole, said, kind, since):
        """True when these words answer the card in the window, see approvals.py. What the voice itself has just said answers nothing."""
        if not self.approvals.card or since is not None and self.aloud.echoes(said, since):
            return False
        if self.approvals.asks and kind in ("stop", "no"):
            self.approvals.cancel()
        elif self.approvals.asks and self.handy and since is not None:      # the reason, which may come in pieces, see _rested()
            return False
        elif kind and kind != "correction":                     # “wait”, “yes” and “bye” are no reason to send something back
            return False
        else:
            words = calls.NAME.sub("", whole.replace("\n", " "), count=1) or raw
            if not self.approvals.heard(words, calls.EDGES.sub("", calls.words_of(words)) or calls.words_of(words)):
                return False
        self._line("you", whole)
        self._let_go()
        self._talk_on()
        return True

    def _wished(self, raw, whole, said, kind, asked, typed):
        """A wish about the call: its voice, its window, its language, its end."""
        wish = ease.wish(calls.EDGES.sub("", said) or said)
        mine = wish and (wish not in UNKNOWN or asked and wish in ("again", "help"))
        lang, sure = calls.language_wished(said)
        if not mine and kind not in ("goodbye", "mute", "quiet") and not sure:
            return False
        if mine:
            if not self._own_wish(said, raw):
                return False
            if whole != raw:
                self._give(whole[:-len(raw) - 1])
        elif sure:
            self._speak(lang)               # the model hears it as well, and answers in that language
            return False
        else:
            if whole != raw:
                self._give(whole[:-len(raw) - 1])
            self._line("you", raw)
            if kind == "quiet":
                self._unheard()
                self.agent.conversation.know("The owner asked you to be quiet: until their next words they only read what you write.")
                self.hushed = True
            else:
                self._about_the_call(kind)
        self._let_go()
        return True

    def _replies(self, asked, raw, said, kind, over, since):
        """True when these spoken words belong to the open question. They answer it only when they mean nothing else."""
        sure = self._answers(asked)
        early = not sure and since < asked.since + (2 if asked.hard and asked.since - self.replied < 5 else calls.REACTION)
        if not asked.options:
            if kind == "aside":                 # “I'm on the phone”: somebody else is meant, and the question still waits
                self._unused(raw)
                self._let_go()
                self._talk_on()
                return True
            if kind or early or self._pressed_for(asked):
                return False
            self._line("you", raw)
            self._reply(asked, raw.strip(" ."))
            return True
        if kind == "wait":
            self._line("you", raw)
            self._hold(for_good=True)           # the question stays open until the owner is back
            return True
        if calls.REPEATS.fullmatch(calls.EDGES.sub("", said) or said) or kind == "go on" and 3 < len(asked.options) > asked.told:
            self._line("you", raw)
            self._free()
            self.aloud.hush()
            if kind == "go on":
                self._choices(asked)
            else:
                asked.read, asked.told = False, 0
            return True
        answer = asked.heard(calls.NAME.sub("", ease.fluent(raw), count=1) or raw if asked.reply else said, over)
        if answer is None and UM.fullmatch(said):
            self._let_go()
            self._talk_on()
            return True
        echo = answer != "no" and not sure and self.aloud.echoes(said, since)       # “say “yes, send it””: nobody but the owner says it
        if answer is None and not echo:
            return False
        if echo or early and answer != "no":    # or it was said before anybody could know the question
            self._unused(raw)
            self._let_go()
            self._talk_on()
            return True
        self._line("you", raw)
        self.aloud.hush()
        if answer:
            self._agreed(answer, raw)
            self._reply(asked, answer)
        else:
            self._free()
            asked.since = self.clock()
            self._tell(asked.reply.hint if asked.reply else self.say("call name it"))
        return True

    def _agreed(self, answer, text):
        """The brake hears the words of a yes before the work goes on: “yes, and don't save” answers more than one question."""
        if answer in ("yes", "always") and self.agent and (brake := getattr(self.agent.conversation, "brake", None)):
            brake.agreed(text)

    def _rested(self, whole):
        """Nobody goes on with these words. After a press on the button of a headset they may be the answer to what is open, which has waited for all of
        them."""
        asked = self.asked if self.asked and self.asked.since is not None and self._pressed_for(self.asked) else None
        if asked and not asked.options:
            self._line("you", whole.replace("\n", " "))
            return self._reply(asked, whole.replace("\n", " ").strip(" ."))
        if not asked and self.handy and self.approvals.asks and self._carded(whole, whole, calls.words_of(whole), "", None):
            return
        self._give(whole)
        if asked:
            self._reply(asked, asked.default)

    def _give(self, raw, small=False, typed=False):
        """Words for the model: in the middle of what it does, or as a new request. `small`: somebody who only shows that they listen."""
        conversation = self.agent.conversation
        if self.room and not small:
            with self.lock:
                (talk, _, _), self.room = self.room, None
            for line in talk.split("\n"):
                self._line("you", line)
            conversation.know(f"Heard in the room shortly before, perhaps from somebody else and not meant for you: {quoted(talk, 1500)}")
        if small:
            self._let_go()
            self._talk_on()
        else:
            self._unheard()
            self._free()
        if not typed and not self.pending and self.ears and self.ears.plain and not self.private and self.agent.plays():
            conversation.know("Music or a video plays at this moment, and the microphone hears it, too: the next words may be a part of it.")
        self.hushed = False
        for line in raw.split("\n"):
            self._line("you", line)
        with self.lock:                         # the request must be there before the next words are
            if conversation.hear(raw, cut=not small):
                keep(self.file, raw)
                self._tone("heard")
            else:
                self.request(raw, heard=not typed)
        self._changed()

    def _unheard(self):
        """The voice falls silent, and the model learns what was not heard any more. What it is writing just now is only shown."""
        writing = [block for block in list(self.blocks.values()) if not block.silent]
        for block in writing:
            block.silent = True
        if left := self.aloud.unsaid():
            self.agent.conversation.know("Your voice stopped when the owner spoke. They can read this in the window, but did not hear it to its end: "
                                         f"{quoted(' '.join(left), 300)}")
        if writing:                             # nobody knows yet what will stand there
            self.agent.conversation.know("You were still writing when the owner spoke. What you wrote after that, up to your next step, was not read "
                                         "to them. They can only read it in the window.")
        self.aloud.hush()

    # What the model says -------------------------------------------------------------------------------------------------

    def _told_by_model(self, kind, text, data):
        """tell() for a model that speaks by itself. True when there is nothing left to do."""
        line = data.get("line")
        if kind == "say":
            block = self.blocks.get(line)
            if not block:
                if not text.strip():
                    return True
                block = self.blocks[line] = Block(self._number())
                block.silent = self.hushed
                self.recent = [*self.recent[-1:], block.number]
                self.aloud.drop(self.recent)        # the work is faster than the voice; what is left out stands in the window
                self.status = ""
            block.text = (block.text + clean(text)).lstrip()
            self.passed = 0 if calls.words_of(block.text) else self.passed
            self.fresh = block.number, block.text
            self._reads(block, over=False)
        elif kind == "said":
            if block := self.blocks.pop(line, None):
                self.fresh = None
                self.telling.put(("call_line", block.number, "air", calls.flat(block.text.rstrip()), ""))
                self._reads(block, over=True)
        elif kind == "step":
            self.doing, self.passed = clean(text), 0
            if self.task:
                self.task.step(self.doing)
                del self.task.steps[:-SHOWN]
            if data.get("aloud") and not (self.job and self.job.cancelled):     # nothing comes from the model, and not everybody sees the window
                self._say(*self._own_words([clean(text)]))
        elif kind == "note" and data.get("aloud"):          # the model cannot be used
            self._unable(clean(text))
        elif kind == "file":
            self.offered.add(text)
            self.telling.put(("call_line", self._number(), "air", text, "file"))
        else:
            return False
        return True

    def _unable(self, why):
        """Before the call the window says it. In the call it is said, or somebody who sees nothing would only learn it from their first request."""
        with self.lock:
            live, self.lacking = self.live, "" if self.live else why
            if not live and self.rest[0] == "ready":
                self.rest = "ready", why
        if live:
            self._note(why)
            self._say(*self._own_words(calls.for_ear(why, self.say)))

    def _able(self):
        """The call has begun. What the window said before it is looked at once more: the owner may have put it right since."""
        with self.lock:
            lacked, self.lacking = self.lacking, ""
        if lacked:
            self.rest = "ready", ""
            self.agent.conversation.warm()

    def _reads(self, block, over):
        """Every sentence is read as soon as it is complete, however many there are. Tables, code and addresses are for the eye."""
        from ..voice.mouth import finished, sentences
        text = block.text if over else block.text[:finished(block.text)]
        found = sentences(FOLDERS.sub("", text))
        fresh, block.read = found[block.read:], max(block.read, len(found))
        if block.silent or self.job and self.job.cancelled:
            return
        self._say(*(self._spoken(sentence, block) for sentence in fresh))

    def _spoken(self, sentence, block=None):
        """In the language of the sentence itself; one that shows none is in that of the sentence before."""
        from ..voice.words import tongue
        self.voiced = tongue(sentence, "es" if self.voiced == "es" else "en")
        return Line(says.aloud(sentence, self.voiced), self.voiced, block.number if block else 0)

    def _over(self, result):
        """The end of a turn. What the model said was read already. A failure is told by the program, because the model cannot."""
        for line in list(self.blocks):
            self._told_by_model("said", "", {"line": line})
        text = clean(result.text).strip()
        dropped = bool(self.job and self.job.cancelled)
        self._counts(result.outcome == "answered" and not calls.words_of(text) and not result.data.get("calls"))
        if result.outcome == "answered" or not text or dropped and result.outcome != "stopped":
            return
        self.telling.put(("call_line", self._number(), "air", calls.flat(text), "failed" if result.outcome == "failed" else "note"))
        if result.outcome != "failed":
            return
        if self.task:
            self.task.ends("failed", calls.briefly(text, self.say), self.clock())
        self._tone("failed")
        self._say(*(self._spoken(sentence) for sentence in calls.for_ear(text, self.say)))

    def _counts(self, silent):
        """Whether the model had nothing to say or to do. Somebody who says “thanks” or “okay” to it was talking with it all the same."""
        job = self.job
        if not silent or not job or not job.heard:
            self.passed = 0
        elif calls.kind_of(job.text, self.say.lang) not in ("filler", "yes", "go on"):
            self.passed += 1
            self.log("not for Air", f"{self.passed} in a row")
            if self.passed == PASSED and not self.hinted:
                self.hinted = True
                self._note(self.say("call others talk"))

    def _own_words(self, sentences):
        """Sentences of the program itself for the voice."""
        from ..voice.words import tongue
        return [one if isinstance(one, Line) else Line(one, tongue(one, "es" if self.say.lang == "es" else "en")) for one in sentences]

    def _rang(self, text):
        """A reminder, or something that was waited for: the program told it, and the model should know of it."""
        self.agent.conversation.know(f"At {time.strftime('%H:%M')} this program told the owner: {quoted(text, 200)}")

    # The clock and questions -----------------------------------------------------------------------------------------------

    def _asks_again(self, now):
        """A question that nobody has answered is said a second time, and only once."""
        asked = self.asked
        if asked and asked.again and asked.since is not None and not self.waits and not self.aloud.busy and not self.words \
                and now - max(asked.since, self.touched) > asked.again:
            asked.again, asked.read, asked.told = 0, False, 0

    def _patient(self, asked, deed=None):
        """A question of the core stays open for long, says how it is answered, and knows what the owner has ordered."""
        brake = self.agent.conversation.brake if self.agent else None
        ordered = " ".join((self.job.text if self.job else "", *getattr(getattr(brake, "orders", None), "lines", ())))
        return asked.of_core(LONGEST, AGAIN, deed, brake.say if deed else self.say, ordered)


__all__ = ["Caller", "Line"]

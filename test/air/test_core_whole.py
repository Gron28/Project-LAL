"""A whole call with a model that hears its owner itself: from the words out of the recogniser to a real process that speaks like Claude Code, over
our real server for tools, to the pretend desk and back to the voice. Ears, voice, window and desk are pretend, and there is no model anywhere."""
import http.server
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pretend import Mail, Notes, Paint                              # noqa: E402
from test_call import Base, Ears, Mouth, Window                     # noqa: E402
from test_core_local import Served                                  # noqa: E402
from air import call as call_module, ease                           # noqa: E402
from air.agent import Agent                                         # noqa: E402
from air.brain import Brain                                         # noqa: E402
from air.basics import Trouble                                      # noqa: E402
from air.call import Aloud, Call, Halt                              # noqa: E402
from air.core.caller import Line                                    # noqa: E402
from air.core.device import Device                                  # noqa: E402
from air.core.talk import ClaudeTalk, make_talk                     # noqa: E402
from air.heed import cut                                            # noqa: E402
from air.speech import Speech                                        # noqa: E402
from air.voice.follow import Heard                                  # noqa: E402

HERE = Path(__file__).resolve().parent
UNKNOWN = "again", "help", "read on", "meant"               # wishes that are the model's to understand


class SignedIn:
    """What the rest of the program knows of Claude: that it is chosen. The talk alone asks it something."""
    signed, closed = True, False

    def __init__(self, name="haiku"):
        self.name, self.called, self.used = name, f"Claude {name.capitalize()}", {}

    def problem(self):
        return ""

    def close(self):
        self.closed = True

    @staticmethod
    def _hidden():
        return {}

    def __getattr__(self, name):
        raise AssertionError(f"Claude was asked past the talk: {name}")


class Whole(Base):
    LANG, PROGRAMS = "en", (Paint, Notes)

    def setUp(self):
        super().setUp()
        self.stop, self.talks, self.spoke = Halt(), [], []
        self.record, self.plan = self.home / "record.jsonl", self.home / "plan.json"
        patch = mock.patch.dict(os.environ, {"PRETEND_CLAUDE": str(self.plan)})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(lambda: [talk.close() for talk in self.talks])

    def begin(self, *turns, slow=False, **plan):
        """A call with the real agent. `turns` and `plan`: what the process does, see pretend_claude.py. `slow`: a sentence
        lasts until mouth.next()."""
        if not hasattr(self, "desk"):
            self.sit_down()
        self.plans(turns=list(turns), **plan)
        self.mouth, self.made = Mouth(slow), []

        def make_ears(lang, stop):
            self.made.append(Ears(lang, stop))
            return self.made[-1]
        with mock.patch.object(call_module.cli, "usual", lambda *_: Speech(lang=self.LANG)):
            self.call = Call(self.store, self.stop, self.desk, make_ears, self.clock)
        brain = Brain()
        brain.online = SignedIn()
        self.agent = Agent(self.call, self.store, self.stop, desktop=self.desk, brain=brain)
        self.agent.at_terminal = False
        self.agent.mouth = lambda lang: (self.spoke.append(lang), self.mouth)[1]
        self.agent.hush = lambda: self.mouth.hush()
        self.agent.conversation.make = self.talk_to
        self.start()
        self.until(lambda: self.notes("started"), why="the process never started")

    def plans(self, **plan):
        """What every program does that is started from now on."""
        self.plan.write_text(json.dumps({"record": str(self.record), "persists": True, **plan}), encoding="utf-8")

    def sit_down(self):
        self.desk = Window(*self.PROGRAMS)
        self.desk.speed = 50.0

    def talk_to(self, *given, model="", brain=None, **more):
        self.talks.append(make_talk(*given, model=model, brain=brain, **more) if brain else
                          ClaudeTalk(*given, model=model, **more, program=[sys.executable, str(HERE / "pretend_claude.py")]))
        return self.talks[-1]

    # What reached the other side
    def notes(self, kind=None):
        try:
            lines = self.record.read_text(encoding="utf-8").splitlines(keepends=True)
        except OSError:
            return []
        found = [json.loads(line) for line in lines if line.endswith("\n")]
        return [one for one in found if kind in (None, one["kind"])]

    def given(self):
        """What the model got from the owner, line by line, without the facts of the program."""
        return [line for one in self.notes("user") for content in one["content"] if not content.startswith("<air>") for line in content.split("\n")]

    def facts(self):
        return "\n".join(content for one in self.notes("user") for content in one["content"] if content.startswith("<air>"))

    def answers(self):
        """What the tools answered, as the model reads it."""
        return ["\n".join(one["texts"]) for one in self.notes("answer")]

    # What the owner does and gets
    def hear(self, *texts, seconds=8):
        """Somebody says it, and the model has it."""
        for text in texts:
            self.ears.say(text)
        self.until(lambda: texts[-1] in self.given(), seconds, why=f"the model never got “{texts[-1]}”, only {self.given()[-3:]}")

    def says(self, *sentences, seconds=8):
        self.until(lambda: all(one in self.mouth.said for one in sentences), seconds)

    def quiet(self):
        """The voice has said all that it has to say. It has a thread of its own, so the end of the work is not its end."""
        self.until(lambda: not self.call.aloud.busy, why=f"the voice never ended, now {self.call.aloud.now!r}")

    def reads_on(self, to=""):
        """The slow voice goes on until it begins with this sentence, or to its end."""
        def there():
            now = self.call.aloud.now
            if now == to if to else not self.call.aloud.busy:
                return True
            if now and self.mouth.now == now:               # it was told that it has begun, so it can end
                self.mouth.next()
            return False
        self.until(there)

    def idle(self, seconds=8):
        self.until(lambda: not self.call.pending, seconds, why="the work never ended")

    def log(self):
        return self.call.log.path.read_text(encoding="utf-8")


# What somebody could say in a call. Each of them reaches the model letter for letter, also those that code could easily take for something else.
SAID = """\
open the calendar and tell me what I have on Friday
can you hear me well?
are you still there or not?
make the second circle a bit smaller
no, the blue one beside the window
that is not what I meant
it stopped raining, so forget about the umbrella
stop the music when the song is over
wait until the page has loaded and then press the first link
don't close anything yet
what does this button do?
write to Ana that the train is late
the volume of the video is too low
say it again, but in simple words
yes, but only the first three
no idea, choose one for me
hm, maybe
how do I turn a table into a chart?
I would like a recipe with pumpkin
search for red shoes and sort them by price
quiet cafés near the station
put a star on top of the tree
the last one was better
undo that and try it with the pencil
which of these two is cheaper?
is it going to rain tomorrow?
read me the first paragraph
read the title only, please
my brother sings louder than that
it looks good now
well, that was quick
I never said that you should delete it
let's do the letter first and the pictures later
the end of the story is missing
move the window to the left half
type goodbye at the end of the letter
a mute person wrote this book
show me where the settings are
wrong folder, it is in the other one
save it as garden plan
why is everything grey?
go back to where we were
who painted this?
one more thing about the garden
thanks, and now the same for June
do it like last time
abrí el calendario y decime qué tengo el viernes
¿me escuchás bien?
hacé el segundo círculo un poco más chico
no, el azul que está al lado de la ventana
eso no es lo que quise decir
pará la música cuando termine la canción
esperá a que cargue la página y apretá el primer enlace
todavía no cierres nada
¿para qué sirve este botón?
escribile a Ana que el tren viene tarde
el volumen del video está muy bajo
decilo otra vez, con palabras simples
sí, pero solo los tres primeros
ni idea, elegí vos
¿cómo convierto una tabla en un gráfico?
quiero una receta con calabaza
buscá zapatos rojos y ordenalos por precio
poné una estrella arriba del árbol
el último estaba mejor
deshacé eso y probá con el lápiz
¿cuál de los dos es más barato?
¿mañana llueve?
leeme el primer párrafo
mi hermano canta más fuerte
ahora sí se ve bien
yo nunca dije que lo borraras
falta el final del cuento
pasá la ventana a la mitad izquierda
escribí chau al final de la carta
mostrame dónde están los ajustes
no era esa carpeta, es la otra
guardalo como plano del jardín
¿por qué está todo gris?
volvé a donde estábamos
una cosa más sobre el jardín
gracias, y ahora lo mismo para junio
hacelo como la otra vez""".splitlines()


class WordForWord(Whole):
    """What people say arrives letter for letter."""

    def kept(self, text):
        """Whether it is one of the few that the call keeps for itself: a stop, a wait, its end, or a wish about its voice."""
        name = call_module.NAME.match(text)
        said = call_module.words_of(text[name.end():] if name and call_module.words_of(text[name.end():]) else text)
        wish = ease.wish(call_module.EDGES.sub("", said) or said)
        return call_module.kind_of(said, "en") in ("stop", "hang up", "goodbye", "mute", "quiet", "wait") or wish not in ("", None, *UNKNOWN)

    def test_few_are_kept(self):
        self.assertEqual([text for text in SAID if self.kept(text)], [])

    def test_with_nothing_running(self):
        self.begin()
        told = []
        for text in SAID:
            if cut(text):
                continue
            told.append(text)
            self.ears.on[2]()
            self.ears.on[0](Heard("Something quite different", text))
            self.until(lambda: self.given()[-1:] == [text], why=f"“{text}” did not arrive: {self.given()[-2:]}")
            self.idle()
        self.assertGreater(len(told), 75)
        self.assertEqual(self.given(), told)

    def test_in_the_middle_of_the_work(self):
        self.begin([["say", "I begin."], ["wait", 60], ["say", "That was all."]])
        self.ears.say("Do something long")
        self.says("I begin.")
        told = [text for text in SAID[1::3]]
        self.assertGreater(len(told), 25)
        for text in told:
            self.ears.on[2]()
            self.ears.on[0](Heard("Something quite different", text))
        self.until(lambda: len(self.notes("user")) > len(told), 20)
        self.assertEqual(self.given(), ["Do something long", *told])
        self.assertEqual(self.call.pending, 1)          # still the same request, and nothing else waits

    def test_a_sentence_in_two_pieces(self):
        """Somebody breathes in the middle. The two pieces are one request, and neither is changed."""
        self.begin()
        self.ears.say("Open Paint and")
        self.assertEqual((self.call.pending, self.given()), (0, []))
        self.hear("draw a circle")
        self.idle()
        self.assertEqual(self.given(), ["Open Paint and", "draw a circle"])
        self.assertEqual(len(self.notes("user")), 1)
        self.ears.say("Could you do some")
        self.clock.more += 5                            # nothing more comes
        self.until(lambda: self.given()[-1] == "Could you do some")

    def test_typed(self):
        self.begin([["say", "One moment."], ["wait", 60]])
        self.call.written("Write  “stop”  in the note")
        self.says("One moment.")
        self.call.written("And in bold")
        self.until(lambda: len(self.given()) == 2)
        self.assertEqual(self.given(), ["Write  “stop”  in the note", "And in bold"])

    def test_the_model_knows_that_nobody_hears_it(self):
        self.begin(["Yes."], ["Yes, again."])
        self.call.habits.set("voice", "no")
        self.until(lambda: self.call.silent)
        self.hear("is it raining")
        self.assertIn("Your voice is off", self.facts())
        self.assertNotIn("Your voice is on again", self.facts())
        self.call.habits.set("voice", "yes")
        self.until(lambda: not self.call.silent)
        self.hear("and tomorrow")
        self.assertIn("Your voice is on again", self.facts())

    def test_what_was_drawn_goes_when_the_call_ends(self):
        self.begin(["Yes."])
        tidied = []
        with mock.patch.object(self.agent.conversation, "tidy", lambda: tidied.append(1)):
            self.call.hang_up()
            self.assertTrue(tidied)


class Voices(unittest.TestCase):
    """The queue of the voice, with one language that this computer cannot speak."""

    class Dumb:
        def say(self, text):
            raise Trouble("There is no voice for this language.")

    def heard(self, tongue, *lines):
        mouth, dumb = Mouth(), self.Dumb()
        aloud = Aloud(lambda lang="": mouth if (lang or tongue) == "en" else dumb, mouth.hush, lambda: None, lambda: self.fail("a flaw"))
        mouth.told = aloud.told
        thread = threading.Thread(target=aloud.run, daemon=True)
        thread.start()
        aloud.say(*lines)
        end = time.monotonic() + 3
        while aloud.busy and time.monotonic() < end:
            time.sleep(0.01)
        aloud.box.put(None)
        thread.join(3)
        self.assertFalse(aloud.waiting)
        return mouth.said

    def test_one_sentence_without_a_voice_does_not_silence_the_others(self):
        lines = Line("I found it.", "en", 1), Line("Se llama notas.", "es", 1), Line("Shall I open it?", "en", 1), Line("It is new.", "en", 0)
        self.assertEqual(self.heard("en", *lines), list(lines))         # the voice of the conversation says that one as well as it can
        self.assertEqual(self.heard("es", *lines), [lines[0], *lines[2:]])


class Late(unittest.TestCase):
    """The voice tells from a thread of its own what it begins to say, and that news can come after the owner has spoken."""

    def setUp(self):
        self.mouth, self.held, self.go = Mouth(slow=True), threading.Event(), threading.Event()
        self.aloud = Aloud(lambda lang="": self.mouth, self.mouth.hush, lambda: None, lambda: None)
        self.mouth.told, self.late = self.told, True
        thread = threading.Thread(target=self.aloud.run, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.go.set(), self.aloud.box.put(None), thread.join(3)))

    def told(self, sentence):
        if sentence and self.late:
            self.late = False
            self.held.set()
            self.go.wait(5)
        self.aloud.told(sentence)

    def begins_late(self):
        self.aloud.say(Line("Say it so.", "en"))
        self.assertTrue(self.held.wait(5))          # the voice says it, and nobody knows yet

    def until(self, true):
        end = time.monotonic() + 5
        while not true():
            self.assertLess(time.monotonic(), end, f"it did not happen; said {self.mouth.said}, now {self.aloud.now!r}, waits {self.aloud.waiting}")
            time.sleep(0.005)

    def test_the_same_sentence_again_after_the_owner_spoke(self):
        """The answer to every bare yes is the same sentence. The news about the first one took the second one for itself, and it was never said."""
        self.begins_late()
        self.aloud.pause()
        self.aloud.hush()
        self.aloud.say(Line("Say it so.", "en"))
        self.go.set()
        self.until(lambda: self.mouth.said == ["Say it so."] * 2 and self.mouth.now)

    def test_a_noise_while_a_sentence_begins(self):
        """It was nothing, so what was cut off is begun once more."""
        self.begins_late()
        self.aloud.pause()
        self.aloud.go_on()
        self.go.set()
        self.until(lambda: self.mouth.said == ["Say it so."] * 2 and self.aloud.now == self.mouth.now == "Say it so.")
        self.mouth.next()
        self.assertFalse(self.aloud.busy)


class Speaking(Whole):
    def test_it_speaks_while_it_works(self):
        """What it says before a tool is heard before the tool has ended, and what it says at the end only once."""
        self.begin([["call", "computer", {"actions": [{"action": "screenshot"}]}], ["say", "I look at it first. Then I tell"],
                    ["call", "computer", {"actions": [{"action": "wait", "duration": 1}]}], ["say", "I see an empty note. Shall I write in it?"]])
        self.desk.speed = 1.0
        self.hear("What is on my screen?")
        self.says("I look at it first.")
        self.assertEqual(len(self.answers()), 1)
        self.idle()
        self.quiet()
        self.assertEqual(self.mouth.said, ["I look at it first.", "Then I tell", "I see an empty note.", "Shall I write in it?"])
        self.assertEqual(self.desk.texts("air")[-2:], ["I look at it first. Then I tell", "I see an empty note. Shall I write in it?"])

    def test_a_long_answer_is_read_to_its_end(self):
        story = " ".join(f"This is sentence number {number} of the story." for number in range(1, 31))
        self.begin([["say", story]])
        self.hear("Tell me a long story")
        self.says("This is sentence number 30 of the story.")
        self.assertEqual(" ".join(self.mouth.said), story)

    def test_the_same_answer_twice(self):
        """Who asks twice hears it twice."""
        self.begin([["say", "It is four o'clock."]], [["say", "It is four o'clock."]])
        for count in (1, 2):
            self.ears.say("What time is it?")
            self.until(lambda: len(self.given()) == count)
            self.idle()
            self.quiet()
        self.assertEqual(self.mouth.said, ["It is four o'clock."] * 2)

    def test_what_is_for_the_eye_is_only_shown(self):
        text = ("It is in `C:\\Users\\Someone\\Documents\\list.txt` now.\n\n```\nfor x in y:\n    print(x)\n```\n\n"
                "| a | b |\n|---|---|\n| 1 | 2 |\n\nSee https://example.com/a/very/long?address=1 for more.")
        self.begin([["say", text]])
        self.hear("Where is it?")
        self.idle()
        self.quiet()
        said = " ".join(self.mouth.said)
        self.assertIn("list.txt", said)
        for silent in ("Someone", "Users", "print", "|", "https", "address"):
            self.assertNotIn(silent, said)
        for shown in ("Someone", "print(x)", "1  2", "address=1"):
            self.assertIn(shown, self.desk.texts("air")[-1])

    def test_each_sentence_in_its_own_language(self):
        self.begin([["say", "Good morning, this is your computer. Ahora te lo digo en español, así lo escuchás bien."]])
        self.hear("Say it in both languages")
        self.idle()
        self.quiet()
        self.assertEqual(self.spoke[-2:], ["en", "es"])

    def test_the_owner_speaks_into_it(self):
        """The voice stops at once, the model hears the words while it works, and knows what was not heard. What it says after that is read again."""
        self.begin([["say", "The first thing is a table. The second thing is a chair. The third thing is a lamp."], ["wait", 1],
                    ["call", "computer", {"actions": [{"action": "wait", "duration": 1}]}], ["say", "Only the chair, then."]], slow=True)
        self.hear("What is in the room?")
        self.says("The first thing is a table.")
        self.until(lambda: "lamp" in str(self.desk.texts("air")))
        hushed = self.mouth.hushed
        self.hear("Only the chair please")
        self.until(lambda: self.mouth.hushed > hushed)
        self.assertRegex(self.facts(), "did not hear it to its end: “The first thing is a table. The second")
        self.says("Only the chair, then.")
        self.assertNotIn("The second thing is a chair.", self.mouth.said)

    def test_the_owner_speaks_while_it_still_writes(self):
        """A real model writes for seconds. What comes after the interruption is only shown, and it must not believe that this was heard."""
        for heard in (False, True):                     # its first sentence was cut off, or was just over
            with self.subTest(heard=heard):
                self.begin([["say", "The first thing is a table. The second thing is a chair. The third thing is a lamp."],
                            ["say", "Only the chair, then."]], slow=True, pace=0.15)
                self.hear("What is in the room?")
                self.says("The first thing is a table.")
                if heard:
                    self.reads_on()
                self.hear("Only the chair please")
                self.assertNotIn("lamp", str(self.desk.texts("air")))
                self.assertEqual("did not hear it to its end: “The first thing is a table.”" in self.facts(), not heard)
                self.assertIn("still writing", self.facts())
                self.says("Only the chair, then.")
                self.assertIn("lamp", str(self.desk.texts("air")))
                self.assertEqual(self.mouth.said, ["The first thing is a table.", "Only the chair, then."])
                self.finish()
                for talk in self.talks:
                    talk.close()
                self.record.unlink()

    def test_somebody_who_only_shows_that_they_listen(self):
        """“mm-hmm” reaches the model, but no series of actions stops for it, and the voice only begins its sentence once more."""
        self.begin([["call", "computer", {"actions": [{"action": "screenshot"}]}], ["say", "First I open it. Then I write in it."],
                    ["call", "computer", {"actions": [{"action": "wait", "duration": 1}, {"action": "type", "text": "abc"}]}],
                    ["say", "Now it is there."]], slow=True)
        self.desk.speed = 1.0
        self.hear("Open the note")
        self.says("First I open it.")
        self.until(lambda: "abc" in str(self.desk.states))
        self.hear("mhm")
        self.assertEqual(len(self.answers()), 1)                            # the series was still at work
        self.reads_on(to="Then I write in it.")
        self.assertEqual(self.mouth.said, ["First I open it."] * 2 + ["Then I write in it."])
        self.until(lambda: len(self.answers()) == 2)
        self.assertIn("Sent 2 of 2: wait, type.", self.answers()[1])
        self.assertNotIn("The owner", self.answers()[1])

    def test_work_that_is_faster_than_the_voice(self):
        """Of what it said long ago nothing is read any more. The window has all of it."""
        self.begin([["say", f"Step {number} begins. It is about thing {number}."] for number in range(1, 7)], slow=True)
        self.hear("Do six things")
        self.idle()
        self.reads_on()
        self.assertEqual(self.mouth.said[0], "Step 1 begins.")
        self.assertEqual(self.mouth.said[-4:], ["Step 5 begins.", "It is about thing 5.", "Step 6 begins.", "It is about thing 6."])
        self.assertNotIn("Step 3 begins.", self.mouth.said)
        self.assertEqual(len([text for text in self.desk.texts("air") if text.startswith("Step")]), 6)

    def test_a_reminder_of_the_program_is_known_to_the_model(self):
        self.begin([["say", "Good evening."]], [["say", "Call Anna."]])
        self.hear("Good evening")
        self.idle()
        self.call.tell("note", "Reminder: call Anna", bell=True)
        self.says("Reminder:", "call Anna")
        self.hear("What was that?")
        self.says("Call Anna.")
        self.assertRegex(self.facts(), r"At \d\d:\d\d this program told the owner: “Reminder: call Anna”")

    def test_a_reminder_does_not_wait_for_the_end_of_a_story(self):
        """It would be late behind all that is still to be read aloud."""
        self.begin(slow=True)
        aloud = self.call.aloud
        aloud.say(Line("One. Two. Three. Four.", "en", 1))
        self.until(lambda: self.mouth.waiting)
        time.sleep(0.1)
        self.call.tell("note", "Reminder: drink water", bell=True)
        self.reads_on()
        self.assertEqual(self.mouth.said, ["One.", "Two.", "Reminder:", "drink water", "Three.", "Four."])

    def reminded(self):
        guide = self.agent.guide
        guide.remind("Reminder: drink water", Speech(lang="en"))
        self.assertIn("reminder", guide.shown)
        return guide

    def test_a_reminder_goes_when_the_owner_has_seen_it(self):
        self.begin([["say", "You are welcome."]])
        guide = self.reminded()
        self.ears.say("Close the reminder")
        self.until(lambda: not guide.shown)
        self.hear("Nice weather today")
        self.says("You are welcome.")
        self.assertEqual(self.given(), ["Nice weather today"], "the first words were only about the card")
        self.reminded()
        self.hear("Okay, thanks")
        self.until(lambda: not guide.shown)

    def test_other_words_leave_a_reminder(self):
        self.begin([["say", "It is sunny."]])
        guide = self.reminded()
        self.hear("Okay, what is the weather like?")
        self.says("It is sunny.")
        self.assertEqual(guide.shown, {"reminder"})
        self.agent.owner_did("closed reminder")
        self.assertFalse(guide.shown or guide.due)

    def test_the_voice_gets_one_sentence_at_a_time(self):
        """The rest can still be dropped, for example when the work is faster than the voice. A story and an answer of the call are never dropped."""
        self.begin(slow=True)
        aloud = self.call.aloud
        aloud.say(Line("One. Two. Three.", "en", 1), Line("Four.", "en", 2), Line("Five.", "en", 0), Line("Six.", "en", 3))
        self.until(lambda: self.mouth.waiting)
        time.sleep(0.2)
        self.assertEqual((self.mouth.said, [str(one) for one in self.mouth.waiting]), (["One."], ["Two."]))
        aloud.drop({3})
        self.assertEqual([str(one) for one in aloud.unsaid()], ["One.", "Two.", "Five.", "Six."])
        self.reads_on()
        self.assertEqual(self.mouth.said, ["One.", "Two.", "Five.", "Six."])

    def test_be_quiet(self):
        self.begin([["say", "Once there was a king. It goes on."], ["wait", 1], ["say", "And on."]], [["say", "Hello again."]], slow=True)
        self.hear("Tell me")
        self.says("Once there was a king.")
        self.ears.say("be quiet")
        self.idle()
        self.until(lambda: "And on." in self.desk.texts("air"))
        self.assertEqual(self.mouth.said, ["Once there was a king."])
        self.hear("What else?")
        self.says("Hello again.")
        self.assertIn("asked you to be quiet", self.facts())


class Stopping(Whole):
    def stopped(self, by):
        began = time.monotonic()
        by()
        self.until(lambda: not self.call.pending, 3, why="the work did not end")
        return time.monotonic() - began

    def test_at_once_and_nothing_after_it(self):
        """In the middle of a series: it ends, what the program sends after that is refused, and the next request is a new one."""
        self.begin([["say", "I wait."], ["call", "computer", {"actions": [{"action": "screenshot"}]}],       # without a picture nothing is sent
                    ["call", "computer", {"actions": [{"action": "wait", "duration": 30}, {"action": "type", "text": "late"}]}],
                    ["call", "computer", {"actions": [{"action": "type", "text": "later"}]}], ["say", "Written."]], [["say", "Here I am."]])
        self.desk.speed = 1.0                                               # the thirty seconds are thirty seconds
        self.hear("Write something later")
        self.says("I wait.")
        self.until(lambda: "late" in str(self.desk.states))
        self.assertTrue(self.agent.conversation.sends)
        self.assertLess(self.stopped(lambda: self.ears.say("stop")), 0.5)
        time.sleep(0.5)
        self.assertNotIn("Written.", self.desk.texts("air"))
        self.assertNotIn("late", "".join(getattr(program, "text", "") for program in self.desk.running))
        self.hear("Are you there?")
        self.says("Here I am.")
        self.assertIn("The owner stopped you", self.facts())
        self.assertEqual(self.given(), ["Write something later", "Are you there?"])

    def test_one_that_does_not_listen(self):
        """The program ignores the order to end. The owner does not notice it."""
        self.begin([["say", "I think."], ["wait", 30]], deaf=True, later={"turns": [[["say", "Something new."]]], "deaf": False})
        self.hear("Think about it")
        self.says("I think.")
        self.call.happened("stop")
        self.hear("Say it", seconds=25)
        self.says("Something new.", seconds=25)
        self.assertEqual(len(self.notes("started")), 2)

    def test_before_the_model_has_the_words(self):
        self.begin(*[[["wait", 0.5], ["say", "I delete it."]]] * 8)
        for pause in (0, 0.001, 0.003, 0.01, 0.03, 0.1):
            with self.subTest(pause):
                self.ears.say("Delete all of it")
                time.sleep(pause)
                self.assertLess(self.stopped(lambda: self.ears.say("stop")), 0.5)
                time.sleep(0.7)
                self.assertEqual(self.mouth.said, [])
        self.hear("Is everything all right?")
        self.says("I delete it.")

    def test_hanging_up_in_the_middle(self):
        self.begin([["say", "I work."], ["wait", 60]])
        self.hear("Work")
        self.says("I work.")
        self.ears.say("hang up")
        self.until(lambda: not self.call.live and self.desk.asked, 3)       # shall it be finished, or dropped?
        self.call.happened("answered", self.desk.asked["options"][1], self.desk.asked["number"])
        self.idle(3)

    def test_wait_and_go_on(self):
        """Nothing is sent as long as the owner needs, and what they said last goes on from there."""
        self.begin([["call", "computer", {"actions": [{"action": "screenshot"}]}], ["say", "I type now."], ["wait", 0.5],
                    ["call", "computer", {"actions": [{"action": "type", "text": "abc"}]}], ["say", "Look at it."]])
        self.hear("Write abc")
        self.says("I type now.")
        self.ears.say("wait")
        self.assertTrue(self.agent.conversation.held)
        time.sleep(1.5)
        self.clock.more += 550                          # somebody at the door takes nine minutes
        time.sleep(0.5)
        self.assertEqual((self.call.pending, len(self.answers())), (1, 1))
        self.ears.say("go on")
        self.says("Look at it.")
        self.assertIn("Sent 1 of 1: type.", self.answers()[1])
        self.assertEqual(self.given(), ["Write abc"])                       # neither word was for the model


class Asking(Whole):
    """A mail is about to be sent: a real press on a real button of the pretend program, and the brake that asks before it."""
    PROGRAMS = (Mail,)
    AFTER, HINT = [["say", "That is how it stands."]], "Say “yes, send it”."

    def ready(self, *turns, asks="Send the mail to Ana", hint=HINT, **more):
        self.sit_down()
        self.mail = self.desk.running[0]
        self.mail.writing, self.mail.to, self.mail.subject, self.mail.body = True, "Ana Ruiz", "Lunch", "Shall we meet at one?"
        device = Device(self.desk, self.stop)
        shot = device.look()
        element = next(e for _, e in self.desk.described(self.mail) if e.name == "Send")
        press = {"action": "left_click", "coordinate": list(shot.of_picture(*element.centre)), "target": "the button Send, for the mail to Ana Ruiz",
                 "risk": "send"}
        look = ["call", "computer", {"actions": [{"action": "screenshot"}]}]
        self.begin([look, ["call", "computer", {"actions": [press]}], *self.AFTER], *turns, **more)
        self.hear(asks)
        self.until(lambda: self.call.asked and self.call.asked.since is not None and self.mouth.said and (more.get("slow") or
                   self.mouth.said[-1] == hint), why=f"nobody was asked, only {self.mouth.said}")
        if not more.get("slow"):
            self.quiet()                        # what is said while it still speaks can be its own voice

    def test_yes_with_the_name_of_what_it_allows(self):
        self.ready()
        self.assertIn("Ana", self.desk.asked["text"])
        self.assertEqual(self.mail.sent, [])
        self.clock.more += 3
        self.ears.say("yes, send it")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)

    def test_yes_to_all_of_them(self):
        """The words for the button “Always”."""
        self.ready()
        self.assertIn("always", self.desk.asked["options"])
        self.clock.more += 3
        self.ears.say("yes to all")                                     # that alone could be a television
        self.until(lambda: self.mouth.said.count(self.HINT) == 2, why="nobody said how")
        self.quiet()
        self.assertEqual(self.mail.sent, [])
        self.clock.more += 6
        self.ears.say("yes to all of these, send them")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)
        self.assertTrue(self.agent.conversation.brake.yeses[-1].always)

    def test_a_yes_that_does_not_name_it(self):
        """The question stays open, and only the words that answer it are said."""
        self.ready()
        for count, words in enumerate(("yes, go ahead", "that's right", "do it"), 2):
            self.clock.more += 6
            before = len(self.mouth.said)
            self.ears.say(words)
            self.until(lambda: self.mouth.said.count(self.HINT) == count, why="nobody said how")
            self.quiet()
            self.assertEqual(self.mouth.said[before:], [self.HINT])
            self.assertTrue(self.call.asked)
        self.assertEqual(self.mail.sent, [])
        self.clock.more += 6
        self.ears.say("Yes, send the email to Ana, that's fine.")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)
        self.assertEqual(self.given(), ["Send the mail to Ana"])        # and none of these words went to the model

    def test_in_spanish(self):
        self.ready(asks="Mandale el mail a Ana", hint="Decí “sí, mandalo”.")
        self.assertIn("¿", self.desk.asked["text"])
        self.clock.more += 3
        self.ears.say("Sí, dale.")
        self.until(lambda: self.mouth.said.count("Decí “sí, mandalo”.") == 2)
        self.quiet()
        self.clock.more += 6
        self.ears.say("Sí, mandá el mail a Ana.")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)

    def test_its_own_voice_is_no_answer(self):
        """What it tells its owner to say would be a yes. From the loudspeaker it is none, and the question is not lost by it either."""
        self.ready(slow=True)
        self.reads_on(to=self.HINT)
        self.clock.more += 3
        for words in ("yes, send it", "Yes send it.", "send it", "yes"):
            self.ears.say(words)                                        # it begins while the voice says just that
            time.sleep(0.1)
            self.assertTrue(self.call.asked, words)
            self.until(lambda: self.call.aloud.now or not self.call.aloud.busy)
        self.assertEqual(self.mail.sent, [])
        self.assertEqual(self.given(), ["Send the mail to Ana"])
        self.reads_on()
        self.clock.more += 1
        self.ears.say("yes, send it")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)

    def test_the_button(self):
        self.ready()
        self.call.happened("answered", "yes", self.call.asked.number)
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)

    def test_at_the_button_it_waits_for_two_minutes(self):
        """The window gets the place and the time. When the ring is empty it means no, and the model is told that nobody answered."""
        with mock.patch.object(Window, "beside", True):
            self.ready()
            send = next(e for _, e in self.desk.described(self.mail) if e.name == "Send")
            self.assertEqual(self.desk.asked["near"], tuple(round(v) for v in send.box))
            self.assertGreaterEqual(self.desk.asked["seconds"], 120)
            self.clock.more += 100
            time.sleep(0.3)
            self.assertTrue(self.call.asked, "somebody who reads slowly still has time")
            self.clock.more += 60
            self.idle()
        self.assertEqual(self.mail.sent, [])
        self.assertIn("did not answer", self.answers()[1])
        self.assertNotIn("said no", self.answers()[1])

    def test_at_the_button_the_ring_knows_who_needs_longer(self):
        with mock.patch.object(Window, "beside", True):
            self.ready()
            whole = self.desk.asked["seconds"]
            self.clock.more += 60
            self.call.happened("typing")
            self.until(lambda: self.desk.left, why="the ring went on without them")
            left, of = self.desk.left[-1]
            self.assertTrue(whole - 5 < left <= whole and of == whole, (left, of, whole))
            self.ears.say("wait")
            self.until(lambda: self.desk.left[-1][0] == 0, why="the ring runs, and the question waits")
            self.clock.more += 300
            time.sleep(0.3)
            self.assertTrue(self.call.asked)

    def test_when_the_button_is_gone_the_question_stays_as_long_as_before(self):
        with mock.patch.object(Window, "beside", True):
            self.ready()
            self.call.happened("elsewhere", "", self.call.asked.number)
            self.clock.more += 300
            time.sleep(0.3)
            self.assertTrue(self.call.asked)
            self.call.happened("answered", "yes", self.call.asked.number)
            self.idle()
        self.assertEqual(len(self.mail.sent), 1)

    def test_no(self):
        self.ready()
        self.ears.say("no")
        self.idle()
        self.assertEqual(self.mail.sent, [])
        self.assertRegex(self.answers()[1], "(?i)said no|not allow|refus")

    def test_do_not_do_it(self):
        """That is a no to this question. Without one it would stop the whole work."""
        for words in ("no, don't do it", "no lo hagas"):
            with self.subTest(words):
                self.tearDownCall()
                self.ready()
                self.ears.say(words)
                self.idle()
                self.assertEqual(self.mail.sent, [])
                self.assertRegex(self.answers()[1], "(?i)said no")
                self.quiet()
                self.assertIn("That is how it stands.", self.mouth.said)

    def test_a_typed_answer(self):
        """Nobody but the owner types, so a bare yes is enough there. One that contradicts itself is not."""
        self.ready()
        self.call.written("no, yes")
        time.sleep(0.2)
        self.assertTrue(self.call.asked)
        self.assertEqual(self.mail.sent, [])
        self.call.written("yes, go ahead please")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)
        self.assertEqual(self.given(), ["Send the mail to Ana"])

    def test_other_words_are_no_answer_and_reach_the_model(self):
        """They are neither a yes nor a no: nothing is sent, and the model reads them as a message of its owner."""
        for words in ("Is that the right address?", "First add a greeting to it", "yes and also send one to Tom", "Yes, send it to Tom."):
            with self.subTest(words):
                self.tearDownCall()
                self.ready()
                self.clock.more += 3
                self.hear(words)
                self.idle()
                self.assertEqual(self.mail.sent, [])
                self.assertIn("Their words come as their own message", self.answers()[1])

    def tearDownCall(self):
        if hasattr(self, "call"):
            self.finish()
            for talk in self.talks:
                talk.close()
            self.record.unlink()
            self.stop = Halt()
            del self.call

    def test_nobody_is_there(self):
        """It is said once more after three quarters of a minute, stays open for ten, and then nothing is sent."""
        self.ready()
        question = self.mouth.said[0]
        times = self.mouth.said.count(question)
        self.clock.more += 40
        time.sleep(0.4)
        self.assertEqual(self.mouth.said.count(question), times)
        self.clock.more += 10
        self.until(lambda: self.mouth.said.count(question) == times + 1)
        self.clock.more += 300
        time.sleep(0.4)
        self.assertTrue(self.call.asked)
        self.assertEqual(self.mouth.said.count(question), times + 1)
        self.clock.more += 300
        self.idle()
        self.assertEqual(self.mail.sent, [])

    def test_the_answer_comes_late(self):
        self.ready()
        self.clock.more += 500
        self.until(lambda: self.mouth.said.count(self.HINT) == 2)       # it was said once more
        self.quiet()
        self.clock.more += 1
        self.ears.say("yes, send it")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)

    def test_stop(self):
        self.ready()
        self.ears.say("stop")
        self.idle(3)
        time.sleep(0.3)
        self.assertEqual(self.mail.sent, [])
        self.assertIsNone(self.call.asked)

    def test_a_moment_please(self):
        """“Wait” leaves the question open, and a murmur does too."""
        self.ready()
        self.ears.say("one moment")
        self.clock.more += 550
        time.sleep(0.4)
        self.assertTrue(self.call.asked)
        self.ears.say("hmm")
        time.sleep(0.2)
        self.assertTrue(self.call.asked)
        self.clock.more += 1
        self.ears.say("yes, send it")
        self.idle()
        self.assertEqual(len(self.mail.sent), 1)
        self.assertEqual(self.given(), ["Send the mail to Ana"])

    def test_what_was_it(self):
        self.ready()
        question = self.mouth.said[0]
        self.clock.more += 3
        self.ears.say("what?")
        self.until(lambda: self.mouth.said.count(question) == 2)
        self.assertTrue(self.call.asked)
        self.assertEqual(self.given(), ["Send the mail to Ana"])


class Unsaved(Whole):
    """A note is to be closed without saving. “Don't save” is neither a no nor the voice of Air itself, and nobody is asked twice."""
    PROGRAMS = (Notes,)

    def ready(self, asks):
        self.sit_down()
        self.note = self.desk.running[0]
        self.note.text, device = "The ferry leaves at a quarter past nine", Device(self.desk, self.stop)
        shot, self.note.dialog = device.look(), "closing"
        element = next(e for _, e in self.desk.described(self.note) if e.name == "Don't save")
        press = {"action": "left_click", "coordinate": list(shot.of_picture(*element.centre)), "target": "Don't save", "risk": "delete"}
        self.note.dialog = None
        act = lambda *actions: ["call", "computer", {"actions": [*actions, {"action": "screenshot"}]}]
        self.begin([act(), act({"action": "key", "text": "alt+f4"}), act(press), ["say", "It is closed."]])
        self.hear(asks)

    def test_the_order_is_enough(self):
        self.ready("Close this, and don't save it.")
        self.says("It is closed.")
        self.assertEqual((self.desk.running, self.desk.asked), ([], None))

    def answers_both(self, said):
        self.ready("Tidy up")
        self.until(lambda: self.call.asked and self.call.asked.since is not None)
        self.assertIn("May I close", self.desk.asked["text"])
        self.until(lambda: any(one.startswith("May I") for one in self.mouth.said))
        self.quiet()
        self.clock.more += 3
        self.ears.say(said)
        self.says("It is closed.")
        self.assertEqual((self.desk.running, len([one for one in self.mouth.said if one.startswith("May I")])), ([], 1))
        self.assertEqual(self.given(), ["Tidy up"], "these words were an answer, and nothing for the model")

    def test_dont_save_close_it(self):
        self.answers_both("Don't save it, just close it.")

    def test_no_do_not_save(self):
        self.answers_both("No, I said do not, do not save it.")

    def test_dont_save_to_the_question_about_the_changes(self):
        """It was taken for an echo while the question itself still said “Don't save” aloud."""
        self.ready("Close it")
        self.until(lambda: self.call.asked and self.call.asked.since is not None)
        self.assertIn("has changes that were not saved. May I throw them away?", self.desk.asked["text"])
        self.clock.more += 3
        self.ears.say("Don't save.")
        self.says("It is closed.")
        self.assertEqual(self.desk.running, [])


class Breaking(Whole):
    def test_the_program_dies_in_the_middle(self):
        """A new one goes on with the same words, and knows what was said and done before."""
        self.begin([["say", "I start with it."], ["wait", 0.3], ["crash", 3]], later={"turns": [[["say", "The list is there."]]]})
        self.hear("Make a list")
        self.says("I start with it.")
        self.says("The list is there.", seconds=20)
        self.idle()
        self.assertEqual(len(self.notes("started")), 2)
        self.assertEqual(self.given(), ["Make a list", "Make a list"])          # once to each of the two
        self.assertIn("What was said and done until now:\nAir: I start with it.", self.facts())
        self.assertFalse(self.desk.texts("air", "failed"))

    def test_words_while_it_dies(self):
        """Nothing that the owner says around a crash is lost."""
        self.begin([["say", "I start with it."], ["wait", 0.5], ["crash", 3]])
        self.hear("Make a list")
        self.says("I start with it.")
        for word in ("Apples", "Pears", "Plums", "Cherries", "Lemons"):
            self.ears.say(f"Put {word} on it")
            time.sleep(0.2)
        self.until(lambda: "Put Lemons on it" in self.given() + self.facts().split("\n"), 20)
        self.idle(20)
        got = "\n".join(self.given()) + self.facts()
        for word in ("Apples", "Pears", "Plums", "Cherries", "Lemons"):
            self.assertIn(f"Put {word} on it", got)

    def test_a_long_silence(self):
        """A model that thinks for minutes is waited for; the owner is told that it is still at it, and may stop it."""
        self.begin([["say", "I think about it."], ["wait", 2], ["say", "There it is."]])
        self.hear("Think hard")
        self.says("I think about it.")
        self.clock.more += 200
        self.says("There it is.")
        self.idle()

    def test_no_answer_because_of_the_network(self):
        """Whoever cannot see the window hears it once, in the language of the call, and the answer after it."""
        self.begin([["retry"], ["wait", 1.2], ["say", "There it is."]])
        self.talks[-1].ways["slow"] = 0.3
        self.hear("Look it up")
        self.says("No answer from Claude yet.", "There it is.")
        self.idle()
        self.assertEqual(sum("No answer from Claude" in one for one in self.mouth.said), 1, self.mouth.said)
        self.assertNotIn("I am trying again", str(self.mouth.said))             # the first try again is only shown

    def test_the_log_tells_what_happened(self):
        """After a bad call: when each sentence was heard, what became of it, every tool with its seconds, what was said and what was refused."""
        self.begin([["say", "I look."], ["call", "computer", {"actions": [{"action": "screenshot"}]}],
                    ["call", "computer", {"actions": [{"action": "fly"}]}], ["say", "There is nothing."]])
        self.hear("Look at it")
        self.idle()
        log = self.log()
        order = ["request +Look at it", "to the model +Look at it", "Air says +I look", r"tool +\d+\.\d s +computer screenshot",
                 r"tool, not done +\d+\.\d s +computer fly", "Air says +There is nothing",
                 r"turn +over after \d+\.\d s; first word after \d.* 2 tools.* 1 not done"]
        at = [re.search(rf"^\d\d:\d\d:\d\d\.\d +{line}", log, re.M) for line in order]
        self.assertTrue(all(at), log)
        self.assertEqual([one.start() for one in at], sorted(one.start() for one in at))


class Choosing(Whole):
    """Another model in the middle of a call."""

    def setUp(self):
        super().setUp()
        patch = mock.patch("air.claude.Claude", SignedIn)
        patch.start()
        self.addCleanup(patch.stop)

    def test_it_goes_on_where_the_other_one_was(self):
        self.begin([["say", "The meeting is at five."]])
        self.hear("When is the meeting?")
        self.idle()
        self.plans(turns=[[["say", "Yes, at five."]]])
        self.call._choose_model("claude sonnet")
        self.assertEqual(self.store["online_mind"], "sonnet")
        self.assertIn("Now I think with Claude Sonnet", self.call.rest[1] + str(self.desk.lines))
        first, second = self.notes("started")
        self.assertEqual((first["names"]["--model"], second["names"]["--model"]), ("haiku", "sonnet"))
        self.hear("Are you sure?")
        self.says("Yes, at five.")
        self.assertRegex(self.facts(), r"Owner: When is the meeting\?\nAir: The meeting is at five\.")

    def test_a_model_on_this_computer_and_back(self):
        """It hears every word itself and has the same tools as Claude, and knows what was said before it came."""
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Served)
        server.name, server.ollama, server.able, server.bodies = "pretend-qwen3:4b", True, ["completion", "vision", "tools"], []
        server.no_tools, server.slow = False, threading.Event()
        act = lambda **what: ("computer", {"actions": [what]})
        server.turns = ["", [act(action="screenshot")], ["I press it.", act(action="key", text="a")], "Pressed."]       # the first: into the memory
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.begin([["say", "The meeting is at five."]])
        self.hear("When is the meeting?")
        self.idle()
        self.agent.brain.settings.url, self.agent.brain.port = f"http://127.0.0.1:{server.server_port}", server.server_port
        self.call._choose_model("near pretend-qwen3:4b")
        self.assertEqual((self.store["online_mind"], self.store["mind"]), ("", "pretend-qwen3:4b"))
        self.assertIn("Now I think with pretend-qwen3:4b.", self.call.rest[1] + str(self.desk.lines))
        self.ears.say("Press a, please")
        self.says("Pressed.")
        self.idle()
        loaded, first, _, last = server.bodies
        self.assertEqual((loaded["model"], loaded["options"]["num_ctx"]), ("pretend-qwen3:4b", 16384))
        self.assertRegex(first["messages"][1]["content"], r"(?s)Owner: When is the meeting\?\nAir: The meeting is at five\..*Press a, please")
        self.assertLessEqual({"computer", "this_call"}, {tool["function"]["name"] for tool in first["tools"]})
        self.assertIn("Sent 1 of 1: key.", [message["content"] for message in last["messages"] if message["role"] == "tool"][-1])
        self.plans(turns=[[["say", "Here I am."]]])
        self.call._choose_model("claude opus")
        self.assertEqual((self.store["online_mind"], self.notes("started")[-1]["names"]["--model"]), ("opus", "opus"))
        self.assertEqual(server.bodies[-1]["keep_alive"], 0, "the memory is free again")
        self.hear("Are you there?")
        self.says("Here I am.")

    def test_one_that_cannot_be_used_is_not_taken(self):
        """The owner hears one plain sentence when they choose it, and not silence at their next words."""
        self.begin()
        self.hear("Hello")
        self.idle()
        self.plans(auth=False)
        self.call._choose_model("claude sonnet")
        self.until(lambda: "is not signed in" in str(self.desk.lines))
        self.assertIn("I stay with Claude Haiku", str(self.desk.lines))
        self.assertEqual((self.agent.brain.online.name, self.store["online_mind"]), ("haiku", "sonnet"))       # what it is until they choose
        self.plans()
        self.hear("Are you there?")
        self.says("Are you there?")
        self.assertEqual(self.notes("started")[-1]["names"]["--model"], "haiku")

    def test_in_the_middle_of_the_work(self):
        """What runs is finished by the one that began it."""
        self.begin([["say", "I begin."], ["wait", 1], ["say", "The first one says this."]])
        self.hear("Do something")
        self.says("I begin.")
        self.plans(turns=[[["say", "The second one says this."]]])
        self.call._choose_model("claude sonnet")
        self.says("The first one says this.")
        self.idle()
        self.hear("And now?")
        self.says("The second one says this.")

    def signed_out(self, start=None):
        """A call with a Claude Code in which nobody is signed in."""
        before, self.until = self.until, lambda true, seconds=8, why="": None if "never started" in why else before(true, seconds, why)
        with mock.patch.object(self, "start", start or self.start):
            self.begin([["error", "authentication_failed", "Not logged in · Please run /login"]], auth=False)
        self.until = before

    def test_not_signed_in_before_the_call(self):
        """The window says it while the owner still looks at it, and the voice says it when the call begins."""
        begin = self.start
        self.signed_out(lambda: begin(False))
        self.until(lambda: self.desk.state == "ready" and "is not signed in" in self.desk.states[-1][1], why=str(self.desk.states[-3:]))
        self.assertEqual(self.mouth.said, [])
        self.desk.on_call("begin")
        self.says("Claude Code isn't signed in with a Claude plan.")
        self.assertIn("is not signed in", str(self.desk.lines))

    def test_signed_in_between_the_window_and_the_call(self):
        begin = self.start
        self.signed_out(lambda: begin(False))
        self.until(lambda: "is not signed in" in str(self.desk.states[-1:]))
        self.plans(turns=[[["say", "Here I am."]]])
        self.desk.on_call("begin")
        self.until(lambda: self.ears.on)
        self.hear("Are you there?")
        self.says("Here I am.")
        self.assertNotIn("signed in", str(self.mouth.said) + str(self.desk.lines))

    def test_not_signed_in_at_the_first_request(self):
        """It is said aloud, and after signing in the next words are answered without starting anything anew."""
        self.signed_out()
        self.says("Claude Code isn't signed in with a Claude plan.")
        self.mouth.said.clear()
        self.hear("Hello")
        self.says("Claude Code isn't signed in with a Claude plan.", "Open a terminal, write claude, and sign in.")
        self.idle()
        self.until(lambda: "failed" in [kind for _, _, kind in self.desk.lines.values()], why=str(self.desk.lines))     # another thread shows it
        self.plans(turns=[[["say", "Here I am."]]])
        self.hear("Are you there?")
        self.says("Here I am.")

    def test_claude_is_not_installed(self):
        before, self.until = self.until, lambda true, seconds=8, why="": None if "never started" in why else before(true, seconds, why)
        real = self.talk_to
        self.talk_to = lambda *given, **more: self.without(real(*given, **more))
        self.begin()
        self.until = before
        self.says("Claude Code isn't installed on this computer, and Claude thinks for me through it.")
        self.mouth.said.clear()
        self.ears.say("Hello")
        self.says("Claude Code isn't installed on this computer, and Claude thinks for me through it.")

    @staticmethod
    def without(talk):
        talk.claude.given = [""]            # what program() of claude.py returns then
        return talk


if __name__ == "__main__":
    unittest.main()

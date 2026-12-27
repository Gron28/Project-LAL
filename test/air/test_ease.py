"""A call for somebody who has only their voice, only their eyes, only a keyboard, or little time to answer. With the pretend call of test_call.py."""
from pathlib import Path
import re
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_call import Base, Ears, Helper, Lacking, Mouth  # noqa: E402
from air import ease, shortcut  # noqa: E402
from air.basics import Result  # noqa: E402
from air.call import EDGES, Asked, words_of  # noqa: E402
from air.heed import cut  # noqa: E402
from air.speech import CALL, SENTENCES, Speech  # noqa: E402

LISTED = tuple("Report,Letter,Budget,Notes,Photo,Song,Film".split(","))


def wish(text):
    return ease.wish(EDGES.sub("", words_of(text)))


class Words(unittest.TestCase):
    def test_wishes_about_the_call(self):
        for name, said in {
                "again": "What?|say that again|please repeat that|I didn't hear you|¿Qué?|repetí|no te entendí",
                "help": "What can I say?|what are my options|¿qué puedo decir?",
                "speak slower": "talk slower, please|speak a bit more slowly|you speak too fast|hablá más despacio",
                "speak faster": "speak faster|hablá más rápido", "speak louder": "speak up|I can't hear you|no te escucho",
                "more time": "give me more time to speak|don't interrupt me|let me finish|dame más tiempo para hablar|no me cortes",
                "less time": "don't wait so long|no esperes tanto", "read on": "read on|read the rest|seguí leyendo",
                "voice off": "stop reading aloud|only write|solo escribí", "voice on": "talk again|podés hablar",
                "sound on": "make a sound while you think|hacé un sonido mientras pensás", "sound off": "no thinking sounds|stop beeping",
                "headset on": "use my earbuds|use my earbuds' microphone|please listen through my headphones|usá los auriculares",
                "headset off": "use the laptop's microphone|switch to the computer mic|usá el micrófono de la compu",
                "opens on": "start by yourself when I log in|open when I turn on the computer|abrite cuando prendo la compu",
                "opens off": "don't start by yourself|no te abras más sola", "larger": "make your letters bigger|agrandá tus letras",
                "doze": "stay quiet until I call you", "meant": "that was for you|era para vos"}.items():
            for text in said.split("|"):
                with self.subTest(text):
                    self.assertEqual(wish(text), name)

    def test_requests_are_none_of_them(self):
        for text in ("make the text bigger|read it|read this page|turn on the sound|start Word when I log in|make it bigger|give me more details|"
                     "play a sound|read it to me|open the log file|repeat the song|open when ready|cómo estás|listen|make the letters larger").split("|"):
            with self.subTest(text):
                self.assertEqual(wish(text), "")

    def test_who_stutters_is_understood(self):
        for said, meant in {"s-s-stop": "stop", "St st stop": "stop", "y-y-yes": "yes", "o-o-open Paint": "open Paint", "o… open it": "open it",
                            "p-p-pará": "pará", "ab-abrí el Paint": "abrí el Paint", "write to to Tom": "write to Tom"}.items():
            self.assertEqual(ease.fluent(said), meant)
        for text in "re-read it|bye-bye|e-mail Ana|co-coordinate|give it to Tom|a to-do list|10-100|no no no|I I I want".split("|"):
            self.assertEqual(ease.fluent(text), text)

    def test_ordinary_words_answer(self):
        ask = lambda options, default="": Asked("What now?", options, default)
        for options, answers in (
                (("yes", "no"), {"yes go on": "yes", "no, leave it": "no", "leave it": "no", "never mind": "no"}),
                (("save", "don't save", "cancel"), {"the second one": "don't save", "don't save": "don't save", "no, leave it": "cancel", "none": "cancel",
                                                    "the last one": "cancel", "number two": "don't save"}),
                (LISTED, {"seven": "Film", "the seventh": "Film", "number 5": "Photo", "the letter": "Letter", "no": None, "leave it": None})):
            for said, meant in answers.items():
                with self.subTest(said, options=options):
                    self.assertEqual(ask(options).heard(words_of(said)), meant)

    def test_the_answers_are_read_aloud_with_numbers_when_there_are_many(self):
        say = Speech(lang="en")
        self.assertEqual(Asked("Now?", ("save", "don't save", "cancel"), "").aloud(say), ["save, don't save or cancel?"])
        self.assertEqual(Asked("Now?", ("yes", "no"), "").aloud(say), [])
        many = Asked("Which?", LISTED, "")
        self.assertEqual(many.aloud(say)[0::5], ["Number 1, Report.", "There are 2 more. Ask me to read on."])
        self.assertEqual(many.aloud(say, 5), ["Number 6, Song.", "Number 7, Film."])

    def test_every_sentence_of_it_is_there_in_both_languages_and_none_would_end_something(self):
        from air.call import kind_of
        for name, pair in SENTENCES.items():
            if re.match(r"call (?:or|choice|more|pick|any|help|read|waits|slower|faster|voice|sound|doz|awake|opens|shut|answer$)", name):
                self.assertEqual(len(pair), 2)
                for lang, text in zip(("en", "es"), pair):
                    self.assertNotIn(kind_of(text, lang), ("stop", "hang up", "mute"), text)
        self.assertEqual(len(CALL["instead"]), 2)


class Kept(unittest.TestCase):
    def test_a_damaged_file_and_odd_values_do_no_harm(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "call.json"
            for text in ("{", "[]", '{"opens": "always", "pause": 1e999, "speed": 99, "voice": 3, "other": 1}', '{"speed": true}'):
                path.write_text(text, encoding="utf-8")
                kept = ease.Habits(Path(folder))
                self.assertEqual((kept["opens"], kept["pause"], kept["voice"]), ("no", 0.0, "yes"))
                self.assertLessEqual(kept["speed"], ease.FAST)
            kept.set("opens", "yes")
            self.assertEqual(ease.Habits(Path(folder))["opens"], "yes")

    def test_how_loud_and_with_which_voice(self):
        with tempfile.TemporaryDirectory() as folder:
            path, usual = Path(folder) / "call.json", (100, "", "")
            of = lambda kept: (kept["loud"], kept["voice en"], kept["voice es"])
            self.assertEqual(of(ease.Habits(Path(folder))), usual)
            for text, holds in (('{"loud": 3}', (10, "", "")), ('{"loud": 1000}', usual), ('{"loud": "50"}', usual), ('{"loud": false}', usual),
                                ('{"loud": 55.7}', (55, "", "")), ('{"voice en": 7, "voice es": ["a"]}', usual),
                                ('{"voice en": "system A\\n2 B", "voice es": "' + "x" * 121 + '"}', usual),
                                ('{"voice en": "system Señora", "voice es": "' + "x" * 120 + '"}', (100, "system Señora", "x" * 120))):
                path.write_text(text.replace("{", '{"standard": 1, ', 1), encoding="utf-8")
                self.assertEqual(of(ease.Habits(Path(folder))), holds, text)
            kept = ease.Habits(Path(folder))
            self.assertEqual((kept.add("loud", 10), kept.add("loud", -15), kept["loud"]), (False, True, 85))
            kept.set("voice es", "system Microsoft Pablo")
            self.assertEqual(of(ease.Habits(Path(folder))), (85, "system Señora", "system Microsoft Pablo"))

    def test_a_voice_of_the_system_gives_way_once_to_those_of_air(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "call.json"
            path.write_text('{"voice": "yes", "speed": 2, "loud": 60, "voice en": "system Microsoft David Desktop", "voice es": "better 3"}', encoding="utf-8")
            of = lambda kept: [kept[key] for key in ("speed", "loud", "voice en", "voice es")]
            self.assertEqual(of(ease.Habits(Path(folder))), [2, 60, "", "better 3"], "the rest stays as its owner wants it")
            ease.Habits(Path(folder)).set("voice en", "system Microsoft David Desktop")
            self.assertEqual(of(ease.Habits(Path(folder))), [2, 60, "system Microsoft David Desktop", "better 3"], "chosen again, it stays")

    def test_a_look_is_kept_as_the_window_tells_it(self):
        with tempfile.TemporaryDirectory() as folder:
            kept = ease.Habits(Path(folder))
            self.assertEqual(kept.look, [55, .88, 97, .585, 0, 1, .35, 1])                      # what the window shows by itself, see taste.cs
            kept.wear("212 0.1 220 0.3 0.5 1.6 0 9")
            self.assertEqual(kept.look, [212, .1, 220, .3, .5, 1.6, 0, 1.4])
            for told in ("", "1 2 3", "a b c d e f g h", "nan 1 1 1 1 1 1 1", "1 1 1 1 1 1 1 inf"):
                kept.wear(told)
            self.assertEqual(ease.Habits(Path(folder)).look, [212, .1, 220, .3, .5, 1.6, 0, 1.4])
            self.assertEqual(kept["voice"], "yes")

    def test_the_sounds_are_short_and_quiet(self):
        for name in ease.TONES:
            samples = ease.sound(name)
            loud = name == "reminder"           # it is there to be heard
            self.assertLess(len(samples) / ease.RATE, 1.6 if loud else 0.3)
            self.assertLess(max(samples), 32767 * (0.21 if loud else 0.1))
            self.assertEqual(ease.as_file(samples)[:4], b"RIFF")


class Login(unittest.TestCase):
    def test_the_entry_comes_and_goes(self):
        with tempfile.TemporaryDirectory() as folder:
            shortcut.at_login(True, folder)
            entry = next(Path(folder).iterdir())
            if sys.platform == "win32":
                self.assertIn(f"-X {shortcut.LOGIN} ", shortcut._read(entry)["arguments"])
                self.assertTrue(shortcut._read(entry)["arguments"].endswith("call"))
            shortcut.at_login(False, folder)
            self.assertEqual(list(Path(folder).iterdir()), [])
            shortcut.at_login(False, folder)

    def test_on_linux(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(shortcut.sys, "platform", "linux"):
            shortcut.at_login(True, folder)
            self.assertIn(f'"-X" "{shortcut.LOGIN}"', (Path(folder) / "lal-air.desktop").read_text(encoding="utf-8"))
            shortcut.at_login(False, folder)
            self.assertEqual(list(Path(folder).iterdir()), [])


class Case(Base):
    def make(self, *given, **how):
        super().make(*given, **how)
        self.played = []
        self.call.tones = self.played.append

    def notes(self):
        return self.desk.texts("air", "note")

    def settle(self, seconds=0.12):
        time.sleep(seconds)


class Voice(Case):
    """Nothing but a voice."""

    def test_these_work_while_it_speaks_and_while_it_works(self):
        self.make(Helper.operate)
        self.busy()
        quick = mock.Mock()
        quick.wished.return_value, self.agent.part = Result("done", "Volume 60 %."), lambda name: quick
        self.ears.say("louder")
        self.until(lambda: "Volume 60 %." in self.notes())
        self.ears.say("give me more time to speak")
        self.until(lambda: self.call.habits["pause"] == ease.STEP)
        self.assertEqual((self.agent.asked, self.call.pending, self.agent.running), (["draw a circle in Paint"], 1, "core"))
        self.ears.say("s-s-stop")
        self.until(lambda: not self.call.pending)

    def test_slower_is_about_the_voice_or_about_the_work(self):
        self.make(Helper.operate)
        self.speed = 0
        self.mouth.pace = lambda speed: setattr(self, "speed", speed)
        self.busy()
        self.ears.say("slower")
        self.until(lambda: self.agent.conversation.words == ["slower"])
        self.ears.say("speak slower")
        self.until(lambda: self.speed == -1)

    def test_a_voice_without_a_pace_says_so(self):
        self.make()
        self.ears.say("speak slower")
        self.until(lambda: any("cannot change how fast" in note for note in self.notes()))

    def test_leave_it_answers_a_question_and_does_not_end_the_work(self):
        answers = []

        def work(helper, _):
            helper.running = "operate"
            answers.append(helper.call.ask("Shall I save it?", ("save", "don't save", "cancel"), "cancel"))
            answers.append(helper.call.ask("Which one?", LISTED, "Report"))
        self.make(work)
        self.ears.say("write it down for the baker")
        self.until(lambda: self.desk.asked)
        self.until(lambda: "save, don't save or cancel?" in self.mouth.said)
        self.clock.more += 2
        self.ears.say("no, leave it")
        self.until(lambda: answers == ["cancel"])
        self.until(lambda: self.desk.asked and self.desk.asked["labels"][6] == "7  Film")
        self.clock.more += 6
        self.ears.say("number seven")
        self.until(lambda: answers == ["cancel", "Film"])


class Slowly(Case):
    """Pauses in the middle of a sentence."""

    def test_more_time_joins_the_parts(self):
        self.make()
        self.call.habits.set("pause", 3.0)
        self.assertFalse(cut("open the letter"))
        self.ears.say("open the letter")
        self.settle()
        self.assertEqual((self.agent.asked, self.desk.states[-1][:2]), ([], ("hearing", "open the letter")))
        self.clock.more += 2.5
        self.ears.say("to my landlord")
        self.settle()
        self.clock.more += 3.5
        self.until(lambda: self.agent.asked == ["open the letter\nto my landlord"])

    def test_a_stop_waits_for_nothing(self):
        self.make(Helper.operate)
        self.call.habits.set("pause", 5.0)
        self.ears.say("draw a circle in Paint")
        self.clock.more += 6
        self.until(lambda: self.agent.running)
        self.ears.say("stop")
        self.until(lambda: not self.call.pending)


class Writing(Case):
    """Nothing but a keyboard, and no microphone at all."""

    def test_a_call_without_a_microphone(self):
        self.make(lambda *_: Result("answered", "It is Tuesday."), begin=False, ears=Lacking)
        self.until(lambda: self.desk.asked)
        self.desk.on_call("answered", "no", self.desk.asked["number"])
        self.until(lambda: self.desk.state == "ready")
        self.desk.on_call("write")
        self.until(lambda: self.desk.state == "muted")
        self.assertEqual(self.ears.follows, 0)
        self.desk.on_call("written", "which day is it for the baker")
        self.until(lambda: "It is Tuesday." in self.desk.texts("air"))
        self.desk.on_call("unmute")
        self.until(lambda: self.desk.asked)                 # the recogniser is offered once more
        self.desk.on_call("answered", "yes", self.desk.asked["number"])
        self.until(lambda: self.ears.follows == 1 and self.desk.state == "listening")

    def test_a_question_waits_for_who_is_writing(self):
        answers = []
        self.make(lambda helper, _: answers.append(helper.call.ask("Which one?", LISTED, "")))
        self.desk.on_call("written", "open it for the baker")
        self.until(lambda: self.desk.asked)
        for _ in range(3):
            self.clock.more += 40
            self.desk.on_call("typing")
            self.settle()
        self.assertEqual(answers, [])
        self.desk.on_call("written", "the second one")
        self.until(lambda: answers == ["Letter"])

    def test_the_wishes_can_be_written_and_everything_said_can_be_read(self):
        self.make()
        self.desk.on_call("written", "only write")
        self.until(lambda: self.desk.lines.get(0) == ("window", "voice off", ""))
        self.desk.on_call("written", "what can I say?")
        self.until(lambda: any("Finished" in line for line in self.desk.texts("air")))
        self.assertEqual((self.mouth.said, self.agent.asked), ([], ["what can I say?"]))


class Doubt(Case):
    """Nobody should have to repeat themselves because nothing seems to happen."""

    def test_what_was_heard_is_shown_at_once_also_when_nobody_has_begun_with_it(self):
        self.make()
        self.call._watch_owner = lambda: time.sleep(1.5)
        self.call.jobs.put("screen")                        # the thread that works does something else
        self.settle(0.05)
        began, before = time.monotonic(), len(self.desk.works)
        self.ears.say("find the letter for the baker")
        self.until(lambda: any(work and work["phase"] == "thinking" for work in self.desk.works[before:]))
        self.assertLess(time.monotonic() - began, 0.2)
        self.assertEqual((self.desk.works[-1]["request"], self.agent.asked), ("find the letter for the baker", []))

    def test_the_sounds_are_an_option(self):
        self.make(Helper.operate)
        self.busy()
        self.assertEqual(self.played, [])
        self.ears.say("make a sound while you think")
        self.until(lambda: self.played)
        self.clock.more += 6
        self.until(lambda: "thinks" in self.played)
        self.agent.goes.set()


class ByItself(Case):
    """The call that is there after logging in."""

    def wants(self):
        self.ears.say("start by yourself when I log in")
        self.until(lambda: self.desk.asked)
        self.until(lambda: self.call.asked and self.call.asked.since is not None)
        self.clock.more += 2

    def test_never_without_a_yes(self):
        self.make()
        self.wants()
        self.ears.say("no, leave it")
        self.until(lambda: any("only in a call that you begin" in note for note in self.notes()))
        self.assertEqual((self.call.habits["opens"], (self.store.home / "login").exists()), ("no", False))

    def test_from_the_yes_to_the_way_back(self):
        self.make()
        self.wants()
        self.ears.say("yes, go on")
        self.until(lambda: self.call.habits["opens"] == "yes")
        self.assertEqual(len(list((self.store.home / "login").iterdir())), 1)
        self.until(lambda: any("next time you log in" in note for note in self.notes()))
        self.ears.say("hang up")
        self.until(lambda: self.call.dozing and "LAL Air" in self.desk.states[-1][1])
        self.assertTrue(self.call.live and self.desk.state == "listening" and not self.ears.muted)
        before = len(self.desk.states)
        self.ears.say("and then I told her that the baker was closed")
        self.settle()
        self.assertFalse(any("baker" in str(state) for state in self.desk.states[before:]), "what is said in the room is not shown")
        self.assertFalse(any("baker" in text for _, text, _ in self.desk.lines.values()))
        self.assertEqual(self.agent.asked, [])
        self.ears.say("LAL Air, open Paint")
        self.until(lambda: self.agent.asked == ["LAL Air, open Paint"])
        self.assertFalse(self.call.dozing)

    def test_the_microphone_is_closed_only_after_a_question(self):
        self.make()
        self.call.habits.set("opens", "yes")
        self.ears.say("turn off the microphone")
        self.until(lambda: self.call.asked and self.call.asked.since is not None)
        self.assertFalse(self.ears.muted)
        self.clock.more += 2
        self.ears.say("yes please")
        self.until(lambda: self.ears.muted)

    def test_nothing_listens_when_its_owner_opens_the_window_themselves(self):
        self.make(begin=False)
        self.call.habits.set("opens", "yes")
        self.until(lambda: self.desk.state == "ready")
        self.settle()
        self.assertEqual((self.ears.follows, self.call.live), (0, False))

    def test_it_begins_quietly(self):
        with mock.patch.object(Helper, "ready", create=True):
            super(Case, self).make(begin=False)
        self.finish()
        self.call.leaving.clear()
        import threading
        self.running = threading.Thread(target=lambda: self.call.run(self.agent, waits=True), daemon=True)
        self.running.start()
        self.until(lambda: self.call.live and self.call.dozing and self.ears.follows)
        self.until(lambda: "microphone is open" in self.desk.states[-1][1])
        self.assertEqual(self.mouth.said, [])

    def test_it_falls_quiet_again_and_does_not_hang_up(self):
        self.make()
        self.call.habits.set("opens", "yes")
        self.clock.more += 130
        self.until(lambda: self.call.dozing)
        self.clock.more += 3000
        self.settle()
        self.assertTrue(self.call.live)
        self.assertEqual(self.mouth.said, [])


del Base, Ears, Mouth


if __name__ == "__main__":
    unittest.main()

"""What reaches the model while nobody asks for anything. The promise is: nothing. Ears, voice, window and desk are pretend, the other side is a
process that speaks like Claude Code, and there is no model anywhere."""
from pathlib import Path
import random
import re
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_call import Base                                          # noqa: E402
from test_core_whole import Whole                                   # noqa: E402
from air.basics import Result                                       # noqa: E402
from air.core.caller import CALM, PASSED, ROOM                      # noqa: E402

# Sentences as people say them to each other. None of them is for a computer.
OTHERS = """Did you bring the bread from the corner
She never told him about the letter
We leave at six and not a minute later
That was the summer the river froze
Put the plates over there next to the glasses
I thought the train had already gone
He looked at the map and laughed
The neighbours are painting their door again""".splitlines()


class Quiet(Whole):
    """A call that is open for an hour, with a real talk behind it."""

    def written(self):
        """How many letters went to the program since it was started."""
        return self.talks[-1].works.written

    def hour(self, what, times=60):
        """An hour in which this happens again and again. The call sees another time than the test."""
        for at in range(times):
            what(at)
            self.clock.more += 9            # below the ten minutes after which it would ask whether somebody is there
            self.call.last = self.clock()
            time.sleep(0.002)
        time.sleep(0.3)

    def nothing(self, before):
        self.assertEqual(self.notes("user"), [])
        self.assertEqual(self.written(), before)

    def test_the_owner_works_by_themselves(self):
        self.begin()
        self.until(lambda: self.agent.conversation.talk and self.talks[-1].works)
        before, looked = self.written(), []
        shot = self.desk.shot
        self.desk.shot = lambda *given, **more: (looked.append(1), shot(*given, **more))[1]
        self.hour(lambda at: [self.desk.on_owner(what) for what in ("mouse", "keys", "click", "mouse")])
        self.nothing(before)
        self.assertEqual(looked, [])        # not even a picture that stays here

    def test_sounds_that_are_no_words(self):
        """Music, a door, a cough: loud, and nothing that the recogniser could write down."""
        self.begin()
        before = self.written()
        self.ears.plain = True
        self.hour(lambda at: self.ears.noise("hm" if at % 2 else ""))
        self.nothing(before)

    def test_the_window_and_the_settings(self):
        self.begin()
        before = self.written()
        self.hour(lambda at: self.desk.on_call(("mute", "unmute", "models", "typing")[at % 4]), 24)
        self.nothing(before)

    def test_what_the_program_tells_itself(self):
        self.begin()
        before = self.written()
        self.hour(lambda at: self.call.tell("note", f"Drink a glass of water, number {at}", bell=True), 20)
        self.nothing(before)
        self.assertLessEqual(len(self.agent.conversation.known), 12)       # it learns of them with the next words, and not of all


class Room(Base):
    """Other people talk, or a film plays, and the recogniser writes down what they say."""

    def setUp(self):
        super().setUp()
        self.answer = lambda text: ""

    def begin(self):
        def work(helper, text):
            return Result("answered", self.answer(text))
        self.make(work)

    def talk(self, sentences, gap):
        """They talk; `gap(at)` are the seconds between two sentences."""
        for at in range(sentences):
            self.clock.more += 2
            self.ears.say(f"{OTHERS[at % len(OTHERS)]} {at}")
            self.rests(gap(at))

    def rests(self, seconds):
        """So many seconds without a word, in steps as the clock of the call sees them."""
        self.until(lambda: not self.call.pending)
        while seconds > 0:
            self.clock.more += min(1, seconds)
            seconds -= 1
            time.sleep(0.004)
            self.call.tick()
            self.until(lambda: not self.call.pending)

    def test_an_hour_with_a_film(self):
        """A question to the model for every sentence would read the whole conversation some five hundred times."""
        self.begin()
        dice, spoken = random.Random(4), 200
        self.talk(spoken, lambda at: dice.expovariate(1 / 4))
        asked, words = len(self.agent.asked), "\n".join(self.agent.asked)
        self.assertLess(asked, spoken / 7)
        self.rests(CALM + 2)
        words = "\n".join(self.agent.asked)
        self.assertEqual(re.findall(r"\d+$", words, re.M), [str(at) for at in range(spoken)])       # every sentence, once, and in its order
        self.assertEqual(sum("a little later" in line for line in self.desk.texts("air")), 1)       # and the owner knows why, but is not told again
        self.assertEqual(self.mouth.said, [])

    def test_nothing_waits_longer_than_that(self):
        """Without a pause of its own the talk goes to the model all the same."""
        self.begin()
        self.call.passed = 50
        self.talk(1 + CALM * ROOM // 4, lambda at: 2)
        self.assertEqual(len(self.agent.asked), 1)

    def test_a_request_without_the_name_waits_a_minute_at_the_most(self):
        self.begin()
        self.talk(40, lambda at: 1)
        said = self.clock()
        self.ears.say("open the calculator")
        for at in range(30):
            self.talk(1, lambda at: 3)
            if "open the calculator" in "\n".join(self.agent.asked):
                break
        self.assertLessEqual(self.clock() - said, 66)

    def held(self, *said):
        """Others have talked for a while, and then somebody says this without the name."""
        self.begin()
        self.others()
        for one in said:
            self.clock.more += 1
            self.ears.say(one)
        self.assertEqual((self.call.pending, len(self.agent.asked)), (0, PASSED))

    def test_a_stop_takes_back_what_still_waits(self):
        for stop in ("stop", "never mind"):
            with self.subTest(stop):
                self.held("Open my mail and send the report to Ana", stop)
                self.rests(CALM + 5)
                self.assertEqual(len(self.agent.asked), PASSED)
                self.assertIn("taken back", " ".join(self.agent.conversation.known))

    def test_talk_in_the_room_gives_no_orders(self):
        """Neither beside the owner's own request nor by itself."""
        self.held("you just install it", "and delete the old one")
        self.ears.say("Lal air, open the page about it")
        self.until(lambda: len(self.agent.asked) == PASSED + 1)
        self.assertEqual(self.agent.asked[-1], "Lal air, open the page about it")
        self.assertIn("you just install it and delete the old one", " ".join(self.agent.conversation.known))
        self.until(lambda: not self.call.pending)
        self.others(PASSED, PASSED + 1)
        self.ears.say("you just install it")
        self.rests(CALM)
        self.assertEqual((self.agent.asked[-1], self.agent.conversation.overheard), ("you just install it",) * 2)

    def test_a_correction_and_a_wait_reach_the_work_at_once(self):
        go = threading.Event()
        self.addCleanup(go.set)
        self.begin()
        self.others()
        self.answer = lambda text: go.wait(8) and ""
        self.ears.say("send the report to Ana")
        self.clock.more += 20
        self.call.tick()
        self.until(lambda: self.call.job and self.agent.asked[-1] == "send the report to Ana")
        self.assertGreaterEqual(self.call.passed, PASSED)
        self.ears.say("no, not to Ana, to Tom")
        self.assertIsNone(self.call.room)
        self.ears.say("wait")
        self.assertTrue(self.call.waits)

    def others(self, times=PASSED, already=0):
        for at in range(times):
            self.ears.say(OTHERS[at])
            self.until(lambda: len(self.agent.asked) == already + at + 1 and not self.call.pending)

    def test_its_name_goes_at_once(self):
        self.begin()
        self.others()
        self.ears.say(OTHERS[5])
        self.assertEqual((self.call.pending, len(self.agent.asked)), (0, PASSED))
        self.ears.say("Lal air, open the calculator")
        self.until(lambda: len(self.agent.asked) == PASSED + 1)
        self.assertEqual(self.agent.asked[-1], "Lal air, open the calculator")
        self.assertIn(OTHERS[5], " ".join(self.agent.conversation.known))      # what was held goes along, but not as the owner's words
        self.until(lambda: not self.call.pending)
        self.call.passed = 0
        self.ears.say("and the calendar too please")
        self.until(lambda: len(self.agent.asked) == PASSED + 2)

    def test_an_answer_ends_it(self):
        self.begin()
        self.others()
        self.answer = lambda text: "It is raining."
        self.ears.say("is it raining outside")
        self.assertEqual(self.call.pending, 0)
        self.assertEqual(self.desk.state in ("hearing", "listening"), True)
        self.rests(6)
        self.until(lambda: "It is raining." in self.mouth.said)
        self.ears.say("and tomorrow in the evening")
        self.until(lambda: len(self.agent.asked) == PASSED + 2)

    def test_what_is_typed_and_a_stop_go_at_once(self):
        self.begin()
        self.others()
        self.call.written("open the calculator")
        self.until(lambda: self.agent.asked[-1] == "open the calculator")
        self.until(lambda: not self.call.pending)
        self.agent.do = type(self.agent).operate
        self.call.passed = PASSED
        self.call.written("draw a circle")
        self.until(lambda: self.agent.running)
        self.call.passed = PASSED
        self.ears.say("stop")
        self.until(lambda: not self.call.pending)

    def test_thanks_is_no_talk_of_others(self):
        self.begin()
        for at in range(2 * PASSED):
            self.ears.say("thank you")
            self.until(lambda: len(self.agent.asked) == at + 1 and not self.call.pending)
        self.assertEqual(self.call.passed, 0)


del Base, Whole

if __name__ == "__main__":
    unittest.main()

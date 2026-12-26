"""The conversation: every sentence of the owner reaches the model once and in its order, whatever happens in which moment."""
import pathlib
import queue
import random
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from air.agent import Agent                                         # noqa: E402
from air.basics import Result, Stopped                              # noqa: E402
from air.core import conversation                                   # noqa: E402
from air.core.conversation import Conversation, in_short            # noqa: E402
from air.core.device import patches                                 # noqa: E402
from air.core.talk import Talk                                      # noqa: E402
from air.diary import Diary                                         # noqa: E402
from air.owner import Silent                                        # noqa: E402
from air.store import Store                                         # noqa: E402
from pretend import Notes, Pretend                                  # noqa: E402


class NoModel:
    """Stands where the brain is. Whoever asks a model here has taken a wrong way."""
    online = None

    def __init__(self, name=""):
        self.calls, self.stop, self.settings, self.wake = [], threading.Event(), mock.Mock(mind="pretend:4b"), None
        if name:
            self.online = mock.Mock()
            self.online.name = name

    def __getattr__(self, name):
        if name in ("emit", "nerves", "say"):
            return None
        raise AssertionError(f"a model was asked: {name}")

    def close(self):
        """The session has ended."""


class Scripted(Talk):
    """The real Talk, with a model that only notes what it gets and does what the test wants. `works(words)` is run for everything it takes up."""

    def __init__(self, *given, works=None, **more):
        more = {key: value for key, value in more.items() if key in ("account", "log", "record")}
        super().__init__(*given, **more)
        self.got, self.facts, self.works_on, self.closes = [], [], works or (lambda talk, words: None), 0

    def _run(self):
        while True:
            if self._stopped():
                raise Stopped()
            with self.state:
                messages, self.inbox = self.inbox, []
            if messages:
                self.toolbox.informed()
                self.got += [line for message in messages for line in message.words.split("\n")]
                self.facts += [message.known for message in messages]
                self.works_on(self, [message.words for message in messages])
                self._end()
            if self._over():
                return Result("answered", self.last, path="model")

    def close(self):
        super().close()
        self.closes += 1


class Kept(Diary):
    """The log of a call, and its lines for the test."""

    def __init__(self, folder):
        super().__init__(folder)
        self.lines = []

    def __call__(self, what, text=""):
        self.lines.append((what, text))
        super().__call__(what, text)


class Air(unittest.TestCase):
    """An agent with a pretend desk, and a conversation with a scripted model."""
    MIND = "haiku"

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.store, self.stop, self.owner, self.talks, self.works = Store(self.folder.name), threading.Event(), Silent(), [], None
        self.desk, self.store.diary = Pretend(Notes), Kept(self.store.data("logs"))
        self.lines = self.store.diary.lines
        self.agent = Agent(self.owner, self.store, self.stop, desktop=self.desk, brain=NoModel(self.MIND))
        self.agent.at_terminal = False
        self.agent.conversation = self.talk = Conversation(self.agent, make=self.make)
        self.addCleanup(self.agent.close)

    def make(self, *given, **more):
        self.given = more
        self.talks.append(Scripted(*given, works=lambda talk, words: self.works and self.works(talk, words), **more))
        return self.talks[-1]

    def begin(self, text):
        """The request on a thread of its own, as the call does it."""
        self.talk.coming()
        box = queue.Queue()
        thread = threading.Thread(target=lambda: box.put(self.agent.handle(text)), daemon=True)
        thread.start()
        return box

    def wait(self, what, seconds=5):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, "nothing happened")
            time.sleep(0.002)

    def log(self, what):
        return [text for name, text in self.lines if name == what]


class Turns(Air):
    def test_a_request_reaches_the_model_as_it_was_said(self):
        def works(talk, words):
            talk._piece("Hello. I am ")
            talk._piece("Air.")
            talk._end()
            talk._piece("And you?")
        self.works = works
        result = self.agent.handle("  Hey, lal air, um – who ARE you?  ")
        self.assertEqual(self.talks[0].got, ["Hey, lal air, um – who ARE you?"])
        self.assertEqual((result.outcome, result.text), ("answered", "Hello. I am Air.\n\nAnd you?"))
        self.assertEqual(self.owner.told[-1][0], "result")
        said = [(text, data["line"]) for kind, text, data in self.owner.told if kind == "say"]
        self.assertEqual(said, [("Hello. I am ", 1), ("Air.", 1), ("\n\nAnd you?", 2)])
        self.assertEqual([data["line"] for kind, _, data in self.owner.told if kind == "said"], [1, 2])
        self.assertEqual(self.log("Air says"), ["Hello. I am Air.", "And you?"])
        self.assertFalse(self.agent.busy)
        self.assertEqual(self.agent.running, "")

    def test_the_tokens_of_a_call_are_counted(self):
        self.works = lambda talk, words: talk.tell("tokens", "", counts=(1200, 50_000, 300, 0.5 * len(self.talks[-1].got)), program=7)
        self.begin("One").get(timeout=5)
        self.begin("Two").get(timeout=5)
        told = [text for what, text in self.lines if what == "tokens"]
        self.assertEqual(len(told), 2)
        self.assertTrue(told[1].startswith("1,200 tokens read for the first time, 50,000 read again, 300 written; the call until now: 2,400 tokens"), told)
        self.assertIn("1.00 dollars", told[1], "a program counts since its start, so this is no sum of its turns")
        self.assertNotIn("tokens", str(self.owner.told if hasattr(self.owner, "told") else ""), "the owner is not told after every turn")
        answer = self.talk.toolbox.call("this_call", {})
        self.assertIn("100,000 read again, 600 written", answer.text)
        self.assertIn("logs", answer.text)

    def test_facts_go_beside_the_words_and_never_into_them(self):
        self.store.remember("My sister is called Eli")
        self.agent.handle("hello")
        self.assertEqual(self.talks[0].got, ["hello"])
        self.assertRegex(self.talks[0].facts[0], r"^Now it is \w+day \d{4}-\d\d-\d\d \d\d:\d\d \(UTC[+-]\d{4}\)\.\nThe usual folders")
        self.assertIn("My sister is called Eli", self.talks[0].facts[0])
        self.agent.handle("and now?")
        self.assertEqual(self.talks[0].facts[1], "")                    # nothing new, so nothing is told
        self.talk.know("A reminder rang: tea.")
        self.talk.know("A reminder rang: tea.")
        self.agent.handle("what was that?")
        self.assertEqual(self.talks[0].facts[2], "A reminder rang: tea.")
        with mock.patch.object(conversation, "TIME_AGAIN", -1):
            self.agent.handle("late?")
        self.assertRegex(self.talks[0].facts[3], r"^Now it is [^\n]+$")

    def test_an_empty_answer_is_an_answer(self):
        result = self.agent.handle("mm")
        self.assertEqual((result.outcome, result.text), ("answered", ""))

    def test_words_in_the_middle_go_to_the_same_turn_at_once(self):
        go = threading.Event()
        self.works = lambda talk, words: go.wait(5) if words == ["draw a house"] else None
        box = self.begin("draw a house")
        self.wait(lambda: self.talks and self.talks[0].got)
        began = time.monotonic()
        self.assertTrue(self.talk.hear("make it blue"))
        self.assertTrue(self.talk.hear("mm-hmm", cut=False))
        self.assertLess(time.monotonic() - began, 0.1)
        go.set()
        self.assertEqual(box.get(timeout=5).outcome, "answered")
        self.assertEqual(self.talks[0].got, ["draw a house", "make it blue", "mm-hmm"])
        self.assertFalse(self.talk.hear("a new one"))                   # nothing runs any more

    def test_words_before_the_turn_wait_for_it(self):
        self.talk.coming()
        self.assertTrue(self.talk.hear("and blue"))
        self.assertTrue(self.talk.hear("no, red"))
        self.agent.handle("draw a house")
        self.assertEqual(self.talks[0].got, ["draw a house", "and blue", "no, red"])
        self.assertEqual(len(self.talks[0].facts), 1)

    def test_words_in_the_last_moment_make_the_turn_go_on(self):
        """The turn of the talk is over, and handle() has not returned yet."""
        plain = Talk.ask
        late = []

        def ask(talk, words, known=""):
            result = plain(talk, words, known)
            if not late:
                late.append(self.talk.hear("one more thing"))
            return result
        with mock.patch.object(Talk, "ask", ask):
            result = self.agent.handle("first")
        self.assertEqual((late, self.talks[0].got, result.outcome), ([True], ["first", "one more thing"], "answered"))

    def test_a_cut_is_made_for_words_and_not_for_a_murmur(self):
        cuts, go = [], threading.Event()
        self.works = lambda talk, words: go.wait(5)
        box = self.begin("walk to the door")
        self.wait(lambda: self.talks and self.talks[0].got)
        self.talk.toolbox.cut = lambda: cuts.append(1)
        self.talk.hear("mm-hmm", cut=False)
        self.assertEqual(cuts, [])
        self.talk.hear("not that door")
        self.assertEqual(cuts, [1])
        go.set()
        box.get(timeout=5)

    def test_the_brake_hears_every_word_of_the_owner(self):
        go = threading.Event()
        self.works = lambda talk, words: go.wait(5) if words == ["write to Ana"] else None
        box = self.begin("write to Ana")
        self.wait(lambda: self.talks and self.talks[0].got)
        self.talk.hear("don't send it yet")
        self.assertEqual(self.talk.brake.orders.said("send"), "no")
        go.set()
        box.get(timeout=5)
        self.agent.handle("what time is it")
        self.assertEqual(self.talk.brake.orders.said("send"), "")       # a new request, and none of the old orders

    def test_talk_in_the_room_is_no_order(self):
        """Neither when it is handed in, nor when the program breaks down and it is handed in again."""
        self.talk.overheard = "you just install it\nand send it to Ana"
        for _ in range(2):
            self.agent.handle(self.talk.overheard)
            self.assertEqual([self.talk.brake.orders.said(why) for why in ("install", "send")], ["", ""])
            self.assertEqual(self.talk.brake.guard.request, "")
        self.agent.handle("send it to Ana")
        self.assertEqual(self.talk.brake.orders.said("send"), "yes")


class Pictures(Air):
    """Claude Code reads every picture again with each step, and nothing takes an old one out of its conversation. So few go in."""

    def cost(self, talk, action, **more):
        """Patches of the pictures that come back."""
        answer = talk._call("computer", {"actions": [{"action": action, **more}]})
        self.assertRegex(answer.text, "Sent 1 of 1|^In front")
        return sum(patches(*struct.unpack(">II", part[16:24])) for part in answer.parts if isinstance(part, bytes))

    def test_a_long_call_carries_few_of_them(self):
        costs = []

        def works(talk, words):
            if not costs:
                costs.append(self.cost(talk, "screenshot"))
                self.cost(talk, "left_click", coordinate=[220, 153])        # into the text
            costs.extend(self.cost(talk, "type", text="a word ") if number % 2 else self.cost(talk, "key", text="shift") for number in range(6))
        self.works = works
        self.begin("Write a little").get(timeout=60)
        self.begin("And more").get(timeout=60)
        whole, *more = costs
        self.assertEqual(len(more), 12)
        self.assertGreater(whole, 1000)
        self.assertTrue(0 < sum(more) < 0.5 * whole * len(more), more)
        self.assertEqual(more[::2], [0] * 6, "also the first one of the new request: the model still has what it saw")

    def test_after_a_stop_and_with_another_model_the_first_one_is_whole(self):
        costs = []
        self.works = lambda talk, words: costs.append([self.cost(talk, "screenshot"), self.cost(talk, "key", text="shift")] if not costs else
                                                      [self.cost(talk, "key", text="shift") for _ in range(2)])
        self.begin("One").get(timeout=10)
        self.stop.set()
        self.agent.conversation.halt()
        self.stop.clear()
        self.begin("Two").get(timeout=10)
        whole = costs[0][0]
        self.assertGreater(whole, 1000)
        self.assertEqual(costs, [[whole, 0]] * 2)
        self.talk.toolbox.unseen()                  # what every new program of Claude begins with, see ClaudeTalk._open
        self.assertTrue(self.talk.toolbox.whole)


class Stops(Air):
    def test_a_stop_ends_the_turn_and_what_waits(self):
        self.works = lambda talk, words: self.stop.wait(5)
        box = self.begin("something long")
        self.wait(lambda: self.talks and self.talks[0].got)
        began = time.monotonic()
        self.agent.halt()
        self.assertEqual(box.get(timeout=3).outcome, "stopped")
        self.assertLess(time.monotonic() - began, 0.3)
        self.assertFalse(self.talk.hear("open the door"))               # after a stop everything is a new request
        self.works = None
        self.assertEqual(self.agent.handle("open the door").outcome, "answered")
        self.assertEqual(self.talks[0].got, ["something long", "open the door"])
        self.assertIn("The owner stopped you here", self.talks[0].facts[1])

    def test_a_stop_while_everything_is_getting_ready(self):
        ready, go = self.talk._ready, threading.Event()
        self.talk._ready = lambda: go.wait(5) and ready()
        box = self.begin("first")
        self.wait(lambda: self.talk.turn)
        self.talk.hear("second")
        self.agent.halt()
        go.set()
        self.assertEqual(box.get(timeout=3).outcome, "stopped")
        self.assertEqual(self.talks[0].got, [])

    def test_a_stop_between_two_threads_is_not_lost(self):
        """The worker has taken the request, and the stop comes before it does anything with it. What is said next is another request."""
        self.talk.coming()
        self.talk.taken()
        self.agent.halt()
        self.assertFalse(self.talk.hear("open the door"))
        self.talk.coming()
        self.assertTrue(self.talk.hear("the red one"))
        self.assertEqual(self.agent.handle("something long").outcome, "stopped")
        self.assertEqual(self.agent.handle("open the door").outcome, "answered")
        self.assertEqual(self.talks[0].got, ["open the door", "the red one"])

    def test_a_tool_does_nothing_after_the_stop(self):
        answers = []

        def works(talk, words):
            if words == ["go"]:
                self.stop.wait(5)
                time.sleep(0.05)
                answers.append(talk.toolbox.call("read", {}).text)
        self.works = works
        box = self.begin("go")
        self.wait(lambda: self.talks and self.talks[0].got)
        self.agent.halt()
        box.get(timeout=3)
        self.assertIn("The owner stopped this", answers[0])
        self.agent.handle("again")
        self.assertTrue(self.talk.toolbox.call("read", {}).ok)

    def test_a_turn_that_never_ends_is_left_behind(self):
        """The thread at work hangs in something that knows no stop. The next request gets a new talk with the account of the old one."""
        go = threading.Event()
        self.addCleanup(go.set)

        def works(talk, words):
            if words == ["hang"]:
                talk._piece("I look.")
                talk._end()
                go.wait(20)
                talk._piece("A ghost speaks.")
        self.works = works
        box = self.begin("hang")
        self.wait(lambda: self.owner.told and self.owner.told[-1][0] == "said")
        with mock.patch.object(conversation, "ENDS", 0.2):
            result = self.agent.handle("what now?")
        self.assertEqual(result.outcome, "answered")
        self.assertEqual(self.talks[1].got, ["what now?"])
        self.assertIn("Owner: hang", self.talks[1].account())
        self.assertIn("Air: I look.", self.talks[1].account())
        self.wait(lambda: self.talks[0].closes)
        go.set()
        box.get(timeout=5)
        self.assertNotIn("A ghost speaks.", " ".join(self.owner.texts("say")))
        self.assertFalse(self.talk.runs)

    def test_a_hold_reaches_the_device_also_before_there_is_one(self):
        self.talk.hold(True)
        self.talk.prepare()
        self.assertTrue(self.talk.device.held.is_set())
        self.talk.hold(False)
        self.assertFalse(self.talk.device.held.is_set())

    def test_a_hold_ends_with_a_stop_and_with_a_new_request(self):
        """In the terminal and in the bar nobody says “go on” after that, and the hands would rest for ever."""
        self.sent = []

        def works(talk, words):
            if words == ["go"]:
                self.stop.wait(5)
            else:
                self.sent.append(talk.toolbox.call("computer", {"actions": [{"action": "wait", "duration": 0}]}).ok)
        self.works = works
        for ends in (lambda: self.agent.steer("stop"), self.agent.halt):
            box = self.begin("go")
            self.wait(lambda: self.talk.device and self.talk.runs)
            self.assertTrue(self.agent.steer("wait"))
            self.assertTrue(self.talk.held and self.talk.device.held.is_set())
            ends()
            box.get(timeout=3)
            self.assertFalse(self.talk.held or self.talk.device.held.is_set())
        self.talk.hold(True)                            # said when nothing ran any more
        self.begin("again").get(timeout=5)
        self.assertEqual(self.sent, [True])

    def test_every_reason_for_a_hold_ends_by_itself(self):
        """The bar that is closed again, or the moment after Esc, does not take back a “wait”."""
        self.talk.prepare()
        held = self.talk.device.held
        self.talk.hold(True)
        self.talk.hold(True, "the bar is open")
        self.talk.hold(False, "the bar is open")
        self.assertTrue(held.is_set())
        self.talk.hold(False)
        self.assertFalse(held.is_set())

    def test_escape_after_a_wait(self):
        self.works = lambda talk, words: self.stop.wait(5)
        box = self.begin("go")
        self.wait(lambda: self.agent.guide and self.talks and self.talks[0].got)
        self.agent.steer("wait")
        self.agent.owner_did("escape")                  # it rests for a second, and then the older reason still counts
        self.assertTrue(self.talk.held and self.talk.device.held.is_set())
        self.agent.steer("go on")
        self.assertFalse(self.talk.held)
        self.agent.halt()
        box.get(timeout=3)

    def test_no_password_in_the_log(self):
        self.talk.prepare()
        record = self.talk.record
        record.secret("Sup3rS3cret!")
        record.step("tool", name="computer", arguments={"actions": [{"action": "type", "text": "Sup3rS3cret!"}]}, answer="Not typed: Sup3rS3cret!",
                    ok=False, seconds=0.1)
        lines = " ".join(text for _, text in self.lines)
        self.assertIn("computer", lines)
        self.assertNotIn("Sup3r", lines)


class Changes(Air):
    def test_another_model_gets_the_account(self):
        self.works = lambda talk, words: talk._piece("The capital is Quito.")
        self.agent.handle("what is the capital of Ecuador?")
        self.agent.brain.online.name = "sonnet"
        self.agent.handle("and its height?")
        self.assertEqual((self.given["model"], len(self.talks)), ("sonnet", 2))
        self.assertIn("The capital is Quito.", self.talks[1].account())
        self.assertIn("The usual folders", self.talks[1].facts[0])      # it knows nothing about the owner
        self.wait(lambda: self.talks[0].closes == 1)

    def test_the_web_search_of_claude_only_after_a_yes(self):
        self.agent.handle("hello")
        self.assertFalse(self.given["online"])
        self.store.set("online", "yes")
        self.agent.handle("hello again")
        self.assertTrue(self.given["online"])

    def test_to_think_less_is_the_choice_of_the_owner(self):
        self.agent.handle("hello")
        self.assertFalse(self.given["quick"])
        self.store.set("quick", "yes")
        self.agent.handle("hello again")
        self.assertEqual((self.given["quick"], len(self.talks)), (True, 2))

    def test_without_a_screen_the_model_knows_it_and_has_no_tools_for_it(self):
        self.store.set("screen", "no")
        self.agent.given = None
        self.assertEqual(self.agent.handle("what time is it?").outcome, "answered")
        self.assertFalse({"computer", "open", "window", "read"} & set(self.talk.toolbox.tools))
        self.assertIn("find_files", self.talk.toolbox.tools)
        self.assertIn("the owner has switched its use off", self.talks[0].facts[0])

    def test_all_tools_are_there_and_none_twice(self):
        self.agent.handle("hello")
        names = [tool["name"] for tool in self.talk.toolbox.list()]
        self.assertEqual(len(names), len(set(names)))
        self.assertLessEqual({"computer", "open", "window", "read", "find_files", "write_file", "try_file", "reminders", "search_web"}, set(names))
        for tool in self.talk.toolbox.list():
            self.assertLess(len(tool["description"]), 4096)
            self.assertNotIn("—", tool["description"])

    def test_a_new_talk_begins_with_nothing(self):
        self.agent.handle("my name is Bo")
        self.agent._forget()
        self.agent.handle("who am I?")
        self.assertNotIn("Bo", self.talks[1].account())

    def test_what_goes_wrong_while_getting_ready_ends_nothing(self):
        broken = [OSError("full")]

        def make(*given, **more):
            if broken:
                raise broken.pop()
            return self.make(*given, **more)
        self.talk.make = make
        box = self.begin("first")
        self.assertEqual(box.get(timeout=5).outcome, "failed")
        self.assertEqual(self.agent.handle("first").outcome, "answered")

    def test_words_for_a_turn_that_never_came_are_given_back(self):
        self.talk.coming()
        self.talk.hear("and this")
        self.assertEqual(self.talk.unheard(), ["and this"])
        self.assertEqual(self.talk.unheard(), [])
        self.assertFalse(self.talk.hear("a new one"))


class Log(Air):
    def test_after_a_call_one_can_read_what_happened(self):
        def works(talk, words):
            talk._piece("I look at the windows.")
            talk._end()
            talk._call("read", {})
            talk._call("window", {"do": "close", "id": "nothing like this"})
            talk._piece("There it is.")
        self.works = works
        self.agent.handle("what is open?")
        kinds = [what for what, _ in self.lines if what in ("to the model", "Air says", "tool", "tool, not done", "turn")]
        self.assertEqual(kinds, ["to the model", "Air says", "tool", "tool, not done", "Air says", "turn"])
        self.assertRegex(self.log("tool")[0], r'^\d+\.\d s  read \{\}  →  \S')
        self.assertRegex(self.log("turn")[0], r"^over after \d+\.\d s; first word after \d+\.\d s; 2 times spoken; 2 tools, \d+\.\d s; 1 not done$")
        self.assertTrue(self.log("to the model")[0].startswith("what is open?"))

    def test_what_is_typed_stands_nowhere_in_it(self):
        told = in_short({"actions": [{"action": "type", "text": "my secret letter"}, {"action": "left_click", "coordinate": [3, 4]}]})
        self.assertEqual(told, "type(text 16 letters); left_click(coordinate [3, 4])")
        self.assertNotIn("Dear", in_short({"path": "a.txt", "text": "Dear " + "x" * 100}))

    def test_a_conversation_with_a_broken_log_goes_on(self):
        self.talk.coming()
        self.agent.handle("hello")
        self.talk.record.record.folder = pathlib.Path(self.folder.name) / "settings.json" / "no folder"
        (pathlib.Path(self.folder.name) / "settings.json").touch()
        self.assertTrue(self.talk.toolbox.call("read", {}).ok)


class Races(Air):
    """Many sentences at any moment. The caller does what call.py does: hear() first, and what that does not take is a new request; a stop drops what
    waits, and the worker looks whether it was dropped before it begins."""

    def run_a_talk(self, seed, stops):
        chance, jobs, done, lock = random.Random(seed), queue.Queue(), [], threading.Lock()
        talks = len(self.talks)
        pause = lambda: time.sleep(chance.choice((0, 0, 0.0005, 0.002, 0.004)))
        self.works = lambda talk, words: time.sleep(random.choice((0, 0, 0.001, 0.003)))
        given, stopped, waiting = [], [], []

        def work():
            while (job := jobs.get()) is not None:
                with lock:
                    if job["dropped"]:
                        continue
                    self.talk.taken()
                if chance.random() < 0.3:
                    time.sleep(0.001)
                done.append(self.agent.handle(job["text"]).outcome)
        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        for number in range(12):
            if stops and chance.random() < 0.15:
                with lock:
                    stopped.append(len(given))
                    for job in waiting:
                        job["dropped"] = True
                    self.agent.halt()
            words = f"{seed}-{number}"
            given.append(words)
            with lock:
                if not self.talk.hear(words, cut=chance.random() < 0.8):
                    self.talk.coming()
                    waiting.append({"text": words, "dropped": False})
                    jobs.put(waiting[-1])
            pause()
        jobs.put(None)
        worker.join(10)
        self.assertFalse(worker.is_alive(), f"{seed}: it hangs")
        self.assertEqual(len(self.talks) - talks <= 1, True)
        return given, [words for words in self.talks[-1].got if words.startswith(f"{seed}-")], stopped, done

    def test_every_sentence_arrives_once_and_in_order(self):
        for seed in range(400):
            given, got, _, done = self.run_a_talk(seed, stops=False)
            self.assertEqual(got, given, seed)
            self.assertEqual(set(done), {"answered"})
        self.assertFalse(self.talk.runs)
        self.assertEqual((self.talk.early, self.talk.waiting), ([], 0))
        self.assertTrue(self.log("kept"), "no sentence came into a gap, so nothing was tested")

    def test_with_stops_nothing_comes_twice_or_late(self):
        for seed in range(1000, 1400):
            given, got, stopped, _ = self.run_a_talk(seed, stops=True)
            self.assertEqual(got, sorted(set(got), key=given.index), seed)
            after = given[stopped[-1]:] if stopped else given
            self.assertEqual([words for words in got if words in after], after, f"{seed}: {given} {got} {stopped}")


if __name__ == "__main__":
    unittest.main()

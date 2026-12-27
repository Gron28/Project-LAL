"""The call: listening, understanding who is meant, acting and speaking at the same time. With pretend ears, voice, window, desktop and model, and a
clock that can be moved. No microphone, no sound, no network."""
from collections import deque
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pretend import Pretend  # noqa: E402
from air import call as call_module  # noqa: E402
from air.basics import Result, Stopped, Trouble  # noqa: E402
from air.call import Asked, Call, for_ear, kind_of, language_wished, words_of  # noqa: E402
from air.core.caller import LONGEST  # noqa: E402
from air.desktop.port import Refused  # noqa: E402
from air.heed import cut  # noqa: E402
from air.speech import Speech  # noqa: E402
from air.store import Store, patiently  # noqa: E402
from air.voice import Mouth as RealMouth  # noqa: E402

GOT = "The speech recogniser is missing"


class Clock:
    """Time as it is, and as much more as a test adds."""
    more = 0.0

    def __call__(self):
        return time.monotonic() + self.more


class Window(Pretend):
    """A pretend desktop with the window of a call: everything it was told to show."""

    def __init__(self, *programs):
        super().__init__(*programs)
        self.on_call, self.states, self.lines, self.asked, self.levels, self.places = None, [], {}, None, [], []
        self.works = []                             # what the window was told about the work, with each state
        self.opened, self.breaks, self.stops, self.ended = 0, 0, 0, False

    def start(self, on_owner=None):
        self.on_owner = on_owner or self.on_owner

    def stop(self):
        self.stops += 1
        super().stop()

    def close(self):
        self.ended = True

    def call(self, on_call, lang="en", keys=""):
        self.on_call, self.opened, self.lang = on_call, self.opened + 1, lang

    def call_language(self, lang):
        self.lang = lang

    def call_state(self, state, caption="", doing="", seconds=0, work=None):
        if self.breaks:
            self.breaks -= 1
            raise Trouble("The screen helper ended unexpectedly.")
        self.states.append((state, caption, doing))
        self.works.append(work)
        self.seconds = seconds

    def call_level(self, loud):
        self.levels.append(loud)

    def call_line(self, number, who, text, kind=""):
        self.lines[number] = (who, text, kind)
        if who == "window":
            self.forms = [*getattr(self, "forms", []), text]

    beside = False                          # whether a question can stand right at the button that it is about

    def call_ask(self, number, text, options=(), labels=(), default="", detail="", near=None, seconds=0):
        self.asked = {"number": number, "text": text, "options": list(options), "labels": list(labels), "detail": detail, "near": near,
                      "seconds": seconds}
        self.left = []
        return self.beside and bool(near)

    def call_left(self, seconds, whole):
        self.left.append((seconds, whole))

    def call_unask(self, yes=False):
        self.asked, self.went_on = None, yes

    def call_models(self, models):
        self.menu = models

    cards, card = True, None

    def call_cards(self, card):
        self.card = card

    def open_place(self, address):
        self.places.append(address)

    @property
    def state(self):
        return self.states[-1][0] if self.states else ""

    def texts(self, who="", kind=None):
        return [text for _, (by, text, sort) in sorted(self.lines.items()) if by.startswith(who) and kind in (None, sort)]


class Ears:
    """Hears what the test says."""

    def __init__(self, lang, stop):
        self.lang, self.stop, self.muted, self.closed = lang, stop, False, False
        self.lacks, self.problem, self.troubles, self.own, self.follows, self.on, self.loud = "", "", [], [], 0, None, 0.25
        self.plain, self.wanted, self.finished = False, None, 0

    def finish(self):
        self.finished += 1

    def through(self, name, alone=False):
        self.wanted, self.alone = name, alone

    def missing(self):
        return self.lacks

    def ready(self):
        return self.lacks or self.problem

    def fetch(self, owner):
        if not owner.allows("Shall I get the speech recogniser? It is 692 MB."):
            return False
        owner.tell("status", "Getting the speech recogniser: 58 of 692 MB")
        time.sleep(0.05)
        self.lacks = ""
        return True

    def follow(self, said, part, began, level, hints=None, trouble=None):
        self.follows += 1
        self.deaf = trouble
        if self.troubles:
            raise self.troubles.pop(0)
        self.on = (said, part, began, level)
        while not self.stop.is_set():
            level(self.loud)
            if self.troubles:
                raise self.troubles.pop(0)
            self.stop.wait(0.02)

    def speak(self, lang):
        self.lang = lang

    def mute(self, on):
        self.muted = on

    def hears(self, text):
        self.own.append(text)

    def close(self):
        self.closed = True

    def say(self, *texts):
        """The last one is the finished sentence, the ones before it are what was understood on the way."""
        self.on[2]()
        for text in texts[:-1] or texts:
            self.on[1](text)
        self.on[0](texts[-1])

    def noise(self, text="hm"):
        """Something that sounded like speech, and was none."""
        self.on[2]()
        self.on[1](text)
        self.on[1]("")


class Lacking(Ears):
    """The recogniser is not on this computer yet."""

    def __init__(self, *given):
        super().__init__(*given)
        self.lacks = GOT


class Mouth:
    """A voice without a sound. A sentence lasts until the test says next(), or no time at all. The test and the thread of the voice use it at
    the same time, as with the real one."""

    def __init__(self, slow=False):
        self.lock = threading.RLock()
        self.slow, self.said, self.waiting, self.now, self.told, self.hushed, self.problem = slow, [], deque(), "", None, 0, ""

    def ready(self):
        return self.problem

    def say(self, text, more=False):
        with self.lock:
            self.waiting.append(text)
            idle = not self.now
        if idle:
            self.next()

    def next(self):
        with self.lock:
            now = self.now = self.waiting.popleft() if self.waiting else ""
            if now:
                self.said.append(now)
        self.told(now)
        if now and not self.slow:
            self.next()

    def hush(self):
        with self.lock:
            self.hushed += 1
            self.waiting.clear()
            spoke, self.now = self.now, ""
        if spoke:
            self.told("")

    def close(self):
        self.hush()


class Settable(Mouth):
    """One whose owner can choose how it sounds. It remembers how each sentence was said."""
    known = [{"id": "system Zira", "name": "Zira"}, {"id": "better 0", "name": "Ana"}]

    def __init__(self, slow=False):
        super().__init__(slow)
        self.how, self.sounds = {"pace": 0, "loud": 100, "choose": ""}, []
        for name in self.how:
            setattr(self, name, lambda value, name=name: self.how.update({name: value}))

    def voices(self):
        return self.known

    def next(self):
        before = len(self.said)
        if self.waiting:
            self.sounds.append((self.waiting[0], *self.how.values()))
        super().next()
        self.sounds = self.sounds[:max(before, len(self.said))]


class Speaker:
    """A loudspeaker without a sound, for the real Mouth."""

    def __init__(self):
        self.said, self.until = [], 0.0

    def problem(self):
        return ""

    def begin(self, sentence):
        self.said.append(sentence)
        self.until = time.monotonic() + 0.02

    def over(self):
        return time.monotonic() >= self.until

    def cut(self):
        self.until = 0.0

    close = cut


class Talk:
    """In place of core.conversation.Conversation: takes every word that comes while a request runs, and remembers what it was told."""
    brake = asking = None

    def __init__(self, why=""):
        self.why, self.runs, self.sends, self.words, self.known, self.held, self.halts, self.left = why, False, 0, [], [], False, 0, 0
        self.tell, self.warmed = None, 0

    def warm(self):
        """As the real one: what is wrong is told at once, in a thread of its own."""
        self.warmed += 1
        if self.why:
            self.tell("note", self.why, aloud=True)

    prepare = tidy = lambda self: ""

    def coming(self):
        self.sends += 1

    def taken(self):
        self.sends = max(0, self.sends - 1)

    def hear(self, text, cut=True):
        if self.runs or self.sends:
            self.words.append(text)
        return bool(self.runs or self.sends)

    def know(self, fact):
        self.known.append(fact)

    def hold(self, on, why=""):
        self.held = on

    def halt(self):
        self.halts, self.runs, self.sends = self.halts + 1, False, 0

    def abandon(self):
        self.left, self.runs = self.left + 1, False

    def unheard(self):
        return []


class Helper:
    """In place of the agent: does what a test wants while a request runs, and remembers what it was told meanwhile."""

    def __init__(self, call, stop, desk, mouth, work, why=""):
        self.call, self.stop, self.desk, self.voice, self.do = call, stop, desk, mouth, work
        self.brain, self.running, self.asked, self.parts, self.lines = SimpleNamespace(online=None, warm=lambda: None), "", [], {}, 0
        self.conversation = Talk(why)
        self.conversation.tell = call.tell
        self.goes = threading.Event()               # the work that waits for it goes on
        self.sings = False                          # music comes out of the loudspeaker

    def mouth(self, lang):
        self.spoke = lang
        return self.voice

    def hush(self):
        self.voice.hush()

    def says(self, *pieces):
        """What the model writes: one block, piece by piece."""
        self.lines += 1
        for piece in pieces:
            self.call.tell("say", piece, line=self.lines)
        self.call.tell("said", line=self.lines)

    def handle(self, text):
        self.stop.clear()
        self.hush()
        self.asked.append(text)
        self.conversation.runs = True
        try:
            result = self.do(self, text) or Result("answered", f"Finished {text}")
            if result.outcome == "answered":
                self.says(result.text)
        except Stopped:
            result = Result("stopped", "Stopped.")
        finally:
            self.running, self.conversation.runs = "", False
        for file in result.files:
            self.call.tell("file", file)
        self.call.tell("result", result=result)

    def operate(self, _=None, text=""):
        """Works in a program until the test lets it end."""
        self.running = "core"
        self.call.tell("step", "open Paint")
        while not self.goes.wait(0.005):
            if self.stop.is_set():
                raise Stopped()

    def plays(self):
        return self.sings

    def halt(self):
        self.stop.set()
        self.hush()

    def owner_did(self, what):
        pass

    def close(self):
        self.halt()


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.store, self.stop, self.clock = Store(self.home / "home"), threading.Event(), Clock()
        self.running = None

    def until(self, true, seconds=8, why=""):
        end = time.monotonic() + seconds
        while not true():
            if time.monotonic() > end:
                self.fail(why or f"it did not happen; states {self.desk.states[-6:]}, lines {self.desk.lines}, said {self.mouth.said}")
            time.sleep(0.005)

    def make(self, work=lambda helper, text: None, slow=False, lang="en", begin=True, ears=None, desk=None, why=""):
        """A call in which `work` is done for every request. `why`: Claude cannot be used."""
        self.desk, self.mouth = desk or Window(), Mouth(slow)
        self.made = []

        def make_ears(lang, stop):
            one = (ears or Ears)(lang, stop)
            self.made.append(one)
            return one
        with mock.patch.object(call_module.cli, "usual", lambda *_: Speech(lang=lang)):
            self.call = Call(self.store, self.stop, self.desk, make_ears, self.clock)
        self.agent = Helper(self.call, self.stop, self.desk, self.mouth, work, why)
        self.start(begin)

    def start(self, begin=True):
        self.call.open()
        self.ended = []

        def run():
            try:
                self.ended.append(self.call.run(self.agent))
            except Trouble as problem:
                self.ended.append(problem)
        self.running = threading.Thread(target=run, daemon=True)
        self.running.start()
        self.addCleanup(self.finish)
        if begin:
            self.until(lambda: self.desk.state == "ready")
            self.desk.on_call("begin")
            self.until(lambda: self.ears.on and self.desk.state in ("listening", "speaking"))

    @property
    def ears(self):
        return self.made[-1]

    def finish(self):
        self.call.leaving.set()
        self.running.join(5)
        self.assertFalse(self.running.is_alive(), "the call did not end")

    def busy(self, text="draw a circle in Paint"):
        """Something is being done in a program."""
        self.ears.say(text)
        self.until(lambda: self.agent.running)


class Words(unittest.TestCase):
    """What a sentence is by its words alone."""

    def test_kinds(self):
        for kind, sentences in {
            "stop": "stop|Stop!|stop it|please stop|cancel that|no no wait|no, no, no|never mind|stop stop stop|pará|para|basta|cancelá|dejalo|"
                    "no sigas|"
                    "forget it|okay stop now|that's enough|stop what you are doing|pará eso",
            "wait": "wait|hold on|one moment, please|wait a second|esperá|un momento|espera un momento|no wait|just a minute|hang on",
            "go on": "go on|continue|seguí|you can go on|okay, go on|continuá",
            "yes": "yes|ok|mhm|perfect|dale|sure",
            "no": "no|nope|no no",
            "hang up": "hang up|goodbye, hang up|chau, cortá|cortá|colgá|bye, please hang up|you can hang up now|end the call|chau, podés cortar",
            "goodbye": "goodbye|bye bye|chau|that's all, thanks|eso es todo|hasta luego",
            "mute": "stop listening|mute the microphone|dejá de escuchar|don't listen",
            "quiet": "be quiet|shut up|callate|silencio|stop talking",
            "aside": "hold on, I am on the phone|I'm in a meeting|I'll call you back|estoy al teléfono|te llamo después|not you|estoy en una reunión|"
                     "sorry, on the phone|"
                     "I wasn't talking to you|wait, I'm on the phone",
            "filler": "thanks|thank you very much|gracias|great, thanks|muy bien|hello",
            "": "no, the other one|make it red|bigger|open the calculator|stop the music|cancel the meeting on Friday|what time is it|para mañana poné una alarma|"
                "wait for the download and open it|close the window|cortá el video por la mitad|mute the sound|call Anna|"
                "I am in a hurry, open the mail|"
                "say goodbye to Tom in the mail|pasá la página",
        }.items():
            for sentence in sentences.split("|"):
                with self.subTest(sentence):
                    self.assertEqual(kind_of(sentence, "es" if re.search("[áéíóúñ]", sentence) else "en"), kind)

    def test_its_name(self):
        """As the recogniser wrote it down when the voices of Windows said it."""
        for text, rest in (("Lal air, open the calculator", "open the calculator"), ("Hey lao air what time is it", "what time is it"),
                           ("Lawl Air", ""), ("Lau, go on", "go on"), ("Hey Lalair, press 5", "press 5"), ("Hey, air, stop", "stop"),
                           ("Laler apreta el cinco", "apreta el cinco"), ("Open the calculator", None), ("Low air pressure brings rain", None),
                           ("Lola, come here", None), ("Hey, open the mail", None)):
            with self.subTest(text):
                found = call_module.NAME.match(text)
                self.assertEqual(found and text[found.end():], rest)

    def test_another_language(self):
        for lang, sentences in {"es": "speak Spanish|let's speak Spanish, please|hablemos en español|habla espanyol|switch to Spanish|"
                                      "i want us to talk in spanish|You want to talk in Spanish?|can we speak Spanish|change the language to Spanish|"
                                      "quiero hablar en español|I don't speak English|no hablo inglés|not English, Spanish|in Spanish, please|"
                                      "put it in Spanish|Espanol",
                                "en": "hablemos en inglés|speak English|cambiá a inglés, por favor",
                                "": "write it in Spanish|translate this to English|speak louder|hablá más fuerte|what is a Spanish guitar"}.items():
            for sentence in sentences.split("|"):
                with self.subTest(sentence):
                    self.assertEqual(language_wished(words_of(sentence))[0], lang)


class Answers(unittest.TestCase):
    """What counts as an answer to a question."""

    def heard(self, asked, said, over=False):
        return asked.heard(words_of(said), over)

    def check(self, asked, expected):
        for answer, sentences in expected.items():
            for sentence in sentences.split("|"):
                with self.subTest(sentence):
                    self.assertEqual(self.heard(asked, sentence), answer)

    def test_what_is_easy_to_take_back(self):
        self.check(Asked("I have tried 14 times and am not finished. Shall I go on?", ("yes", "no"), "no"), {
            "yes": "yes|yes, please|sure|ok|yes, go on|sí|dale",
            "no": "no|no, thanks|better not|no, don't",
            None: "the weather will be nice tomorrow|shall I go on|yes we can do that on Tuesday"})

    def test_sending_needs_its_name(self):
        for asked in (Asked("May I press button “Send” in “Mail”?", ("yes", "no"), "no", "To: ana@example.com\nLunch on Friday?", hard=True),
                      Asked("¿Puedo presionar botón “Enviar” en “Correo”?", ("yes", "no"), "no", "Para: ana@example.com", hard=True)):
            self.check(asked, {
                "yes": "yes, send it|send it|yes, send it to Ana|sí, mandalo|yes, please send the mail" if asked.text.startswith("May") else
                       "sí, mandalo|sí, envialo|mandáselo|sí, mandalo a Ana|dale, enviá",
                "no": "no|don't send it|no, to Tom|no lo mandes|yes, but not to him",
                "": "yes|sure|sí|yes, please|dale|yes, send it to Tom" if asked.text.startswith("May") else "yes|sure|sí|dale|sí, mandalo a Pedro",
                None: "the game starts at eight|may I press button Send in Mail|we were on a break"})

    def test_deleting_running_paying_and_the_power(self):
        for question, detail, good, bad in (
                ("Put 5 files into the recycle bin?", "a.txt\nb.txt", "yes, delete them|yes, throw them away|yes, a.txt and b.txt", "yes|okay"),
                ("¿Mando 5 archivos a la papelera?", "a.txt", "sí, borralos|sí, a la papelera|sí, eliminalos", "sí|dale|bueno"),
                ("Shut the computer down now? Programs with unsaved work will ask you first.", "", "yes, shut it down|yes, turn it off", "yes|ok"),
                ("¿Apago la computadora ahora?", "", "sí, apagala|apagala", "sí|claro"),
                ("May I run these commands?", "python -m unittest", "yes, run them|run them", "yes|go ahead"),
                ("May I press button “Buy now” in “Shop”?", "Total: 20 €", "yes, buy it|yes, pay", "yes|okay")):
            asked = Asked(question, ("yes", "no"), "no", detail, hard=True)
            for said, answer in [(one, "yes") for one in good.split("|")] + [(one, "") for one in bad.split("|")[:2]]:
                with self.subTest(f"{question} {said}"):
                    self.assertEqual(self.heard(asked, said), answer)

    def test_people_say_yes_in_many_ways(self):
        easy = Asked("I have tried 14 times and am not finished. Shall I go on?", ("yes", "no"), "no")
        hard = Asked("May I press button “Send” in “Mail”?", ("yes", "no"), "no", "To: ana@example.com", hard=True)
        for said in ("all right|go on|keep going|that's fine|sounds good|go for it|exactly|right|why not|sure, why not|I think so|no problem|bueno|"
                     "está bien|vale|de acuerdo|seguí|cómo no|por qué no|listo").split("|"):
            with self.subTest(said):
                self.assertEqual((self.heard(easy, said), self.heard(hard, said)), ("yes", ""))
        for said in "fine, send it|all right, send it|está bien, mandalo|go ahead and send it".split("|"):
            with self.subTest(said):
                self.assertEqual(self.heard(hard, said), "yes")
        for said, answer in (("not now", "no"), ("todavía no", "no"), ("is that the right one", None), ("good morning", None), ("thanks", None)):
            with self.subTest(said):
                self.assertEqual(self.heard(easy, said), answer)

    def test_its_own_question_from_the_loudspeaker_is_no_answer(self):
        asked = Asked("May I press button “Send” in “Mail”?", ("yes", "no"), "no", "", hard=True)
        self.assertIsNone(self.heard(asked, "press button send in mail", over=True))
        self.assertEqual(self.heard(asked, "yes, send it", over=True), "yes")

    def test_one_of_several(self):
        names = (r"C:\Work\Report March.docx", r"C:\Work\Report April.docx", r"C:\Old\Offer.pdf")
        asked = Asked("Which one?", names, names[0])
        for said, place in (("the second one", 1), ("the first", 0), ("number three", 2), ("the last one", 2), ("April", 1), ("the offer", 2),
                            ("la segunda", 1), ("el último", 2), ("report March please", 0)):
            with self.subTest(said):
                self.assertEqual(self.heard(asked, said), names[place])
        for said in ("the report", "yes", "what is this", "the green one"):
            with self.subTest(said):
                self.assertIsNone(self.heard(asked, said))

    def test_when_the_owner_typed_the_password(self):
        asked = Asked("Please type the password yourself, then say “go on”.", ("go on", "stop"), "stop")
        for said, answer in (("go on", "go on"), ("done", "go on"), ("listo", "go on"), ("I'm ready", "go on"), ("where was it again", None)):
            self.assertEqual(self.heard(asked, said), answer, said)


class ForTheEar(unittest.TestCase):
    say = Speech(lang="en")

    def test_short_answers_are_read_whole_and_without_signs(self):
        self.assertEqual(for_ear("**Paris** is the capital of France. See https://example.com/paris for more.", self.say),
                         ["Paris is the capital of France.", "See for more."])

    def test_of_a_long_list_only_the_beginning(self):
        text = "There are eight:\n\n" + "\n".join(f"- Fruit {n}" for n in range(1, 9))
        self.assertEqual(for_ear(text, self.say), ["There are eight:", "Fruit 1", "Fruit 2", "Fruit 3", "The other 5 are in the window."])
        self.assertEqual(for_ear("- One\n- Two\n- Three\n- Four", self.say), ["One", "Two", "Three", "Four"])

    def test_of_a_long_text_five_sentences(self):
        found = for_ear(" ".join(f"This is sentence number {n} of it." for n in range(1, 20)), self.say)
        self.assertEqual((len(found), found[-1]), (6, "The rest is in the window."))

    def test_what_only_an_eye_can_use(self):
        rest = "The rest is in the window."
        for text, said in (
                (r"I made “Report.docx” in C:\Users\ana\LAL Air.", ["I made “Report.docx” in LAL Air."]),
                (r"Moved C:\a b\one.txt and D:\two.txt to C:\new place", ["Moved one.txt and two.txt to new place"]),
                ("I read /home/ana/texts/notes.txt and/or 3/4 of it.", ["I read notes.txt and/or 3/4 of it."]),
                ("No server answers at 127.0.0.1:11434. Start the program Ollama, or write: air doctor", ["No server answers.", rest]),
                ("The model x:4b is not installed. Get it with: ollama pull x:4b\nInstalled now: –.", ["The model isn't installed.", rest]),
                ("Something went wrong (ValueError: list.index(x): x not in list). See the journal.", ["Something went wrong.", "See the journal."]),
                ("Pressed button “Seven”. “Display is 0” is “Display is 7” now.", ["Pressed button “Seven”.", "Display is 7."]),
                ("“Se muestra 0” ahora es “Se muestra 7”.", ["Se muestra 7."]), ("“Name” is “Ana” now.", ["“Name” is “Ana” now."]),
                ("Told it. “Save as” is in front now; new: field “Name”, button “Save.”.", ["Told it.", "“Save as” is in front now."]),
                ("Pressed button “More”. New: button “A. B.”, check box “Loud” ….", ["Pressed button “More”."]),
                ("Lo presioné; apareció: campo “Nombre”.", ["Lo presioné."]),
                ("What is new: it has “two” eyes.", ["What is new:", "it has “two” eyes."]),
                ("Get the one that fits, qwen3.5:4b? It is large.", ["Get the one that fits?", "It is large."]),
                ("(80 × 15 ÷ 100) = 12", ["12"]), ("5 km = 3.1 miles", ["5 km = 3.1 miles"])):
            with self.subTest(text):
                self.assertEqual(for_ear(text, self.say), said)

    def test_code_and_tables_are_only_mentioned(self):
        self.assertEqual(for_ear("```python\nprint(1)\n```", self.say), ["The rest is in the window."])

    def test_what_is_read_while_it_is_written_stays_the_same(self):
        text = "Here it is. The first point is short.\n\n1. One thing.\n2. Another thing.\n3. A third.\n4. And more.\n5. Still more.\n\nThat was all."
        whole = for_ear(text, self.say)
        for end in range(len(text)):
            found = for_ear(text[:end], self.say, over=False)
            self.assertEqual(found, whole[:len(found)], text[:end])


class CutTooEarly(unittest.TestCase):
    def test_no_sentence_ends_like_this(self):
        for text in ("abrí Paint y", "could you find some", "Could you find some?", "Can you read can read the", "write a poem about my",
                     "poné una alarma para el"):
            self.assertTrue(cut(text), text)
        for text in ("turn it on", "what is it for", "press y", "apretá la a", "who is it from", "poné una alarma a la una", "open Paint", "más grande", "sí",
                     "de una", "stop", "scroll up", "log in", "give me that"):
            self.assertFalse(cut(text), text)


class Beginning(Base):
    def test_the_window_is_there_before_anything_else(self):
        self.make(begin=False)
        self.assertEqual(self.desk.opened, 1)
        self.until(lambda: self.desk.state == "ready")
        self.assertEqual((self.ears.follows, self.mouth.said), (0, []))         # the microphone is still closed
        self.until(lambda: self.agent.conversation.warmed)
        self.desk.on_call("begin")
        self.until(lambda: self.ears.follows == 1)
        self.until(lambda: self.desk.state == "listening")
        self.assertEqual(self.mouth.said, [])                   # that it listens is seen

    def test_a_flaw_at_the_beginning_is_tried_again_and_then_told(self):
        """Two threads that loaded the same part stopped each other, and the window said “getting ready” for ever."""
        for times, state in ((1, "ready"), (2, "trouble")):
            left = [times]

            class Breaks(Ears):
                def __init__(self, *given):
                    if left[0]:
                        left[0] -= 1
                        raise RuntimeError("deadlock detected")
                    super().__init__(*given)
            with self.subTest(times):
                self.make(begin=False, ears=Breaks)
                self.until(lambda: self.desk.state == state)

    def test_every_part_is_loaded_before_the_threads_begin(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); from air.call import loaded; loaded(); print(*sys.modules)"
        ran = subprocess.run([sys.executable, "-c", code, str(Path(call_module.__file__).parents[1])], capture_output=True, text=True, timeout=60)
        self.assertEqual(ran.stderr, "")
        self.assertTrue({"air.voice.near", "air.voice.ears", "air.agent", "air.core.abilities", "air.study", "air.maker"} <= set(ran.stdout.split()))

    def test_a_missing_recogniser_is_fetched_after_asking(self):
        class Lacking(Ears):
            def __init__(self, *given):
                super().__init__(*given)
                self.lacks = GOT
        self.make(begin=False, ears=Lacking)
        self.until(lambda: self.desk.asked)
        self.assertIn("692 MB", self.desk.asked["text"])
        self.desk.on_call("begin")                              # pressed too early: the call begins as soon as it can hear
        self.desk.on_call("answered", "yes", self.desk.asked["number"])
        self.until(lambda: self.ears.follows == 1)
        self.assertIn(("loading", "Getting the speech recogniser: 58 of 692 MB", ""), self.desk.states)

    def test_without_a_recogniser_it_can_be_tried_again(self):
        class Lacking(Ears):
            def __init__(self, *given):
                super().__init__(*given)
                self.lacks = GOT
        self.make(begin=False, ears=Lacking)
        self.until(lambda: self.desk.asked)
        self.clock.more += 600                                  # nobody may be sitting there yet
        time.sleep(0.1)
        self.assertTrue(self.desk.asked)
        self.desk.on_call("answered", "no", self.desk.asked["number"])
        self.until(lambda: self.agent.conversation.warmed)
        self.until(lambda: self.desk.state == "ready")          # nothing is wrong: the owner did not want it now
        self.assertIn("cannot hear", self.desk.states[-1][1])
        self.desk.on_call("written", "open the mail")
        self.until(lambda: self.agent.asked == ["open the mail"])
        self.desk.on_call("begin")
        self.until(lambda: self.desk.asked)

    def test_no_microphone(self):
        class Deaf(Ears):
            def __init__(self, *given):
                super().__init__(*given)
                self.problem = "There is no microphone. Connect one and try again."
        self.make(begin=False, ears=Deaf)
        self.until(lambda: self.desk.state == "ready")
        self.desk.on_call("begin")
        self.until(lambda: self.desk.states[-1][:2] == ("trouble", "There is no microphone. Connect one and try again."))
        self.ears.problem = ""
        self.desk.on_call("begin")
        self.until(lambda: self.ears.follows)

    def test_the_button_works_again_when_nothing_has_changed(self):
        """The window keeps a pressed button grey until it is told a state."""
        self.make(begin=False)
        self.until(lambda: self.desk.state == "ready")
        self.ears.problem = "There is no microphone. Connect one and try again."
        for _ in range(3):
            told = len(self.desk.states)
            self.desk.on_call("begin")
            self.until(lambda: len(self.desk.states) > told and self.desk.state == "trouble")
        self.ears.problem = ""
        self.desk.on_call("begin")
        self.until(lambda: self.call.live)

    def test_a_stop_ends_only_the_question_that_was_open(self):
        self.make(begin=False, ears=lambda *given: Lacking(*given))
        self.until(lambda: self.desk.asked)
        self.desk.on_owner("escape twice")
        self.until(lambda: self.desk.state == "ready" and not self.desk.asked)
        self.desk.on_call("begin")
        self.until(lambda: self.desk.asked)
        self.desk.on_call("answered", "yes", self.desk.asked["number"])
        self.until(lambda: self.call.live)

    def test_a_flaw_while_it_looks_for_the_recogniser(self):
        broken = mock.patch.object(Ears, "missing", side_effect=[OSError("The disk is full."), ""])
        with broken:
            self.make(begin=False)
            self.until(lambda: self.desk.state == "trouble")
            self.assertIn("The disk is full.", self.desk.states[-1][1])
            self.desk.on_call("begin")
            self.until(lambda: self.call.live)

    def test_a_computer_without_a_voice(self):
        self.desk, self.mouth = Window(), Mouth()
        self.mouth.problem, self.made = "Windows has no voice for English.", []
        self.call = Call(self.store, self.stop, self.desk, lambda *given: self.made.append(Ears(*given)) or self.made[-1], self.clock)
        self.agent = Helper(self.call, self.stop, self.desk, self.mouth, lambda *_: None)
        self.call.say = Speech(lang="en")
        self.start(begin=False)
        self.until(lambda: "Windows has no voice for English." in self.desk.texts("air", "note"))
        self.desk.on_call("begin")
        self.until(lambda: self.ears.on)
        self.ears.say("open the mail")
        self.until(lambda: "Finished open the mail" in self.desk.texts("air", ""))
        self.assertEqual(self.mouth.said, [])


class Talking(Base):
    def test_a_request_is_shown_and_done(self):
        self.make()
        self.ears.on[2]()
        self.ears.on[1]("Open the")
        self.until(lambda: self.desk.states[-1] == ("hearing", "Open the", ""))
        self.ears.on[0]("Open the mail.")
        self.until(lambda: self.desk.texts("air", "") == ["Finished Open the mail."])
        self.assertEqual((self.agent.asked, self.desk.texts("you")), (["Open the mail."], ["Open the mail."]))
        self.until(lambda: self.desk.state == "listening" and self.desk.works[-1] is None)
        self.assertEqual(self.mouth.said, ["Finished Open the mail."])

    def test_an_answer_is_read_while_it_is_written(self):
        go = threading.Event()

        def work(helper, text):
            for piece in ("The sky ", "is **blue**. ", "That is because"):
                helper.call.tell("say", piece, line=1)
            go.wait(3)
            helper.call.tell("say", " of the air.", line=1)
            helper.call.tell("said", line=1)
            return Result("done", "")
        self.make(work)
        self.ears.say("why is the sky blue?")
        self.until(lambda: self.mouth.said == ["The sky is blue."])
        self.until(lambda: any("because" in text for text in self.desk.texts("air")))
        go.set()
        self.until(lambda: self.mouth.said == ["The sky is blue.", "That is because of the air."])
        self.until(lambda: self.desk.texts("air") == ["The sky is blue. That is because of the air."])

    def test_it_is_silent_as_soon_as_somebody_speaks(self):
        self.make(lambda *_: Result("answered", "One is here. Two is there. Three is gone."), slow=True)
        self.ears.say("what do you see?")
        self.until(lambda: self.mouth.now == "One is here." and self.desk.state == "speaking")
        self.ears.on[2]()                                       # somebody begins to speak
        self.until(lambda: self.mouth.now == "", seconds=0.3)
        self.ears.on[1]("and")
        self.until(lambda: self.desk.states[-1][:2] == ("hearing", "and"))
        self.ears.on[0]("and now open the mail")
        self.until(lambda: len(self.agent.asked) == 2)
        self.assertNotIn("Two is there.", self.mouth.said)

    def test_it_goes_on_when_that_was_nothing(self):
        self.make(lambda *_: Result("answered", "One is here. Two is there."), slow=True)
        self.ears.say("what do you see?")
        self.until(lambda: self.mouth.now == "One is here.")
        self.ears.noise()
        self.until(lambda: self.mouth.said == ["One is here."] * 2)
        self.mouth.next()
        self.until(lambda: self.mouth.now == "Two is there.")
        self.assertEqual(len(self.agent.asked), 1)

    def test_go_on_when_nothing_is_left_to_read(self):
        """The agent knows what was stopped or ended half done."""
        self.make()
        self.ears.say("go on")
        self.until(lambda: self.agent.asked == ["go on"])

    def test_wait_and_go_on_while_it_speaks(self):
        self.make(lambda *_: Result("answered", "One is here. Two is there. Three is gone."), slow=True)
        self.ears.say("what do you see?")
        self.until(lambda: self.mouth.now == "One is here.")
        self.mouth.next()
        self.until(lambda: self.mouth.now == "Two is there.")   # another thread gives it to the voice
        self.ears.say("wait")
        self.ears.noise()
        self.clock.more += 60
        time.sleep(0.15)
        self.assertEqual((self.mouth.now, self.mouth.said), ("", ["One is here.", "Two is there."]))
        self.ears.say("go on")
        self.until(lambda: self.mouth.now == "Two is there.")
        self.mouth.next()
        self.until(lambda: self.mouth.now == "Three is gone.")
        self.assertEqual(self.agent.asked, ["what do you see?"])

    def test_the_voice_says_everything_once(self):
        """The real voice says a text in pieces and tells each of them. What was said once came again after every noise."""
        self.make(lambda *_: Result("answered", "One is here. Two is there."))
        speaker = Speaker()
        self.agent.voice = RealMouth("en", speaker=speaker)
        self.ears.say("what do you see?")
        self.until(lambda: speaker.said == ["One is here.", "Two is there."])
        self.call.tell("note", "Reminder: call Anna", bell=True)
        self.until(lambda: speaker.said[2:] == ["Reminder:", "call Anna"])
        self.until(lambda: not self.call.aloud.busy)
        self.ears.noise()
        time.sleep(0.1)
        self.assertEqual(len(speaker.said), 4)
        self.until(lambda: not self.call.aloud.busy)

    def test_a_yes_to_a_question_in_the_answer(self):
        self.make(lambda _, text: Result("answered", "I am not sure. Shall I look for it?") if "who" in text else None)
        self.ears.say("who won?")
        self.until(lambda: self.mouth.said[-1:] == ["Shall I look for it?"])
        self.until(lambda: not self.call.pending)
        self.ears.say("yes, please")
        self.until(lambda: self.agent.asked == ["who won?", "yes, please"])

    def test_what_did_not_work_is_told(self):
        self.make(lambda *_: Result("failed", "I cannot reach Claude."))
        self.ears.say("pay in the shop")
        self.until(lambda: self.mouth.said == ["I can't reach Claude."])
        self.until(lambda: self.desk.texts("air", "failed") == ["I cannot reach Claude."])
        self.until(lambda: any(work and work["phase"] == "failed" for work in self.desk.works))
        self.clock.more += 21
        self.until(lambda: self.desk.works[-1] is None)

    def test_a_reminder_is_spoken(self):
        self.make()
        self.call.tell("note", "Reminder: call Anna", bell=True)
        self.until(lambda: self.mouth.said == ["Reminder:", "call Anna"])

    def test_a_reminder_does_not_wait_for_go_on(self):
        self.make(Helper.operate)
        self.busy()
        self.ears.say("wait")
        self.until(lambda: self.call.waits)
        self.call.tell("note", "Reminder: call Anna", bell=True)
        self.until(lambda: self.mouth.said[-2:] == ["Reminder:", "call Anna"])
        self.assertTrue(self.call.waits)

    def test_files_can_be_opened_and_programs_cannot(self):
        files = [str(self.home / "Report.docx"), str(self.home / "setup.exe")]
        self.make(lambda *_: Result("done", "Made it.", files=files))
        self.ears.say("write a report")
        self.until(lambda: self.desk.texts("air", "file") == files)
        for path in (*files, r"C:\Windows\System32\cmd.exe"):
            self.desk.on_call("open", path)
        self.until(lambda: len(self.desk.places) == 2)
        self.assertEqual(sorted(self.desk.places), sorted([files[0], str(self.home)]))

    def test_a_wish_for_a_language(self):
        """Said or typed. The next call begins with the language that was chosen, and the listening never stops."""
        self.make()
        first = self.ears
        self.ears.say("speak Spanish please")
        self.until(lambda: self.desk.texts("air", "note") == ["Ahora hablo en español."])
        self.until(lambda: self.ears.lang == "es" and self.desk.lang == "es")
        self.assertEqual((self.store["language"], self.agent.asked), ("es", ["speak Spanish please"]))      # Claude answers in it as well
        self.desk.on_call("written", "hablá en inglés")
        self.until(lambda: self.ears.lang == "en" and self.desk.lang == "en")
        self.assertEqual((self.ears is first, first.follows, first.stop.is_set()), (True, 1, False))
        self.ears.say("abrí el correo y mostrame los mensajes nuevos")
        self.until(lambda: len(self.agent.asked) == 3 and not self.call.pending)
        self.assertEqual(self.desk.lang, "en")                  # they said what they want

    def test_the_window_speaks_as_its_owner_does(self):
        self.make()
        self.ears.say("abrí Paint")                             # too little to tell
        self.until(lambda: self.agent.asked and not self.call.pending)
        self.assertEqual(self.desk.lang, "en")
        self.ears.say("abrí el correo y mostrame los mensajes nuevos")
        self.until(lambda: self.desk.lang == "es" and self.ears.lang == "es")
        self.assertEqual(self.store["language"], "")
        self.ears.say("now close the window that you have opened")
        self.until(lambda: self.desk.lang == "en")


class Seen(Base):
    """What the window shows of the work."""

    def work(self, **wanted):
        """Waits until the window shows this."""
        self.until(lambda: self.desk.works[-1] and {key: self.desk.works[-1][key] for key in wanted} == wanted, why=f"{wanted}")

    def test_the_steps_and_how_it_goes(self):
        go = threading.Semaphore(0)

        def work(helper, text):
            helper.running = "core"
            for kind, words in (("status", "Thinking …"), ("step", "Looking for bees"), ("status", "Reading page 1 of 3 …"),
                                ("status", "Reading page 2 of 3 …")):
                helper.call.tell(kind, words)
                go.acquire(timeout=3)
            return Result("answered", "Bees fly.")
        self.make(work)
        self.ears.say("research how bees fly")
        self.work(request="research how bees fly", phase="working", steps=[], text="Thinking")
        go.release()
        self.work(steps=["Looking for bees"], marks=["now"], at=0, of=0)
        go.release()
        self.work(steps=["Looking for bees", "Reading page 1 of 3"], marks=["done", "now"])
        go.release()
        self.work(steps=["Looking for bees", "Reading page 2 of 3"], marks=["done", "now"])
        go.release()
        self.until(lambda: self.mouth.said == ["Bees fly."])
        self.until(lambda: self.desk.works[-1] is None)         # an answer is its own end

    def test_an_empty_question(self):
        say, spanish = Speech(lang="en"), Speech(lang="es")
        for text, request, speech, whole in (
                ("Todavía falta: “”. ¿Lo hago yo?", "abrí Paint", spanish, "Todavía falta: “abrí Paint”. ¿Lo hago yo?"),
                ("Still to do: . Shall I do it for you?", "open Paint", say, "Still to do: “open Paint”. Shall I do it for you?"),
                ("Todavía falta: Presionar “”. ¿Lo hago yo?", "abrí Paint", spanish, "Todavía falta: Presionar algo sin nombre. ¿Lo hago yo?"),
                ("May I press button “” in “Mail”?", "send it", say, "May I press button without a name in “Mail”?"),
                ("What shall the file “a” be called?", "", say, "What shall the file “a” be called?")):
            with self.subTest(text):
                self.assertEqual(call_module.filled(text, speech, request), whole)
        self.make(lambda helper, _: Result("answered", helper.call.ask("Still to do: “”. Shall I do it for you?") + helper.call.ask("“ ”?" * 0)))
        self.ears.say("open the mail")
        self.until(lambda: self.desk.asked)
        self.assertEqual(self.desk.asked["text"], "Still to do: “open the mail”. Shall I do it for you?")
        self.clock.more += 1
        self.desk.on_call("answered", "yes", self.desk.asked["number"])
        self.until(lambda: "yesno" in self.desk.texts("air"))   # the second one had no words, so nobody was asked


class During(Base):
    """Listening goes on while something runs."""

    def test_the_buttons_do_not_wait_for_a_second_esc(self):
        self.make(lambda *_: None)
        done = threading.Event()
        self.agent.owner_did = lambda what: done.wait(5)
        began = time.monotonic()
        self.desk.on_owner("escape")
        self.assertLess(time.monotonic() - began, 1)
        done.set()

    def test_a_stop_acts_on_the_words_so_far(self):
        self.make(Helper.operate)
        self.busy()
        self.ears.on[2]()
        began = time.monotonic()
        self.ears.on[1]("stop")
        self.assertTrue(self.stop.is_set())                     # before the callback is over
        self.until(lambda: self.agent.running == "", seconds=0.33)
        self.assertLess(time.monotonic() - began, 0.33)
        self.until(lambda: "stopped" in self.desk.forms)        # the window shows it, too
        self.until(lambda: "Stopped." in self.desk.texts("air"))
        self.ears.on[0]("stop")
        time.sleep(0.05)
        self.assertEqual((self.agent.asked, self.mouth.said), (["draw a circle in Paint"], []))
        self.until(lambda: self.desk.works[-1] is None)

    def test_a_stop_also_drops_what_was_waiting(self):
        self.make(Helper.operate)
        self.busy()
        self.ears.say("open the calculator")
        self.ears.say("no no wait")
        self.until(lambda: not self.call.pending)
        self.ears.say("open the mail")
        self.until(lambda: len(self.agent.asked) == 2)
        self.assertEqual(self.agent.asked[1], "open the mail")

    def test_para_is_a_stop_only_when_nothing_follows(self):
        self.make(Helper.operate, lang="es")
        self.busy("dibujá un círculo en Paint")
        self.ears.on[2]()
        self.ears.on[1]("Para")
        self.assertTrue(self.agent.conversation.held)         # the hands rest at once
        self.ears.on[1]("Para mañana")
        self.clock.more += 1
        time.sleep(0.12)
        self.assertFalse(self.stop.is_set())
        self.ears.on[0]("para mañana poné una alarma a las 8")
        self.until(lambda: not self.agent.conversation.held)
        self.ears.on[2]()
        self.ears.on[1]("Para")
        self.clock.more += 0.4                                  # and nothing more comes
        self.until(lambda: self.call.stops)                     # the event itself is taken back as soon as the work has ended

    def test_wait_before_the_work_has_begun(self):
        """The agent lets the hands go when a request begins."""
        ready = threading.Event()

        def work(helper, text):
            ready.wait(3)
            helper.conversation.hold(False)
            helper.operate()
        self.make(work)
        self.ears.say("draw a circle in Paint")
        self.until(lambda: self.agent.asked)
        self.ears.say("wait")
        ready.set()
        self.until(lambda: self.agent.running)
        self.until(lambda: self.agent.conversation.held)
        self.ears.say("go on")
        time.sleep(0.12)
        self.assertFalse(self.agent.conversation.held)

    def test_while_it_waits_it_says_nothing(self):
        self.make(Helper.operate)
        self.busy()
        self.ears.say("wait")
        for _ in range(3):
            self.clock.more += 21
            time.sleep(0.1)
        self.assertEqual(self.mouth.said, [])

    def test_who_wants_something_new_does_not_wait_any_more(self):
        self.make(Helper.operate)
        self.busy()
        self.ears.say("wait")
        self.assertTrue(self.agent.conversation.held)
        self.ears.say("open the calculator")
        self.assertFalse(self.agent.conversation.held)
        self.assertEqual(self.agent.conversation.words, ["open the calculator"])        # what runs hears it at once
        self.assertEqual(self.call.pending, 1)

    def decides(self, running="", answer=""):
        """A first request that the model still thinks about, until something ends it."""
        def work(helper, text):
            if len(helper.asked) > 1:
                return Result("done", "Did it.")
            helper.running = running
            if answer:
                self.call.tell("say", answer)
            while not helper.goes.wait(0.005):
                if self.stop.is_set():
                    raise Stopped()
        self.make(work)

    def leaves_a_card(self, name="one", text="waiting\ntitle: New front page\n"):
        folder = self.store.outbox() / "approvals" / name
        folder.mkdir(parents=True)
        (folder / "status.md").write_text(text, encoding="utf-8")
        return folder / "status.md"

    def with_a_card(self, **how):
        """A call in which a card waits, and has been told."""
        with mock.patch.object(call_module, "CARDS", 0.02):
            self.make(**how)
            card = self.leaves_a_card()
            self.until(lambda: self.desk.card and self.desk.card["hears"] and any("New front page" in text for text in self.desk.texts("air")))
            self.until(lambda: not self.call.aloud.busy or self.mouth.slow and self.mouth.now and self.mouth.next())
        return card

    def test_a_card_that_waits_is_shown_told_and_approved_aloud(self):
        card = self.with_a_card()
        self.assertIn("This waits for your OK: New front page", " ".join(self.mouth.said))
        self.assertIn("Only they can answer it", str(self.agent.conversation.known))
        self.ears.say("Yes, approve it.")
        self.until(lambda: self.desk.card["foot"] == "done")
        self.assertEqual((card.read_text(encoding="utf-8"), self.agent.asked), ("waiting\ntitle: New front page\n", []))
        self.clock.more += 7
        self.until(lambda: patiently(card.read_text) == "approved\ntitle: New front page\n")
        self.until(lambda: self.desk.card is None)

    def test_after_a_press_the_whole_reason_is_waited_for(self):
        card = self.with_a_card()
        self.call.tones = lambda name: None
        self.desk.on_call("mute")
        self.until(lambda: self.call.muted)
        self.call.pressed("")
        self.until(lambda: not self.call.muted and self.ears.on)
        self.call._opened()
        self.ears.say("Send it back")
        self.until(lambda: self.call.approvals.asks)
        self.ears.say("the picture")
        self.clock.more += 2
        time.sleep(0.15)
        self.assertTrue(self.call.approvals.asks, "half a reason is none")
        self.ears.say("is too dark")
        self.clock.more += 3
        self.until(lambda: self.desk.card["foot"] == "done")
        self.clock.more += 7
        self.until(lambda: "the picture" in (text := patiently(card.read_text)) and "is too dark" in text)
        self.assertEqual(self.agent.asked, [])

    def test_a_card_is_sent_back_aloud(self):
        """The reason in the same sentence, or in the next one. What is for Claude goes to Claude all the same."""
        card = self.with_a_card()
        self.ears.say("What is on my screen?")
        self.until(lambda: self.agent.asked == ["What is on my screen?"])
        self.ears.say("Send it back.")
        self.until(lambda: self.desk.card["foot"] == "why" and not self.call.aloud.busy)
        self.ears.say("Never mind.")
        self.until(lambda: self.desk.card["foot"] == "ask")
        self.ears.say("Send it back.")
        self.until(lambda: self.desk.card["foot"] == "why" and not self.call.aloud.busy)
        self.ears.say("The offers are the ones of last year.")
        self.until(lambda: self.desk.card["foot"] == "done")
        self.assertEqual(self.desk.card["why"], "The offers are the ones of last year.")
        self.ears.say("Undo.")
        self.until(lambda: self.desk.card["foot"] == "why")
        self.call.happened("card", "cancel", self.desk.card["number"])
        self.ears.say("Send it back, because the button is too small.")
        self.until(lambda: self.desk.card["why"] == "the button is too small")
        self.finish()                                                       # LAL Air is closed within the seconds of Undo
        self.assertEqual(card.read_text(encoding="utf-8"), "sent back\nthe button is too small\ntitle: New front page\n")
        self.assertEqual(self.agent.asked, ["What is on my screen?"])

    def test_a_card_is_answered_by_typing_and_by_pressing(self):
        self.with_a_card()
        self.call.happened("written", "approve")
        self.until(lambda: self.desk.card["foot"] == "done")
        self.call.happened("card", "undo", self.desk.card["number"])
        self.until(lambda: self.desk.card["foot"] == "ask")
        self.call.happened("card", "approve", self.desk.card["number"])
        self.until(lambda: self.desk.card["foot"] == "done")
        self.assertEqual(self.agent.asked, [])

    def test_the_voice_of_air_approves_nothing(self):
        """Its own words come back through the microphone while it says them."""
        self.with_a_card(slow=True, work=lambda helper, text: helper.says("I would approve it. "))
        self.ears.say("Should I take the new page?")
        self.until(lambda: self.mouth.now.startswith("I would"))
        self.ears.say("approve it")
        time.sleep(0.2)
        self.assertEqual(self.desk.card["foot"], "ask")

    def test_a_question_about_the_work_comes_before_a_card(self):
        self.with_a_card(work=lambda helper, text: helper.call.ask("May I press button “Send” in “Mail”?", ("yes", "no"), "no", ""))
        self.ears.say("send the letter")
        self.until(lambda: self.desk.asked)
        self.ears.say("no")
        self.until(lambda: not self.desk.asked)
        self.assertEqual(self.desk.card["foot"], "ask")

    def test_a_card_before_and_after_the_call(self):
        """It is shown while LAL Air is open. It is only said when somebody can hear it, and once."""
        with mock.patch.object(call_module, "CARDS", 0.02):
            self.make(begin=False)
            self.until(lambda: self.desk.state == "ready")
            self.leaves_a_card()
            self.until(lambda: self.desk.card)
            time.sleep(0.1)
            self.assertEqual((self.desk.card["hears"], self.mouth.said), (False, []))
            self.desk.on_call("begin")
            self.until(lambda: self.desk.card["hears"] and "This waits for your OK: New front page" in " ".join(self.mouth.said))
            self.desk.on_call("mute")
            self.until(lambda: not self.desk.card["hears"])
            self.assertEqual(len([text for text in self.mouth.said if "New front page" in text]), 1)

    def test_a_card_where_there_is_no_window_for_it(self):
        """As on Linux: its page stands in the conversation, and it is answered aloud or by writing."""
        desk = Window()
        desk.cards = False
        with mock.patch.object(call_module, "CARDS", 0.02):
            self.make(desk=desk)
            card = self.leaves_a_card()
            page = card.parent / "card.html"
            page.write_text("<p>All of it</p>", encoding="utf-8")
            self.until(lambda: any("New front page" in text for text in self.desk.texts("air")) and not self.call.aloud.busy)
        self.ears.say("Approve it.")
        self.until(lambda: self.call.approvals.foot == "done")
        self.assertIsNone(self.desk.card)

    def test_what_happened_can_be_read_in_a_file(self):
        self.make(Helper.operate)
        self.busy()
        self.call.log("heard", "“Abrí Paint”")
        opened = []
        self.desk.open_place = opened.append
        self.call.happened("log")
        self.until(lambda: opened)
        self.assertIn("“Abrí Paint”", Path(opened[0]).read_text(encoding="utf-8"))

    def test_the_words_of_a_song(self):
        """Without anything that takes the loudspeaker out of the microphone, somebody sings into the call. Claude is told, and decides."""
        self.make()
        self.agent.sings = self.ears.plain = True
        self.ears.say("yesterday all my troubles seemed so far away")
        self.until(lambda: self.agent.asked)
        self.assertIn("Music or a video plays at this moment", str(self.agent.conversation.known))

    def test_a_stop_that_is_on_its_way_does_not_end_the_next_request(self):
        self.make(Helper.operate)
        self.busy()
        order = []

        def stop():
            time.sleep(0.3)
            order.append("stopped")
        self.desk.stop = stop
        self.agent.do = lambda *_: order.append("asked")
        self.ears.say("stop")
        self.ears.say("open the calculator")
        self.until(lambda: "asked" in order)
        self.assertEqual((order[0], order[-1]), ("stopped", "asked"))
        self.assertNotIn("Stopped.", self.mouth.said)

    def test_two_requests_at_once(self):
        self.make()
        sent = [threading.Thread(target=self.call.request, args=(f"request {n}",)) for n in range(8)]
        for thread in sent:
            thread.start()
        self.until(lambda: len(self.agent.asked) == 8 and not self.call.pending)
        self.assertEqual(sorted(self.agent.asked), sorted(f"request {n}" for n in range(8)))

    def test_a_stop_between_two_requests_is_not_lost(self):
        """The agent forgets an old stop when it begins. One that came right before must hold all the same."""
        begins = threading.Event()

        class Slow(Helper):
            def handle(self, text):
                begins.set()
                time.sleep(0.1)
                super().handle(text)
        with mock.patch(f"{__name__}.Helper", Slow):
            self.make(Slow.operate)
        self.ears.say("draw a circle in Paint")
        begins.wait(2)
        self.ears.say("stop")
        self.until(lambda: self.agent.asked and not self.call.pending)
        self.until(lambda: any("Stopped" in text for text in self.desk.texts("air")))

    def test_it_is_called_by_name(self):
        self.make(Helper.operate)
        self.busy()
        self.ears.say("Hey LAL Air, with a small hat on top")
        self.assertEqual(self.agent.conversation.words, ["Hey LAL Air, with a small hat on top"])

    def test_what_is_typed_while_it_works(self):
        self.make(Helper.operate)
        self.busy()
        self.desk.on_call("written", "with a small hat on top")
        self.assertEqual(self.agent.conversation.words, ["with a small hat on top"])
        self.desk.on_call("written", "stop")
        self.until(lambda: not self.call.pending)

    def test_a_sentence_in_two_parts_is_one_request(self):
        for half, rest, whole in (("abrí Paint y", "dibujá un círculo", "abrí Paint y\ndibujá un círculo"),
                                  ("could you find some", "recipes with lentils and rice", "could you find some\nrecipes with lentils and rice")):
            with self.subTest(half):
                self.make()
                self.ears.say(half)
                self.until(lambda: self.desk.states[-1][:2] == ("hearing", half))      # the window shows that it still listens
                self.clock.more += 1.5
                self.ears.say(rest)
                self.until(lambda: self.agent.asked and not self.call.pending)
                self.assertEqual((self.agent.asked, self.desk.texts("you")), ([whole], [half, rest]))
                self.finish()

    def test_the_rest_may_take_long_when_it_began_in_time(self):
        self.make()
        self.ears.say("open Paint and")
        self.clock.more += 1.5
        self.ears.on[2]()
        self.clock.more += 5
        self.ears.on[1]("draw")
        time.sleep(0.15)
        self.assertEqual(self.agent.asked, [])
        self.ears.on[0]("draw a circle")
        self.until(lambda: self.agent.asked == ["open Paint and\ndraw a circle"])

    def test_nothing_comes_after_the_beginning(self):
        self.make()
        self.ears.say("abrí Paint y")
        time.sleep(0.15)
        self.assertEqual(self.agent.asked, [])
        self.clock.more += 2.1
        self.until(lambda: self.agent.asked == ["abrí Paint y"])


class Hanging(Base):
    """Nobody has to close the window because something in LAL Air hangs or breaks."""

    def setUp(self):
        super().setUp()
        self.stop, self.wakes = call_module.Halt(), threading.Event()
        self.addCleanup(self.wakes.set)

    def hangs(self, running=""):
        """The first request hangs where no stop reaches it, until the test wakes it up."""
        self.after = []

        def work(helper, text):
            if len(helper.asked) > 1:
                return Result("done", "Did it.")
            helper.running = running
            self.wakes.wait(30)
            for deed in (lambda: self.stop.is_set() or self.after.append("no stop"), lambda: self.call.tell("step", "press “Send”"),
                         lambda: self.call.allows("Shall I go on?")):
                try:
                    deed()
                    self.after.append("went on")
                except Stopped:
                    self.after.append("stopped")
            return Result("done", "Too late.")
        self.make(work)
        self.ears.say("what stands in the window?")
        self.until(lambda: self.agent.asked and self.agent.running == running)

    def test_work_that_hangs_is_told_and_given_up(self):
        self.hangs()
        self.clock.more += call_module.SLOW + 1
        self.until(lambda: "This takes unusually long." in self.mouth.said)
        time.sleep(0.2)
        self.assertEqual((self.mouth.said.count("This takes unusually long."), self.call.pending), (1, 1))
        self.clock.more += call_module.HANGS
        self.until(lambda: any("what stands in the window?” did not get any further" in text for text in self.desk.texts("air")))
        self.assertTrue(self.stop.is_set())
        time.sleep(0.2)
        self.clock.more += call_module.LETS_GO + 1
        self.until(lambda: not self.call.pending)
        self.ears.say("open the calculator")
        self.until(lambda: self.agent.asked[1:] == ["open the calculator"] and not self.call.pending)
        self.wakes.set()

    def test_what_was_left_behind_does_nothing_when_it_wakes_up(self):
        self.hangs("core")
        self.ears.say("stop")
        self.ears.say("open the calculator")
        time.sleep(0.2)
        self.assertEqual(len(self.agent.asked), 1)                  # it gets a moment to end by itself
        self.clock.more += call_module.LETS_GO + 1
        self.until(lambda: self.agent.asked[1:] == ["open the calculator"] and not self.call.pending)
        self.assertEqual(self.agent.conversation.left, 1)
        self.assertFalse(self.stop.is_set())
        self.wakes.set()
        self.until(lambda: len(self.after) == 3)
        self.assertEqual(self.after, ["went on", "stopped", "stopped"])
        time.sleep(0.1)
        self.assertNotIn("Too late.", self.desk.texts("air"))
        self.ears.say("open the notes")                             # and there is one worker, not two
        self.until(lambda: self.agent.asked[2:] == ["open the notes"] and not self.call.pending)

    def test_a_worker_that_died_is_replaced(self):
        def work(helper, text):
            if len(helper.asked) == 1:
                raise SystemExit
        self.make(work)
        with mock.patch("threading.excepthook"):
            self.ears.say("open the notes")
            self.until(lambda: "Something in me broke" in " ".join(self.mouth.said))
        self.ears.say("open the calculator")
        self.until(lambda: self.agent.asked == ["open the notes", "open the calculator"] and not self.call.pending)

    def test_who_takes_their_time_does_not_hang(self):
        """A step that waits, for which the conversation has a limit of its own, and an owner who said “wait”."""
        for case in ("core", "wait"):
            with self.subTest(case):
                self.wakes.clear()
                self.hangs("core" if case == "core" else "")
                if case == "wait":
                    self.ears.say("wait")
                    self.until(lambda: self.call.waits)
                self.clock.more += call_module.HANGS + 10
                time.sleep(0.2)
                self.assertFalse(self.stop.is_set())
                self.assertNotIn("This takes unusually long.", self.mouth.said)
                self.wakes.set()
                self.until(lambda: not self.call.pending or self.desk.asked)
                self.ears.say("stop")
                self.finish()

    def test_a_stop_that_hangs_does_not_hold_up_the_next_request(self):
        self.make(Helper.operate)
        self.busy()
        self.desk.stop = lambda: self.wakes.wait(30)
        with mock.patch.object(call_module, "LETS_GO", 0.3):
            self.ears.say("stop")
            self.until(lambda: not self.call.pending)
            self.agent.do = lambda helper, text: None
            self.ears.say("open the calculator")
            self.until(lambda: self.agent.asked[1:] == ["open the calculator"] and not self.call.pending)


class NothingIsLost(Base):
    """What was heard perfectly was “not used” or “dropped”, and answers came when nobody waited for them any more."""

    def test_a_sentence_in_the_moment_when_a_question_opens(self):
        """It began before “May I look this up?” stood there, and was passed over."""
        answers = []

        def work(helper, text):
            helper.running = "research"
            if len(helper.asked) == 1:
                helper.goes.wait(3)
                answers.append(helper.call.ask("May I look this up on the web: “carve wooden spoon”?"))
        self.make(work)
        self.ears.say("look it up on the web")
        self.until(lambda: self.agent.running)
        self.ears.on[2]()
        self.agent.goes.set()
        self.until(lambda: self.desk.asked)
        self.ears.on[0]("No, I never told you to write a love letter")
        self.until(lambda: answers == ["no"])                   # other words are no yes, and Claude hears them
        self.assertEqual(self.agent.conversation.words, ["No, I never told you to write a love letter"])

    def test_nothing_else_presses_dont_save(self):
        about = Asked("“Blender” has unsaved changes. What shall I do?", ("Save", "Don't Save", "Cancel"), "")
        for text, option in (("save", "Save"), ("save it", "Save"), ("no, cancel", "Cancel"), ("I don't want to save it", "Don't Save"),
                             ("say it again", None), ("close blender", None), ("yes", None), ("I don't know", None),
                             ("if you are not sure how to save it then look it up", None)):
            self.assertEqual(about.heard(words_of(text)), option, text)

    def test_noise_does_not_make_it_begin_again_and_again(self):
        self.make(lambda *_: Result("answered", "One is here. Two is there."), slow=True)
        self.ears.say("what do you see?")
        said = ["One is here."]
        self.until(lambda: self.mouth.said == said)
        for more in ("One is here.", "Two is there.", "Two is there."):
            self.ears.noise()
            said.append(more)
            self.until(lambda: self.mouth.said == said and self.call.aloud.now == more)


class Questions(Base):
    def asks(self, question="May I press button “Send” in “Mail”?", detail="To: ana@example.com", options=("yes", "no")):
        """Work that puts a question, and what became of it."""
        self.answers = []

        def work(helper, text):
            helper.running = "core"
            answer = helper.call.ask(question, options, "no", detail)
            self.answers.append(answer)
            return Result("done", "Sent.") if answer == "yes" else Result("declined", "Not done: I need your yes for that.")
        self.make(work)
        self.ears.say("send it")
        self.until(lambda: self.desk.asked and self.call.asked and self.call.asked.read)

    def later(self):
        """After the owner had the time to understand the question."""
        self.clock.more += 1

    def test_the_button_is_enough(self):
        self.asks()
        self.desk.on_call("answered", "yes", self.desk.asked["number"])
        self.until(lambda: self.answers == ["yes"])

    def test_a_button_of_an_older_question_does_nothing(self):
        self.asks()
        self.desk.on_call("answered", "yes", self.desk.asked["number"] - 1)
        time.sleep(0.1)
        self.assertEqual(self.answers, [])

    def test_what_began_before_the_question_is_no_answer(self):
        self.make(lambda helper, text: None)
        self.ears.on[2]()                                       # somebody begins to speak
        asked = []
        thread = threading.Thread(target=lambda: asked.append(self.call.ask("Shall I go on?")), daemon=True)
        thread.start()
        self.until(lambda: self.desk.asked)
        self.ears.on[0]("yes")
        time.sleep(0.1)
        self.assertEqual(asked, [])
        self.later()
        self.ears.say("yes")
        self.until(lambda: asked == ["yes"])

    def test_a_question_waits_for_who_said_wait(self):
        self.asks()
        self.later()
        self.ears.say("hold on")
        self.clock.more += 200
        time.sleep(0.15)
        self.assertEqual((self.answers, bool(self.desk.asked)), ([], True))
        self.ears.say("yes, send it")
        self.until(lambda: self.answers == ["yes"])

    def test_an_answer_in_the_window_silences_the_question(self):
        for what, answer in (("answered", "no"), ("written", "no")):
            with self.subTest(what):
                self.asks()
                self.call.aloud.now, hushed = "May I press button “Send” in “Mail”?", self.mouth.hushed
                self.desk.on_call(what, answer, self.desk.asked["number"])
                self.until(lambda: self.answers == ["no"])
                self.until(lambda: self.mouth.hushed > hushed)

    def test_what_is_easy_to_take_back(self):
        self.asks("I have tried 14 times and am not finished. Shall I go on?", detail="")
        self.later()
        self.ears.say("sure")
        self.until(lambda: self.answers == ["yes"])

    def test_what_the_question_says_is_not_read_again(self):
        self.make(lambda *_: self.call.allows("Send “I am late” to “Ana”?", "→ Ana\nI am late\nSee you at eight.") and None)
        self.ears.say("tell Ana that I am late")
        self.until(lambda: "Say “yes, send it”." in self.mouth.said)
        self.assertEqual(self.mouth.said, ["Send “I am late” to “Ana”?", "See you at eight.", "Say “yes, send it”."])

    def test_what_the_question_says_does_not_stand_below_it_again(self):
        below = lambda text, detail: Asked(text, ("yes", "no"), "no", detail).below
        self.assertEqual(below("Send “hi” to “Ana Ruiz”?", "→ Ana Ruiz\nhi"), "")
        self.assertEqual(below("Send “hi” to “Ana Ruiz”?", "→ Ana Ruiz\nhi\n+ taxes.pdf"), "hi\n+ taxes.pdf")      # all of it, or nothing
        self.assertEqual(below("Send “Dear Ana, I will …” to “Ana”?", "→ Ana\nDear Ana, I will not come."), "Dear Ana, I will not come.")
        self.assertEqual(below("Send “see you” to “Ana”?", "→ Anabel\nsee you"), "→ Anabel\nsee you")

    def test_the_window_knows_whether_the_work_goes_on(self):
        self.make(lambda *_: self.call.allows("Delete “taxes.pdf”?") and None)
        for answer in ("yes", "no"):
            self.ears.say(f"delete the taxes {answer}")
            self.until(lambda: self.desk.asked)
            self.desk.on_call("answered", answer, self.desk.asked["number"])
            self.until(lambda: not self.desk.asked)
            self.assertEqual(self.desk.went_on, answer == "yes")

    def test_everything_that_is_allowed_is_hard(self):
        self.make()
        answers = []
        for question in ("Shut the computer down now?", "Move 3 files to “Taxes”?"):
            threading.Thread(target=lambda: answers.append(self.call.allows(question)), daemon=True).start()
            self.until(lambda: self.desk.asked and self.desk.asked["text"] == question)
            self.later()
            self.ears.say("yes")
            time.sleep(0.1)
            if not answers:
                self.desk.on_call("answered", "no", self.desk.asked["number"])
                self.until(lambda: answers)
        self.assertEqual(answers, [False, True])                # moving files can be undone

    def test_no_answer_is_a_no_and_the_call_goes_on(self):
        self.asks()
        self.clock.more += 100                                  # it is said once more, and stays open for whoever is at the door
        time.sleep(0.1)
        self.assertEqual(self.answers, [])
        self.clock.more += LONGEST
        self.until(lambda: self.answers == ["no"])
        self.until(lambda: self.desk.state == "listening" and self.desk.asked is None)

    def test_a_stop_in_the_moment_when_a_question_opens(self):
        """Neither the question nor a yes that follows may do anything."""
        for wait in (0, 0.001, 0.005, 0.02):
            with self.subTest(wait):
                answers = []

                def work(helper, text):
                    helper.running = "core"
                    helper.goes.wait(3)
                    answers.append(helper.call.ask("May I press button “Send” in “Mail”?"))
                self.make(work)
                self.ears.say("send it")
                self.until(lambda: self.agent.running)
                self.agent.goes.set()
                time.sleep(wait)
                self.ears.on[2]()
                self.ears.on[1]("stop")
                self.desk.on_call("answered", "yes", self.call.asks)
                self.until(lambda: not self.call.pending)
                self.assertEqual(answers, [])
                self.until(lambda: self.desk.asked is None)

    def test_a_stop_while_it_is_open(self):
        self.asks()
        self.later()
        self.ears.say("stop")
        self.until(lambda: not self.call.pending)
        self.assertEqual(self.answers, [])

    def test_it_is_asked_again_when_it_was_not_understood(self):
        self.asks()
        self.later()
        before = len(self.mouth.said)
        self.ears.say("what?")
        self.until(lambda: any("Send" in text for text in self.mouth.said[before:]))

    def test_one_of_several_and_free_words(self):
        self.make()
        answers = []
        threading.Thread(target=lambda: answers.append(self.call.ask("Which one?", ("Report March.docx", "Report April.docx"), "Report March.docx")),
                         daemon=True).start()
        self.until(lambda: self.desk.asked)
        self.later()
        self.ears.say("the second one")
        self.until(lambda: answers == ["Report April.docx"])
        threading.Thread(target=lambda: answers.append(self.call.ask("What shall the folder be called?", (), "")), daemon=True).start()
        self.until(lambda: self.desk.asked and self.desk.asked["options"] == [])
        self.later()
        self.ears.say("I'm on the phone")
        time.sleep(0.2)
        self.assertEqual((len(answers), self.agent.asked), (1, []), "it was said to somebody else, so the question still waits")
        self.ears.say("Holiday pictures.")
        self.until(lambda: answers[1:] == ["Holiday pictures"])


class ByButton(Base):
    """The button of a headset opens the microphone for one sentence."""

    def ready(self, away="no", **how):
        self.sounds, self.rests = [], []
        self.make(begin=False, **how)
        self.call.habits.set("away", away)
        self.call.headset = mock.Mock(rest=self.rests.append)
        self.call.tones = self.sounds.append
        self.until(lambda: self.desk.state == "ready")

    def press(self, microphone="{mic of the headset}", opens=True):
        self.call.pressed(microphone)
        if opens:
            self.until(lambda: self.call.live and not self.call.muted and self.ears.on)
            self.call._opened()                             # the first sound of the microphone

    def wait(self, seconds):
        """The clock goes on, and the call looks at it."""
        self.clock.more += seconds
        time.sleep(0.15)

    def closed(self):
        self.until(lambda: self.call.muted and self.ears.muted, why="the microphone stayed open")

    def test_one_press_is_enough_for_a_request(self):
        self.ready()
        self.press()
        self.assertEqual((self.ears.wanted, self.ears.alone, self.sounds), ("", True, ["listens"]), "the headset goes on sounding well")
        self.ears.say("open the calculator")
        self.wait(3)
        self.closed()
        self.until(lambda: "Finished open the calculator" in self.mouth.said)
        self.assertEqual((self.agent.asked, self.sounds), (["open the calculator"], ["listens", "rests"]))
        self.assertTrue(self.call.live, "the call goes on without a microphone")
        self.press()
        self.ears.say("and now the notes")
        self.wait(3)
        self.closed()
        self.until(lambda: self.agent.asked[-1] == "and now the notes")
        self.assertEqual(self.rests, [], "what plays is left alone")

    def test_somebody_may_stop_to_think(self):
        self.ready()
        self.press()
        for part in ("in", "the picture", "make the moon bigger"):
            self.ears.say(part)
            self.wait(2)
            self.assertEqual((self.call.muted, self.agent.asked), (False, []))
        self.wait(1)
        self.closed()
        self.until(lambda: self.agent.asked == ["in\nthe picture\nmake the moon bigger"])

    def test_also_while_it_works(self):
        go_on = threading.Event()
        self.addCleanup(go_on.set)
        self.ready(work=lambda helper, text: go_on.wait(10) and None)
        self.press()
        self.ears.say("draw a house")
        self.wait(3)
        self.closed()
        self.until(lambda: self.agent.asked)
        self.press()
        self.ears.say("the door")
        self.wait(2)
        self.assertEqual((self.call.muted, self.agent.conversation.words), (False, []))
        self.ears.say("should be red")
        self.wait(3)
        self.closed()
        self.until(lambda: self.agent.conversation.words == ["the door\nshould be red"])

    def test_in_another_room_the_headset_has_the_microphone(self):
        self.ready(away="yes")
        self.press()
        self.assertEqual((self.ears.wanted, self.rests), ("{mic of the headset}", [True]), "what plays pauses, it would sound badly")
        self.assertIn(call_module.AWAY, self.agent.conversation.known)
        self.ears.say("open the calculator")
        self.wait(3)
        self.closed()
        self.assertEqual(self.rests, [True, False])

    def test_which_microphone_can_be_said(self):
        self.ready()
        self.press()
        self.ears.say("use my earbuds")
        self.until(lambda: self.call.habits["away"] == "yes")
        self.wait(3)
        self.closed()
        self.press()
        self.assertEqual(self.ears.wanted, "{mic of the headset}")
        self.ears.say("use the laptop's microphone")
        self.until(lambda: self.call.habits["away"] == "no")
        self.wait(3)
        self.closed()
        self.press()
        self.assertEqual((self.ears.wanted, self.agent.asked), ("", []))

    def test_without_the_button_these_words_go_to_the_model(self):
        self.make()
        self.ears.say("use my earbuds")
        self.until(lambda: self.agent.asked == ["use my earbuds"])
        self.assertEqual(self.call.habits["away"], "no")

    def test_it_waits_as_long_as_somebody_speaks(self):
        self.ready()
        self.press()
        self.ears.on[2]()
        self.ears.on[1]("open the")
        for _ in range(4):
            self.wait(5)
            self.ears.on[1]("open the calculator and then")
        self.assertFalse(self.call.muted)
        self.ears.on[0]("open the calculator and then the notes")
        self.wait(3)
        self.closed()

    def test_nobody_says_anything(self):
        self.ready()
        self.press()
        self.wait(5)
        self.assertFalse(self.call.muted)
        self.wait(5)
        self.closed()
        self.assertEqual((self.agent.asked, self.sounds), ([], ["listens", "failed"]))

    def test_a_headset_may_need_long_to_open_its_microphone(self):
        self.ready()
        self.call.pressed("x")
        self.until(lambda: self.call.live)
        self.wait(10)
        self.assertEqual((self.call.muted, self.sounds), (False, []))
        self.call._opened()
        self.wait(5)
        self.assertEqual((self.call.muted, self.sounds), (False, ["listens"]))

    def test_pressed_again_it_ends_the_sentence(self):
        self.ready()
        self.press()
        self.ears.say("open the calculator")
        self.press(opens=False)
        self.assertEqual(self.ears.finished, 1)
        self.wait(0.7)
        self.closed()
        self.until(lambda: self.agent.asked == ["open the calculator"])

    def test_it_is_pressed_to_answer_a_question(self):
        self.ready(work=lambda helper, text: Result("answered", helper.call.ask("Which colour?", ("red", "blue"), "")))
        self.press()
        self.ears.say("draw a circle")
        self.wait(3)
        self.closed()
        self.until(lambda: self.call.asked and self.call.asked.read)
        self.press()
        self.ears.say("blue")
        self.until(lambda: "blue" in self.mouth.said)
        self.wait(1)
        self.closed()

    def test_an_open_question_waits_for_the_whole_answer(self):
        answers = []
        self.ready(work=lambda helper, text: answers.append(helper.call.ask("What shall the folder be called?", (), "")))
        self.press()
        self.ears.say("make a folder")
        self.wait(3)
        self.closed()
        self.until(lambda: self.call.asked and self.call.asked.read)
        self.press()
        self.ears.say("in")
        self.wait(2)
        self.assertEqual((self.call.muted, answers), (False, []))
        self.ears.say("the garden")
        self.wait(3)
        self.closed()
        self.until(lambda: answers == ["in the garden"])

    def test_other_words_than_the_choices_are_waited_for_too(self):
        answers = []
        self.ready(work=lambda helper, text: answers.append(helper.call.ask("Which colour?", ("red", "blue"), "")))
        self.press()
        self.ears.say("draw a circle")
        self.wait(3)
        self.closed()
        self.until(lambda: self.call.asked and self.call.asked.read)
        self.press()
        self.ears.say("in")
        self.wait(2)
        self.assertEqual((self.call.muted, answers), (False, []))
        self.ears.say("the style of a children's book")
        self.wait(3)
        self.closed()
        self.until(lambda: answers == [""])
        self.assertEqual(self.agent.conversation.words, ["in\nthe style of a children's book"])

    def test_without_a_microphone_in_the_headset_its_own_voice_answers_nothing(self):
        self.ready(work=lambda helper, text: Result("answered", helper.call.ask("Which colour?", ("red", "blue"), "")))
        self.press("")
        self.ears.say("draw a circle")
        self.wait(3)
        self.closed()
        self.until(lambda: self.call.asked and "red or blue?" in self.mouth.said)
        self.press("")
        self.ears.say("blue")
        time.sleep(0.1)
        self.assertTrue(self.call.asked, "it may be the loudspeaker")

    def test_it_interrupts_the_voice(self):
        self.ready(slow=True)
        self.press()
        self.ears.say("tell me something")
        self.wait(3)
        self.closed()
        self.until(lambda: self.mouth.now)
        before = self.mouth.hushed
        self.press()
        self.until(lambda: self.mouth.hushed > before)

    def test_the_call_stays_without_asking_whether_somebody_is_there(self):
        self.ready()
        self.press()
        self.ears.say("open the calculator")
        self.wait(3)
        self.closed()
        self.until(lambda: not self.call.pending)
        self.wait(4000)
        self.assertTrue(self.call.live)
        self.assertNotIn(self.call.say("call still there"), self.mouth.said)

    def test_opened_in_the_window_it_stays_open(self):
        self.ready()
        self.press()
        self.wait(10)
        self.closed()
        self.desk.on_call("unmute")
        self.until(lambda: not self.call.muted)
        self.wait(30)
        self.assertFalse(self.call.muted)

    def test_the_model_knows_it_once(self):
        self.ready()
        for _ in range(2):
            self.press()
            self.wait(10)
            self.closed()
        self.assertEqual(self.agent.conversation.known.count(call_module.NEARBY), 1)


class Ending(Base):
    def test_hang_up_in_the_window(self):
        self.make()
        self.ears.say("open the mail")
        self.until(lambda: self.desk.texts("air", ""))
        self.clock.more += 65
        self.desk.on_call("mute")
        self.desk.on_call("end")
        self.assertTrue(self.ears.stop.is_set())                # the microphone closes before the callback is over
        self.until(lambda: self.desk.state == "ended")
        self.assertGreaterEqual(self.desk.seconds, 65)
        self.desk.on_call("begin")                              # and call again, with the recogniser that is still in the memory
        self.until(lambda: self.ears.follows == 2)
        self.assertEqual((len(self.made), self.ears.stop.is_set(), self.ears.muted), (1, False, False))
        self.ears.say("open the calculator")
        self.until(lambda: len(self.agent.asked) == 2)

    def test_goodbye_hang_up(self):
        self.make()
        self.ears.say("goodbye, hang up")
        self.until(lambda: self.desk.state == "ended")

    def test_a_goodbye_alone_is_asked_about(self):
        self.make()
        self.ears.say("goodbye")
        self.until(lambda: self.desk.asked and "hang up" in self.desk.asked["text"])
        self.clock.more += 1
        self.ears.say("yes")
        self.until(lambda: self.desk.state == "ended")

    def test_a_goodbye_in_two_parts(self):
        self.make()
        said, _, began, *_ = self.ears.on
        with mock.patch.object(call_module, "BREATH", 0.1):
            self.ears.say("chau")
            began()                                             # somebody goes on to speak
            time.sleep(0.25)
            self.assertIsNone(self.desk.asked)
            said("cortá")
            self.until(lambda: self.desk.state == "ended")
        self.assertIsNone(self.desk.asked)

    def test_work_that_runs_is_finished_or_left(self):
        for answer in ("Finish it", "Leave it"):
            with self.subTest(answer):
                self.make(Helper.operate)
                self.busy()
                self.desk.on_call("end")
                self.until(lambda: self.desk.asked)
                self.assertEqual(self.desk.asked["options"], ["Finish it", "Leave it"])
                self.assertNotEqual(self.desk.state, "ended")
                self.desk.on_call("answered", answer, self.desk.asked["number"])
                if answer == "Finish it":
                    time.sleep(0.05)
                    self.assertFalse(self.stop.is_set())
                    self.agent.goes.set()
                self.until(lambda: self.desk.state == "ended")
                self.assertEqual(bool(self.desk.texts("air", "")), answer == "Finish it")

    def test_the_work_ends_before_the_owner_decides(self):
        self.make(Helper.operate)
        self.busy()
        self.desk.on_call("end")
        self.until(lambda: self.desk.asked)
        self.agent.goes.set()
        self.until(lambda: self.desk.state == "ended" and self.desk.asked is None)

    def test_after_ten_minutes_without_a_word(self):
        self.make()
        self.clock.more += 599
        time.sleep(0.12)
        self.assertEqual(self.mouth.said, [])
        self.clock.more += 2
        self.until(lambda: self.mouth.said == ["Are you still there?", "Otherwise I hang up in a minute."] and not self.call.aloud.busy)
        self.ears.say("ok")                                     # any word is enough
        self.until(lambda: self.agent.asked and not self.call.pending)
        self.clock.more += 100
        time.sleep(0.5)
        self.assertEqual(self.desk.state, "listening")
        self.clock.more += 510
        self.until(lambda: self.mouth.said.count("Are you still there?") == 2)
        self.clock.more += 61
        self.until(lambda: self.desk.state == "ended")
        self.assertIn("ten minutes", self.desk.states[-1][1])

    def test_not_while_something_runs(self):
        self.make(Helper.operate)
        self.busy()
        self.clock.more += 2000
        time.sleep(0.12)
        self.assertNotEqual(self.desk.state, "ended")

    def test_mute(self):
        self.make()
        self.desk.on_call("mute")
        self.assertTrue(self.ears.muted)
        self.until(lambda: self.desk.state == "muted")
        self.ears.on[0]("open the mail")                        # it was on its way already
        self.desk.on_call("unmute")
        self.until(lambda: self.desk.state == "listening")
        self.assertEqual((self.ears.muted, self.agent.asked), (False, []))
        self.ears.say("stop listening")
        self.assertTrue(self.ears.muted)
        self.until(lambda: any("button" in text for text in self.desk.texts("air", "note")))

    def test_a_reminder_outlives_the_window(self):
        """It said that it would tell the owner, so it does."""
        self.make()
        self.agent.parts["quick"] = quick = mock.Mock(timers=[1])
        self.desk.on_call("closed")
        self.until(lambda: self.ears.stop.is_set() and not self.call.live)
        told = len(self.desk.states)
        time.sleep(0.15)
        self.assertEqual((len(self.desk.states), self.desk.opened, self.ended), (told, 1, []))      # nobody talks to a window that is gone
        quick.timers = []
        self.call.tell("note", "Reminder: call Anna", bell=True)
        self.until(lambda: self.mouth.said == ["Reminder:", "call Anna"])
        self.until(lambda: self.desk.texts("air", "note") == ["Reminder: call Anna"] and self.desk.opened == 2)
        self.desk.on_call("closed")
        self.until(lambda: self.ended == [0])

    def test_the_window_is_closed(self):
        self.make(Helper.operate)
        self.busy()
        self.desk.on_call("closed")
        self.until(lambda: self.ended == [0])
        self.assertEqual((self.ears.stop.is_set(), self.ears.closed, self.desk.ended, self.agent.running), (True, True, True, ""))


class Twice(Base):
    """A second double click on the desktop. Two calls would both do what is said."""

    def test_the_first_one_comes_to_the_front(self):
        lock = call_module.alone(self.store)
        self.addCleanup(lock.close)
        self.make()
        self.assertIsNone(call_module.alone(self.store))
        self.until(lambda: self.desk.opened == 2)
        self.assertEqual((self.desk.state, self.call.live), ("listening", True))

    def test_the_first_one_was_just_ending(self):
        lock = call_module.alone(self.store)
        threading.Timer(0.2, lock.close).start()
        with call_module.alone(self.store) as second:
            self.assertTrue(second)
            self.assertFalse((self.store.data() / "call.again").exists())

    def test_the_first_one_hangs(self):
        with call_module.alone(self.store), mock.patch.object(call_module, "ANSWERS", 0.1):
            call_module.alone(self.store).close()


class Trouble_(Base):
    """What breaks repairs itself or ends with one plain sentence."""

    def test_the_microphone_is_pulled_out_and_comes_back(self):
        self.make()
        with mock.patch.object(call_module, "PAUSES", (0.02, 0.02, 0.02)):
            self.ears.troubles.append(Trouble("The microphone stopped while I was listening.", "Check that it is connected."))
            self.until(lambda: self.desk.state == "trouble")
            self.assertIn("Check that it is connected.", self.desk.states[-1][1])
            self.until(lambda: self.desk.state == "listening")
        self.ears.say("open the mail")
        self.until(lambda: self.agent.asked == ["open the mail"])

    def test_it_does_not_come_back(self):
        self.make()
        with mock.patch.object(call_module, "PAUSES", (0.02, 0.02, 0.02)):
            self.ears.troubles += [Trouble("The microphone stopped.")] * 4
            self.until(lambda: not self.call.live)
        self.until(lambda: self.desk.states[-1][:2] == ("trouble", "The microphone stopped."))
        self.desk.on_call("begin")
        self.until(lambda: self.call.live)

    def test_the_recogniser_has_a_flaw(self):
        self.make()
        with mock.patch.object(call_module, "PAUSES", (0.02, 0.02, 0.02)):
            self.ears.troubles.append(ValueError("what"))
            self.until(lambda: self.ears.follows == 2)
            self.until(lambda: self.desk.state == "listening")

    def test_a_microphone_that_gives_nothing(self):
        self.make()
        self.ears.deaf("No sound comes from the microphone. Check that it is connected.")
        self.until(lambda: self.desk.states[-1][:2] == ("trouble", "No sound comes from the microphone. Check that it is connected."))
        self.until(lambda: self.mouth.said == ["No sound comes from the microphone."])
        self.ears.deaf("")
        self.until(lambda: self.desk.state == "listening")

    def test_a_flaw_in_one_sentence_does_not_close_the_microphone(self):
        self.make()
        with mock.patch.object(call_module, "kind_of", side_effect=ValueError("odd")):
            self.ears.on[2]()
            self.ears.on[0]("open the mail")
        self.until(lambda: any("ValueError" in text for text in self.desk.texts("air", "note")))
        self.assertEqual(self.ears.follows, 1)
        self.ears.say("open the mail")
        self.until(lambda: self.agent.asked == ["open the mail"])

    def test_a_flaw_ends_no_thread(self):
        """A program file of LAL Air that was only half written once stopped every request that followed, without a word."""
        with mock.patch.object(Window, "start", side_effect=[None, SyntaxError("odd"), ValueError("odd"), None, None, None]), \
                mock.patch.object(Window, "stop", side_effect=OSError("odd")), mock.patch.object(Helper, "owner_did", side_effect=OSError("odd")):
            self.make(Helper.operate)
            with mock.patch.object(self.mouth, "say", side_effect=ImportError("odd")):
                self.busy()
                self.desk.on_call("written", None)              # nothing that a window ever sends
                self.call.tell("say", "I open it.", line=1)     # it cannot be said now
                self.call.tell("said", line=1)
                self.until(lambda: self.call.pending == 1 and not self.call.aloud.busy)
                self.ears.say("stop")
                self.until(lambda: not self.call.pending)
        self.ears.say("open the mail")
        self.until(lambda: self.agent.running)
        self.agent.goes.set()
        self.until(lambda: "Finished open the mail" in self.desk.texts("air", ""))
        self.until(lambda: not self.call.aloud.busy)

    def test_the_helper_dies_and_the_window_comes_back(self):
        self.make()
        self.desk.breaks = 1
        self.ears.on[1]("open")
        self.until(lambda: self.desk.breaks == 0 and self.desk.state == "hearing")
        self.ears.on[0]("open the mail")
        self.until(lambda: self.agent.asked == ["open the mail"])
        self.assertFalse(self.ears.muted)

    def test_the_helper_dies_again_and_again(self):
        self.make()
        self.desk.breaks = 100
        for n in range(8):
            self.call._changed()
            self.ears.on[1](f"open {n}")
            time.sleep(0.02)
        self.until(lambda: self.ended)
        self.assertIn("screen helper", str(self.ended[0]))
        self.assertTrue(self.ears.stop.is_set())

    def test_the_work_breaks(self):
        for problem, words in ((Trouble("The screen helper ended unexpectedly.", "air doctor"), "air doctor"), (ValueError("odd"), "ValueError")):
            with self.subTest(words):
                def work(helper, text):
                    raise problem
                self.make(work)
                self.ears.say("open the mail")
                self.until(lambda: any(words in text for text in self.desk.texts("air", "failed")))
                self.until(lambda: self.mouth.said)
                self.until(lambda: self.desk.state == "listening")

    def test_no_window_on_this_system(self):
        class Bare(Window):
            def call(self, *_, **__):
                raise Refused("There is no window for a call on this system yet.", "unsupported")
        self.desk = Bare()
        with mock.patch("air.desktop.choose", lambda *_: self.desk):
            with self.assertRaises(Trouble):
                call_module.run(self.store)

    def test_the_window_and_the_program_begin_at_once(self):
        both, met = threading.Barrier(2), []

        class Slow(Window):
            def call(self, *_, **__):
                met.append(both.wait(10))
                raise Refused("That is enough for this test.", "unsupported")
        self.desk = Slow()
        with mock.patch("air.desktop.choose", lambda *_: self.desk), mock.patch.object(call_module, "loaded", lambda: met.append(both.wait(10))):
            with self.assertRaises(Trouble):
                call_module.run(self.store)
        self.assertEqual(sorted(met), [0, 1])               # each of them waited for the other

    def test_only_the_program_itself_has_the_loudspeaker(self):
        """A call that a test makes is silent, whatever happens in it: somebody may sleep next to this computer."""
        self.make()
        self.assertNotIsInstance(self.call.tones, call_module.ease.Tones)
        made = []

        class Seen(Call):
            def __init__(self, *given):
                super().__init__(*given)
                made.append(self)

        class Bare(Window):
            def call(self, *_, **__):
                raise Refused("That is enough for this test.", "unsupported")
        with mock.patch("air.desktop.choose", lambda *_: Bare()), mock.patch.object(call_module, "Call", Seen), \
                mock.patch.object(call_module, "loaded", lambda: None), self.assertRaises(Trouble):
            call_module.run(Store(self.home / "other"))
        self.assertIsInstance(made[0].tones, call_module.ease.Tones)


class TheVoiceInTheMenu(Base):
    """What its owner sets about the voice, in the window and by voice."""
    SAMPLE = "This is how I sound now."

    def make(self, *given, slow=False, **how):
        patch = mock.patch.object(call_module, "SETTLES", 0.05)
        patch.start()
        self.addCleanup(patch.stop)
        begin = how.pop("begin", True)
        super().make(*given, begin=False, **how)
        self.mouth = self.agent.voice = Settable(slow)
        self.agent.new_voices = mock.Mock()
        self.until(lambda: self.desk.state == "ready")
        if begin:
            self.desk.on_call("begin")
            self.until(lambda: self.ears.on and self.desk.state == "listening")

    def choose(self, *wanted):
        for one in wanted:
            self.desk.on_call("model", one)

    def kept(self):
        return call_module.ease.Habits(self.store.home)

    def test_say_that_again_is_not_about_the_sample(self):
        self.make()
        self.call._say("The bakery opens at seven.")
        self.until(lambda: "The bakery opens at seven." in self.mouth.said and not self.call.aloud.busy)
        self.choose("loud 90")
        self.until(lambda: self.SAMPLE in self.mouth.said and not self.call.aloud.busy)
        self.assertNotIn(self.SAMPLE, [str(line) for line in self.call.aloud.last])

    def test_the_switch_counts_before_the_voice_is_silenced(self):
        self.make()
        seen, hush = [], self.call.aloud.hush
        with mock.patch.object(self.call.aloud, "hush", lambda *given: (seen.append(self.call.habits["voice"]), hush(*given))[1]):
            self.call._reads_aloud(False)
        self.assertEqual(seen[0], "no")

    def test_a_slider_counts_at_once_and_one_sample_says_so_also_without_a_call(self):
        self.make(begin=False)
        for one in ("loud 90", "loud 60", "loud 40"):
            self.call._choose_model(one) if one == "loud 40" else self.choose(one)
            time.sleep(0.01)
        self.until(lambda: self.mouth.said)
        time.sleep(0.2)
        self.assertEqual(self.mouth.sounds[-1], (self.SAMPLE, 0, 40, ""))
        self.assertLess(len(self.mouth.sounds), 3, "not one for each step; a slow computer may need a second one")
        before = len(self.mouth.said)
        self.choose("pace -3")
        self.until(lambda: len(self.mouth.said) == before + 1)
        self.assertEqual(self.mouth.sounds[-1], (self.SAMPLE, -3, 40, ""))
        self.assertEqual((self.kept()["loud"], self.kept()["speed"]), (40, -3))
        self.assertEqual(self.desk.state, "ready")

    def test_the_real_voice_hears_of_it_before_its_next_sentence(self):
        self.make(begin=False)
        speaker = Speaker()
        self.agent.voice = RealMouth("en", speaker=speaker)
        self.call.habits.set("speed", 2)
        self.choose("loud 40")
        self.until(lambda: speaker.said == [self.SAMPLE])
        self.assertEqual(speaker.airy, 90)
        self.choose("airy 30")
        self.until(lambda: len(speaker.said) == 2)
        self.choose("voice better 0")
        self.until(lambda: len(speaker.said) == 3)
        self.assertEqual((speaker.pace, speaker.loud, speaker.airy, speaker.choice, self.kept()["airy"]), (2, 40, 30, "better 0", 30))
        self.until(lambda: not self.call.aloud.busy)

    def test_odd_values_do_no_harm(self):
        self.make(begin=False)
        for one in ("loud 900", "loud 0", "loud x", "loud", "pace 1.5", "pace -99", "airy 200", "airy -5"):
            self.call._choose_model(one)
        self.assertEqual((self.call.habits["loud"], self.call.habits["speed"], self.call.habits["airy"]), (10, -4, 0))

    def test_a_voice_is_chosen_for_the_language_in_use(self):
        self.make()
        self.choose("voice better 0")
        self.until(lambda: self.mouth.sounds == [(self.SAMPLE, 0, 100, "better 0")])
        self.assertEqual((self.kept()["voice en"], self.kept()["voice es"]), ("better 0", ""))
        self.until(lambda: self.SAMPLE in self.ears.own, why="its own voice would be taken for the owner's")
        self.choose("voice ")
        self.until(lambda: self.mouth.sounds[1:] == [(self.SAMPLE, 0, 100, "")])
        self.assertEqual(self.kept()["voice en"], "")

    def test_no_sample_while_somebody_speaks(self):
        self.make()
        self.ears.on[2]()                                   # its owner begins to speak
        self.ears.on[1]("what is")
        self.choose("loud 50")
        self.until(lambda: self.mouth.how["loud"] == 50)
        time.sleep(0.2)
        self.assertEqual((self.mouth.said, self.call.aloud.kept), ([], []))

    def test_what_is_being_said_goes_on_and_only_its_next_sentence_changes(self):
        self.make(lambda *_: Result("answered", "It is Tuesday. Tomorrow is Wednesday."), slow=True)
        self.ears.say("which day is it for the baker")
        self.until(lambda: self.mouth.now == "It is Tuesday." and len(self.mouth.waiting) == 1)
        self.choose("loud 50")
        self.until(lambda: self.mouth.how["loud"] == 50)
        time.sleep(0.2)
        self.assertEqual(self.mouth.now, "It is Tuesday.")
        self.mouth.next()
        self.mouth.next()
        self.assertEqual(self.mouth.sounds, [("It is Tuesday.", 0, 100, ""), ("Tomorrow is Wednesday.", 0, 50, "")])

    def test_a_sample_makes_way_for_the_next_one(self):
        self.make(slow=True)
        self.choose("loud 50")
        self.until(lambda: self.mouth.now == self.SAMPLE)
        self.choose("loud 30")
        self.until(lambda: self.mouth.sounds[1:] == [(self.SAMPLE, 0, 30, "")])
        self.mouth.next()

    def test_the_switch_does_what_the_words_do(self):
        self.make(slow=True)
        self.choose("loud 80")
        self.until(lambda: self.mouth.now == self.SAMPLE)
        self.choose("speaks")
        self.until(lambda: "voice off" in self.window())
        self.until(lambda: (self.mouth.now, self.kept()["voice"]) == ("", "no"))
        self.assertIn("I only write now. Everything stands in the window.", self.desk.texts("air", "note"))
        said = len(self.mouth.said)
        self.choose("loud 60", "voice system Zira")         # nothing speaks while it is off, and both count when it speaks again
        self.until(lambda: self.kept()["voice en"] == "system Zira" and self.kept()["loud"] == 60)
        time.sleep(0.2)
        self.assertEqual(len(self.mouth.said), said)
        self.choose("speaks")
        self.until(lambda: self.mouth.now == "I read my answers aloud again.")
        self.assertEqual(self.mouth.sounds[-1][1:], (0, 60, "system Zira"))
        self.until(lambda: self.window()[-1] == "voice on")
        self.mouth.next()

    def window(self):
        """What the window was told about itself, for a screen reader."""
        return [text for text in getattr(self.desk, "forms", []) if text]

    def test_questions_and_reminders_with_the_voice_off(self):
        self.make(lambda helper, text: Result("done", "Sent.") if helper.call.allows("Send it?") else None)
        self.call.tones = mock.Mock()
        self.choose("speaks")
        self.until(lambda: self.kept()["voice"] == "no")
        self.ears.say("send the letter to Anna")
        self.until(lambda: self.desk.asked)
        time.sleep(0.8)
        self.assertEqual(self.mouth.said, [])
        self.ears.say("yes, send it")
        self.until(lambda: not self.call.pending and not self.desk.asked)
        self.call.tell("note", "Reminder: call Anna", bell=True)
        self.until(lambda: self.mouth.said == ["Reminder:", "call Anna"], why="it has its hour")
        self.until(lambda: "Reminder: call Anna" in self.desk.texts("air", "note"))

    def test_the_switch_before_a_call(self):
        self.make(begin=False)
        self.choose("speaks")
        self.until(lambda: self.desk.states[-1][:2] == ("ready", "I only write now. Everything stands in the window."))
        self.choose("speaks")
        self.until(lambda: self.mouth.said == ["I read my answers aloud again."])

    def test_louder_is_its_own_voice_first_and_then_the_computer(self):
        self.make()
        quick = mock.Mock()
        quick.wished.return_value, self.agent.part = Result("done", "Volume 60 %."), lambda name: quick
        self.ears.say("speak softer")
        self.until(lambda: self.mouth.sounds == [("I speak more softly now.", 0, 80, "")])
        self.ears.say("speak louder")
        self.until(lambda: self.mouth.sounds[1:] == [("I speak louder now.", 0, 100, "")])
        quick.wished.assert_not_called()
        self.ears.say("speak louder")
        self.until(lambda: "Volume 60 %." in self.desk.texts("air", "note"))
        quick.wished.assert_called_once_with("volume", "+10", self.call.say)
        self.call.habits.set("loud", 10)
        self.ears.say("speak softer")
        self.until(lambda: "My voice cannot go further than that." in self.desk.texts("air", "note"))
        self.ears.say("louder")                             # the bare word is about the computer, as before
        self.until(lambda: quick.wished.call_count == 2)
        self.assertEqual(self.call.habits["loud"], 10)

    # More voices

    def fetches(self, end=None):
        """In place of voice.better.fetch: asks, tells how far it is until the test lets it end, and ends as the test wants."""
        self.goes = threading.Event()

        def fetch(owner, folder, lang, stop):
            if not owner.allows("Shall I get a better voice? It is 129 MB."):
                return False
            while not self.goes.wait(0.01):
                if stop.is_set():
                    raise Stopped()
                owner.tell("status", "Getting the voice: 50 of 129 MB")
            if end:
                raise end
            owner.tell("note", "The better voice is here. It counts from the next start.")
            return True
        patch = mock.patch("air.voice.better.fetch", fetch)
        patch.start()
        self.addCleanup(patch.stop)
        self.choose("voices", "voices")                     # pressed twice, asked once
        self.until(lambda: self.desk.asked)

    def answer(self, word):
        self.desk.on_call("answered", word, self.desk.asked["number"])

    def test_more_voices_count_at_once(self):
        self.make(begin=False)
        self.call.dumb.add("es")
        self.fetches()
        self.answer("yes")
        self.until(lambda: self.desk.states[-1][:2] == ("ready", "Getting the voice: 50 of 129 MB"))
        self.agent.new_voices.assert_not_called()
        self.goes.set()
        self.until(lambda: self.desk.states[-1][1].startswith("The better voices are here."))
        self.agent.new_voices.assert_called_once_with()
        self.until(lambda: self.mouth.said == [self.SAMPLE])
        self.assertEqual((self.call.asks, self.call.dumb), (1, set()))
        self.assertFalse(any("next start" in text for text in self.desk.texts()))
        self.assertEqual({self.kept()["voice en"], self.kept()["voice es"], self.mouth.how["choose"]}, {""}, "whatever was chosen before")

    def test_the_menu_stops_what_it_fetches(self):
        self.make(begin=False)
        self.choose("voice system Zira")
        self.until(lambda: self.mouth.said == [self.SAMPLE] and not self.call.aloud.busy)
        self.fetches()
        self.answer("yes")
        self.until(lambda: self.call.coming == "Getting the voice: 50 of 129 MB")
        self.choose("voices stop")
        self.until(lambda: self.desk.states[-1][1] == "Nothing new was fetched. My voice stays as it is.")
        self.assertEqual((self.kept()["voice en"], self.kept()["voice es"]), ("system Zira", ""))
        self.until(lambda: not self.call.voicing.locked())
        self.choose("voices stop")                          # nothing is on its way, so there is nothing to ask either
        time.sleep(0.1)
        self.assertEqual(self.call.asks, 1)

    def test_a_no_a_stop_and_a_failure_change_nothing(self):
        self.make()
        stays = "Nothing new was fetched. My voice stays as it is."
        self.fetches()
        self.answer("no")
        self.until(lambda: self.desk.texts("air", "note").count(stays) == 1)
        self.fetches()
        self.answer("yes")
        self.until(lambda: "Getting the voice: 50 of 129 MB" in self.desk.texts())
        self.until(lambda: not self.call.aloud.busy)
        self.desk.on_call("stop")
        self.until(lambda: self.desk.texts("air", "note").count(stays) == 2)
        self.fetches(Trouble("The voice could not be fetched completely (the disk is full).", "Try again with: air voice better."))
        self.answer("yes")
        self.goes.set()
        self.until(lambda: "The voice could not be fetched completely (the disk is full). My voice stays as it is." in self.desk.texts("air", "note"))
        self.agent.new_voices.assert_not_called()
        self.assertFalse(self.call.voicing.locked() or self.call.coming)


if __name__ == "__main__":
    unittest.main()

"""The terminal: what the owner sees while they type, while something works, and when they are asked."""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from screen import PretendConsole  # noqa: E402
from air.basics import Result  # noqa: E402
from air.brain import Stopped  # noqa: E402
from air.console import Keys, UnixConsole, looks  # noqa: E402
from air.prose import Prose, Style, bald, cut, rows_of, width  # noqa: E402
from air import term  # noqa: E402
from air.term import Draft, Lines, Plain, Question, Simple, Terminal, command  # noqa: E402

LEFT, RIGHT, UP, DOWN = "\x1b[D", "\x1b[C", "\x1b[A", "\x1b[B"


class PretendAgent:
    """Does what a test wants while a request runs."""

    def __init__(self, stop, work=None):
        self.stop, self.work, self.asked, self.steered, self.uses = stop, work, [], [], True

    def handle(self, text):
        self.stop.clear()
        self.asked.append(text)
        try:
            result = self.work(text) if self.work else Result("answered", f"You said {text}")
        except Stopped:
            result = Result("stopped", "Stopped.")
        self.owner.tell("result", result.text, result=result)
        return result

    def steer(self, text):
        self.steered.append(text)
        return self.uses

    def halt(self):
        self.stop.set()


STATS = {"stats": (("what was done", "lo que se hizo"), lambda text: "3 calls")}


class Session:
    """A Terminal that runs in a thread, as it would for an owner."""

    def __init__(self, work=None, columns=60, height=16, commands=None, history=None, load=None, keeps=None, **options):
        self.stop, self.raised = threading.Event(), None
        self.console = PretendConsole(columns, height)
        self.terminal = Terminal(self.console, Style(colour=False), self.stop, commands, history, keeps=keeps)
        self.agent = PretendAgent(self.stop, work and (lambda text: work(self.terminal, text)))
        self.agent.owner = self.terminal
        self.thread = threading.Thread(target=self._run, args=(load or (lambda: self.agent), options), daemon=True)
        self.thread.start()

    def _run(self, load, options):
        try:
            self.terminal.run(load, **options)
        except RuntimeError as error:
            self.raised = error

    def type(self, *keys):
        self.console.type(*keys)

    def sees(self, what, seconds=3.0):
        """Waits until this is on the screen."""
        return wait(lambda: what in self.console.screen.text(), seconds)

    def line(self, what, seconds=3.0):
        wait(lambda: self.console.screen.line() == what, seconds)
        return self.console.screen.line()

    @property
    def text(self):
        return self.console.screen.text()


def wait(what, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.005)
    return bool(what())


class Conversation(unittest.TestCase):
    def test_a_request_and_its_answer_stay_as_a_record(self):
        s = Session(greeting="**LAL Air**")
        s.type("hello there", "\r")
        self.assertTrue(s.sees("You said hello there"))
        self.assertTrue(wait(lambda: s.console.screen.line() == "› |"))
        self.assertEqual([row for row in s.text.split("\n") if row], ["  LAL Air", "› hello there", "  You said hello there", "›"])

    def test_output_never_tears_the_line_that_is_being_typed(self):
        go = threading.Event()

        def work(owner, text):
            go.wait(3)
            for i in range(30):
                owner.tell("act", f"Step {i}", ok=True)
            return Result("done", "All of it.")
        s = Session(work)
        s.type("start", "\r", "next th")
        self.assertEqual(s.line("› next th|"), "› next th|")
        go.set()
        self.assertTrue(s.sees("✓ All of it."))
        s.type("ing")
        self.assertEqual(s.line("› next thing|"), "› next thing|")
        self.assertEqual(s.text.count("next th"), 1)
        self.assertEqual([row for row in s.text.split("\n") if "Step" in row], [f"  ✓ Step {i}" for i in range(30)])

    def test_an_answer_grows_and_is_not_repeated(self):
        go = threading.Event()

        def work(owner, text):
            owner.tell("say", "The answer is ")
            owner.tell("say", "long")
            go.wait(3)
            owner.tell("say", " and good.\nSecond line")
            return Result("answered", "The answer is long and good.\nSecond line")
        s = Session(work)
        s.type("why", "\r")
        self.assertTrue(s.sees("  The answer is long\n"))
        go.set()
        self.assertTrue(s.sees("Second line"))
        wait(lambda: s.console.screen.line() == "› |")
        self.assertEqual(s.text.count("The answer is long"), 1)
        self.assertEqual(s.text.count("Second line"), 1)

    def test_what_was_added_or_changed_afterwards_is_shown(self):
        def work(owner, text):
            owner.tell("say", "Berlin has 3 million")
            return Result("answered", "Berlin has 3 million\n\nSources: 1 example.org" if text == "added" else "Berlin has 4 million")
        s = Session(work)
        s.type("added", "\r")
        self.assertTrue(s.sees("Sources: 1 example.org"))
        self.assertEqual(s.text.count("Berlin has 3"), 1)
        s.type("changed", "\r")
        self.assertTrue(s.sees("Berlin has 4 million"))

    def test_long_answers_scroll_away_whole(self):
        lines = [f"Line {i} of a long answer" for i in range(60)]

        def work(owner, text):
            for line in lines:
                owner.tell("say", line + "\n")
            return Result("answered", "\n".join(lines))
        s = Session(work, height=10)
        s.type("go", "\r")
        self.assertTrue(s.sees("Line 59"))
        wait(lambda: s.console.screen.line() == "› |")
        self.assertEqual([row.strip() for row in s.text.split("\n") if "Line" in row], lines)

    def test_a_long_paragraph_that_is_still_written_fits_a_small_window(self):
        words = " ".join(f"word{i}" for i in range(200))
        go = threading.Event()

        def work(owner, text):
            for i in range(0, len(words), 7):
                owner.tell("say", words[i:i + 7])
            go.wait(3)
            return Result("answered", words)
        s = Session(work, columns=40, height=8)
        s.type("go", "\r")
        self.assertTrue(s.sees("word199"))
        go.set()
        self.assertTrue(wait(lambda: "Esc Esc stops" not in s.text and "word0 " in s.text))
        self.assertEqual(" ".join(s.text.split()).replace("› go ", "").removesuffix(" ›"), words)

    def test_files_and_reasons(self):
        path = Path(tempfile.gettempdir()).resolve() / "letter.docx"
        said = {"a": Result("done", "I wrote the letter.", files=[path]), "b": Result("failed", "There is no printer.\nPlug one in.")}
        s = Session(lambda owner, text: said[text], columns=120)
        s.type("a", "\r")
        self.assertTrue(s.sees(f"  → {path}"))
        s.type("b", "\r")
        self.assertTrue(s.sees("  ✗ There is no printer.\n    Plug one in."))

    def test_more_requests_wait_for_their_turn(self):
        go = threading.Event()

        def work(owner, text):
            go.wait(3)
            return Result("done", f"{text} is ready")
        s = Session(work, commands={**STATS, "pace": (("how fast", "qué tan rápido"), lambda text: f"Pace: {text}")})
        s.agent.uses = False
        s.type("first", "\r", "second", "\r", "/pace slow", "\r", "/stats", "\r", "draft")
        self.assertTrue(s.sees("Next: second"))
        self.assertTrue(s.sees("Next: /pace slow"))
        self.assertTrue(s.sees("3 calls"))              # what only looks something up does not wait
        self.assertEqual(s.line("› draft|"), "› draft|")
        go.set()
        self.assertTrue(s.sees("second is ready"))
        self.assertEqual(s.agent.asked, ["first", "second"])
        self.assertTrue(wait(lambda: "Next:" not in s.text))
        self.assertTrue(s.sees("Pace: slow"))
        self.assertEqual((s.text.count("› second"), s.text.count("› /pace slow")), (1, 1))
        self.assertLess(s.text.index("first is ready"), s.text.index("› second"))

    def test_a_low_window_keeps_the_input_line(self):
        go = threading.Event()

        def work(owner, text):
            owner.tell("say", "some words of an answer " * 6)
            go.wait(3)
            return Result("answered", f"some words of an answer about {text}")
        s = Session(work, columns=24, height=5)
        s.agent.uses = False
        s.type("one", "\r", "two", "\r", "three", "\r", "four", "\r", "draft")
        self.assertTrue(s.sees("Next: four"))
        self.assertEqual(s.line("› draft|"), "› draft|")
        go.set()
        self.assertTrue(s.sees("about four"))
        self.assertTrue(wait(lambda: s.line("› draft|") == "› draft|"))
        self.assertNotRegex(s.text, "Next:|Esc Esc")
        self.assertEqual(s.text.count("answer"), 4 * 7)         # nothing of the live part was left behind above the window

    def test_a_correction_goes_to_the_running_work(self):
        go = threading.Event()
        s = Session(lambda owner, text: go.wait(3) and Result("done", "ok"))
        s.type("first", "\r", "the blue one", "\r")
        self.assertTrue(wait(lambda: s.agent.steered == ["the blue one"]))
        self.assertTrue(s.sees("I will take that into account."))
        go.set()
        self.assertEqual(s.agent.asked, ["first"])

    def test_once_ends_after_the_request(self):
        s = Session(first="do it", once=True)
        s.thread.join(3)
        self.assertFalse(s.thread.is_alive())
        self.assertEqual(s.terminal.last.text, "You said do it")
        self.assertNotIn("›\n", s.text)

    def test_a_narrower_window_leaves_nothing_behind(self):
        s = Session(columns=60)
        s.type("a rather long line that will be broken when the window shrinks")
        s.line("› ows shrinks|", 0.3)
        s.console.screen.resize(30)
        s.type("!")
        self.assertTrue(wait(lambda: "!" in s.text))
        self.assertEqual(s.text.count("a rather long line"), 1)
        shown = "".join(row[2:] for row in s.text.split("\n") if row).replace(" ", "")
        self.assertEqual(shown, "aratherlonglinethatwillbebrokenwhenthewindowshrinks!")


    def test_typing_works_before_the_agent_is_there(self):
        ready, s = threading.Event(), None

        def load():
            ready.wait(3)
            return s.agent
        s = Session(load=load, greeting="**LAL Air**", commands=STATS)
        self.assertTrue(s.sees("LAL Air"))
        s.type("hello", "\r", "/stats", "\r", "next")
        self.assertEqual(s.line("› next|"), "› next|")
        self.assertIn("Thinking", s.text)
        self.assertIn("Next: /stats", s.text)
        ready.set()
        self.assertTrue(s.sees("You said hello"))
        self.assertTrue(s.sees("3 calls"))
        ready.clear()
        s = Session(load=load)
        s.type("hello", "\r", "\x03")
        self.assertTrue(s.sees("Stopping"))
        ready.set()
        self.assertTrue(s.sees("■ Stopped."))
        self.assertEqual(s.agent.asked, [])

    def test_an_agent_that_cannot_be_made_ends_the_session(self):
        def load():
            raise RuntimeError("The server is elsewhere.")
        s = Session(load=load)
        s.thread.join(3)
        self.assertEqual(str(s.raised), "The server is elsewhere.")

    def test_a_drawing_stays_after_one_request_until_enter(self):
        drawn = ["card"]
        for end in (lambda s: s.type("\r"), lambda s: drawn.clear()):          # Enter, or its × on the screen
            drawn[:] = ["card"]
            s = Session(first="draw it", once=True, keeps=lambda: ("drawing stays", True) if drawn else ())
            self.assertTrue(s.sees("The drawing stays until you press Enter."))
            s.thread.join(0.4)
            self.assertTrue(s.thread.is_alive())
            end(s)
            s.thread.join(2)
            self.assertFalse(s.thread.is_alive())
            self.assertEqual(s.text.count("The drawing stays"), 1)

    def test_a_reminder_is_waited_for_and_enter_does_not_end_it(self):
        timers = [1]
        s = Session(first="remind me of the bread", columns=100, once=True, keeps=lambda: ("timer stays", False) if timers else ())
        self.assertTrue(s.sees("until it rings"))
        s.type("\r")
        s.thread.join(0.4)
        self.assertTrue(s.thread.is_alive())
        timers.clear()
        s.thread.join(2)
        self.assertFalse(s.thread.is_alive())

    def test_nothing_from_outside_steers_the_terminal(self):
        bad = "Sunny\x1b]52;c;cm0gLXJm\x07 \x1b[2J\x1b[H\x9b31m\r\b\u202eevil"
        path = Path(tempfile.gettempdir()).resolve() / "a.txt"

        def work(owner, text):
            for kind in ("status", "step", "act", "note", "draw", "say"):
                owner.tell(kind, bad)
            owner.ask(bad, (bad, "no"), "no", bad)
            return Result("done", bad, files=[path])
        s, sent = Session(work, columns=150), []
        write = s.console.write
        s.console.write = lambda text: (sent.append(text), write(text))
        with mock.patch.object(term, "CALM", 0.05):
            s.type("x", "\r")
            self.assertTrue(s.sees("Enter: no"))
            s.type("\r")
            self.assertTrue(s.sees("✓ Sunny"))
        for order in ("\x1b]52", "\x1b[2J", "\x1b[H", "\x9b", "\b", "\u202e"):
            self.assertNotIn(order, "".join(sent), repr(order))


class Stopping(unittest.TestCase):
    @staticmethod
    def endless(owner, text):
        while not owner.stop.wait(0.01):
            pass
        raise Stopped()

    def test_escape_twice_stops_and_keeps_the_draft(self):
        s = Session(self.endless)
        s.type("run", "\r", "my next idea", "\x1b")
        self.assertTrue(s.sees("Esc again to stop"))
        self.assertFalse(s.stop.is_set())
        s.type("\x1b")
        self.assertTrue(s.sees("■ Stopped."))
        self.assertEqual(s.line("› my next idea|"), "› my next idea|")

    def test_escape_stops_an_answer_that_comes_in_fast(self):
        def work(owner, text):
            while not owner.stop.is_set():
                owner.tell("say", "word ")
                time.sleep(0.004)
            raise Stopped()
        s = Session(work)
        s.type("run", "\r")
        s.sees("word word")
        s.type("\x1b")
        self.assertTrue(s.sees("Esc again to stop", 0.5))
        s.type("\x1b")
        self.assertTrue(s.sees("■ Stopped.", 0.5))

    def test_escape_once_changes_nothing(self):
        s = Session(self.endless)
        s.type("run", "\r", "\x1b")
        s.sees("Esc again to stop")
        time.sleep(1.1)
        s.type("\x1b")
        time.sleep(0.2)
        self.assertFalse(s.stop.is_set())
        s.agent.halt()

    def test_ctrl_c_stops_then_empties_then_leaves(self):
        s = Session(self.endless)
        s.type("run", "\r")
        s.sees("Esc Esc stops")
        s.type("\x03")
        self.assertTrue(s.sees("■ Stopped."))
        s.type("abc")
        s.line("› abc|")
        s.type("\x03")
        self.assertEqual(s.line("› |"), "› |")
        self.assertTrue(s.thread.is_alive())
        s.type("\x03")
        self.assertTrue(s.sees("Ctrl+C again to leave"))
        s.type("\x03")
        s.thread.join(2)
        self.assertFalse(s.thread.is_alive())

    def test_stopping_forgets_what_was_waiting(self):
        s = Session(self.endless)
        s.agent.uses = False
        s.type("one", "\r", "two", "\r")
        s.sees("Next: two")
        s.type("\x1b", "\x1b")
        self.assertTrue(s.sees("■ Stopped."))
        time.sleep(0.1)
        self.assertEqual(s.agent.asked, ["one"])

    def test_the_end_of_the_keyboard_ends_the_session(self):
        s = Session()
        s.type("")
        s.thread.join(2)
        self.assertFalse(s.thread.is_alive())


class Asking(unittest.TestCase):
    def setUp(self):
        self.answers = []
        self.calm, term.CALM = term.CALM, 0.05

    def tearDown(self):
        term.CALM = self.calm

    def asking(self, *question, **more):
        def work(owner, text):
            self.answers.append(owner.ask(*question, **more))
            return Result("done", f"got {self.answers[-1]}")
        return Session(work)

    def test_a_key_and_enter(self):
        s = self.asking("May I send this?", detail="To: Ana\nSee you tomorrow")
        s.type("send it", "\r")
        self.assertTrue(s.sees("? May I send this?"))
        self.assertIn("│ To: Ana\n    │ See you tomorrow", s.text)
        self.assertEqual(s.console.screen.bells, 1)
        s.type("y", "\r")
        self.assertTrue(s.sees("got yes"))
        self.assertIn("    › yes", s.text)

    def test_who_has_just_stopped_it_is_asked_nothing_more(self):
        def work(owner, text):
            time.sleep(2 * term.CALM)           # until then a question would wait, because the owner has just typed
            owner.stop.set()
            owner.ask("May I send this?")
        s = Session(work)
        s.type("send it", "\r")
        self.assertTrue(s.sees("Stopped."))
        self.assertNotIn("May I send this?", s.text)

    def test_enter_alone_is_a_no(self):
        s = self.asking("May I send this?")
        s.type("send it", "\r")
        s.sees("yes   no   (Enter: no)")
        s.type("\r")
        self.assertTrue(s.sees("got no"))

    def test_nobody_answers_by_accident_while_typing(self):
        term.CALM = 0.4
        s = self.asking("May I delete it?")
        s.type("start", "\r")
        for char in "yes please do":
            s.type(char)
            time.sleep(0.03)
        self.assertNotIn("May I delete it?", s.text)
        self.assertTrue(s.sees("May I delete it?"))
        s.type("\r")
        self.assertTrue(s.sees("got no"))
        self.assertEqual(s.line("› yes please do|"), "› yes please do|")

    def test_other_words_are_a_no_and_a_correction(self):
        s = self.asking("May I send this?")
        s.type("send it", "\r")
        s.sees("Enter: no")
        s.type("to Bob instead", "\r")
        self.assertTrue(s.sees("got no"))
        self.assertEqual(s.agent.steered, ["to Bob instead"])

    def test_long_answers_stand_one_below_the_other(self):
        names = [f"C:/Users/ana/Documents/letters/{i}/contract.docx" for i in range(3)]
        s = self.asking("Which one?", names, names[0])
        s.type("read it", "\r")
        self.assertTrue(s.sees("    2 C:/Users/ana/Documents/letters/1/contract.docx\n"))
        self.assertTrue(all(len(row) <= 60 for row in s.text.split("\n")))
        s.type("2", "\r")
        self.assertTrue(s.sees("letters/1/contract.docx"))
        self.assertTrue(wait(lambda: self.answers == [names[1]]))

    def test_free_text(self):
        s = self.asking("What is the name?", (), "")
        s.type("x", "\r")
        s.sees("What is the name?")
        s.type("Ana María", "\r")
        self.assertTrue(s.sees("got Ana María"))

    def test_stopping_instead_of_answering(self):
        s = self.asking("May I?")
        s.type("x", "\r")
        s.sees("May I?")
        s.type("\x03")
        self.assertTrue(s.sees("■ Stopped."))
        self.assertEqual(self.answers, [])
        self.assertEqual(s.line("› |"), "› |")

    def test_what_an_answer_means(self):
        q = Question("¿Puedo seguir?", ("yes", "always", "no"), "no", "")
        for said, meant in (("", "no"), ("s", "yes"), ("sí", "yes"), ("SI", "yes"), ("siempre", "always"), ("y", "yes"), ("n", "no"),
                            ("2", "always"), ("9", None), ("quizás", None)):
            self.assertEqual(q.understand(said), meant, said)
        q = Question("May I?", ("yes", "no"), "no", "")
        for said, meant in (("yes please", "yes"), ("OK", "yes"), ("sure, go ahead!", "yes"), ("dale", "yes"), ("no thanks", "no"), ("nope", "no"),
                            ("no, gracias", "no"), ("yes, but to Ana", None), ("not yet", None), ("yesterday", None), ("do it later", None)):
            self.assertEqual(q.understand(said), meant, said)
        q = Question("Which one?", ("send", "sender", "all of them"), "", "")
        self.assertEqual([q.understand(said) for said in ("send", "sende", "se", "a")], ["send", "sender", None, "all of them"])


class Typing(unittest.TestCase):
    def test_what_was_typed_before_it_was_there_is_sent(self):
        """Until LAL Air begins, a terminal of Linux and macOS makes a line break of Enter. Later the same sign is Ctrl+J."""
        out, into = os.pipe()
        self.addCleanup(os.close, out)
        self.addCleanup(os.close, into)
        system = SimpleNamespace(tcgetattr=lambda _: [0, 0, 0, 0, 0, 0, [0, 0]], tcsetattr=lambda *_: None, TCSADRAIN=1, ICRNL=1, IXON=2,
                                 ICANON=1, ECHO=2, ISIG=4, IEXTEN=8, VMIN=0, VTIME=1)
        os.write(into, b"what is 15% of 80\n")
        with mock.patch.dict(sys.modules, termios=system), mock.patch("sys.stdin", mock.Mock(fileno=lambda: out)), \
                mock.patch("air.console.select.select", lambda *who: who[:3]), mock.patch("sys.stdout", io.StringIO()), UnixConsole() as console:
            first = console.read()
            os.write(into, b"one\ntwo")
            self.assertEqual((first, console.read()), ("what is 15% of 80\r", "one\ntwo"))

    def test_editing(self):
        cases = [(["hello", LEFT, LEFT, "X"], "› helX|lo"), (["one two", "\x17", "2"], "› one 2|"), (["abc", "\x01", "x", "\x05", "z"], "› xabcz|"),
                 (["ab cd", "\x1b[1;5D", "\x15"], "› |cd"), (["ab", LEFT, "\x1b[3~"], "› a|"), (["año 😀", "\x7f"], "› año |"),
                 (["日本", LEFT, "x"], "› 日x|本"), (["ab\tcd"], "› abcd|"), (["a b", "\x1bb", "\x1bb", "\x0b"], "› |"), (["word", "\x08"], "› |")]
        for keys, line in cases:
            s = Session()
            s.type(*keys)
            self.assertEqual(s.line(line), line, keys)

    def test_finding_and_putting_back(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "history.jsonl"
            file.write_text('"open the calculator"\n"what is a bee"\n"open Notepad"\n"cut off', encoding="utf-8")
            for keys, line in ((["open", "\x12"], "› open Notepad|"), (["open", "\x12", "\x12"], "› open the calculator|"),
                               (["open", "\x12", "\x12", "\x12"], "› open the calculator|"), (["zzz", "\x12"], "› zzz|"),
                               (["one two three", "\x17", "\x01", "\x19"], "› three|one two")):
                s = Session(history=file)
                s.type(*keys)
                self.assertEqual(s.line(line), line, keys)

    def test_a_very_long_line_answers_at_once(self):
        draft = Draft()
        draft.insert("ñandú " * 20000)
        draft.rows(60)
        began = time.perf_counter()
        for key in ("left", "right", "home", "end") * 5:
            draft.key(key)
            rows, (y, x) = draft.rows(60)
        self.assertLess(time.perf_counter() - began, 0.5)
        self.assertEqual((len(rows), y, x), (2001, 2000, 0))
        self.assertEqual("".join(rows), draft.text)

    def test_what_is_a_command(self):
        for said, meant in (("/pace slow", ("pace", "slow")), (" /HELP ", ("help", "")), ("?", ("help", "")), ("/", ("help", "")),
                            ("exit", ("quit", "")), ("Quit.", ("quit", "")), ("chau", ("quit", "")), ("/ayuda", ("help", "")),
                            ("/remember I like\ntea", ("remember", "I like\ntea")), ("quit the calculator", ("", "quit the calculator")),
                            ("/etc/hosts", ("", "/etc/hosts")), ("exit full screen", ("", "exit full screen")),
                            ("Air setup", ("setup", "")), ("air doctor", ("doctor", "")), ("air quality in Rome", ("", "air quality in Rome"))):
            self.assertEqual(command(said), meant, said)

    def test_a_paste_without_marks_that_comes_in_two_pieces(self):
        s = Session(height=30)
        s.type("first\rsecond\r", "third\r", "fourth")
        self.assertEqual(s.line("  fourth|"), "  fourth|")
        self.assertEqual(s.agent.asked, [])

    def test_a_paste_is_not_sent(self):
        for paste in ("\x1b[200~first\r\nsecond\x1b[201~", "first\rsecond"):
            s = Session()
            s.type(paste)
            self.assertEqual(s.line("  second|"), "  second|")
            self.assertEqual(s.agent.asked, [])
            s.type("\r")
            self.assertTrue(wait(lambda: s.agent.asked == ["first\nsecond"]))

    def test_a_very_long_text_stays_in_a_few_rows(self):
        s = Session(height=12)
        s.type("\x1b[200~" + "\n".join(f"line {i}" for i in range(100)) + "\x1b[201~")
        self.assertEqual(s.line("  line 99|"), "  line 99|")
        self.assertLessEqual(len(s.text.split("\n")), 8)
        s.type("\r")
        self.assertTrue(s.sees("… 92"))

    def test_earlier_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "history.jsonl"
            s = Session(history=file)
            s.type("one", "\r")
            self.assertTrue(s.sees("You said one"))
            s.type("two", "\r")
            self.assertTrue(s.sees("You said two"))
            s.type("dra", UP)
            self.assertEqual(s.line("› two|"), "› two|")
            s.type(UP, UP)
            self.assertEqual(s.line("› one|"), "› one|")
            s.type(DOWN, DOWN)
            self.assertEqual(s.line("› dra|"), "› dra|")
            other = Session(history=file)
            other.type(UP)
            self.assertEqual(other.line("› two|"), "› two|")
            other.type("!", "\r")
            self.assertTrue(other.sees("You said two!"))
            s.type("\x03", "three", "\r")
            self.assertTrue(s.sees("You said three"))           # two sessions at once lose nothing of each other
            self.assertEqual([json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()], ["one", "two", "two!", "three"])

    def test_commands(self):
        said = []
        s = Session(commands={**STATS, "stand": (("test", "prueba"), lambda text: said.append(text) or "good"),
                              "fail": (("test", "prueba"), lambda text: 1 / 0)})
        s.type("/st")
        self.assertTrue(s.sees("/stats     what was done"))
        self.assertEqual(s.line("› /st|"), "› /st|")
        s.type("a", "\t")
        self.assertEqual(s.line("› /sta|"), "› /sta|")
        s.type("n", "\t", "x y", "\r")
        self.assertTrue(s.sees("good"))
        self.assertEqual(said, ["x y"])
        s.type("/nope", "\r")
        self.assertTrue(s.sees("There is no /nope."))
        s.type("/fail", "\r")
        self.assertTrue(s.sees("ZeroDivisionError"))
        s.type("/quit", "\r")
        s.thread.join(2)
        self.assertFalse(s.thread.is_alive())

    def test_a_path_is_no_command(self):
        s = Session()
        s.type("/home/ana/x.txt what is this", "\r")
        self.assertTrue(wait(lambda: s.agent.asked == ["/home/ana/x.txt what is this"]))

    def test_keys(self):
        keys = Keys()
        self.assertEqual(keys.feed("\x1b"), [])
        self.assertEqual(keys.feed("[A"), [("key", "up")])
        self.assertEqual(keys.feed("\x1b"), [])
        self.assertEqual(keys.flush(), [("key", "escape")])
        self.assertEqual(keys.feed("\x1bOH\x1b[99z\x1b[1;5Ca\r"), [("key", "home"), ("key", "word right"), ("text", "a"), ("key", "enter")])
        self.assertEqual(keys.feed("\x1b[200~a\x07\rb"), [])
        self.assertEqual(keys.feed("c\x1b[20"), [])
        self.assertEqual(keys.feed("1~d"), [("paste", "a\nbc"), ("text", "d")])

    def test_moving_in_a_text_with_several_lines(self):
        draft = Draft(["old"])
        draft.insert("first\nsecond line")
        draft.key("up")
        self.assertEqual(draft.at, 5)
        draft.key("up")
        self.assertEqual(draft.text, "old")
        draft.key("down")
        self.assertEqual(draft.text, "first\nsecond line")


class Text(unittest.TestCase):
    def rows(self, text, limit=50, **style):
        return rows_of(text, Style(**{"colour": False, **style}), limit)

    def test_markdown(self):
        self.assertEqual(self.rows("# Title\n\n\n\nSome **bold** and `code` text with a [link](http://a.b/c).\n- one\n"
                                   "- two is a long entry that has to go on in the next row\n1. first\n> said"), [
            "  Title", "", "  Some bold and code text with a link", "  (http://a.b/c).", "  • one",
            "  • two is a long entry that has to go on in the", "    next row", "  1. first", "  │ said"])

    def test_words_are_not_marks(self):
        self.assertEqual(self.rows("2 * 3 * 4 and snake_case_name and __init__.py and 5*6"),
                         ["  2 * 3 * 4 and snake_case_name and __init__.py", "  and 5*6"])

    def test_program_text_is_left_alone(self):
        self.assertEqual(self.rows("Run:\n```python\ndef f():\n    return  '**x**'\n```\nDone"),
                         ["  Run:", "", "    def f():", "        return  '**x**'", "", "  Done"])

    def test_a_table(self):
        rows = self.rows("| Fruit | Price |\n|---|---:|\n| Apple | 1.20 |\n| Dragon fruit | 12.5 |\nAfter")
        self.assertEqual(rows, ["  Fruit         Price", "  ────────────  ─────", "  Apple          1.20", "  Dragon fruit   12.5", "", "  After"])
        rows = self.rows("| A | B |\n|---|---|\n| " + "many words " * 8 + "| short |", 40)
        self.assertTrue(all(width(row) <= 40 for row in rows))
        self.assertIn("short", rows[2])

    def test_colours_do_not_count_as_width(self):
        for row in rows_of("**" + "bold words " * 20 + "**\n日本語のテキスト" * 6, Style(), 40):
            self.assertLessEqual(width(bald(row)), 40)

    def test_without_special_signs(self):
        self.assertEqual(self.rows("- one", signs=False), ["  - one"])

    def test_pieces_give_the_same_as_the_whole(self):
        text = "# A\nSome *words* here\n\n| a | b |\n|--|--|\n| 1 | 2 |\n\n```\nx = 1\n```\n- end"
        whole, prose, rows = self.rows(text), Prose(Style(colour=False), 50), []
        for char in text:
            rows += prose.push(char)
            prose.open_rows()
        self.assertEqual(rows + prose.end(), whole)

    def test_cut(self):
        self.assertEqual([cut("a  b\nc", 10), cut("abcdef", 4), cut("日本語", 5)], ["a b c", "abc…", "日本…"])

    def test_a_very_narrow_window(self):
        answer = "some words of an answer " * 5
        for columns in (12, 16, 24):
            go = threading.Event()
            s = Session(lambda owner, text: owner.tell("say", answer) or go.wait(3) and Result("answered", answer), columns=columns, height=12)
            s.type("tell me something", "\r")
            self.assertTrue(s.sees("Esc Esc"), s.text)
            s.type("/s")
            wait(lambda: s.console.screen.line() == "› /s|")
            live = s.console.screen.line()
            go.set()
            self.assertEqual(live, "› /s|", s.text)
            self.assertTrue(wait(lambda: "Esc Esc" not in s.text))
            self.assertNotRegex(s.text, r"(?m)^\S*[a-z]+$", columns)       # every row keeps its margin, so none was broken by the terminal

    def test_signs_and_colours(self):
        class Tty(io.StringIO):
            encoding = "utf-8"

            def isatty(self):
                return True
        bare = {name: "" for name in ("NO_COLOR", "TERM", "WT_SESSION", "TERM_PROGRAM", "ConEmuANSI")}
        with mock.patch("air.console._in_colour", return_value=True):
            for more, wanted in (({"WT_SESSION": "1"}, (True, True)), ({"NO_COLOR": "1", "WT_SESSION": "1"}, (False, True)),
                                 ({"TERM": "dumb"}, (False, True)), ({"TERM": "linux"}, (True, False))):
                with mock.patch.dict(os.environ, {**bare, **more}):
                    self.assertEqual(looks(Tty()), wanted, more)
            with mock.patch.dict(os.environ, bare), mock.patch("sys.platform", "win32"):
                self.assertEqual(looks(Tty()), (True, "classic"))
        self.assertEqual(looks(io.StringIO()), (False, False))
        self.assertEqual([Style(False, signs).sign("done") for signs in (True, "classic", False)], ["✓", "√", "+"])


class LineByLine(unittest.TestCase):
    """For screen readers: nothing that was shown changes, and no sign carries a meaning alone."""

    def run_(self, lines, work=None, **options):
        self.shown, stop, lines = io.StringIO(), threading.Event(), iter(lines)
        self.simple = Simple(Style(False, False), stop, STATS, out=self.shown, read=lambda: next(lines, ""))
        self.agent = PretendAgent(stop, work and (lambda text: work(self.simple, text)))
        self.agent.owner = self.simple
        last = self.simple.run(lambda: self.agent, **options)
        self.assertNotIn("\x1b", self.shown.getvalue())
        return last

    def test_a_conversation(self):
        self.run_(["hello\n", "/stats\n", "/nope\n", "\n", "exit\n", "never\n"], greeting="**LAL Air**")
        self.assertEqual(self.agent.asked, ["hello"])
        self.assertEqual(self.shown.getvalue(), "  LAL Air\n>   You said hello\n\n>   3 calls\n\n"
                                                ">   There is no /nope. Perhaps: /stats /quit\n\n> > ")

    def test_an_answer_is_read_once_and_in_whole_lines(self):
        def work(owner, text):
            for piece in ("One ", "line.\nAnd ", "another"):
                owner.tell("say", piece)
            return Result("answered", "One line.\nAnd another")
        self.run_(["tell me\n"], work)
        self.assertEqual(self.shown.getvalue(), "> " + "  One line.\n  And another\n\n" + "> \n")

    def test_who_has_just_stopped_it_is_asked_nothing_more(self):
        self.run_(["yes\n"], lambda owner, text: owner.stop.set() or owner.ask("May I send it?"), first="send it", once=True)
        self.assertNotIn("May I", self.shown.getvalue())

    def test_a_yes_that_was_typed_before_the_question_is_dropped(self):
        order = []
        with mock.patch("air.term.forget_typed", lambda stream: order.append(("dropped", "Question" in self.shown.getvalue()))):
            self.run_(["no\n"], lambda owner, text: order.append(owner.ask("May I send it?")) or Result("done", "ok"), first="send it", once=True)
        self.assertEqual(order, [("dropped", False), "no"])

    def test_failures_and_questions_are_told_in_words(self):
        answers = []

        def work(owner, text):
            owner.tell("act", "I see no Save here.", ok=False)
            owner.tell("status", "Reading …")
            answers.append(owner.ask("May I send it?", detail="To: Ana"))
            return Result("failed", "There is no printer.")
        for said, meant, steered in (("yes\n", "yes", []), ("\n", "no", []), ("to Bob\n", "no", ["to Bob"])):
            last = self.run_([said], work, first="send it", once=True)
            self.assertEqual((answers.pop(), self.agent.steered, last.outcome), (meant, steered, "failed"))
            self.assertIn("  Not done: I see no Save here.\n  Reading …\n  Question: May I send it?\n    | To: Ana\n  1. yes\n  2. no (Enter)\n? ",
                          self.shown.getvalue())
            self.assertIn("  Not done: There is no printer.\n", self.shown.getvalue())


class Pipes(unittest.TestCase):
    def test_the_answer_and_the_rest_go_different_ways(self):
        out, err = io.StringIO(), io.StringIO()
        owner = Plain(Style(False, False), out=out, err=err)
        owner.tell("status", "Working")
        owner.tell("status", "Working")
        owner.tell("act", "Pressed Save", ok=True)
        owner.tell("say", "never shown")
        self.assertEqual(owner.ask("May I?", detail="the text"), "no")
        owner.tell("result", "", result=Result("answered", "Forty-two."))
        self.assertEqual(out.getvalue(), "Forty-two.\n")
        self.assertEqual(err.getvalue(), "  ... Working\n  + Pressed Save\n  ? May I?\n    the text\n    (no)\n")

    def test_failures_are_no_answers(self):
        out, err = io.StringIO(), io.StringIO()
        Plain(Style(False, False), quiet=True, out=out, err=err).tell("result", "", result=Result("failed", "No printer."))
        self.assertEqual((out.getvalue(), err.getvalue()), ("", "No printer.\n"))

    def test_json(self):
        out = io.StringIO()
        owner = Lines(out)
        owner.tell("act", "Pressed “Save”", ok=True, how="done")
        self.assertEqual(owner.ask("May I?"), "no")
        owner.tell("result", "Fine.", result=Result("done", "Fine.", files=[Path("a.txt")], data={"seconds": 1.5}))
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([line["kind"] for line in lines], ["act", "question", "result"])
        self.assertEqual((lines[0]["text"], lines[1]["answer"], lines[2]["outcome"], lines[2]["files"]), ("Pressed “Save”", "no", "done", ["a.txt"]))


if __name__ == "__main__":
    unittest.main()

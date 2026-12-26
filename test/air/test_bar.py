"""The request bar: what is done and what the owner sees when they write a request over another program. With a pretend desktop, and where Claude is
needed, a pretend one."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pretend import Calculator, Pretend  # noqa: E402
from air.agent import Agent  # noqa: E402
from air.bar import Bar, lines_of  # noqa: E402
from air.basics import Result, Stopped, Trouble  # noqa: E402
from air.brain import Brain  # noqa: E402
from air.core.conversation import Conversation  # noqa: E402
from air.core.talk import ClaudeTalk  # noqa: E402
from air.desktop.link import Link  # noqa: E402
from air.desktop.port import Refused  # noqa: E402
from air.store import Store  # noqa: E402

HELPER = """
import json, os, sys, time
say = lambda **data: print(json.dumps(data), flush=True)
say(event="hello", system="pretend", able=["draw"])
for line in sys.stdin:
    asked = json.loads(line)
    with open(sys.argv[1], "a") as log:
        log.write(json.dumps([os.getpid(), asked["do"], asked.get("keys")]) + "\\n")
    if asked["do"] == "bar":
        say(event="bar", what="said", text="hello", number=0)
    if asked["do"] == "wipe" and asked["layer"] == "crash":
        os.close(1)
        time.sleep(0.3)
        os._exit(1)
    say(n=asked.get("n"), ok=True)
"""


class Desk(Pretend):
    """A pretend desktop with the windows of the bar: what each of them shows now."""

    def __init__(self, *programs):
        super().__init__(*programs)
        self.hint, self.earlier, self.on_bar, self.refuses = "", [], None, None
        self.asked, self.window, self.views, self.places, self.ended = None, None, [], [], False

    def start(self, on_owner=None):
        self.on_owner = on_owner or self.on_owner

    def close(self):
        self.ended = True

    def listen(self, keys, on_bar=None, hint="", earlier=()):
        if self.refuses:
            raise self.refuses
        self.on_bar, self.hint, self.earlier = on_bar, hint, list(earlier)

    def question(self, number, text, options=(), labels=(), default="", detail=""):
        self.asked = {"number": number, "text": text, "options": list(options), "labels": list(labels), "default": default, "detail": detail}

    def unask(self):
        self.asked = None

    def answer(self, number=0, title="", lines=(), more=False, files=(), labels=()):
        text = "\n".join("".join(words for words, _ in line) for line in lines)
        self.window = {"number": number, "title": title, "text": text, "more": more, "files": list(files)} if lines else None
        self.views.append(self.window)

    def open_place(self, address):
        self.places.append(address)

    def pill(self, layer):
        """What stands in the small line at the top."""
        return " ".join(shape["text"] for shape in self.drawn.get(layer, ()) if "text" in shape)


class PretendAgent:
    """Does what a test wants while a request runs."""

    def __init__(self, bar, stop, desk, work):
        self.bar, self.stop, self.desk, self.do, self.asked, self.steered, self.uses = bar, stop, desk, work, [], [], False
        self.brain, self.guide, self.no_desk = mock.Mock(), mock.Mock(shown=set()), None
        self.running, self.conversation = "", mock.Mock()

    def screen(self):
        return self.desk

    def greeting(self):
        return ""

    def handle(self, text):
        self.stop.clear()
        self.asked.append(text)
        try:
            result = self.do(text)
        except Stopped:
            result = Result("stopped", "Stopped.")
        self.bar.tell("result", result.text, result=result)

    def steer(self, text):
        self.steered.append(text)
        return self.uses

    def owner_did(self, what):
        if what == "escape twice":
            self.halt()

    def halt(self):
        self.stop.set()

    def close(self):
        self.desk.close()


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.store = Store(self.folder / "home")
        self.enterContext(mock.patch("air.filemap.start"))          # or a process of its own would map the real folders
        self.store.values["folder"] = str(self.folder / "out")
        self.stop, self.desk, self.printed, self.ended = threading.Event(), Desk(Calculator), io.StringIO(), []

    def open(self, agent):
        """The bar runs in a thread, as it would in its terminal."""
        self.bar = Bar(self.store, self.stop)
        self.agent = agent(self.bar)

        def run():
            try:
                self.ended.append(self.bar.run(self.agent))
            except Trouble as problem:
                self.ended.append(problem)
        self.enterContext(contextlib.redirect_stdout(self.printed))
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.bar.leaving.set)
        self.until(lambda: self.desk.on_bar or self.ended)

    def real(self, answer):
        """With the agent itself."""
        self.record, plan = self.folder / "record.jsonl", self.folder / "plan.json"
        plan.write_text(json.dumps({"record": str(self.record), "persists": True, "turns": [[["say", answer]]]}), encoding="utf-8")
        self.enterContext(mock.patch.dict(os.environ, {"PRETEND_CLAUDE": str(plan)}))

        def agent(bar):
            made = Agent(bar, self.store, self.stop, self.desk, Brain(), self.folder)
            made.brain.online = mock.Mock(signed=True, called="Claude Haiku", used={}, **{"problem.return_value": ""})
            made.brain.online.name = "haiku"
            made.at_terminal = False
            made.conversation.make = lambda *given, brain=None, **more: ClaudeTalk(
                *given, **more, program=[sys.executable, str(Path(__file__).with_name("pretend_claude.py"))])
            return made
        self.open(agent)

    def pretend(self, work=lambda text: Result("done", f"Did {text}.")):
        self.open(lambda bar: PretendAgent(bar, self.stop, self.desk, work))

    def says(self, text):
        for what, words in (("opened", ""), ("closed", ""), ("said", text)):
            self.desk.on_bar(what, words, 0)

    def until(self, true, seconds=5):
        end = time.monotonic() + seconds
        while not (value := true()):
            self.assertLess(time.monotonic(), end, (self.desk.window, self.desk.asked, list(self.desk.drawn), self.ended))
            time.sleep(0.01)
        return value


class Requests(Base):
    def test_a_request_goes_to_claude(self):
        """With the agent itself, and a program that speaks like Claude Code."""
        self.real("Two.")
        self.says("how many hands do I have?")
        self.until(lambda: self.desk.window and not self.desk.window["more"])
        self.assertEqual((self.desk.window["text"], self.desk.pill("work")), ("Two.", ""))
        self.assertIn("how many hands do I have?", self.record.read_text(encoding="utf-8"))

    def test_an_answer_is_shown_while_it_is_written(self):
        def work(text):
            for piece in ("The sky is **blue** because", " air scatters", " blue light", " the most."):
                self.bar.tell("say", piece)
                time.sleep(0.1)
            return Result("answered", "The sky is **blue** because air scatters blue light the most.")
        self.pretend(work)
        self.says("why is the sky blue?")
        self.until(lambda: self.desk.window and not self.desk.window["more"])
        first, last = next(view for view in self.desk.views if view), self.desk.window
        self.assertTrue(first["more"] and last["text"].startswith(first["text"]) and first["text"].startswith("The sky is blue"), self.desk.views)
        self.assertEqual((last["title"], last["text"]), ("why is the sky blue?", "The sky is blue because air scatters blue light the most."))
        self.assertEqual(len({view["number"] for view in self.desk.views if view}), 1)
        self.says("and at night?")
        self.until(lambda: self.desk.window and self.desk.window["title"] == "and at night?")
        self.assertIn(None, self.desk.views[-4:] + self.desk.views)         # the old answer goes when the next request begins

    def test_a_request_during_another_one(self):
        go = threading.Event()
        self.pretend(lambda text: go.wait(5) and Result("done", f"Did {text}."))
        self.says("first")
        self.until(lambda: self.agent.asked)
        self.agent.uses = True
        self.says("louder")
        self.agent.uses = False
        self.says("second")
        self.says("third")
        self.assertEqual((self.agent.asked, self.agent.steered), (["first"], ["louder", "second", "third"]))
        go.set()
        self.until(lambda: self.agent.asked == ["first", "second", "third"])

    def test_escape_twice_stops_all_of_it(self):
        def work(text):
            while not self.stop.wait(0.01):
                pass
            raise Stopped()
        self.pretend(work)
        self.says("first")
        self.until(lambda: self.agent.asked)
        self.says("second")
        self.desk.on_owner("escape twice")
        self.until(lambda: not self.bar.busy)
        self.assertEqual(self.agent.asked, ["first"])
        self.assertIn(mock.call("Stopped.", "said", 5), self.until(lambda: self.agent.guide.pill.mock_calls[2:] and self.agent.guide.pill.mock_calls))

    def test_what_was_read_already_stays(self):
        def work(text):
            self.bar.tell("say", "Half of an ")
            self.bar.tell("say", "answer")
            time.sleep(0.05)
            return Result("failed", "The model stopped answering.")
        self.pretend(work)
        self.says("tell me something")
        self.until(lambda: self.desk.window and not self.desk.window["more"])
        self.assertEqual(self.desk.window["text"], "Half of an answer\n\nThe model stopped answering.")

    def test_what_went_wrong_can_be_read_in_peace(self):
        self.pretend(lambda text: (self.bar.tell("note", "The network is slow."), Result("failed", "I found no page."))[1])
        self.says("look it up")
        self.until(lambda: self.desk.window)
        self.assertEqual(self.desk.window["text"], "I found no page.\n\nThe network is slow.")

    def test_a_drawing_is_not_covered_by_the_same_words(self):
        def work(text):
            self.bar.tell("draw", "button “Save”: at the top")
            self.agent.guide.shown.add("marks")
            return Result("answered", "button “Save”: at the top\n" * 3)
        self.pretend(work)
        self.says("where is the save button?")
        self.until(lambda: self.agent.asked and not self.bar.busy and self.bar.telling.empty())
        time.sleep(0.05)
        self.assertIsNone(self.desk.window)
        self.assertIn("at the top", self.printed.getvalue())

    def test_commands(self):
        self.pretend()
        self.says("/help")
        self.until(lambda: self.desk.window and "/avoid" in self.desk.window["text"])
        self.says("/nonsense")
        self.until(lambda: self.desk.window and "/nonsense" in self.desk.window["text"])
        self.says("/stop")
        self.until(lambda: self.desk.window and self.desk.window["text"] == "Nothing is running now.")
        self.assertEqual(self.agent.asked, [])


class Questions(Base):
    def put(self, *question, **more):
        """Starts a request that asks something. The answer becomes the text of its result."""
        self.pretend(lambda text: Result("done", f"answer {self.bar.ask(*question, **more)}"))
        self.says("send it")
        return self.until(lambda: self.desk.asked)

    def ends_with(self, text):
        self.until(lambda: any(call.args[:1] == (text,) for call in self.agent.guide.pill.mock_calls))
        self.assertIsNone(self.desk.asked)

    def test_a_button(self):
        asked = self.put("¿Le mando este mensaje a Ana?", detail="Hola Ana")
        self.assertEqual((asked["options"], asked["labels"], asked["default"], asked["detail"]), (["yes", "no"], ["Sí", "No"], "no", "Hola Ana"))
        self.desk.on_bar("answered", "yes", asked["number"] - 1)            # to the question before, which is long gone
        time.sleep(0.15)
        self.assertEqual(self.desk.asked, asked)
        self.desk.on_bar("answered", "no", asked["number"])
        self.ends_with("answer no")

    def test_a_closed_question_is_a_no(self):
        self.desk_answer("")
        self.ends_with("answer no")

    def desk_answer(self, text):
        asked = self.put("Send this message to Ana?")
        self.desk.on_bar("answered", text, asked["number"])

    def test_the_answer_may_be_written_in_the_bar(self):
        self.put("Send this message to Ana?")
        self.says("yes, please")
        self.ends_with("answer yes")
        self.assertEqual(self.agent.steered, [])

    def test_other_words_are_no_permission(self):
        self.put("Send this message to Ana?")
        self.says("to Tom instead")
        self.ends_with("answer no")
        self.assertEqual(self.agent.steered, ["to Tom instead"])

    def test_a_command_is_no_answer(self):
        asked = self.put("Send this message to Ana?")
        self.says("/help")
        time.sleep(0.05)
        self.assertEqual(self.desk.asked, asked)
        self.desk.on_bar("answered", "yes", asked["number"])
        self.ends_with("answer yes")
        self.until(lambda: self.desk.window and "/avoid" in self.desk.window["text"])

    def test_a_file_keeps_its_name(self):
        asked = self.put("Which one?", ("report.docx", "other.docx"), "report.docx")
        self.assertEqual(asked["labels"], ["report.docx", "other.docx"])
        self.desk.on_bar("answered", "other.docx", asked["number"])
        self.ends_with("answer other.docx")

    def test_stopping_takes_the_question_back(self):
        self.put("Send this message to Ana?")
        self.desk.on_owner("escape twice")
        self.ends_with("Stopped.")


class Windows(Base):
    def test_the_hands_rest_while_the_owner_writes(self):
        go = threading.Event()
        self.pretend(lambda text: go.wait(5) and Result("done", "Done."))
        self.agent.conversation = Conversation(mock.Mock())
        self.desk.on_bar("opened", "", 0)
        self.assertFalse(self.agent.conversation.held)          # nothing runs, so nothing has to wait
        self.desk.on_bar("closed", "", 0)
        self.says("first")
        self.until(lambda: self.agent.asked)
        self.agent.running = "core"
        self.desk.on_bar("opened", "", 0)
        self.assertTrue(self.agent.conversation.held)
        self.desk.on_bar("closed", "", 0)
        self.assertFalse(self.agent.conversation.held)
        go.set()

    def test_escape_closes_the_answer(self):
        self.pretend(lambda text: Result("answered", "Lima"))
        self.says("capital of Peru?")
        self.until(lambda: self.desk.window)
        self.desk.on_bar("opened", "", 0)
        self.desk.on_owner("escape")                    # this one is for the bar
        time.sleep(0.05)
        self.assertTrue(self.desk.window)
        self.desk.on_bar("closed", "", 0)
        self.desk.on_owner("escape")
        self.until(lambda: self.desk.window is None)

    def test_files(self):
        made = self.folder / "Trip.docx"
        self.pretend(lambda text: Result("done", "I wrote it.", files=[made if text == "write" else self.folder / "game.py"]))
        self.says("write")
        self.until(lambda: self.desk.window)
        self.assertEqual(self.desk.window["files"], [("Open Trip.docx", str(made)), ("Show in folder", str(self.folder))])
        for place in (str(made), "https://example.org", "C:/Windows/System32/calc.exe", "file:///C:/x.exe"):
            self.desk.on_bar("open", place, 1)
        self.assertEqual(self.desk.places, [str(made), "https://example.org"])
        self.says("code")
        self.until(lambda: self.desk.window and self.desk.window["title"] == "code")
        self.assertEqual(self.desk.window["files"], [("Show in folder", str(self.folder))])         # a program is not started by a button

    def test_lines(self):
        look = lambda text: [[tuple(part) for part in line] for line in lines_of(text)]
        self.assertEqual(look("\n\nLima is **big**\n\n\n- one `x`\n10. ten"),
                         [[("Lima is ", ""), ("big", "bold")], [], [("•\t", "item"), ("one ", ""), ("x", "code")], [("10.\t", "item"), ("ten", "")]])
        self.assertEqual(look("## Plan\n```\nif x:\n    | y |\n\n```"), [[("Plan", "bold")], [("if x:", "code")], [("    | y |", "code")]])
        table = look("| Year | People |\n|---|---|\n| 2010 | 8 |\n| 2020 | 10 |\nend")
        self.assertEqual({line[0][1] for line in table[:-2] if line}, {"code"})
        self.assertEqual(table[-1], [("end", "")])
        self.assertEqual(len({len(line[0][0]) for line in table[:-2] if line}), 1, table)           # the numbers stand below each other


class Sessions(Base):
    def test_quit_ends_it(self):
        self.pretend()
        self.says("quit")
        self.thread.join(5)
        self.assertEqual((self.ended, self.desk.ended, self.agent.asked), ([0], True, []))

    def test_ctrl_c_ends_it(self):
        self.bar = Bar(self.store, self.stop)
        self.bar.leaving.wait = mock.Mock(side_effect=KeyboardInterrupt)
        with contextlib.redirect_stdout(self.printed):
            self.assertEqual(self.bar.run(PretendAgent(self.bar, self.stop, self.desk, None)), 0)
        self.assertTrue(self.desk.ended)
        self.assertIn("Ctrl+Shift+Space", self.printed.getvalue())

    def test_why_it_cannot_run(self):
        for kind, words in (("blocked", "Another program uses Ctrl+Shift+Space already"), ("already", "running already"),
                            ("unsupported", "on this system"), ("failed", "cannot open")):
            self.desk, self.ended = Desk(), []
            self.desk.refuses = Refused("Something technical.", kind)
            self.pretend()
            self.thread.join(5)
            self.assertIn(words, str(self.ended[0]))
            self.assertTrue(self.desk.ended)
        self.store.values["shortcut"], self.ended = "", []
        self.pretend()
        self.assertIn("/shortcut", str(self.ended[0]))

    def test_a_request_that_breaks_does_not_end_it(self):
        def work(text):
            raise {"one": Trouble("The screen helper ended unexpectedly.", "air doctor"), "two": KeyError("place")}.get(text) or Stopped()
        self.pretend(work)
        self.agent.handle = work                        # so that it comes out of the agent
        for text, words in (("one", "The screen helper ended unexpectedly. air doctor"), ("two", "KeyError: 'place'")):
            self.says(text)
            self.until(lambda: self.desk.window and words in self.desk.window["text"])
        self.says("three")
        self.until(lambda: mock.call("Stopped.", "said", 5) in self.agent.guide.pill.mock_calls)

    def test_a_helper_that_cannot_come_back_ends_it(self):
        self.pretend()
        self.desk.start = mock.Mock(side_effect=Trouble("The screen helper did not start."))
        self.thread.join(5)
        self.assertEqual(str(self.ended[0]), "The screen helper did not start.")

    def test_it_goes_on_without_its_terminal(self):
        self.printed.close()
        self.pretend(lambda text: Result("answered", "Lima"))
        self.says("capital of Peru?")
        self.until(lambda: self.desk.window and self.desk.window["text"] == "Lima")

    def test_earlier_requests(self):
        file = self.store.data() / "history.jsonl"
        file.write_text('"abrí la calculadora"\n', encoding="utf-8")
        self.pretend()
        self.assertEqual((self.desk.earlier, self.desk.hint), (["abrí la calculadora"], "Preguntá o pedí algo a LAL Air"))
        self.says("cerrá la calculadora")
        self.until(lambda: self.agent.asked)
        kept = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(kept, ["abrí la calculadora", "cerrá la calculadora"])

    def test_a_new_helper_has_the_shortcut_again(self):
        log, heard = self.folder / "log", []
        link = Link([sys.executable, "-c", HELPER, str(log)])
        self.addCleanup(link.close)
        link.start()
        link.listen("ctrl+alt+a", lambda *event: heard.append(event))
        link._ask("bar")
        self.until(lambda: heard == [("said", "hello", 0)])
        with self.assertRaises(Trouble):
            link.wipe("crash")                          # from here on every request gets a new helper, also one that comes at once
        begin, begun, threads = subprocess.Popen, [], [threading.Thread(target=link.wipe, args=(name,)) for name in "abc"]

        def slowly(*command, **more):
            begun.append(command)
            time.sleep(0.2)
            return begin(*command, **more)
        with mock.patch("air.desktop.link.subprocess.Popen", slowly):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
        done = [json.loads(line) for line in log.read_text().splitlines()]
        second = [(what, keys) for process, what, keys in done if process != done[0][0]]
        self.assertEqual(len(begun), 1)                 # three threads have found out that it is gone
        self.assertEqual(second[:2], [("begin", None), ("listen", "ctrl+alt+a")])


if __name__ == "__main__":
    unittest.main()

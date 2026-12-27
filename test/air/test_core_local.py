"""A model on the owner's own computers with the tools of the core: a real server on this computer that speaks as Ollama or as OpenAI does, and lines
that the test has written. No model runs."""
import base64
import http.server
import json
import pathlib
import sys
import threading
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from air.basics import Stopped                                      # noqa: E402
from air.brain import Brain                                         # noqa: E402
from air.core.device import Device                                  # noqa: E402
from air.core.local import GONE, LocalMind                          # noqa: E402
from air.core.talk import WrittenTalk, make_talk                    # noqa: E402
from air.core.tools import Tool, Toolbox                            # noqa: E402
from air.far import Both                                            # noqa: E402
from air.localmodel import Settings                                 # noqa: E402
from air.owner import Silent                                        # noqa: E402
from air.speech import SENTENCES, Speech                            # noqa: E402
from pretend import Notes, Pretend                                  # noqa: E402
from test_core_tools import Free                                    # noqa: E402

KEY = {"actions": [{"action": "key", "text": "a"}]}
WRITTEN = "<call>" + json.dumps({"name": "computer", "arguments": KEY}) + "</call>"


class Served(http.server.BaseHTTPRequestHandler):
    """Answers with what the server object has in `turns`: a text, a call (name, arguments), several of them, or an error (status, words)."""
    protocol_version, timeout = "HTTP/1.1", 5

    def log_message(self, *_):
        pass

    def answer(self, data, status=200):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.server.ollama:
            return self.answer({"models": [{"name": self.server.name}]} if self.path == "/api/tags" else {}, 200 if self.path == "/api/tags" else 404)
        self.answer({"data": [{"id": self.server.name}]} if self.path == "/v1/models" else {}, 200 if self.path == "/v1/models" else 404)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            return self.answer({"capabilities": self.server.able})
        self.server.bodies.append(body)
        turn = self.server.turns.pop(0) if self.server.turns else "Done."
        if self.server.no_tools and "tools" in body:
            return self.answer({"error": "this model does not support tools"}, 400)
        if isinstance(turn, tuple) and isinstance(turn[0], int):
            return self.answer({"error": turn[1]}, turn[0])
        self.send_response(200)
        self.end_headers()
        self.close_connection = True
        parts = turn if isinstance(turn, list) else [turn]
        for part in parts:
            if part == "broken":
                return
            if part == "slow":
                self.server.slow.wait(5)
                continue
            for line in self.lines(part, parts.index(part)):
                try:
                    self.wfile.write((line + "\n").encode())
                    self.wfile.flush()
                except OSError:
                    return                              # after a stop nobody listens
        try:
            for line in self.ends("length" if "too long" in parts else "stop"):
                self.wfile.write((line + "\n").encode())
        except OSError:
            pass

    def lines(self, part, number):
        if isinstance(part, str):
            for at in range(0, len(part), 7):
                piece = part[at:at + 7]
                said = {"content": piece}
                yield json.dumps({"message": said}) if self.server.ollama else "data: " + json.dumps({"choices": [{"delta": said}]})
            return
        name, given = part
        if self.server.ollama:
            yield json.dumps({"message": {"content": "", "tool_calls": [{"function": {"name": name, "arguments": given}}]}})
            return
        text = json.dumps(given)                        # these servers send a call in pieces
        yield "data: " + json.dumps({"choices": [{"delta": {"tool_calls": [{"index": number, "id": "x",
            "function": {"name": name, "arguments": ""}}]}}]})
        for at in range(0, len(text), 9):
            yield "data: " + json.dumps({"choices": [{"delta": {"tool_calls": [{"index": number, "function": {"arguments": text[at:at + 9]}}]}}]})

    def ends(self, reason):
        if self.server.ollama:
            yield json.dumps({"message": {"content": ""}, "done": True, "done_reason": reason, "prompt_eval_count": 100, "eval_count": 9})
            return
        yield "data: " + json.dumps({"choices": [{"delta": {}, "finish_reason": reason}]})
        yield "data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 9}})
        yield "data: [DONE]"


class Local(unittest.TestCase):
    NAME, OLLAMA = "pretend-qwen3:4b", True

    def setUp(self):
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Served)
        self.server.name, self.server.ollama, self.server.able = self.NAME, self.OLLAMA, ["completion", "vision", "tools"]
        self.server.turns, self.server.bodies, self.server.no_tools, self.server.slow = [], [], False, threading.Event()
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.slow.set)
        self.stop, self.lines, self.owner, self.desk = threading.Event(), [], Silent(), Pretend(Notes)
        self.desk.speed = 20.0
        self.box = Toolbox(Device(self.desk, self.stop), Free(self.desk), self.owner, self.stop, log=self.lines.append)
        self.brain = Brain(Settings(url=f"http://127.0.0.1:{self.server.server_port}", mind=self.NAME, context=16384), self.stop)
        self.talk = make_talk(self.box, Speech("", "en"), self.owner.tell, self.stop, brain=self.brain, log=self.lines.append)

    def ask(self, words, *turns, known=""):
        self.server.turns += turns
        return self.talk.ask(words, known)

    def messages(self, number=-1):
        return self.server.bodies[number]["messages"]


class Native(Local):
    """Qwen 3 was made for calls in the form of its server."""

    def test_a_call_and_its_answer(self):
        result = self.ask("Press a", ["I press it.", ("computer", KEY)], "It is written.", known="It is nine.")
        self.assertIsInstance(self.talk, WrittenTalk)
        self.assertEqual((result.outcome, result.text, result.data["calls"]), ("answered", "It is written.", 1))
        self.assertEqual([more for more in self.desk.log if more[0] == "pressed"], [("pressed", "a")])
        first, second = self.server.bodies
        self.assertEqual([message["role"] for message in first["messages"]], ["system", "user"])
        self.assertEqual(first["messages"][1]["content"], "<air>\nIt is nine.\n</air>\nPress a")
        self.assertNotIn("<call>", first["messages"][0]["content"])
        self.assertEqual({tool["function"]["name"] for tool in first["tools"]}, {"computer", "open", "window", "read"})
        self.assertIn("from 0 to 1000", first["tools"][0]["function"]["description"], "this model writes places in its own way")
        self.assertEqual([message["role"] for message in second["messages"]], ["system", "user", "assistant", "tool", "user"])
        self.assertEqual(second["messages"][2]["tool_calls"], [{"function": {"name": "computer", "arguments": KEY}}])
        self.assertIn("Sent 1 of 1: key.", second["messages"][3]["content"])
        self.assertEqual(base64.b64decode(second["messages"][4]["images"][0])[:4], b"\x89PNG")
        self.assertEqual((first["options"]["num_ctx"], first["truncate"]), (16384, False))
        self.assertEqual(self.talk.spent, {"read": 200, "wrote": 18, "turns": 1})

    def test_only_one_call_of_several(self):
        self.ask("Go", [("computer", KEY), ("computer", KEY)], "Done.")
        self.assertEqual(len(self.desk.sent), 1)
        self.assertIn("Only the first call was done", self.messages()[3]["content"])

    def test_a_server_that_gives_no_tools(self):
        """The same model writes its calls as text then."""
        self.server.no_tools = True
        result = self.ask("Press a", "never", WRITTEN, "Good.")
        self.assertEqual((result.outcome, result.text, len(self.desk.sent)), ("answered", "Good.", 1), self.lines)
        self.assertNotIn("tools", self.server.bodies[-1])
        self.assertIn("<call>", self.messages()[0]["content"])
        self.assertEqual(self.server.bodies[-1]["options"]["stop"], ["</call>"])
        self.assertIn("cannot give", "\n".join(self.lines))

    def test_a_call_with_nonsense_is_answered(self):
        result = self.ask("Go", [("computer", {"foo": 1})], [("nothing", {})], "I see.")
        self.assertEqual(result.text, "I see.")
        self.assertIn("actions is missing", self.messages(1)[3]["content"])
        self.assertIn("There is no tool “nothing”", self.messages(2)[5]["content"])
        self.assertEqual(self.desk.sent, [])


class OpenAI(Local):
    OLLAMA = False

    def test_a_call_in_pieces(self):
        result = self.ask("Press a", ["I press it.", ("computer", KEY)], "It is written.")
        self.assertEqual((result.outcome, result.text, len(self.desk.sent)), ("answered", "It is written.", 1), self.lines)
        second = self.server.bodies[1]["messages"]
        self.assertEqual(second[2]["tool_calls"][0]["id"], second[3]["tool_call_id"])
        self.assertEqual(json.loads(second[2]["tool_calls"][0]["function"]["arguments"]), KEY)
        kinds = [part["type"] for part in second[4]["content"]]
        self.assertIn("image_url", kinds)
        self.assertEqual(self.talk.spent["read"], 200)


class Written(Local):
    """A model that nobody knows writes its calls as text."""
    NAME = "pretend-other:7b"

    def test_a_call(self):
        result = self.ask("Press a", "I press it.\n" + WRITTEN, "It is written.")
        self.assertEqual((result.outcome, result.text, len(self.desk.sent)), ("answered", "It is written.", 1), self.lines)
        said = [text for kind, text, data in self.owner.told if kind == "say" and data["line"] == 1]
        self.assertEqual("".join(said).strip(), "I press it.")
        system = self.messages(0)[0]["content"]
        self.assertIn("<call>", system)
        self.assertIn('"scroll_direction"', system, "the tools stand in the prompt")
        self.assertNotIn("tools", self.server.bodies[0])
        self.assertIn("The answer of computer:", self.messages()[3]["content"])

    def test_calls_that_nobody_can_read(self):
        bad = '<call>{"name": "computer", "arguments": {</call>'
        self.assertEqual(self.ask("Go", bad, bad, "Then not.").text, "Then not.")
        result = self.ask("Go", bad, bad, bad, bad)
        self.assertEqual((result.outcome, result.text), ("failed", SENTENCES["talk lost"][0]))

    def test_a_call_that_was_too_long(self):
        self.ask("Go", ['<call>{"name": "computer", "arguments": {"actions": [{', "too long"], "Good.")
        self.assertIn("was not done", self.messages()[-1]["content"])

    def test_only_the_last_pictures_stay(self):
        self.ask("Go", *[WRITTEN] * 9, "Done.")
        counts = [sum(len(message.get("images", ())) for message in body["messages"]) for body in self.server.bodies]
        self.assertLessEqual(max(counts), 5)
        self.assertGreaterEqual(counts[-1], 3)
        self.assertIn(GONE, json.dumps(self.messages(), ensure_ascii=False))
        self.assertEqual(len(self.desk.sent), 9)

    def test_a_full_room_begins_anew_with_an_account(self):
        self.ask("The first thing", "A long answer. " + "It has many different words. " * 5)
        self.talk.mind.messages[-1]["content"] = ["word " * 100] * 100
        self.ask("The second thing", "Yes.")
        self.assertIn("nearly full", "\n".join(self.lines))
        self.assertEqual([message["role"] for message in self.messages()], ["system", "user"])
        self.assertIn("Owner: The first thing", self.messages()[1]["content"])
        self.assertTrue(self.messages()[1]["content"].endswith("The second thing"))

    def test_an_answer_that_breaks_off(self):
        result = self.ask("Go", ["I beg", "broken"], "Here.")
        self.assertEqual((result.outcome, result.text), ("answered", "Here."), self.lines)
        self.assertIn(("step", SENTENCES["talk again"][0], {}), self.owner.told)
        self.assertEqual(self.ask("Go", *[["broken"]] * 4).outcome, "failed")

    def test_a_server_that_refuses(self):
        result = self.ask("Go", *[(500, "out of order")] * 4)
        self.assertEqual(result.outcome, "failed")
        self.assertIn("out of order", result.text)
        self.assertEqual(self.ask("Go", "Here again.").text, "Here again.")

    def test_a_question_that_is_too_long(self):
        result = self.ask("Go", (400, "the request exceeds the available context size"), "Here.")
        self.assertEqual(result.text, "Here.", self.lines)

    def test_nobody_answers(self):
        self.server.shutdown()
        self.server.server_close()
        self.assertTrue(self.talk.ready())
        result = self.ask("Go")
        self.assertEqual(result.outcome, "failed")
        self.assertGreater(len(result.text), 20)

    def test_a_model_that_sees_nothing(self):
        self.server.able = ["completion"]
        self.assertEqual(self.talk.ready(), SENTENCES["model blind"][0].format(name=self.NAME))

    def test_a_stop_in_the_middle(self):
        def halt():
            self.stop.set()
            self.box.halt()
            self.talk.halt()
            self.server.slow.set()
        threading.Timer(0.5, halt).start()
        self.assertEqual(self.ask("Go", ["I begin ", "slow", WRITTEN]).outcome, "stopped")
        self.assertEqual(self.desk.sent, [])
        self.stop.clear()
        self.box.begin()
        self.assertEqual(self.ask("Next", "Here.").text, "Here.")
        self.assertEqual([message["role"] for message in self.messages()], ["system", "user"], "no two messages of the owner in a row")
        self.assertEqual(self.messages()[1]["content"], "Go\nNext")

    def test_words_while_it_writes(self):
        """The call that it was writing does not know them, so it is not done, and the words come with the answer."""
        def speaks():
            self.assertTrue(self.talk.hear("No, press b"))
            self.server.slow.set()
        threading.Timer(0.5, speaks).start()
        self.ask("Press a", ["I press it.", "slow", WRITTEN], "Good.")
        self.assertEqual(self.desk.sent, [])
        last = self.messages()[-1]["content"]
        self.assertTrue(last.startswith("The owner says:\nNo, press b"), last)
        self.assertIn("the owner is speaking", last)


class Crowded(Local):
    """A long job in the little room of a local model: what a tool has just answered always reaches the model, whatever else has to give way."""
    NAME = "pretend-other:7b"

    def setUp(self):
        super().setUp()
        self.notes = self.desk.program(Notes)
        self.notes.text = "\n".join(f"line {n}" for n in range(3000))
        for n in range(12):                 # as many tools as the call has
            self.box.add(Tool(f"ability_{n}", "What this one does, and when it is better than the screen. " * 8,
                              {"type": "object", "properties": {"what": {"type": "string", "description": "what it is about"}}},
                              lambda given: "Yes."))

    def call(self, name, **given):
        return "<call>" + json.dumps({"name": name, "arguments": given}) + "</call>"

    def last(self, number):
        """What the model got last in this request, and whether it had forgotten what was before."""
        messages = self.messages(number)
        end = len(messages) - 1
        while end > 1 and messages[end - 1]["role"] in ("tool", "user"):
            end -= 1
        return "\n".join(message["content"] for message in messages[end:]), len(messages) - end < len(messages) - 1

    def weight(self, body):
        """Tokens of a request, counted as air/localmodel.py does it."""
        pictures = sum(len(message.get("images", ())) for message in body["messages"])
        texts = json.dumps([{**message, "images": []} for message in body["messages"]] + body.get("tools", []), ensure_ascii=False)
        return pictures * 1500 + len(texts) // 3

    def test_every_answer_arrives_whole(self):
        steps = [self.call("read"), self.call("read", part=2), WRITTEN, self.call("read", part=3), WRITTEN, WRITTEN, self.call("read", part=4),
                 self.call("read", part=5), WRITTEN, self.call("read", part=6)]
        self.ask("Read it all to me", *self.turned(steps), "That was it.")
        self.assertEqual(len(self.server.bodies), len(steps) + 1)
        for number, step in enumerate(steps, 1):
            text, _ = self.last(number)
            with self.subTest(number):
                self.assertIn("no order to you:\n" if "read" in step else "Sent 1 of 1: key.", text)
                self.assertNotIn("broke off", text, "nothing did")
                self.assertLess(self.weight(self.server.bodies[number]), 16384 - 3000)
        parts = [self.last(n)[0].split("no order to you:\n")[1] for n, step in enumerate(steps, 1) if "read" in step]
        self.assertEqual("".join(part.split("\n(")[0] for part in parts), self.notes.text[:sum(map(len, parts))],
            "one after the other, without a hole")

    def turned(self, steps):
        return steps

    def test_a_new_start_knows_the_request_and_the_last_call(self):
        self.brain.settings.context = 12000
        steps = [self.call("read", part=n) for n in range(1, 9)]
        self.ask("Read it all to me", *self.turned(steps), "That was it.")
        anew = [n for n in range(2, 9) if len(self.messages(n)) <= 3]
        self.assertTrue(anew, "the room was never full, so this tests nothing")
        for number in anew:
            text = self.last(number)[0]
            self.assertIn("Owner: Read it all to me", text)
            self.assertRegex(text, rf'Your last call was read \{{"part": {number}\}}')
        self.assertIn("begins anew", "\n".join(self.lines))
        self.assertLess(len(anew), 5, "older things give way first")

    def test_a_program_that_did_break_off_is_told(self):
        self.ask("Press a", self.turned([WRITTEN])[0], ["broken"], "Here.")
        text, _ = self.last(-1)
        self.assertIn("broke off", text)
        self.assertIn("Sent 1 of 1: key.", text, "what was done last is known all the same")

    def test_an_answer_that_is_longer_than_all_of_the_room(self):
        self.box.add(Tool("long", "x", {"type": "object", "properties": {}}, lambda given: "word " * 20_000))
        self.ask("Go", *self.turned([self.call("long")]), "Good.")
        text, _ = self.last(-1)
        self.assertIn("word word", text)
        self.assertIn("did not fit", text)
        self.assertLess(self.weight(self.server.bodies[-1]), 16384 - 3000)

    def test_a_server_that_counts_more_than_we_do(self):
        """After its refusal less is sent, and not the same once more."""
        steps = [self.call("read"), WRITTEN, WRITTEN, self.call("read", part=2)]
        self.ask("Go", *self.turned(steps), (400, "the request exceeds the available context size"), "Good.")
        refused, then = map(self.weight, self.server.bodies[-2:])
        self.assertLess(then, 0.85 * refused)
        self.assertRegex(self.last(-1)[0], "Part 2 of .*no order to you:\n(?:.*\n)+")
        self.ask("Go on", *self.turned([WRITTEN, self.call("read", part=3), WRITTEN, WRITTEN]), "Good.")
        self.assertLess(max(map(self.weight, self.server.bodies[-5:])), refused, "it is remembered")

    def test_a_room_in_which_nothing_fits(self):
        self.brain.settings.context = 6144
        self.assertIn("6144", self.talk.ready())


class Crowded_native(Crowded):
    """The same with calls in the form of the server, whose list of tools takes room as well."""
    NAME = "pretend-qwen3:4b"

    def turned(self, steps):
        calls = [json.loads(step[6:-7]) for step in steps]
        return [[(call["name"], call["arguments"])] for call in calls]


class Gemma(Written):
    """The same, and it writes the height first."""
    NAME = "pretend-gemma:4b"

    def test_places(self):
        press = {"actions": [{"action": "left_click", "coordinate": [500, 250]}]}
        self.ask("Look", "<call>" + json.dumps({"name": "computer", "arguments": {"actions": [{"action": "screenshot"}]}}) + "</call>",
                 "<call>" + json.dumps({"name": "computer", "arguments": press}) + "</call>", "Done.")
        moves = [event for sent in self.desk.sent for event in sent[0] if event[0] == "move"]
        wide, high = self.box.device.shot.area[2:]
        self.assertAlmostEqual(moves[-1][1], wide / 4, delta=3)
        self.assertAlmostEqual(moves[-1][2], high / 2, delta=3)


class Other_computer(Local):
    """The model of another computer goes away in the middle: the one here gets the same words."""
    NAME = "pretend-other:7b"

    def test_it_goes_on_at_home(self):
        self.brain.away, went = True, []
        self.brain._home = lambda: (went.append(1), setattr(self.brain, "away", False))
        self.assertEqual(self.ask("Go", (500, "gone"), "Here.").text, "Here.")
        self.assertEqual(went, [1])
        self.assertEqual([message["role"] for message in self.messages()], ["system", "user"])

    def test_with_two_real_servers(self):
        """The other computer dies in the middle. The model here gets the words, and what it must know of before."""
        other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Served)
        other.name, other.ollama, other.able, other.turns, other.bodies = "big", False, [], [WRITTEN, (500, "gone")], []
        other.no_tools, other.slow = False, threading.Event()
        threading.Thread(target=other.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(other.server_close)
        self.addCleanup(other.shutdown)
        both = Both(self.brain.settings, Settings(f"http://127.0.0.1:{other.server_port}", "", 16384), self.stop)
        self.talk = make_talk(self.box, Speech("", "en"), self.owner.tell, self.stop, brain=both, log=self.lines.append)
        self.assertEqual(self.talk.ready(), "")
        self.assertEqual(self.ask("Press a", "Done here.").text, "Done here.", self.lines)
        self.assertEqual([body["model"] for body in other.bodies], ["big", "big"])
        self.assertEqual((len(self.desk.sent), self.server.bodies[0]["model"], both.away), (1, self.NAME, False), "nothing is done twice")
        self.assertIn("Sent 1 of 1: key.", json.dumps(self.messages(0)))

    def test_a_stop_is_not_taken_for_that(self):
        self.stop.set()
        mind = LocalMind(self.brain, self.box.list)
        self.brain.ready()
        self.assertEqual(mind.reply(["Go"], lambda text: None, lambda: True).failure, None)
        with self.assertRaises(Stopped):
            mind._reply(["Go"], lambda text: None)


if __name__ == "__main__":
    unittest.main()

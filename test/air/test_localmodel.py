"""The line to a model on this computer, against pretend servers that die, hang, or offer models that run elsewhere. No model runs."""
import http.server
import json
import pathlib
import shutil
import socket
import string
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import localmodel as module                                # noqa: E402
from air.localmodel import ENGLISH, ModelError, NotReady, Server, Settings, Stopped, TooLong, shorten  # noqa: E402
from air.speech import SENTENCES, Speech                            # noqa: E402

HERE = {"name": "qwen3.5:4b"}
AWAY = {"name": "gpt-oss:120b-cloud", "remote_host": "https://example.com:443"}
HIDDEN = {"name": "mine:latest", "remote_host": "https://example.com:443"}      # a name of the owner's for a model that runs elsewhere


class Ollama(http.server.BaseHTTPRequestHandler):
    """As the real one answers, in the ways that a test needs."""
    protocol_version = "HTTP/1.1"
    timeout = 5

    def log_message(self, *_):
        pass

    def answer(self, data, status=200):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.server.wait("tags")
        if self.server.kind == "nobody":
            self.close_connection = True
            return
        if self.server.kind == "a web page":
            return self.answer("<html>Hello</html>")
        if self.server.kind == "both":                  # as llama-server did until 2026
            return self.answer({"models": [{"name": "local", "model": "local"}], "object": "list", "data": [{"id": "local"}]})
        if self.server.kind == "openai":
            return self.answer({"data": [{"id": "local"}]} if self.path == "/v1/models" else {}, 200 if self.path == "/v1/models" else 404)
        self.answer({"models": self.server.models})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/show":
            self.server.wait("show")
            about = next((item for item in self.server.models if item["name"] == body["model"]), None)
            return self.answer({**about, "capabilities": ["completion", "vision", "thinking"]} if about else {"error": "not found"}, 200 if about else 404)
        self.server.asked.append(body)
        self.server.wait("answer")
        if self.server.problem:
            return self.answer({"error": self.server.problem}, self.server.status)
        self.send_response(200)
        self.end_headers()                              # no length: the end of the connection is the end of the answer
        for i, line in enumerate(self.server.lines if not self.server.reply else self.server.reply(body)):
            if i:
                self.server.wait("more")
            self.wfile.write(line if isinstance(line, bytes) else line.encode() + b"\n")
            self.wfile.flush()
        self.close_connection = True


class Served(unittest.TestCase):
    def model(self, *lines, models=(HERE,), kind="ollama", hang="", problem="", status=400, reply=None, **settings):
        """`reply` gets each question and returns the lines of its answer."""
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Ollama)
        server.daemon_threads = True
        server.lines, server.models, server.kind, server.problem, server.asked = lines, models, kind, problem, []
        server.status, server.reply = status, reply
        server.go = threading.Event()
        server.wait = lambda where: where == hang and server.go.wait(5)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.go.set)
        self.server, self.stop = server, threading.Event()
        return Server(Settings(url=f"http://127.0.0.1:{server.server_port}", **settings), self.stop)


def said(text, **more):
    return json.dumps({"message": {"content": text}, **more})


def chunk(text, **more):
    return "data: " + json.dumps({"choices": [{"delta": {"content": text}, **more}]})


DONE = json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop", "prompt_eval_count": 7, "eval_count": 3})


def ask(model, text="Hi", on_text=None):
    """One question, as whoever uses the file puts it."""
    if not model.known():
        model.ready()
    messages = {"model": model.settings.mind, "messages": [{"role": "user", "content": text}]}
    return model.stream("/api/chat" if model.kind == "ollama" else "/v1/chat/completions", messages, on_text)


class Alone(unittest.TestCase):
    """The file is also for programs that know nothing of LAL Air."""

    def test_it_needs_nothing_of_the_program_around_it(self):
        with tempfile.TemporaryDirectory() as folder:
            shutil.copy(module.__file__, folder)
            code = ("import sys; sys.path.insert(0, sys.argv[1]); import localmodel\n"
                    "try: localmodel.Server(localmodel.Settings(url='http://127.0.0.1:1')).ready()\n"
                    "except localmodel.NotReady as problem: print(problem)\n"
                    "print(sorted(name for name in sys.modules if name.split('.')[0] == 'air'))")
            ran = subprocess.run([sys.executable, "-I", "-B", "-c", code, folder], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(ran.stderr, "")
        self.assertRegex(ran.stdout, r"does not answer at 127\.0\.0\.1:1\..*\n\[\]")

    def test_air_says_the_same_in_both_languages(self):
        parts = lambda text: {name for _, name, _, _ in string.Formatter().parse(text) if name}
        for name, text in ENGLISH.items():
            for ours in SENTENCES[name]:
                self.assertEqual(parts(ours), parts(text), name)


class Answers(Served):
    def test_a_whole_answer(self):
        model, pieces = self.model(said("Hello "), said("there."), DONE), []
        reply = ask(model, on_text=pieces.append)
        self.assertEqual((reply.text, reply.read, reply.wrote, pieces), ("Hello there.", 7, 3, ["Hello ", "there."]))

    def test_half_an_answer_is_none(self):
        model = self.model(said("The contract ends on 31 March. "), said("The notice period is "))
        with self.assertRaisesRegex(ModelError, "in the middle"):
            ask(model)
        model.say = Speech("resumí el contrato")
        with self.assertRaisesRegex(ModelError, "en medio de la respuesta"):
            ask(model)

    def test_an_answer_that_was_cut_off_or_runs_in_circles(self):
        self.assertEqual(ask(self.model(said("one two "), DONE.replace('"stop"', '"length"'))).reason, "length")
        for piece in ("again and again ", "I am sorry, but I cannot help with that. ", '<div class="cell"></div>\n', "ja",
                      "Then wait until the window opens. It can take a moment or two. "):
            reply = ask(self.model(said("Well: "), *[said(piece)] * 2000))      # and no end
            self.assertEqual((reply.reason, reply.text), ("length", "Well: " + piece), "what it repeated is no part of the answer")

    def test_what_a_program_repeats_on_purpose_is_no_circle(self):
        rows = ["  [" + ",".join("1" if y in (0, 14) or x in (0, 27) else "0" for x in range(28)) + "],\n" for y in range(15)]
        for text in ("const map = [\n" + "".join(rows) + "];\n", '<div class="cell"></div>\n' * 64, "  [0,0,0,0,0,0,0,0,0,0],\n" * 20,
                     "zeros = [" + "0, " * 200 + "]"):
            with self.subTest(text[:30]):
                self.assertEqual(ask(self.model(*[said(text[i:i + 3]) for i in range(0, len(text), 3)], DONE)).text, text)

    def test_one_broken_letter_does_not_spoil_the_answer(self):
        model = self.model(said("Buen "), b'{"message": {"content": "a\xc3o"}}\n', b'{"message": null}\n', DONE)
        self.assertEqual(ask(model).text, "Buen a\ufffdo")

    def test_the_other_protocol(self):
        piece = chunk("Hi", finish_reason=None)
        self.assertEqual(ask(self.model(piece, "", "data: [DONE]", kind="openai", mind="local")).text, "Hi")
        with self.assertRaisesRegex(ModelError, "in the middle"):
            ask(self.model(piece, kind="openai", mind="local"))
        model = self.model(piece, "", "data: [DONE]", kind="both", mind="")
        self.assertEqual((ask(model).text, model.kind), ("Hi", "openai"))

    def test_too_long(self):
        for problem in ("input length exceeds the context length", {"message": "request (9 tokens) exceeds the available context size (8 tokens)"},
                        {"message": "the model is loaded with context length of only 4096 tokens, which is not enough"}):
            self.assertRaises(TooLong, ask, self.model(problem=problem))
        self.assertLess(len(shorten("x" * 5000, 100)), 200)


class Failing(Served):
    """What goes wrong with servers and models, and what the owner reads about it."""

    def test_every_failure_says_what_to_do(self):
        for problem in ("model requires more system memory (5.1 GiB) than is available (2.3 GiB)",
                        "llama-server process has terminated: unable to allocate CUDA0 buffer",
                        "failed to initialize the context: failed to allocate buffer for kv cache",
                        "Post \"http://127.0.0.1:1/completion\": context deadline exceeded"):
            for how in ({"problem": problem, "status": 500}, {"lines": [said("The contract "), json.dumps({"error": problem})]}):
                with self.subTest(problem), self.assertRaises(ModelError) as raised:
                    ask(self.model(*how.pop("lines", ()), **how))
                self.assertNotIsInstance(raised.exception, TooLong)         # or less and less would be sent, again and again
                self.assertRegex(str(raised.exception), "Close other programs")
        with self.assertRaisesRegex(ModelError, "refused: strange thing"):
            ask(self.model(problem="strange thing"))
        with self.assertRaisesRegex(NotReady, "still starting"):
            ask(self.model(problem={"message": "Loading model"}, status=503))

    def test_something_else_answers(self):
        for how in ({"kind": "a web page"}, {"lines": ["<html>Bad gateway</html>"]}):
            with self.subTest(how), self.assertRaisesRegex(ModelError, "neither Ollama nor"):
                ask(self.model(*how.pop("lines", ()), **how))
        with self.assertRaisesRegex(ModelError, "in the middle"):
            ask(self.model(said("Hi"), b'{"message": {"cont'))

    def test_a_server_that_ends_and_a_model_that_is_removed(self):
        model = self.model(said("Hi"), DONE)
        self.assertEqual(ask(model).text, "Hi")
        self.server.models, self.server.problem, self.server.status = [{"name": "other:1b"}], "model 'qwen3.5:4b' not found", 404
        with self.assertRaisesRegex(NotReady, "ollama pull qwen3.5:4b\nInstalled now: other:1b"):
            ask(model)
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaisesRegex(NotReady, "Start the program Ollama"):
            ask(model)
        self.assertFalse(model.known(), "the next question looks again at what is there")


class Stopping(Served):
    def test_at_any_moment(self):
        for hang, lines in (("tags", ()), ("show", ()), ("answer", ()), ("more", (said("Once "), DONE))):
            with self.subTest(hang):
                model, timer = self.model(*lines, hang=hang), threading.Timer(0.3, lambda: self.stop.set())
                timer.start()
                began = time.monotonic()
                self.assertRaises(Stopped, ask, model)
                self.assertLess(time.monotonic() - began, 1.5)      # the server would take 5 seconds

    def test_a_stop_of_before_ends_nothing_new(self):
        model = self.model(said("Hi"), DONE)
        self.stop.set()
        self.assertEqual(model.installed(), ["qwen3.5:4b"])         # as /model after a request that was stopped
        self.assertEqual(model.sizes, {"qwen3.5:4b": 0})            # this server does not tell how large it is
        self.assertGreater(module.room(), 2**29)
        self.assertRaises(Stopped, ask, model)
        model.rest()
        self.stop.clear()
        self.assertEqual(ask(model).text, "Hi")


class Models(Served):
    def test_none_that_runs_elsewhere(self):
        for wanted, there in (("gpt-oss:120b-cloud", (HERE, AWAY)), ("mine:latest", (HERE, HIDDEN)), ("glm:cloud", (HERE,))):
            with self.subTest(wanted), self.assertRaisesRegex(NotReady, "somebody else's computer"):
                ask(self.model(said("Hi"), DONE, models=there, mind=wanted))
            self.assertEqual(self.server.asked, [])
        for there in ((), (AWAY, HIDDEN), ({"name": "nomic-embed-text:latest"},)):
            model = self.model(said("Hi"), DONE, models=there, mind="")
            for _ in range(2):                                      # and the second question is not asked of a model without a name
                with self.subTest(there), self.assertRaisesRegex(NotReady, "No model is installed"):
                    ask(model)
            self.assertEqual(self.server.asked, [])
        self.assertEqual(self.model(models=(AWAY, HERE), mind="").ready().settings.mind, "qwen3.5:4b")

    def test_missing(self):
        with self.assertRaisesRegex(NotReady, "ollama pull other:1b"):
            self.model(mind="other:1b").ready()
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{free.getsockname()[1]}"
        with self.assertRaises(NotReady) as raised:
            ask(Server(Settings(url=url)))
        self.assertIn("Ollama", str(raised.exception))
        self.assertNotIn("Errno", str(raised.exception))

    def test_into_the_memory_and_out_of_it(self):
        model = self.model(DONE)
        model.warm()
        model.rest()
        loaded, gone = self.server.asked
        self.assertEqual((loaded["keep_alive"], loaded["options"]["num_ctx"], gone["keep_alive"]), ("10m", 16384, 0))
        with self.assertRaisesRegex(ModelError, "Close other programs"):
            self.model(problem="unable to allocate CUDA0 buffer", status=500).warm()

    def test_only_this_computer(self):
        for url in ("http://example.com", "https://127.0.0.1", "http://localhost@example.com", "http://127.0.0.1.example.com",
                    "http://127.0.0.1\\@example.com", "http://127.0.0.1:port", "http://127.0.0.1:99999", "http://[::1", "", None):
            self.assertRaises(ModelError, Server, Settings(url=url))
        # Windows would try ::1 first, which takes two seconds for each question, and the name can be given to any computer.
        self.assertEqual(Server(Settings(url="http://localhost:11434/v1")).host, "127.0.0.1")
        self.assertTrue(module.CLOUD.search("glm-4.6:cloud"))


class First(Served):
    """The first start. Nothing is started here: the program is a pretended one."""

    def begin(self, model, program="ollama", comes=True, **how):
        """Runs ready() for a server that rests at the usual address."""
        def run(command, **_):
            self.started.append(command)
            if comes:
                self.server.kind = "ollama"
            return mock.Mock(**{"poll.return_value": None})
        self.started, self.told = [], []
        model.emit = lambda kind, text="", **_: self.told.append((kind, text))
        with mock.patch.object(module, "USUAL", how.get("usual", model.settings.url)), mock.patch.object(module, "ollama", return_value=program), \
                mock.patch.object(module, "SERVICE", mock.Mock(**{"exists.return_value": how.get("service", False)})), \
                mock.patch.object(module.subprocess, "Popen", run):
            return model.ready()

    def test_ollama_is_started_when_it_only_rests(self):
        model = self.model(kind="nobody")
        model.starts = True
        self.begin(model)
        self.assertEqual((self.started, self.told), ([["ollama", "serve"]], [("note", ENGLISH["starting"])]))
        self.assertTrue(model.known())

    def test_it_is_left_alone_otherwise(self):
        for allowed, how in ((False, {}), (True, {"program": ""}), (True, {"usual": "http://127.0.0.1:11434"}), (True, {"service": True})):
            model = self.model(kind="nobody")
            model.starts = allowed
            with self.subTest(how), self.assertRaisesRegex(NotReady, "Start the program Ollama"):
                self.begin(model, **how)
            self.assertEqual(self.started, [])

    def test_a_stop_while_it_starts(self):
        model = self.model(kind="nobody")
        model.starts = True
        threading.Timer(0.5, self.stop.set).start()
        began = time.monotonic()
        self.assertRaises((NotReady, Stopped), self.begin, model, comes=False)
        self.assertLess(time.monotonic() - began, 5)


if __name__ == "__main__":
    unittest.main()

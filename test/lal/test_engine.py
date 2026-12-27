"""What LAL asks of Ollama: lists, sums, fetching, talking and stopping."""
import http.server
from pathlib import Path
import sys
import threading
import time
import unittest
from unittest import mock

from pretend import Case, Ollama
from lal import engine, here


class Lists(Case):
    def test_only_lists_are_asked_and_no_model_runs(self):
        engine.models()
        self.assertEqual({path for path, _ in Ollama.asked}, {"/api/tags", "/api/show"})

    def test_facts_come_from_the_model_and_what_is_unknown_is_left_out(self):
        gone, small, big = engine.models()
        self.assertEqual({k: small[k] for k in ("params", "talk", "longest", "licence", "can")}, {"params": 4.7, "talk": 32, "longest": 262, "licence": "mit", "can": ["Tools", "Thinking"]})
        self.assertTrue(gone["broken"])
        self.assertFalse({"params", "talk", "longest"} & set(big))

    def test_what_fits(self):
        gone, small, big = engine.models()
        self.assertAlmostEqual(engine.needs(small), 3.64, 2)
        self.assertEqual([engine.fits(m, 16) for m in (gone, small, big)], ["damaged", "fits", "too big"])
        here.keep("length", 128)
        self.assertGreater(engine.needs(small), 7)

    def test_a_damaged_model_never_answers(self):
        models = engine.models()
        self.assertEqual(engine.using(models), "small")
        here.keep("using", "gone:1b")
        self.assertEqual(engine.using(models), "small")
        self.assertEqual(engine.using([]), "")

    def test_no_ollama(self):
        with mock.patch.object(engine, "OLLAMA", "http://127.0.0.1:9"):
            self.assertEqual(engine.version(), "")
            self.assertRaisesRegex(here.Trouble, "does not answer", engine.models)
            with self.assertRaisesRegex(here.Trouble, "does not answer"):
                list(engine.talk({"id": "small", "name": "small"}, [{"role": "user", "content": "hi"}]))


    def test_without_ollama_nobody_waits(self):
        began = time.monotonic()
        with mock.patch.object(engine, "OLLAMA", "http://127.0.0.1:9"):
            self.assertEqual(engine.version(), "")
        self.assertLess(time.monotonic() - began, 1.5, "Windows tries for two seconds")

    def test_what_is_known_is_not_asked_again_until_a_model_is_fetched_anew(self):
        for at, one in enumerate(Ollama.kept):
            one.update(digest=f"{at}", modified_at="2026")
        shown = lambda: sum(path == "/api/show" for path, _ in Ollama.asked)  # noqa: E731
        first = engine.models()
        self.assertEqual((shown(), engine.models(), shown()), (3, first, 3))
        Ollama.kept[1].update(modified_at="2027")
        engine.models()
        self.assertEqual(shown(), 4, "a damaged one that was fetched again")

    def test_only_models_that_talk_and_that_run_here(self):
        Ollama.kept[:] = [{"name": "numbers", "size": 300_000_000}, {"name": "far:cloud", "size": 400, "remote_host": "https://ollama.com:443"}, *Ollama.kept]
        self.assertEqual([m["id"] for m in engine.models()], ["gone:1b", "small", "hf.co/someone/Big-9B-GGUF:Q4"])
        self.assertEqual(engine.using(engine.models()), "small")

    def test_of_two_that_fit_the_abler_one_answers(self):
        two = [{"id": "able", "size": 3.4, "params": 4.7, "broken": False}, {"id": "heavy", "size": 3.5, "params": 4.3, "broken": False}]
        self.assertEqual(engine.using(two), "able")

    def test_an_ollama_that_talks_nonsense(self):
        for said in (b"[]", b"5", b"no JSON", b'{"models": null}', b'{"models": [5, {"name": 7}, {"name": "x"}]}', b""):
            class Odd(http.server.BaseHTTPRequestHandler):
                def log_message(self, *_):
                    pass

                def do_GET(self, said=said):  # noqa: N802
                    self.wfile.write(b"HTTP/1.0 200 OK\r\n\r\n" + said)
            odd = http.server.HTTPServer(("127.0.0.1", 0), Odd)
            threading.Thread(target=odd.serve_forever, args=(.02,), daemon=True).start()
            with mock.patch.object(engine, "OLLAMA", f"http://127.0.0.1:{odd.server_port}"):
                self.assertEqual(engine.version(), "", said)
                try:
                    self.assertEqual(engine.models(), [], said)
                except here.Trouble as error:
                    self.assertEqual(str(error), engine.SILENT)
            odd.shutdown()
            odd.server_close()

    def test_a_model_with_unusual_facts_does_not_hide_the_others(self):
        for more in ({"model_info": {"general.parameter_count": None, "general.architecture": 5}}, {"model_info": None, "details": None, "capabilities": None}):
            self.assertEqual(engine._built(more), {})

    def test_a_service_of_linux_is_not_started_by_hand(self):
        """It would run under another name and find none of the models that the service has."""
        (self.home / "ollama.service").write_text("")
        with mock.patch.object(sys, "platform", "linux"), mock.patch.object(engine, "version", lambda: ""), mock.patch.object(engine, "program", lambda: ["ollama", "serve"]):
            with mock.patch.object(engine, "SERVICES", [Path(self.home / "ollama.service")]):
                self.assertRaisesRegex(here.Trouble, "systemctl start ollama", engine.begin)
            with mock.patch.object(engine, "SERVICES", []), mock.patch.object(here, "launch") as launch:
                self.assertRaisesRegex(here.Trouble, "does not answer yet", engine.begin, 0)
            launch.assert_called_once_with(["ollama", "serve"])


class Fetch(Case):
    def test_a_model_comes_with_its_progress(self):
        steps = list(engine.pull("new:1b"))
        self.assertEqual(steps[-1], (100, 100, "success"))
        self.assertIn("new:1b", [m["id"] for m in engine.models()])

    def test_a_name_that_does_not_exist(self):
        self.assertRaisesRegex(here.Trouble, "No model is called “nothing”", list, engine.pull("nothing"))

    def test_a_download_that_ends_in_the_middle_is_no_model(self):
        self.assertRaisesRegex(here.Trouble, "ended in the middle", list, engine.pull("half"))

    def test_a_stop_cuts_the_download(self):
        turn = engine.Turn()
        for count, _ in enumerate(engine.pull("slow", turn)):
            if count == 5:
                turn.stop()
            self.assertLess(count, 8)
        self.assertTrue(Ollama.cut.wait(5), "Ollama was not told to stop")

    def test_remove(self):
        engine.remove("small")
        self.assertNotIn("small", [m["id"] for m in engine.models()])
        self.assertRaises(here.Trouble, engine.remove, "small")


class Talk(Case):
    def say(self, text, **more):
        return list(engine.talk(engine.models()[1], [{"role": "user", "content": text}], **more))

    def test_an_answer_and_its_numbers(self):
        got = self.say("one two")
        self.assertEqual("".join(text for kind, text in got if kind == "say"), "one two ")
        end = dict([got[-1]])["end"]
        self.assertEqual((end["tokens"], end["speed"], end["used"], end["cut"]), (40, 20.0, 100, False))
        self.assertEqual(Ollama.asked[-1][1]["options"]["num_ctx"], 16 * 1024)
        self.assertIs(Ollama.asked[-1][1]["think"], False)

    def test_thoughts_are_kept_apart(self):
        self.assertEqual(self.say("yes", think=True)[0], ("think", "Let me see."))

    def test_a_model_that_cannot_choose_whether_it_thinks_is_asked_again(self):
        self.assertEqual("".join(text for kind, text in self.say("stubborn one") if kind == "say"), "stubborn one ")

    def test_a_stop_from_another_thread(self):
        turn, got = engine.Turn(), []
        for _, text in engine.talk(engine.models()[1], [{"role": "user", "content": "forever"}], turn):
            got.append(text)
            if len(got) == 5:
                threading.Thread(target=turn.stop).start()
        self.assertGreaterEqual(len(got), 5)
        self.assertTrue(Ollama.cut.wait(5), "the model went on writing")

    def test_a_stop_before_the_first_word_and_twice(self):
        turn, began = engine.Turn(), time.monotonic()
        for wait in (.2, .3):
            threading.Timer(wait, turn.stop).start()
        self.assertEqual(self.say("loading", turn=turn), [])
        self.assertLess(time.monotonic() - began, 3)
        self.assertTrue(Ollama.cut.wait(5), "Ollama was not told")

    def test_a_stop_before_there_is_a_connection(self):
        turn, before = engine.Turn(), engine.models() and len(Ollama.asked)
        turn.stop()
        self.assertEqual(list(engine.talk(engine.LAST[1], [{"role": "user", "content": "forever"}], turn)), [])
        self.assertEqual(len(Ollama.asked), before, "Ollama was asked although it was stopped already")

    def test_an_ollama_that_ends_in_the_middle_is_no_answer(self):
        self.assertRaisesRegex(here.Trouble, "ended in the middle", self.say, "it dies here")
        self.assertRaisesRegex(here.Trouble, "ended in the middle", self.say, "nonsense")

    def test_no_memory_is_told_in_words_that_help(self):
        self.assertRaisesRegex(here.Trouble, "not enough free memory for small", self.say, "full")


if __name__ == "__main__":
    unittest.main()

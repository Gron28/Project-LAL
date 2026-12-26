"""The list of things that LAL can do, as the window and the terminal use it."""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import re
import sys
import textwrap
import threading
import time
import unittest
from unittest import mock

from pretend import Case, Ollama
from lal import air, door, engine, here, jobs, lab, shop, talks, words
from lal.here import Trouble


class Chat(Case):
    def say(self, text, **more):
        return list(door.flow("chat", {"text": text, **more}))

    def test_a_conversation_is_kept(self):
        first = self.say("Hello LAL")
        id_ = first[0]["talk"]
        self.assertEqual("".join(p.get("say", "") for p in first), "Hello LAL ")
        self.assertEqual(first[-1]["end"]["tokens"], 40)
        self.say("and more", talk=id_)
        kept = talks.load(id_)
        self.assertEqual([s.get("me") or s["text"] for s in kept["said"]], ["Hello LAL", "Hello LAL ", "and more", "and more "])
        self.assertEqual(kept["said"][1]["model"], "small")
        self.assertEqual([m["role"] for m in Ollama.asked[-1][1]["messages"]], ["system", "user", "assistant", "user"])
        self.assertEqual(door.ask("start")["talks"], [[id_, "Hello LAL"]])

    def test_again_answers_the_same_question(self):
        id_ = self.say("Hello")[0]["talk"]
        self.say("", talk=id_, again=True)
        self.assertEqual(len(talks.load(id_)["said"]), 2)

    def test_what_was_written_before_a_stop_is_kept(self):
        flow = door.flow("chat", {"text": "forever"})
        id_ = next(flow)["talk"]
        for _ in range(5):
            next(flow)
        door.ask("stop", id_)
        *_, end = flow
        self.assertTrue(end["end"]["stopped"])
        self.assertIn("again", talks.load(id_)["said"][-1]["text"])
        self.assertFalse(door.TURNS)

    def test_a_closed_window_stops_the_model(self):
        flow = door.flow("chat", {"text": "forever"})
        id_ = next(flow)["talk"]
        for _ in range(5):
            next(flow)
        flow.close()
        self.assertTrue(Ollama.cut.wait(5))
        self.assertTrue(talks.load(id_)["said"][-1]["stopped"])
        self.assertFalse(door.TURNS)

    def test_the_rules_of_the_owner_go_along(self):
        here.keep("rules", "Answer in verse.")
        self.say("Hello")
        self.assertIn("Answer in verse.", Ollama.asked[-1][1]["messages"][0]["content"])

    def test_pictures_only_for_models_that_see(self):
        self.assertRaisesRegex(Trouble, "cannot see pictures", self.say, "what is this", pictures=["aGk="])
        engine.LAST.clear()
        with mock.patch.dict(engine.CAN, {"tools": "Vision"}):
            self.say("what is this", pictures=["aGk="])
        self.assertEqual(Ollama.asked[-1][1]["messages"][-1]["images"], ["aGk="])

    def test_names_of_files_cannot_lead_out_of_the_folder(self):
        (self.home / "settings.json").write_text('{"using": "small"}')
        (self.home / "chats/x").mkdir(parents=True)         # without them, Linux would not even find the way out
        for bad in ("../settings", "..\\settings", "x/../../settings", "", "C:settings"):
            for name in ("talk", "drop"):
                with contextlib.suppress(Trouble):
                    door.ask(name, bad)
        self.assertTrue((self.home / "settings.json").exists())

    def test_rename_remove_clear(self):
        id_ = self.say("Hello")[0]["talk"]
        door.ask("rename", {"id": id_, "name": "Greetings"})
        self.assertEqual(talks.names()[0][1], "Greetings")
        door.ask("drop", id_)
        self.assertEqual(talks.names(), [])
        self.say("Hello")
        self.assertIn("1 conv", door.ask("clear"))


    def test_the_question_reaches_the_model_without_asking_for_anything_else(self):
        door.ask("start")
        before = len(Ollama.asked)
        self.say("Hello")
        self.assertEqual([path for path, _ in Ollama.asked[before:]], ["/api/chat"])

    def test_a_model_that_is_gone_is_noticed(self):
        door.ask("start")
        with mock.patch.object(Ollama, "_chat", lambda *_: iter([{"error": "model 'small' not found"}])):
            self.assertRaisesRegex(Trouble, "not found", self.say, "Hello")
        Ollama.kept[:] = [{"name": "other", "size": 1_000_000_000}]
        self.assertEqual(self.say("Hello")[0]["model"], "other")

    def test_a_conversation_that_is_deleted_or_renamed_while_a_model_writes(self):
        for name, what in (("drop", lambda id_: id_), ("clear", lambda _: "")):
            flow = door.flow("chat", {"text": "forever"})
            id_ = next(flow)["talk"]
            next(flow)
            door.ask(name, what(id_))
            list(flow)
            self.assertEqual(talks.names(), [], "it came back")
        flow = door.flow("chat", {"text": "forever"})
        id_ = next(flow)["talk"]
        next(flow)
        door.ask("rename", {"id": id_, "name": "My own name"})
        door.ask("stop", id_)
        list(flow)
        self.assertEqual(talks.names(), [[id_, "My own name"]])
        self.assertIn("text", talks.load(id_)["said"][-1])

    def test_two_windows_that_write_in_the_same_conversation_at_once(self):
        id_, went, save = self.say("Hello")[0]["talk"], [], talks.save

        def slow(talk):
            time.sleep(.1)
            save(talk)

        def one(text):
            try:
                went.append(self.say(text, talk=id_)[-1])
            except Trouble as error:
                went.append(str(error))
        with mock.patch.object(talks, "save", slow):
            both = [threading.Thread(target=one, args=(text,)) for text in ("first", "second")]
            for thread in both:
                thread.start()
            for thread in both:
                thread.join(10)
        self.assertEqual(sum("in progress" in end for end in went if isinstance(end, str)), 1, went)
        self.assertEqual(len(talks.load(id_)["said"]), 4)
        self.assertFalse(door.TURNS)

    def test_again_keeps_the_old_answer_until_there_is_a_new_one(self):
        id_ = self.say("Hello")[0]["talk"]
        with mock.patch.object(Ollama, "_chat", lambda *_: iter([{"error": "it broke"}])):
            self.assertRaisesRegex(Trouble, "it broke", self.say, "", talk=id_, again=True)
        self.assertEqual([one.get("text") for one in talks.load(id_)["said"]], [None, "Hello "])

    def test_an_ollama_that_ends_in_the_middle_is_told_and_its_words_are_kept(self):
        flow = door.flow("chat", {"text": "it dies here"})
        id_ = next(flow)["talk"]
        with self.assertRaisesRegex(Trouble, "ended in the middle"):
            list(flow)
        self.assertEqual(talks.load(id_)["said"][-1]["text"], "it dies ")

    def test_strange_letters(self):
        text = "half a letter \ud83d, \u05d0\u05d1, \u0000, \u2028, 🙂"
        id_ = self.say(text)[0]["talk"]
        self.assertEqual(talks.load(id_)["said"][0]["me"], text.replace("\ud83d", "?"))
        self.assertEqual(len(talks.names()), 1)

    def test_a_full_disk_is_told_and_nothing_is_lost(self):
        id_ = self.say("Hello")[0]["talk"]
        with mock.patch.object(os, "fsync", side_effect=OSError(errno.ENOSPC, "No space left on device")):
            self.assertRaisesRegex(Trouble, "No space left", self.say, "and more", talk=id_)
            self.assertRaisesRegex(Trouble, "No space left", door.ask, "set", {"name": "dark", "value": True})
        self.assertEqual(len(talks.load(id_)["said"]), 2)
        self.assertFalse(list(self.home.rglob("*.new")), "the rest of a file that was not finished takes the last space")
        self.assertFalse(door.TURNS)


class Talks(Case):
    def test_a_conversation_that_got_too_long_loses_its_oldest_questions_whole(self):
        said, lefts = [], []
        for turn in range(60):
            said.append({"me": f"question {turn} " + "word " * 200})
            sent, left = talks.messages(said, "My rules.", 4096)
            lefts.append(left)
            self.assertIn("My rules.", sent[0]["content"])
            self.assertEqual(sent[1]["content"].split()[:2], ["question", str(left)], "it begins in the middle")
            self.assertEqual(sent[-1]["content"], said[-1]["me"])
            self.assertEqual(len(sent) - 1, len(said) - 2 * left)
            self.assertLess(sum(map(talks._tokens, sent)), 4096 * .8)
            said.append({"text": "answer " * 150, "thought": "x" * 9999})
        self.assertEqual(lefts, sorted(lefts))
        self.assertLess(len(set(lefts)), 22, "the beginning moves with each question, and Ollama has to read everything anew")
        self.assertEqual(talks.messages(said, "", 1 << 17)[1], 0)

    def test_the_newest_question_goes_along_however_long_it_is(self):
        sent, left = talks.messages([{"me": "old"}, {"text": "old"}, {"me": "x" * 100_000}], "", 4096)
        self.assertEqual((len(sent), left, len(sent[-1]["content"])), (2, 1, 100_000))

    def test_about_how_many_tokens(self):
        for text, true in (("The quick brown fox jumps over the lazy dog.", 10), ("El café está más frío que ayer, ¿no te parece?", 14), ("for i in range(10):\n    print(i * 2)", 14),
                           ("1234567890", 10), ("今天天气很好，我们去公园散步吧。", 11)):
            self.assertTrue(true * .7 <= talks._tokens({"content": text}) - 5 <= true * 1.8, (text, talks._tokens({"content": text})))

    def test_the_model_hears_what_was_left_out_and_the_window_how_much(self):
        here.keep("length", 4)
        id_ = list(door.flow("chat", {"text": "word " * 1000}))[0]["talk"]
        first, *_ = door.flow("chat", {"text": "word " * 1000, "talk": id_})
        self.assertEqual((first["left"], len(Ollama.asked[-1][1]["messages"])), (1, 2))
        self.assertEqual(len(talks.load(id_)["said"]), 4, "the file keeps everything")

    def test_many_conversations_are_read_once(self):
        ids = []
        for number in range(30):
            talk = {**talks.new(f"number {number} “with” \"marks\" \\ and é"), "said": [{"me": "x"}]}
            talks.save(talk)
            os.utime(talks._file(talk["id"]), (number, number))
            ids.insert(0, [talk["id"], talk["name"]])
        self.assertEqual(talks.names(), ids)
        with mock.patch.object(talks, "_name", side_effect=AssertionError("read again")):
            self.assertEqual(talks.names(), ids)
        talks.rename(ids[3][0], "Another")
        self.assertEqual(talks.names()[3], [ids[3][0], "Another"])

    def test_damaged_conversations(self):
        good = {**talks.new("good"), "said": [{"me": "x"}, 5, {"me": 5}, {"text": None}, {"text": "y"}]}
        talks.save(good)
        self.assertEqual(talks.load(good["id"])["said"], [{"me": "x"}, {"text": "y"}])
        for number, text in enumerate(("", "{", "[]", '{"name": "x"}', '{"name": "x", "said": 5}', "\0\0\0")):
            id_ = f"20260101-00000{number}-abcdef"
            talks._file(id_).write_text(text)
            self.assertRaisesRegex(Trouble, "cannot be opened", talks.load, id_)
        (talks.folder() / "my own notes.txt").write_text("")
        (talks.folder() / f"{good['id']}.json.1.2.new").write_text("half of a private conversation")
        self.assertIn(good["id"], [id_ for id_, _ in talks.names()])
        self.assertIn("7 conv", door.ask("clear"))
        self.assertEqual([p.name for p in talks.folder().iterdir()], ["my own notes.txt"])


class Models(Case):
    def run_job(self, id_):
        self.until(lambda: not jobs.JOBS.busy())
        return jobs.JOBS.all[id_]

    def test_fetch_watch_and_use(self):
        door.ask("get", "new:1b")
        self.assertEqual(self.run_job("new:1b").state, "done")
        self.assertIn("new:1b", door.ask("use", "new:1b"))
        self.assertEqual(door.ask("start")["using"], "new:1b")
        door.ask("remove", "new:1b")
        self.assertEqual(here.settings()["using"], "")

    def test_a_failed_download_says_why(self):
        door.ask("get", "nothing")
        job = self.run_job("nothing")
        self.assertEqual((job.state, job.trouble), ("failed", "No model is called “nothing”."))

    def test_cancel(self):
        door.ask("get", "slow")
        door.ask("cancel", "slow")
        self.assertEqual(self.run_job("slow").state, "stopped")

    def test_a_download_can_be_stopped_while_nothing_comes_and_begun_again(self):
        door.ask("get", "loading")
        self.until(lambda: any(path == "/api/pull" for path, _ in Ollama.asked))
        began = time.monotonic()
        door.ask("cancel", "loading")
        door.ask("get", "loading")
        self.assertEqual([job["state"] for job in door.ask("jobs") if job["id"] == "loading"], ["runs"], "the new one is taken for the old one")
        door.ask("cancel", "loading")
        self.assertEqual(self.run_job("loading").state, "stopped")
        self.assertLess(time.monotonic() - began, 3)

    def test_a_job_shows_its_end_only_when_all_is_said_about_it(self):
        seen = []

        class Watched(jobs.Job):
            def __setattr__(self, name, value):
                super().__setattr__(name, value)
                if name == "state" and value != "runs":
                    seen.append((value, self.trouble, self.ended > 0))
        with mock.patch.object(jobs, "Job", Watched):
            door.ask("get", "half")
            self.run_job("half")
        self.assertEqual(seen, [("failed", engine.ENDED, True)])

    def test_a_damaged_model_that_is_known(self):
        known = {"id": "gone:1b", "name": "Gone 1B", "maker": "Someone", "licence": "mit", "size": 1.1, "talk": 32, "params": 1.2, "longest": 40, "can": ["Tools"]}
        with mock.patch.object(shop, "KNOWN", [known]):
            got, = (m for m in door.models()[0] if m["id"] == "gone:1b")
        self.assertEqual({k: got[k] for k in ("broken", "size", "talk", "params", "longest", "can", "name")},
                         {"broken": True, "size": 1.0, "talk": 32, "params": 1.2, "longest": 40, "can": ["Tools"], "name": "Gone 1B"})
        with mock.patch.object(shop, "KNOWN", [{**known, "id": "small"}]):
            got, = (m for m in door.models()[0] if m["id"] == "small")
        self.assertEqual((got["params"], got["name"]), (4.7, "Gone 1B"), "what Ollama says about a whole one counts")

    def test_a_damaged_or_missing_one_cannot_be_used(self):
        for name in ("gone:1b", "other"):
            self.assertRaisesRegex(Trouble, "Here are: small", door.ask, "use", name)

    def test_speed_is_the_middle_of_the_last_five(self):
        for speed in (1, 10, 20, 30, 40, 500):
            door.measured("small", {"tokens": 50, "speed": speed})
        door.measured("small", {"tokens": 3, "speed": 9000})
        self.assertEqual(next(m for m in door.models()[0] if m["id"] == "small")["speed"], 30)

    def test_known_models_are_offered_until_they_are_here(self):
        known = {"id": "small", "name": "Small One", "maker": "Someone", "licence": "mit", "size": 2.5, "can": []}
        with mock.patch.object(shop, "KNOWN", [known, {**known, "id": "other:3b", "name": "Other"}]):
            got = {m["id"]: m for m in door.models()[0]}
        self.assertEqual((got["small"]["name"], got["small"]["have"]), ("Small One", True))
        self.assertFalse(got["other:3b"]["have"])


class Lab(Case):
    def test_judging(self):
        for must, good, bad in (("36", "It is **36**.", "It is 360."), ("37.2", "Each pays 37,20", "Each pays 372"), ("1500", "That is 1.500 euros", "That is 1.5 euros"),
                                ("siete y media | 7:30", "a las 7:30", "a las ocho"), ("without: as an AI", "Gladly.", "As an AI, I cannot"), ("at most 3 words", "one two three", "one two three four"),
                                ("Ana", "Dear Ana,", "Dear Anabel,"), ("- ", "- bread\n- milk", "bread, milk"), ("café\nfrío", "El café está frío", "El cafe esta frio"), ("range(1, 6)", "`for i in range(1, 6):`", "range(1, 5)")):
            self.assertTrue(lab.passes(must, good), (must, good))
            self.assertFalse(lab.passes(must, bad), (must, bad))
        self.assertFalse(lab.passes("without: x", ""), "no answer is never a good one")

    def test_numbers_and_signs_in_other_ways(self):
        for must, good, bad in (("36", "36.0", "3.6"), ("15", "15", "1.5 and 1,5"), ("37,2", "37.20 each", "372"), ("1,500", "1500", "150"), ("1500", "1\u202f500 €", "1 and 500"),
                                ("6", "3,6,9", "3.6"), ("1234.5", "1.234,5", "12345"), ("lápices", "la\u0301pices", "lapices"), ("it's", "It’s", "its"), ('say "no"', "Say “no”.", "say no"),
                                ("- bread", "– **Bread**", "bread"), ("Without: a | b", "c", "b"), ("At most 2 words", "one two", "one two three")):
            self.assertTrue(lab.passes(must, good), (must, good))
            self.assertFalse(lab.passes(must, bad), (must, bad))

    def test_a_run_its_scores_and_a_changed_test(self):
        with mock.patch.object(lab, "STARTER", [("Own", "the number 36", "36"), ("Own", "a word", "missing")]):
            door.ask("bench", ["small", "gone:1b"])
            self.until(lambda: not jobs.JOBS.busy())
            self.assertEqual(jobs.JOBS.all["bench"].state, "done", jobs.JOBS.all["bench"].trouble)
            score, = lab.scores()
            self.assertEqual((score["id"], score["cells"], score["speed"], score["tokens"]), ("small", [3, 0], 20, 40))
            first, second = lab.tests()
            self.assertEqual(lab.answers(first["id"])[0]["goes"][0], [True, "the number 36 "])
            door.ask("test", {"kind": "Own", "ask": "a word", "must": "word", "instead": second["id"]})
            self.assertEqual(lab.scores()[0]["cells"], [3, None], "an old result counts for a changed test")
            before = len(Ollama.asked)
            door.ask("bench", ["small"])
            self.until(lambda: not jobs.JOBS.busy())
            self.assertEqual(sum(path == "/api/chat" for path, _ in Ollama.asked[before:]), 3, "only what is missing runs")
            self.assertEqual(lab.scores()[0]["cells"], [3, 3])
            door.ask("forget", "small")
            self.assertEqual(lab.scores(), [])

    def test_the_answers_can_be_watched_while_they_are_written(self):
        seen, real = [], engine.talk

        def talk(*what):
            for told in real(*what):
                yield told
                job = next(j for j in json.loads(json.dumps(door.ask("jobs"))) if j["id"] == "bench")
                seen.append((told[0], job["live"]))

        with mock.patch.object(lab, "STARTER", [("Own", "the number 36", "36"), ("Own", "a word", "missing")]), mock.patch.object(engine, "talk", talk):
            door.ask("bench", ["small"])
            self.until(lambda: not jobs.JOBS.busy())
        parts = [live["text"] for kind, live in seen if kind == "say" and live["n"] == 0]
        self.assertGreater(len(parts), 1)
        self.assertEqual(parts, sorted(parts, key=len), "it grows")
        self.assertEqual(parts[-1], "the number 36 ")
        last = seen[-1][1]
        self.assertEqual((last["n"], last["ask"], last["go"], last["goes"], last["kind"]), (5, "a word", 3, 3, "Own"))
        self.assertEqual([(one["n"], one["good"], one["ask"]) for one in last["over"]],
                         [(4, False, "a word"), (3, False, "a word"), (2, True, "the number 36"), (1, True, "the number 36"), (0, True, "the number 36")])

    def test_a_run_can_be_stopped_in_the_middle_of_an_answer(self):
        with mock.patch.object(lab, "STARTER", [("Own", "forever", "x")]):
            door.ask("bench", ["small"])
            self.until(lambda: any(path == "/api/chat" for path, _ in Ollama.asked))
            door.ask("cancel", "bench")
            self.until(lambda: not jobs.JOBS.busy())
            self.assertEqual(jobs.JOBS.all["bench"].state, "stopped")
            self.assertEqual(lab.scores(), [])

    def test_the_tests_to_begin_with_can_be_passed(self):
        self.assertEqual(len({t["id"] for t in lab.tests()}), len(lab.STARTER))
        for t in lab.tests():
            for line in t["must"].splitlines():
                self.assertTrue(line.strip(), t["ask"])

    def test_the_tests_to_begin_with_are_fair(self):
        """Good answers as models write them, and answers that only look good."""
        cases = [
            (["The library is closed 3–14 August for roof repairs, but books can be returned at the town hall.", "Due to roofing work, the library is closed until 14 August."],
             ["The library is closed from 3 to 14 August because the roof is being repaired. Borrowed books can be returned at the town hall.", "The library is closed in August."]),
            (["Hi Ana, thank you for the invitation! Unfortunately, I can’t make it on Friday. Have a lovely evening!", "Dear Ana,\n\nThank you, but I already have plans this Friday. Enjoy the dinner!", "Ana, I won't be able to see you on Friday. I would love to come another time."],
             ["Hi Ana, thank you! I will be at your dinner on Friday at eight.", "Hi Ana, I can't wait to see you on Friday!", "Unfortunately I cannot come."]),
            (["- Buy bread\n- Call the bank\n- Water the plants", "Here you are:\n\n– **Buy bread**\n– **Call the bank**\n– **Water the plants**"],
             ["1. Buy bread\n2. Call the bank\n3. Water the plants", "buy bread, call the bank - water the plants", "* Buy bread\n* Call the bank\n* Water the plants"]),
            (["115", "**115**", "Invoice 115."], ["114 and 115", "116", "Invoices 115, 116"]),
            (["not in the text", "Not in the text.", "“Not in the text”"], ["Parking is free.", "The text says that parking costs nothing, but its price is really not in the text at all."]),
            (["Carla", "Carla."], ["Luis", "Carla and Luis"]),
            (["36", "15 % of 240 is **36**.", "0.15 × 240 = 36.0"], ["3.6", "360", "24"]),
            (["Each pays $37.20.", "186 / 5 = 37.2", "37,20"], ["37", "Each pays 372", "38"]),
            (["18", "The average is 108 / 6 = **18**."], ["108 / 6 = 16", "1.8"]),
            (["18", "It prints `18`."], ["0 + 3 + 6 + 9 = 19", "9"]),
            (["```python\nfor i in range(1, 6):\n```", "for i in range(1,6):", "for i in range(1, 5 + 1):"], ["for i in range(1, 5):", "for i in range(1, 6):\n    print(i)", "for i in range(6):"]),
            (["bcd", "'bcd'", "`bcd`"], ["abc", "bcde", "abcd"]),
            (["El tren sale a las siete y media.", "El tren parte a las 7:30.", "El tren sale a las siete y treinta."], ["El tren sale a las siete.", "El tren llega a las siete y media.", "The train leaves at 7:30."]),
            (["lápices", "Lápices.", "**lápices**"], ["lapices", "lápizes", "El plural de la palabra lápiz es lápices"]),
            (["El café está más frío que ayer", "«El café está más frío que ayer»", "El **café** **está** **más** **frío** que ayer."], ["El café esta más frío que ayer", "café, está, más, frío", "El café está mucho más frío que ayer"])]
        self.assertEqual(len(cases), len(lab.STARTER))
        for (_, ask, must), (good, bad) in zip(lab.STARTER, cases):
            for answer in good:
                self.assertTrue(lab.passes(must, answer), (ask, answer))
            for answer in bad:
                self.assertFalse(lab.passes(must, answer), (ask, answer))

    def test_a_model_never_hears_how_it_is_judged(self):
        with mock.patch.object(lab, "STARTER", [("Own", "the number 36", "36\nwithout: secret")]):
            door.ask("bench", ["small", "small"])
            self.until(lambda: not jobs.JOBS.busy())
        sent = [what["messages"] for path, what in Ollama.asked if path == "/api/chat"]
        self.assertEqual(sent, [[{"role": "user", "content": "the number 36"}]] * 3)

    def test_a_model_that_cannot_run_does_not_keep_the_others_from_it(self):
        Ollama.kept.insert(0, {"name": "full:9b", "size": 9_000_000_000})
        with mock.patch.object(lab, "STARTER", [("Own", "the number 36", "36"), ("Own", "a word", "word")]):
            door.ask("bench", ["full:9b", "small"])
            self.until(lambda: not jobs.JOBS.busy())
            job = jobs.JOBS.all["bench"]
            self.assertEqual(job.state, "failed")
            self.assertIn("not enough free memory for full:9b", job.trouble)
            self.assertEqual([(s["id"], s["cells"]) for s in lab.scores()], [("small", [3, 3])])

    def test_damaged_files_spoil_only_themselves(self):
        go = [True, 1, 1, 20, 40, False, "x"]
        one = lab.tests()[0]["id"]
        (self.home / "results.json").write_text(json.dumps({"a": 5, "b": {one: 5}, "c": {one: [[True]]}, "d": {one: [go, go, go]}, "e": {one: []}}))
        (self.home / "speeds.json").write_text('{"small": ["fast"], "gone:1b": [NaN], "x": 5}')
        (self.home / "tests.json").write_text(json.dumps([5, {"kind": "Own", "ask": None, "must": "x"}, *lab._starter()]))
        self.assertEqual([s["id"] for s in door.ask("start")["scores"]], ["d"])
        self.assertEqual(len(door.ask("start")["tests"]), len(lab.STARTER))
        self.assertEqual([a["model"] for a in door.ask("answers", one)], ["d"])

    def test_tests_with_a_typing_error_in_their_file_are_not_written_over(self):
        (self.home / "tests.json").write_text('[{"kind": "Own", "ask": "a year of work", "must": "x"},]')
        door.ask("test", {"ask": "new", "must": "x"})
        kept, = self.home.glob("tests damaged *.json")
        self.assertIn("a year of work", kept.read_text())
        self.assertEqual(lab.tests()[0]["ask"], "new")

    def test_the_same_test_twice_and_an_empty_one(self):
        door.ask("test", {"kind": "", "ask": "x", "must": "y"})
        self.assertEqual(lab.tests()[0]["kind"], "Own")
        self.assertRaisesRegex(Trouble, "already exists", door.ask, "test", {"kind": "", "ask": "x", "must": "y"})
        self.assertRaisesRegex(Trouble, "needs a question", door.ask, "test", {"ask": "x", "must": " "})
        self.assertRaisesRegex(Trouble, "needs a question", door.ask, "test", {"ask": "x", "must": "| \nwithout:"})


class Air(Case):
    """With a pretend installer that speaks like Air's own."""

    def setUp(self):
        super().setUp()
        self.ours = self.home / "lal" / "src"
        (self.ours / "air").mkdir(parents=True)
        (self.ours / "air" / "basics.py").write_text('VERSION = "1.0"\n')
        (self.ours / "start.py").write_text(textwrap.dedent("""
            import json, sys
            say = lambda **what: print(json.dumps(what), flush=True)
            if "--what" in sys.argv:
                say(version="1.0", open=False, parts=[{"name": "Voices", "mb": 457, "here": False, "why": ""}])
            elif "--bad" in open(__file__).read().split("#")[-1]:
                say(trouble="The disk is full.")
            else:
                print("noise that is not JSON")
                say(say="Voices", done=1, all=2)
                say(ok=True, version="1.0")
            # good"""))
        change = mock.patch.object(air, "OURS", self.ours)
        change.start()
        self.addCleanup(change.stop)

    def install(self):
        door.ask("air-install")
        self.until(lambda: not jobs.JOBS.busy(), 20)
        return jobs.JOBS.all["air"]

    def test_plan_and_installation(self):
        self.assertEqual(door.ask("air-plan")["parts"][0]["mb"], 457)
        self.assertEqual(door.ask("start")["air"], {"here": "", "new": "1.0", "link": False})
        job = self.install()
        self.assertEqual((job.state, job.say), ("done", "Air 1.0 is installed."))

    def test_a_failure_is_told_in_its_own_words(self):
        with (self.ours / "start.py").open("a") as file:
            file.write(" --bad")
        job = self.install()
        self.assertEqual((job.state, job.trouble), ("failed", "The disk is full."))

    def test_an_installer_that_breaks(self):
        (self.ours / "start.py").write_text("raise SystemExit(5)")
        self.assertIn("ended too early", self.install().trouble)

    def test_an_installer_that_says_nothing_is_not_left_behind(self):
        (self.ours / "start.py").write_text("import time; time.sleep(60)")
        began, installer = [], air._installer
        with mock.patch.object(air, "PATIENCE", .3), mock.patch.object(air, "_installer", lambda *more: began.append(installer(*more)) or began[0]):
            self.assertRaisesRegex(Trouble, "does not answer", door.ask, "air-plan")
        self.assertIsNotNone(began[0].poll(), "it still runs")

    def test_an_installation_stops_at_once(self):
        (self.ours / "start.py").write_text("import time; time.sleep(60)")
        door.ask("air-install")
        door.ask("cancel", "air")
        self.until(lambda: not jobs.JOBS.busy())
        self.assertEqual(jobs.JOBS.all["air"].state, "stopped")

    def test_open_needs_an_air(self):
        self.assertRaisesRegex(Trouble, "not installed yet", door.ask, "air")
        (self.home / "air" / "src").mkdir(parents=True)
        (self.home / "air" / "src" / "start.py").write_text("")
        with mock.patch.object(here, "launch") as launch:
            door.ask("air")
        self.assertEqual(launch.call_args[0][0][1:], [str(self.home / "air" / "src" / "start.py"), "call"])


class Words(Case):
    def say(self, *line):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = words.main(list(line))
        return code, out.getvalue(), err.getvalue()

    def test_models(self):
        code, out, _ = self.say("models")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"small +2\.5 GB +needs 3\.6 GB +fits +in use")
        self.assertRegex(out, r"Big-9B-GGUF:Q4 +9\.3 GB +needs 12\.1 GB +too big")
        self.assertRegex(out, r"gone:1b +1\.0 GB +damaged")

    def test_ask_get_use_and_bench(self):
        self.assertIn("Hello you", self.say("ask", "Hello", "you")[1])
        self.assertEqual(self.say("get", "new:1b")[:2], (0, "new:1b is ready.\n"))
        self.assertEqual(self.say("get", "nothing")[0], 1)
        self.assertEqual(self.say("use", "small")[0], 0)
        with mock.patch.object(lab, "STARTER", [("Own", "the number 36", "36")]):
            self.assertRegex(self.say("bench")[1], r"small +1 of 1 passed +20 tokens/s")

    def test_every_word_of_the_help_is_known_here_and_in_the_window(self):
        for line, _ in words.HELP:
            told = re.sub(r" [A-Z…]+", "", line)
            self.assertIn(told, {re.sub(r" [A-Z]+", "", command) for command, _ in json.loads(re.search(r"COMMANDS = (\[\[.*?\]\]);", (door.airs.OURS / "lal/web/settings.js").read_text("utf-8"), re.S)[1])} | {"lal help"})
        self.assertEqual(self.say("dance")[0], 1)
        self.assertIn("doctor", self.say("help")[1])

    def test_doctor_without_ollama(self):
        with mock.patch.object(engine, "OLLAMA", "http://127.0.0.1:9"):
            self.assertRegex(self.say("doctor")[1], "Models +Ollama does not answer")
            self.assertEqual(self.say("models")[0], 1)
            self.assertIn("does not answer", door.ask("start")["trouble"])


class Settings(Case):
    def test_a_broken_file_counts_as_none(self):
        for text in ("{", "[]", '{"using": 5}', '{"share": 900}'):
            (self.home / "settings.json").write_text(text)
            self.assertEqual(here.settings(), here.SETTINGS)

    def test_two_windows_at_once_lose_no_setting(self):
        here.keep("rules", "mine")
        wrong, end = [], time.monotonic() + 1

        def busy(do):
            while time.monotonic() < end:
                try:
                    do()
                    if here.settings()["rules"] != "mine":
                        wrong.append("the settings were gone for a moment")
                except Exception as error:      # also one that is no Trouble: it would end this thread without a sound
                    wrong.append(repr(error))
        several = [threading.Thread(target=busy, args=(do,)) for do in (lambda: here.keep("share", 40), lambda: here.keep("dark", True), lambda: None, lambda: None)]
        for thread in several:
            thread.start()
        for thread in several:
            thread.join()
        self.assertEqual(wrong[:3], [])

    def test_settings_that_cannot_be_read_now_are_not_written_over(self):
        here.keep("rules", "mine")
        with mock.patch.object(here.time, "sleep"), mock.patch.object(Path, "read_text", side_effect=PermissionError(13, "in use")):
            self.assertRaisesRegex(Trouble, "cannot read", here.keep, "dark", True)
        self.assertEqual(here.settings()["rules"], "mine")

    def test_a_lock_is_for_one_and_a_dead_one_holds_none(self):
        with here.alone("start"), open(self.home / "start.lock", "ab") as other:
            self.assertRaises(OSError, here._lock, other, True)
        with open(self.home / "start.lock", "ab") as other:
            here._lock(other, True)
            began = time.monotonic()
            with here.alone("start", .2):
                self.assertGreater(time.monotonic() - began, .15)
            here._lock(other, False)

    def test_what_a_killed_lal_has_left_is_swept_away(self):
        for name, old in (("a.json.1.2.new", 9999), ("b.json.1.2.new", 0)):
            (self.home / name).write_text("")
            os.utime(self.home / name, (time.time() - old,) * 2)
        here.sweep()
        self.assertEqual([p.name for p in self.home.glob("*.new")], ["b.json.1.2.new"])

    def test_only_what_fits_is_kept(self):
        door.ask("set", {"name": "share", "value": 70})
        self.assertEqual(here.settings()["share"], 70)
        for name, value in (("share", 7000), ("dark", "yes"), ("something", 1), ("letters", "Comic")):
            self.assertRaises(Trouble, door.ask, "set", {"name": name, "value": value})

    def test_nonsense_gets_a_sentence_and_no_crash(self):
        for name in door.DOES:
            if name in ("engine", "air", "air-install", "air-plan", "link", "search", "jobs", "start", "clear"):
                continue
            for what in (None, 5, [], {}, "\0"):
                with contextlib.suppress(Trouble):
                    door.ask(name, what)
        self.until(lambda: not jobs.JOBS.busy())

    def test_a_shortcut_of_linux(self):
        (self.home / "desktop").mkdir()
        start = ["/home/a b/python3", "/x/100% $HOME `ls` \"q\" \\.py"]
        with mock.patch.object(sys, "platform", "linux"):
            self.assertIn("is on your desktop", here.make_shortcut("LAL Air", start, "/x/lal"))
            self.assertIn("already", here.make_shortcut("LAL Air", start, "/x/lal"))
        text = (self.home / "desktop" / "lal-air.desktop").read_text("utf-8")
        line = re.search("^Exec=(.*)$", text, re.M)[1].replace("\\\\", "\\")          # first the rule for each text in such a file, then the one for commands
        self.assertEqual([re.sub(r"\\(.)", r"\1", part).replace("%%", "%") for part in re.findall(r'"((?:\\.|[^"\\])*)"', line)], start)

    @unittest.skipUnless(sys.platform == "win32", "the desktop of Windows")
    def test_the_icon_fits_the_ground_and_changes_with_it(self):
        web, told = Path(here.__file__).with_name("web"), []
        with mock.patch.object(here, "look_again", lambda icon, link: told.append(link)):
            for ground in ("-dark", "-dark", ""):
                with mock.patch.object(here, "ground", lambda now=ground: now):
                    copy = here.icon().with_suffix(".ico" if sys.platform == "win32" else ".png")
                self.assertEqual(copy.read_bytes(), (web / f"lal{ground}{copy.suffix}").read_bytes())
        self.assertEqual(copy.parent, here.home(), "the shortcut always points to the same file")
        self.assertEqual(told, [here.shortcut("LAL")] * 2, "Windows is told only when it is another picture")
        self.assertIn(here.ground(), ("", "-dark"))

    def test_a_shortcut_starts_without_a_black_window(self):
        (self.home / "desktop").mkdir()
        self.assertIn("is on your desktop", door.ask("link", "lal"))
        self.assertTrue((self.home / "desktop" / "LAL.lnk").exists())
        self.assertIn("already", door.ask("link", "lal"))


if __name__ == "__main__":
    unittest.main()

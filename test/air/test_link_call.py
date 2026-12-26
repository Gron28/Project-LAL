"""The window of a call over the wire: whatever happens to its helper, the owner goes on seeing what is heard and done, or is told that the window has
gone. The helper here is a few lines that write down what they are asked."""
import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.desktop import link as module
from air.panel import pages

HELPER = """
import json, sys, time
def say(data): sys.stdout.write(json.dumps(data) + "\\n"); sys.stdout.flush()
def write(data): asked.write(json.dumps(data) + "\\n"); asked.flush()
asked = open(sys.argv[1], "a+", encoding="utf-8")
asked.seek(0)
first = not asked.read()
write({"do": "started"})
say({"event": "hello", "protocol": 1, "system": "pretend", "able": ["look"], "notes": []})
for line in sys.stdin:
    q = json.loads(line)
    write(q)
    if q.get("text") == "slow": time.sleep(0.6)
    if q.get("text") == "closed by the owner": say({"event": "call", "what": "closed"})
    if "n" in q: say({"n": q["n"], "ok": True, "keys": True, "near": q.get("text") == "at the button", "deaf": q["do"] == "look" and first and "deaf" in sys.argv})
time.sleep(0.2)
"""


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while not true() and time.monotonic() < end:
        time.sleep(0.01)
    return true()


class Call(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.written, self.told = pathlib.Path(folder.name) / "asked.txt", []

    def link(self, *how, lasts=0):
        """A link with an open window of a call. Without `lasts` a helper that ends is always worth a new one."""
        change = mock.patch.object(module, "LASTS", lasts)
        change.start()
        self.addCleanup(change.stop)
        link = module.Link([sys.executable, "-c", HELPER, str(self.written), *how])
        self.addCleanup(link.close)
        link.start()
        self.assertTrue(link.call(lambda *what: self.told.append(what), keys="ctrl+alt+space"))
        return link

    def asked(self, helper):
        """What the helper with this number was asked about the call, without the numbers of the requests."""
        lines = [json.loads(line) for line in self.written.read_text(encoding="utf-8").splitlines()]
        starts = [i for i, line in enumerate(lines) if line["do"] == "started"] + [len(lines)]
        return [{k: v for k, v in q.items() if k != "n"} for q in lines[starts[helper]:starts[helper + 1]] if q["do"].startswith("call")] \
            if helper < len(starts) - 1 else []

    def crash(self, link):
        process = link.process
        process.kill()
        process.wait()
        process.stdin.close()

    def after_a_crash(self, link):
        """What the next helper is asked, once all of it is there."""
        number = self.written.read_text(encoding="utf-8").count('"started"')
        kept = len(link.called)
        self.crash(link)
        self.assertTrue(until(lambda: len(self.asked(number)) == kept), self.asked(number))
        return self.asked(number)

    def test_the_next_helper_shows_what_the_one_before_showed(self):
        link = self.link()
        link.call_state("listening", seconds=70)
        link.call_line(1, "you", "Open")
        link.call_line(1, "you", "Open Paint")
        link.call_line(2, "air", "Opened Paint", "done")
        link.call_level(0.4)
        link.call_state("working", doing="Drawing in Paint")
        link.call_ask(3, "Save it?", ["no", "yes"], default="no")
        window, state, one, two, question = self.after_a_crash(link)
        self.assertEqual((window["again"], window["keys"], window["words"]["mute"]), (True, "ctrl+alt+space", "Mute"))
        self.assertEqual((state["state"], state["doing"]), ("working", "Drawing in Paint"))
        self.assertTrue(70 <= state["seconds"] < 75, state)
        self.assertEqual([(line["number"], line["text"], line["kind"]) for line in (one, two)], [(1, "Open Paint", ""), (2, "Opened Paint", "done")])
        self.assertEqual((question["number"], question["options"], question["default"]), (3, ["no", "yes"], "no"))
        self.assertEqual(self.told, [])

    def test_a_card_stays_in_the_window_of_the_next_helper_until_it_is_gone(self):
        link = self.link()
        link.call_cards({"number": 1, "title": "One"})
        link.call_cards({"number": 1, "title": "One", "foot": "why"})
        link.call_state("listening")                                    # another conversation, and it still waits
        self.assertEqual([line["card"] for line in self.after_a_crash(link) if line["do"] == "call cards"], [{"number": 1, "title": "One", "foot": "why"}])
        link.call_cards(None)
        self.assertNotIn("call cards", [line["do"] for line in self.after_a_crash(link)])

    def test_a_question_at_a_button(self):
        """The helper says whether it stands there. One that does not know of that, as on Linux, shows it where it always did."""
        link = self.link()
        self.assertIs(link.call_ask(1, "Send it?", ["no", "yes"], near=(10.4, 20, 90, 30), seconds=130), False)
        self.assertIs(link.call_ask(2, "at the button", ["no", "yes"], near=(10, 20, 90, 30), seconds=130), True)
        link.call_left(60, 130)
        link.call_ask(3, "Send it?", ["no", "yes"])
        _, one, _, left, without = self.asked(0)
        self.assertEqual((one["near"], one["seconds"]), ([10, 20, 90, 30], 130))
        self.assertEqual((left["do"], left["seconds"], left["whole"]), ("call left", 60, 130))
        self.assertNotIn("near", without)

    def test_a_window_that_is_opened_again_forgets_nothing(self):
        link = self.link()
        link.call_state("listening")
        link.call_line(1, "you", "Open Paint")
        self.assertTrue(link.call(lambda *what: self.told.append(what)))
        self.assertEqual([q["do"] for q in self.after_a_crash(link)], ["call", "call state", "call line"])

    def test_an_answered_question_does_not_come_back(self):
        link = self.link()
        link.call_state("listening")
        link.call_ask(1, "Save it?", ["no", "yes"])
        link.call_unask()
        self.assertNotIn("call ask", [q["do"] for q in self.after_a_crash(link)])

    def test_a_new_conversation_begins_without_the_lines_of_the_last_one(self):
        link = self.link()
        link.call_state("listening")
        link.call_line(1, "you", "Open Paint")
        link.call_state("ended", seconds=9)
        self.assertEqual([q["do"] for q in self.after_a_crash(link)], ["call", "call state", "call line"])     # what was done can still be read
        link.call_state("listening")
        self.assertEqual([q["do"] for q in self.after_a_crash(link)], ["call", "call state"])

    def test_trouble_during_a_call_is_no_end_of_it(self):
        link = self.link()
        link.call_state("listening", seconds=5)
        link.call_state("trouble", "The model does not answer.")
        self.assertEqual([q["state"] for q in self.after_a_crash(link)[1:]], ["listening", "trouble"])
        link.call_state("listening")
        self.assertEqual([q["state"] for q in self.after_a_crash(link)[1:]], ["listening"])

    def test_a_window_that_does_not_stay_open_is_told_as_closed(self):
        link = self.link(lasts=60)
        link.call_state("listening")
        self.crash(link)
        self.assertTrue(until(lambda: self.told))
        self.assertEqual((self.told, self.asked(1)), ([("closed", "", 0)], []))

    def test_a_window_that_the_owner_closed_stays_closed(self):
        link = self.link()
        link.call_state("listening")
        link.call_line(1, "you", "closed by the owner")
        self.assertTrue(until(lambda: self.told))
        self.assertEqual(self.told, [("closed", "", 0)])
        self.crash(link)
        time.sleep(0.4)
        self.assertEqual(self.asked(1), [])
        link.start()                        # the next work needs a helper, and no window
        self.assertEqual(self.asked(1), [])

    def test_loudness_asks_for_no_answer_and_is_never_an_error(self):
        link = self.link()
        link.call_level(0.12345)
        self.assertTrue(until(lambda: len(self.asked(0)) == 2))
        self.assertEqual(self.asked(0)[1], {"do": "call level", "loud": 0.123})
        link.close()
        link.call_level(1)

    def test_the_sound_of_the_voice_goes_to_the_window_that_can_show_it(self):
        link = self.link()
        for system in ("linux", "windows"):
            link.system = system
            link.call_sound(22050, "AAEC")
        self.assertTrue(until(lambda: len(self.asked(0)) == 2))
        self.assertEqual(self.asked(0)[1], {"do": "call sound", "rate": 22050, "sound": "AAEC"})
        link.close()
        link.call_sound(22050, "AAEC")

    def test_a_menu_is_shown_as_it_is_and_not_again_after_a_crash(self):
        link = self.link()
        link.call_state("ready")
        entries = [{"group": "Voz", "name": "Leer en voz alta", "id": "speaks", "on": True},
                   {"group": "Voz", "name": "Volumen", "id": "loud", "on": False,
                    "kind": "range", "value": 60, "least": 10, "most": 100, "step": 5, "unit": "%"},
                   {"group": "Voz", "name": "Zira", "id": "voice system Zira", "on": True, "under": "Voz"}]
        others = [{"group": "Voice", "name": "Mark", "id": "voice system Mark", "on": False, "under": "Voice"}]
        link.call_voices("es", others)
        link.call_models(iter(entries))
        asked = self.asked(0)[-1]
        self.assertEqual((asked["do"], asked["models"], asked["pages"]), ("call models", entries, pages(entries, "en", ("es", others))))
        self.assertEqual([q["do"] for q in self.after_a_crash(link)], ["call", "call state"])

    def test_the_look_is_there_from_the_beginning_and_after_a_crash(self):
        link = self.link()
        self.assertEqual((self.asked(0)[0]["taste"], self.asked(0)[0]["panel"]["title"]), ([], "Settings"))
        link.call_dress([212, .1, 220, .3, 0, 1, .35, 1])
        self.assertEqual(len(self.asked(0)), 1)             # the window that told it wears it already
        link.call_language("es")
        link.call_state("ready")
        window = self.after_a_crash(link)[0]
        self.assertEqual((window["taste"], window["panel"]["title"]), ([212, .1, 220, .3, 0, 1, .35, 1], "Ajustes"))

    def test_the_end_of_one_helper_takes_nothing_from_the_next(self):
        link = self.link("deaf")
        link.call_state("listening")
        outcome = []

        def line():
            until(lambda: len(self.asked(1)) == 2)
            try:
                outcome.append(link.call_line(1, "you", "slow"))        # still without an answer when the first helper ends
            except Exception as error:
                outcome.append(error)
        other = threading.Thread(target=line)
        other.start()
        link.look()
        other.join(5)
        self.assertEqual((outcome, self.told, self.asked(2)), ([None], [], []))


if __name__ == "__main__":
    unittest.main()

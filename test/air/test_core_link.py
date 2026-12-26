"""The four verbs of the bare core over the wire, also when the helper is deaf, ends, or is stopped in the middle. The helper here is a few lines
that write down what they are asked."""
import base64
import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.brain import Stopped
from air.desktop import link as module
from air.desktop.port import Refused

PANE = {"id": "7", "title": "Notes", "app": "notes", "box": [0, 0, 80, 60], "front": True, "own": False, "kind": "window", "private": False,
        "higher": False, "away": False, "owner": "", "unseen": False}
CONTROL = {"key": "1", "role": "button", "name": "Save", "value": "", "box": [10, 10, 30, 12], "states": []}
ANSWERS = {
    "shot": {"picture": base64.b64encode(b"jpeg").decode(), "size": [40, 30], "area": [0, 0, 80, 60], "screen": 1, "panes": [PANE], "front": "7",
             "pointer": [5, 6], "cursor": "hand", "why": "painted"},
    "spot": {"pane": PANE, "element": CONTROL},
    "stir": {"changed": True, "still": False, "took": 0.4, "box": [1, 2, 3, 4], "parts": [[1, 2, 1, 1], [3, 5, 1, 1]], "restless": None},
    "text": {"text": "the end of it", "missing": "start"},
    "idle": {"seconds": 0.1, "acted": 7.5, "clicked": [1, 2, 30.0]},
    "play": {"done": 1, "why": "owner", "text": "The hand.", "took": 0.1, "part": 2, "heard": "own"},
    "look": {"windows": [{**PANE, "front": True}, {**PANE, "id": "8", "title": "Other", "front": False}], "elements": [CONTROL]},
}
HELPER = """
import json, os, sys, time
asked = open(sys.argv[1], "a+", encoding="utf-8")
asked.seek(0)
first = not asked.read()
def write(data): asked.write(json.dumps(data) + "\\n"); asked.flush()
def say(data): sys.stdout.write(json.dumps(data) + "\\n"); sys.stdout.flush()
write({"do": "started"})
say({"event": "hello", "protocol": 1, "system": "pretend", "able": ["look", "act"], "notes": []})
answers = json.loads(sys.argv[2])
for line in sys.stdin:
    q = json.loads(line)
    write(q)
    if q["do"] == "play" and first and "ends" in sys.argv: os._exit(1)
    if q["do"] == "play" and "deaf" in sys.argv: continue
    if "n" in q: say({"n": q["n"], "ok": True, **answers.get(q["do"], {})})
"""
HOLDING = [["down", "left"], ["press", "ctrl"], ["press", "a"], ["release", "a"], ["wait", 0.1], ["release", "ctrl"], ["up", "left"]]


class Wire(unittest.TestCase):
    def link(self, *how, **more):
        folder = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.written = pathlib.Path(folder.name) / "asked.txt"
        link = module.Link([sys.executable, "-c", HELPER, str(self.written), json.dumps(ANSWERS), *how], **more)
        self.addCleanup(link.close)
        link.start()
        return link

    def asked(self):
        lines = [json.loads(line) for line in self.written.read_text(encoding="utf-8").splitlines()]
        return [{k: v for k, v in line.items() if k != "n"} for line in lines if line["do"] != "begin"]

    def test_the_answers(self):
        link = self.link()
        shot = link.shot(screen=1, longest=40)
        self.assertEqual((shot.picture, shot.size, shot.area, shot.screen, shot.front, shot.pointer, shot.cursor, shot.why),
                         (b"jpeg", (40, 30), (0, 0, 80, 60), 1, "7", (5, 6), "hand", "painted"))
        self.assertEqual((shot.panes[0].window.title, shot.panes[0].kind, shot.desktop(39, 29)), ("Notes", "window", (78, 58)))
        spot = link.spot(12, 13)
        self.assertEqual((spot.pane.window.id, spot.element.name, spot.element.box), ("7", "Save", (10, 10, 30, 12)))
        stir = link.stir(change=0.5, box=(1, 2, 3, 4))
        self.assertEqual((stir.changed, stir.still, stir.took, stir.box, stir.restless), (True, False, 0.4, (1, 2, 3, 4), None))
        sent = link.play([["move", 1, 2, 0], ["press", "a"]], keys_to="7", over=[(0, "7")])
        self.assertEqual((sent.done, sent.of, sent.why, sent.text, sent.part, sent.heard), (1, 2, "owner", "The hand.", 2, "own"))
        self.assertEqual(self.asked()[1:], [
            {"do": "shot", "longest": 40, "pointer": True, "screen": 1}, {"do": "spot", "x": 12, "y": 13},
            {"do": "stir", "change": 0.5, "still": 0.25, "most": 3.0, "box": [1, 2, 3, 4]},
            {"do": "play", "events": [["move", 1, 2, 0], ["press", "a"]], "keys_to": "7", "over": [[0, "7", ""]]}])

    def test_where_the_pointer_goes_next(self):
        """Told only to a helper that shows it, and nobody waits for an answer."""
        for able in ({"look", "act"}, {"look", "act", "answers"}):
            link = self.link("deaf")
            link.able = able
            link.aim(3.4, 9)
            link.spot(1, 2)
            self.assertEqual([one for one in self.asked() if one["do"] == "aim"], [{"do": "aim", "x": 3, "y": 9}] * ("answers" in able))

    def test_no_answer_is_not_nothing_there(self):
        self.assertFalse(self.link().spot(12, 13).late)
        with mock.patch.dict(ANSWERS, spot={"pane": PANE, "element": None, "late": True}):
            spot = self.link().spot()
        self.assertEqual((spot.pane.window.id, spot.element, spot.late), ("7", None, True))

    def test_what_belongs_to_the_answers_since(self):
        link = self.link()
        self.assertEqual(link.stir().parts, ((1, 2, 1, 1), (3, 5, 1, 1)))
        self.assertEqual(link.read(limit=13), ("the end of it", "start"))
        self.assertEqual(self.asked()[-1], {"do": "text", "key": "", "limit": 13})
        self.assertEqual(link.acted(), 7.5, "the last act, not the last movement")
        with mock.patch.dict(ANSWERS, idle={"seconds": 0.1, "clicked": [1, 2, 30.0]}):
            self.assertEqual(self.link().acted(), 30.0, "a helper that does not tell it")

    def test_reading_a_window_behind_does_not_change_where_an_act_goes(self):
        link = self.link()
        link.look()
        self.assertEqual(link.target, "7")
        self.assertEqual(link.look(window="8").front.title, "Other")
        self.assertEqual(link.target, "7")

    def test_a_helper_that_ends_while_something_is_down(self):
        """The next one lets go of it first, before anybody can ask it for anything else."""
        link = self.link("ends")
        sent = link.play(HOLDING)
        self.assertEqual((sent.done, sent.why), (0, "unknown"))
        self.assertIn("Look at the screen", sent.text)
        self.assertEqual([line["do"] for line in self.asked()], ["started", "play", "started", "release"])
        self.assertIn("ctrl", json.dumps(self.asked()[-1]))
        self.assertIn("left", json.dumps(self.asked()[-1]))
        self.assertEqual(link.play(HOLDING).done, 1)
        self.assertIsNone(link.held)

    def test_a_helper_that_does_not_answer(self):
        """It may still be typing: it is told to end this, and it is not said that nothing was sent."""
        link = self.link("deaf")
        with mock.patch.object(module, "lasting", lambda events: -14.6):
            sent = link.play(HOLDING)
        self.assertEqual((sent.done, sent.why), (0, "unknown"))
        link.stir()
        self.assertEqual([line["do"] for line in self.asked()], ["started", "play", "cut", "stir"])

    def test_a_stop_in_the_middle(self):
        stopped = threading.Event()
        link = self.link("deaf", stop=stopped)
        threading.Timer(0.2, stopped.set).start()
        since = time.monotonic()
        self.assertRaises(Stopped, link.play, HOLDING)
        self.assertLess(time.monotonic() - since, 0.6)
        time.sleep(0.2)
        self.assertEqual([line["do"] for line in self.asked()], ["started", "play", "stop"])
        self.assertIsNone(link.held)

    def test_a_refusal_is_no_unknown(self):
        link = self.link()
        with mock.patch.object(link, "_ask", side_effect=Refused("It is another window.", "moved")):
            self.assertRaises(Refused, link.play, HOLDING)
        self.assertIsNone(link.held)


if __name__ == "__main__":
    unittest.main()

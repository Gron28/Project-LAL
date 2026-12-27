"""Drawing areas over the wire: what is asked of a screen helper, and what is made of its answers. The helper here is a few lines that write down
what they are asked and answer from a list."""
import ast
import base64
import json
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import Stopped
from air.desktop import link as module
from air.desktop.link import Link
from air.desktop.port import Refused
from air.guard import Guard
from air.guide import Guide
from air.speech import Speech

HELPER = """
import json, sys, threading, time
answers, asked = json.loads(sys.argv[1]), open(sys.argv[2], "a", encoding="utf-8")
def say(data): sys.stdout.write(json.dumps(data) + "\\n"); sys.stdout.flush()
say({"event": "hello", "protocol": 1, "system": "pretend", "able": ["look", "act"], "notes": []})
for line in sys.stdin:
    q = json.loads(line)
    asked.write(line); asked.flush()
    if "n" not in q: continue
    answer = {"ok": True, **answers.get(q["do"], {})}
    later = answer.pop("after", 0)
    threading.Timer(later, say, [{"n": q["n"], **answer}]).start() if later else say({"n": q["n"], **answer})
"""
WINDOW = {"id": "77", "title": "Untitled - Paint", "app": "mspaint", "box": [0, 0, 1000, 700], "front": True}


def packed(*numbers):
    return base64.b64encode(bytes(numbers)).decode()


class Pretended(unittest.TestCase):
    def link(self, **answers):
        """A link to a helper that gives these answers. self.asked() is what the helper was asked."""
        folder = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        written = pathlib.Path(folder.name) / "asked.txt"
        self.asked = lambda what: [q for q in map(json.loads, written.read_text(encoding="utf-8").splitlines()) if q["do"] == what]
        self.stop = threading.Event()
        link = Link([sys.executable, "-c", HELPER, json.dumps({"look": {"windows": [WINDOW]}, **answers}), str(written)], self.stop)
        self.addCleanup(link.close)
        link.start()
        link.look()
        return link


class Ended(Pretended):
    def test_a_reminder_can_be_shown_after_the_work_was_stopped(self):
        """A call that was ended leaves the stop behind. The reminder of nine o'clock asked for the screens then, and the one of a quarter past never rang."""
        shown = {"box": [0, 0, 1920, 1080], "scale": 1.0, "main": True}
        link = self.link(screens={"screens": [shown]}, measure={"sizes": [[90, 20]] * 20})
        link.able = {*link.able, "draw"}
        self.stop.set()
        guide = Guide(link)
        self.addCleanup(guide.wipe, "reminder")
        self.assertTrue(guide.remind("Reminder: get up", Speech(lang="en")))
        self.assertTrue(self.asked("draw"))
        with self.assertRaises(Stopped):
            link.look()


class Sentences(unittest.TestCase):
    def test_why_there_is_no_screen_on_linux_is_told_in_spanish_too(self):
        tree = ast.parse((pathlib.Path(module.__file__).parent / "linux" / "wire.py").read_text(encoding="utf-8"))
        told = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
                if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") in ("WAYLAND", "MISSING")}
        self.assertEqual(len(told), 2)
        for name, sentence in told.items():
            self.assertNotEqual(module.in_spanish(sentence), sentence, name)
        self.assertIn("sudo apt install", module.in_spanish(told["MISSING"]))


class Questions(Pretended):
    def test_a_question_shows_what_it_says(self):
        """A page can hold marks that turn the direction of writing around, and then an amount reads the other way."""
        link = self.link(question={})
        link.question(3, "Pay \u202e001\u202c now?", ("yes", "no"), detail="To: \u202eanA\nAmount: 100\x1b[2J")
        [asked] = self.asked("question")
        self.assertEqual((asked["text"], asked["detail"]), ("Pay 001 now?", "To: anA\nAmount: 100[2J"))


class Files(Pretended):
    def test_a_program_that_the_explorer_shows_as_a_document(self):
        """It leaves out the endings that it knows: “invoice.pdf” is “invoice.pdf.exe”. The guard asks before it opens, not for a real document."""
        home = pathlib.Path(tempfile.mkdtemp(prefix="lal-air-"))
        self.addCleanup(shutil.rmtree, home)
        for name in ("Downloads/invoice.pdf.exe", "Downloads/Thesis.docx", "Downloads/from Ana/photo.jpg.scr", "Desktop/Firefox.lnk"):
            (home / name).parent.mkdir(parents=True, exist_ok=True)
            (home / name).write_bytes(b"")
        folders = {"downloads": home / "Downloads", "descargas": home / "Downloads", "desktop": home / "Desktop"}
        for title, shown, whole, level in (("Downloads - File Explorer", "invoice.pdf", "invoice.pdf.exe", "ask"),
                                           ("Descargas: Explorador de archivos", "invoice.pdf", "invoice.pdf.exe", "ask"),
                                           ("Downloads and 2 more tabs - File Explorer", "Thesis", "Thesis.docx", "free"),
                                           ("from Ana", "photo.jpg", "photo.jpg.scr", "ask"), ("Desktop", "Firefox", "", "free"),
                                           ("Holiday - File Explorer", "invoice.pdf", "", "free")):
            entry = {"key": "7", "role": "list item", "name": shown, "states": ["focused"]}
            window = {**WINDOW, "title": title, "app": "explorer"}
            with mock.patch("air.places.known_folder", lambda name: folders.get(name.lower())):
                link = self.link(look={"windows": [window], "elements": [entry]}, reread={"element": entry})
                view = link.look()
                again = link.reread(view.elements[0])
            self.assertEqual((view.elements[0].value, again), (whole, view.elements[0]), title)
            self.assertEqual(Guard().judge("key", view, again, "enter").level, level, title)


class Drawings(Pretended):
    def test_how_long_a_drawing_stays_and_grows(self):
        link = self.link(draw={})
        dot = {"kind": "oval", "x": 1, "y": 2, "w": 3, "h": 4}
        link.draw("card", [dot], 5)
        link.draw("card", [dot], seconds=5, grow=1.5)
        plain, grown = ({key: value for key, value in asked.items() if key not in ("n", "do")} for asked in self.asked("draw"))
        self.assertEqual(plain, {"layer": "card", "shapes": [dot], "seconds": 5})
        self.assertEqual(grown, {**plain, "grow": 1.5})


class Canvas(Pretended):
    def test_a_stroke_is_sent_in_whole_pixels_to_the_window_that_was_looked_at(self):
        link = self.link(stroke={"done": 2})
        self.assertEqual(link.stroke([[(10.4, 20.6), (30, 40)], [(-5.5, 7)]], hold="shift"), 2)
        [asked] = self.asked("stroke")
        self.assertEqual((asked["lines"], asked["hold"], asked["window"]), ([[[10, 21], [30, 40]], [[-6, 7]]], "shift", "77"))

    def test_a_long_drawing_may_take_long_and_nothing_else(self):
        link = self.link(stroke={"done": 1, "after": 0.6}, snap={"after": 0.6})
        from air.desktop import link as module
        patience, module.PATIENCE = module.PATIENCE, {"stroke": 0.1, "snap": 0.1}
        self.addCleanup(setattr, module, "PATIENCE", patience)
        self.assertEqual(link.stroke([[(0, 0), (900, 0)]]), 1)
        with self.assertRaises(Refused) as caught:
            link.snap((0, 0, 10, 10))
        self.assertEqual(caught.exception.kind, "timeout")

    def test_the_owners_stop_ends_a_stroke_in_the_helper_too(self):
        link = self.link(stroke={"done": 1, "after": 5})
        threading.Timer(0.2, self.stop.set).start()
        began = time.monotonic()
        with self.assertRaises(Stopped):
            link.stroke([[(0, 0), (900, 0)]])
        self.assertLess(time.monotonic() - began, 0.6)
        until = time.monotonic() + 2
        while not self.asked("stop") and time.monotonic() < until:
            time.sleep(0.01)
        self.assertEqual(self.asked("stop"), [{"do": "stop"}])

    def test_the_owners_hand_is_told_as_their_own_and_is_no_stop(self):
        link = self.link(stroke={"ok": False, "kind": "stopped", "error": "The work was stopped."})
        with self.assertRaises(Refused) as caught:
            link.stroke([[(0, 0), (900, 0)]])
        self.assertEqual(caught.exception.kind, "stopped")

    def test_a_snap_tells_the_part_that_was_really_taken(self):
        link = self.link(snap={"snap": 3, "box": [0, 5, 60, 40], "grid": [2, 1], "busy": packed(0, 255), "mean": packed(255, 255, 255, 1, 2, 3)})
        snap = link.snap((-20.2, 5, 80, 40), grid=(2, 1))
        self.assertEqual(self.asked("snap")[0]["box"], [-20, 5, 80, 40])
        self.assertEqual((snap.number, snap.box, snap.grid), (3, (0, 5, 60, 40), (2, 1)))
        self.assertEqual((list(snap.busy), list(snap.mean)), ([0, 255], [255, 255, 255, 1, 2, 3]))

    def test_what_changed(self):
        link = self.link(snap={"snap": 4, "box": [0, 0, 60, 40], "grid": [2, 1], "busy": packed(0, 0), "mean": packed(*[255] * 6)},
                         differ={"box": [10, 11, 12, 13], "share": 0.065, "points": "101", "cells": packed(17, 0)})
        change = link.differ(link.snap((0, 0, 60, 40)), [(10, 11), (50.4, 3), (21, 23)], near=6)
        [asked] = self.asked("differ")
        self.assertEqual((asked["snap"], asked["points"], asked["near"]), (4, [[10, 11], [50, 3], [21, 23]], 6))
        self.assertEqual((change.box, change.share, change.points, list(change.cells)), ((10, 11, 12, 13), 0.065, (True, False, True), [17, 0]))

    def test_nothing_changed(self):
        link = self.link(snap={"snap": 4, "box": [0, 0, 60, 40], "grid": [2, 1]},
                         differ={"box": None, "share": 0, "points": "", "cells": packed(0, 0)})
        change = link.differ(link.snap((0, 0, 60, 40)))
        self.assertEqual((change.box, change.share, change.points, list(change.cells)), (None, 0.0, (), [0, 0]))


if __name__ == "__main__":
    unittest.main()

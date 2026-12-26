"""The button of a headset: what its helper tells, and what happens when it ends. Needs no headset and makes no sound."""
from pathlib import Path
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from air import headset, store

TELLS = """
import json, sys
print(json.dumps({"charge": True}), flush=True)
print("no JSON", flush=True)
for press, microphone in (("previous", "{mic}"), ("next", "{mic}"), ("previous", "")):
    print(json.dumps({"press": press, "microphone": microphone}), flush=True)
sys.stdin.read()
"""


class Headsets(unittest.TestCase):
    def begin(self, code):
        self.presses, self.notes = [], []
        one = headset.Headset(None, "previous", self.presses.append, self.notes.append, [sys.executable, "-c", code])
        self.addCleanup(one.close)
        return one

    def until(self, true):
        end = time.monotonic() + 10
        while not true():
            self.assertLess(time.monotonic(), end, "it did not happen")
            time.sleep(0.01)

    def test_only_its_own_button_counts(self):
        one = self.begin(TELLS)
        self.until(lambda: len(self.presses) == 2)
        self.assertEqual((self.presses, one.charge, self.notes), (["{mic}", ""], True, []))
        one.close()
        one.thread.join(5)
        self.assertEqual((one.thread.is_alive(), one.process.poll(), self.notes), (False, 0, []))

    def test_what_plays_can_rest(self):
        one = self.begin("import json, sys\nfor line in sys.stdin: print(json.dumps({'press': 'previous', 'microphone': line.strip()}), flush=True)")
        self.until(lambda: one.process)
        one.rest(True)
        one.rest(False)
        self.until(lambda: self.presses == ["rest", "go on"])
        one.close()
        one.thread.join(5)
        one.rest(True)                          # it has ended, and nothing happens

    def test_a_helper_that_keeps_ending_is_told_once(self):
        with mock.patch.object(headset, "REST", 0.01):
            one = self.begin("")
            one.thread.join(10)
        self.assertEqual(len(self.notes), 1)

    def test_a_helper_that_cannot_start(self):
        notes = []
        one = headset.Headset(None, "previous", print, notes.append, ["no-such-program-of-air"])
        one.thread.join(5)
        self.assertEqual(len(notes), 1)

    def test_the_setting(self):
        self.assertEqual(store.DEFAULTS["headset"], "", "nobody loses the buttons of their headset without wanting it")
        self.assertTrue(store.fits("headset", "previous") and store.fits("headset", ""))
        self.assertFalse(store.fits("headset", "volume"))

    @unittest.skipUnless(sys.platform == "win32", "the helper is a program for Windows")
    def test_the_helper_can_be_made_here(self):
        import tempfile
        from air.desktop import windows
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            self.assertTrue(windows.headset(folder).exists())


if __name__ == "__main__":
    unittest.main()

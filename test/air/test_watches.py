"""“Tell me when …”: the conditions. The clock, the programs, the battery and the pages are made up, and nothing waits."""
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from pretend import Pretend
from air.owner import Silent
from air.quick import Quick
from air.remind import Remind
from air.speech import Speech
from air.store import Store
from air.watches import WebPage


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name) / "Downloads"
        self.folder.mkdir()
        self.stamp, self.level, self.programs = datetime(2026, 12, 24, 10, 15).timestamp(), (63, True), {7: ("render", 1, 0.0), 8: ("notes", 1, 0.0)}
        self.owner, store = Silent(lambda *_: "yes"), Store(pathlib.Path(folder.name) / "home")
        self.desk = Pretend()
        self.quick = Quick(self.owner, store, lambda: self.desk)
        self.remind = self.quick.remind = Remind(self.owner, store, self.quick.ring, lambda: self.desk, lambda: self.level, clock=lambda: self.stamp,
                                                 programs=lambda: self.programs)
        self.remind.watcher.folder = lambda name: self.folder
        self.remind.bell._run = lambda: None
        self.said = 0

    def wait(self, kind, lang="en", **groups):
        """As core/abilities.py asks for it. Gives the sentence for the owner."""
        good, text = self.remind.watcher.begin(kind, groups, Speech(lang=lang))
        if good:
            self.remind.bell.begin()
        return text

    def later(self, seconds=3):
        """What is told after so many seconds."""
        self.stamp += seconds
        self.remind.watches.look()
        new, self.said = self.owner.texts("note")[self.said:], len(self.owner.texts("note"))
        return new

    def file(self, name, text="x"):
        (self.folder / name).write_text(text, encoding="utf-8")


class Conditions(Base):
    def test_a_download(self):
        self.file("old.zip")
        self.file("film.mp4.crdownload")
        self.assertIn("until 14:15", self.wait("download"))
        self.file("film.mp4.crdownload", "more")
        self.assertEqual(self.later(), [])
        (self.folder / "film.mp4.crdownload").rename(self.folder / "film.mp4")
        self.assertEqual(self.later() + self.later(), ["The download is finished: film.mp4."])
        self.assertEqual(self.quick.timers, [])

    def test_a_download_that_is_cancelled_is_not_called_finished(self):
        self.file("film.mp4.crdownload")
        self.wait("download", "es")
        (self.folder / "film.mp4.crdownload").unlink()
        told = self.later() + self.later()
        self.assertEqual(len(told), 1)
        self.assertIn("Se canceló o falló", told[0])

    def test_a_file(self):
        self.assertIn("report.pdf", self.wait("file", name="report.pdf", folder="downloads"))
        self.file("other.pdf")
        self.assertEqual(self.later(), [])
        self.file("report.pdf", "half")
        self.assertEqual(self.later(), [])
        self.file("report.pdf", "half and the rest")
        self.assertEqual(self.later(), [])                      # it still grows
        self.assertEqual(self.later(), ["“report.pdf” is in “Downloads” now."])
        self.assertIn("already", self.wait("file", name="report.pdf", folder="downloads"))

    def test_the_battery(self):
        self.wait("battery", over="100")
        self.level = (99, True)
        self.assertEqual(self.later(30), [])
        self.level = (100, True)
        self.assertEqual(self.later(30), ["The battery is at 100 %."])
        self.wait("battery", "es", under="20")
        self.level = (20, False)
        self.assertEqual(self.later(30), ["La batería está al 20 %."])

    def test_a_program_closes(self):
        self.assertIn("notes", self.wait("program", name="notes", shut="1").lower())
        self.assertEqual(self.later(), [])
        del self.programs[8]
        self.assertIn("has closed", self.later(5)[0])

    def test_a_program_that_rests_after_its_work_may_be_done(self):
        self.wait("program", name="render")
        test, seconds = self.remind.watches.items[0].test, [0.0]
        test.clock, spent = (lambda: seconds[0]), 0.0
        told = []
        for busy in [1] * 10 + [0] * 200:
            seconds[0] += 3
            spent += 3 * busy
            self.programs = {7: ("render", 1, spent)}
            told += self.later(5)
        self.assertEqual(len(told), 1)
        self.assertIn("may be finished", told[0])               # and not more than that

    def test_a_page(self):
        text = ["Match 12:00\nHome 0 Away 0"]
        page = WebPage(lambda: text[0], "example.com", Speech(lang="en"))
        page.begin(text[0])
        self.assertEqual(page.judge("Match 12:01\nHome 0 Away 0"), "")
        self.assertEqual(page.judge("Match 12:02\nHome 0 Away 0"), "")              # a clock that runs is no news
        self.assertIn("Home 1 Away 0", page.judge("Match 12:03\nHome 1 Away 0"))

    def test_a_slow_page_does_not_stop_the_others(self):
        go = threading.Event()
        page = WebPage(lambda: go.wait(5) and "tickets: sold out", "example.com", Speech(lang="en"), says="sold out")
        self.assertEqual(page(), "")
        go.set()
        end = time.monotonic() + 5
        while page.busy and time.monotonic() < end:
            time.sleep(0.005)
        self.assertIn("sold out", page())


class Limits(Base):
    def test_the_time_is_limited(self):
        self.wait("download")
        self.assertEqual(self.later(3 * 3600), [])
        note, = self.later(3600)
        self.assertRegex(note, "4 hours.*did not happen")
        self.assertEqual(self.remind.watches.items, [])

    def test_a_condition_that_cannot_be_seen_ends(self):
        self.wait("battery", over="100")
        self.level = None
        told = [note for _ in range(6) for note in self.later(30)]
        self.assertEqual(len(told), 1)
        self.assertIn("no longer see", told[0])

    def test_only_a_few_at_once(self):
        for percent in (70, 75, 80, 85, 90):
            self.wait("battery", over=str(percent))
        self.assertIn("already", self.wait("battery", over="100"))
        self.assertEqual(len(self.quick.timers), 5)

    def test_a_page_is_read_only_after_a_yes(self):
        self.owner.answers = lambda *_: "no"
        reads = []
        self.remind.watcher.online, self.remind.watcher.fetch = lambda: "ask", lambda address: reads.append(address) or "text"
        self.wait("page", page="https://example.com")
        self.assertEqual((reads, self.remind.watches.items, len(self.owner.asked)), ([], [], 1))


if __name__ == "__main__":
    unittest.main()

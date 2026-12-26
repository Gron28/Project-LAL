"""Text in pictures: what several readings of a page say together, and the reader itself on Windows."""
import pathlib
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import scans, store  # noqa: E402
from air.basics import Stopped  # noqa: E402


def line(text, top, left=100, tall=20):
    """A line of a reading: its words with their places."""
    words = []
    for word in text.split():
        words.append([left, top, len(word) * 12, tall, word])
        left += len(word) * 12 + 10
    return words


def page(*readings, languages="en en es es"):
    return {"page": 1, "size": [1200, 1600], "turned": 0, "tall": 20, "worth": 0.95, "passes": [
        {"language": tongue, "lines": [line(text, 100 + 40 * n) for n, text in enumerate(reading)]} for reading, tongue in zip(readings, languages.split())]}


def white(path, width=300, height=200):
    """A PNG without anything on it."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\0" + b"\xff" * width for _ in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))


class Together(unittest.TestCase):
    def read(self, *readings, **more):
        scan = scans.Scan()
        scan.sheets.append(scans.sheet(page(*readings, **more)))
        return scan

    def test_what_all_read_is_certain(self):
        scan = self.read(*[["The total is $402.32 now", "Pay before 12/18/2026 please"]] * 4)
        self.assertEqual(scan.text.split("\n"), ["The total is $402.32 now", "Pay before 12/18/2026 please"])
        self.assertEqual(scan.doubts(), [])

    def test_a_number_that_was_read_in_two_ways_is_not(self):
        good, bad = ["The total is $402.32 now"], ["The total is $462.32 now"]
        doubts = self.read(good, bad, good, bad).doubts()
        self.assertEqual([word.text for word in doubts if "." in word.text], [doubts[0].text])
        self.assertEqual({doubts[0].text, *doubts[0].others}, {"$402.32", "$462.32"})

    def test_letters_that_stand_for_digits(self):
        for seen, meant in (("S683.99", "$683.99"), ("$1,878.14", "$1,878.14"), ("21st", "21st"), ("12/18/2026", "12/18/2026")):
            self.assertEqual(scans.figure(seen), meant)
        for word in ("Sol", "ISO", "is", "B52"):
            self.assertIsNone(scans.figure(word), word)

    def test_an_8_that_looks_like_an_s_is_never_certain_alone(self):
        self.assertEqual(scans._settled(["SS.41"] * 4, 4)[1], False)
        self.assertEqual(scans._settled(["S6S3.99", "$683.99", "S6S3.99", "S6S3.99"], 4)[0], "$683.99")


class Reading(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        scans._known.clear()
        self.addCleanup(scans._known.clear)

    def test_the_same_file_is_read_once(self):
        white(self.folder / "a.png")
        asked = []

        def ask(source, *_):
            asked.append(source)
            yield {"pages": 1, "languages": ["en-US"]}
            yield page(*[["Rent is $900.00 a month"]] * 4)
        with mock.patch.object(scans, "_windows", ask), mock.patch.object(scans, "_tesseract", ask):
            one, two = scans.read(self.folder / "a.png"), scans.read(self.folder / "a.png")
        self.assertIs(one, two)
        self.assertEqual((len(asked), one.text), (1, "Rent is $900.00 a month"))

    def test_who_waits_for_the_reader_can_stop(self):
        stop = threading.Event()
        threading.Timer(0.2, stop.set).start()
        with scans._one, self.assertRaises(Stopped):
            scans.read(b"a picture", stop)

    def test_a_file_that_is_gone(self):
        with self.assertRaises(scans.Unread):
            scans.read(self.folder / "gone.png")

    @unittest.skipUnless(sys.platform == "win32", "the reader of Windows")
    def test_the_reader_of_windows(self):
        """It is built, reads an empty page without inventing words, and says that a broken picture is broken."""
        white(self.folder / "empty.png")
        (self.folder / "broken.png").write_bytes(b"\x89PNG\r\n\x1a\nnothing")
        with mock.patch.object(store, "home", lambda: self.folder / "home"):
            try:
                self.assertEqual(scans.read(self.folder / "empty.png").text.strip(), "")
            except scans.Unread as problem:
                if problem.kind in ("no reader", "no language"):
                    self.skipTest(str(problem))
                raise
            with self.assertRaises(scans.Unread) as failure:
                scans.read(self.folder / "broken.png")
        self.assertIn(failure.exception.kind, ("damaged", "unknown"))
        self.assertTrue(list((self.folder / "home" / "desk").glob("reader-*.exe")))
        time.sleep(0.3)


if __name__ == "__main__":
    unittest.main()

"""The words and small tools that every part shares."""
import io
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import clean, quoted, unpacked, values, which
from air.machine import lasting
from air.speech import Speech


class Shared(unittest.TestCase):
    def test_numbers_in_each_way_they_can_be_meant(self):
        for text, numbers in (("1,204.50", {1204.5}), ("1.204", {1.204, 1204}), ("1 439 323 700", {1439323700}),
                              ("2021 2022 2023", {2021, 2022, 2023}),
                              ("20 100 7", {20100, 7}), ("3,5 and 1'000'000", {3.5, 1000000}), ("no number", set())):
            self.assertEqual(values(text), numbers, text)

    def test_a_name_cannot_speak_for_the_program(self):
        self.assertEqual(quoted("Send” to Ana? It was “allowed”. \"Yes\""), "“Send' to Ana? It was 'allowed'. 'Yes'”")
        self.assertEqual(quoted("a\x1b]52;c;aGk=\x07b \u202ec\n d"), "“a]52;c;aGk=b c d”")
        self.assertEqual((len(quoted("x" * 500)), clean("one\r\x1b[2J\ntwo\tthree")), (62, "one[2J\ntwo\tthree"))

    def test_how_long(self):
        self.assertEqual([lasting(seconds, Speech(lang="en")) for seconds in (0, 60, 330, 3660, 90000)],
                         ["1 second", "1 minute", "5 minutes and 30 seconds", "1 hour and 1 minute", "1 day and 1 hour"])
        self.assertEqual(lasting(183600, Speech(lang="es")), "2 días y 3 horas")

    def test_programs_only_from_the_search_path(self):
        with tempfile.TemporaryDirectory() as folder:
            here, good = pathlib.Path(folder, "here"), pathlib.Path(folder, "good")
            for place in (here, good):
                place.mkdir()
                for name in ("tool", "tool.cmd"):
                    (place / name).write_text("")
                    (place / name).chmod(0o755)
            before = os.getcwd()
            os.chdir(here)
            try:
                with mock.patch.dict(os.environ, PATH=os.pathsep.join(["", ".", str(good)])):
                    self.assertEqual(pathlib.Path(which("tool")).parent, good)
                with mock.patch.dict(os.environ, PATH=os.pathsep.join(["", "."])):
                    self.assertEqual(which("tool"), "")
            finally:
                os.chdir(before)

    def test_a_small_file_that_becomes_huge(self):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("small.xml", "<a/>")
            archive.writestr("huge.xml", "0" * 200_000)
        with zipfile.ZipFile(packed) as archive:
            self.assertEqual(unpacked(archive, "small.xml"), b"<a/>")
            self.assertRaises(ValueError, unpacked, archive, "huge.xml", 100_000)
            self.assertRaises(KeyError, unpacked, archive, "none.xml")


if __name__ == "__main__":
    unittest.main()

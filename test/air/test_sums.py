"""Numbers in words, as they are needed to follow the voice in a text."""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.sums import IN_WORDS, worth                                # noqa: E402


class InWords(unittest.TestCase):
    def test_numbers(self):
        for text, value in (("twenty-five", 25), ("ciento veinte", 120), ("two thousand and ten", 2010), ("mil doscientos", 1200), ("seven", 7),
                            ("two hundred and fifty", 250), ("treinta y tres", 33), ("three million", 3_000_000)):
            with self.subTest(text):
                self.assertTrue(re.fullmatch(IN_WORDS, text))
                self.assertEqual(worth(text), value)

    def test_other_words(self):
        for text in ("someone", "often", "tenor", "a hundredth"):
            with self.subTest(text):
                self.assertIsNone(re.search(IN_WORDS, text))


if __name__ == "__main__":
    unittest.main()

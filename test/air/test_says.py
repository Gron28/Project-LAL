"""How a sentence is put when it is spoken."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from air.says import aloud  # noqa: E402


class Voice(unittest.TestCase):
    def test_it_speaks_as_people_do(self):
        self.assertEqual(aloud("I do not know what it is. You cannot see it. It is a tree."), "I don't know what it is. You can't see it. It's a tree.")
        self.assertEqual(aloud("She wrote “I do not know”."), "She wrote “I do not know”.")
        self.assertEqual(aloud("Todavía no sé.", "es"), "Todavía no sé.")


if __name__ == "__main__":
    unittest.main()

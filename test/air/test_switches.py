"""The switches of the computer, played by a table: no test may change the volume or the lights of whoever runs it."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.speech import Speech                                       # noqa: E402
from air.switches import NAMES, Switch, Switches                    # noqa: E402


def pretend_switches(**state):
    """(switches, their state). `broken` holds names that do not move; None means that this computer has none."""
    now = {"volume": 30, "mute": False, "brightness": 60, "dark mode": False, "broken": (), **state}

    def put(name):
        return lambda value: None if name in now["broken"] else now.update({name: value})
    return Switches([Switch(name, words, name in ("volume", "brightness"), lambda name=name: now[name], put(name)) for name, words in NAMES.items()],
                    power=lambda what: now.update(power=what)), now


class Switched(unittest.TestCase):
    def do(self, name, value, lang="en", **state):
        """(what is told, the state afterwards)"""
        switches, now = pretend_switches(**state)
        return switches.do(switches.find(name), value, Speech(lang=lang)), now

    def test_it_says_what_is_true_afterwards(self):
        act, now = self.do("volume", "45")
        self.assertEqual((act.ok, now["volume"]), (True, 45))
        self.assertIn("45 %", act.text)
        act, now = self.do("volume", "45", broken=("volume",))
        self.assertFalse(act.ok)
        self.assertIn("still says 30 %", act.text)

    def test_more_and_less(self):
        for name, value, before, after in (("brightness", "+20", 95, 100), ("volume", "-30", 20, 0), ("volume", "50 %", 30, 50), ("volume", "max", 30, 100),
                                           ("brightness", "85 %", 60, 85), ("dark mode", "on", False, True), ("dark mode", "off", True, False)):
            with self.subTest(name=name, value=value):
                self.assertEqual(self.do(name, value, **{name: before})[1][name], after)

    def test_louder_ends_the_silence(self):
        self.assertEqual(self.do("volume", "+10", mute=True)[1], {"volume": 40, "mute": False, "brightness": 60, "dark mode": False, "broken": ()})
        self.assertTrue(self.do("volume", "-10", mute=True)[1]["mute"])

    def test_a_computer_without_it(self):
        switches, _ = pretend_switches(brightness=None)
        self.assertIsNone(switches.find("brightness"))
        self.assertEqual(switches.find("modo oscuro").name, "dark mode")
        self.assertIsNone(switches.find("the lights"))


if __name__ == "__main__":
    unittest.main()

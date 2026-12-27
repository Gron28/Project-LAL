"""What Air itself writes over the screen: the card of a reminder and the small line. On a pretend desktop."""
import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from pretend import Pretend, Settings
from air.desktop.port import Refused
from air.guide import Guide
from air.speech import Speech


class Staying(unittest.TestCase):
    def setUp(self):
        self.desk = Pretend(Settings)
        self.guide = Guide(self.desk)
        self.addCleanup(self.guide.wipe, "reminder")

    def reminded(self):
        return [shape["text"] for shape in self.desk.drawn.get("reminder", ()) if shape["kind"] == "text"]

    def test_a_reminder_is_large_and_stays(self):
        """A small note in a corner is easily missed."""
        say = Speech(lang="en")
        self.assertTrue(self.guide.remind("Reminder: Drink water", say))
        label, what, button = self.reminded()
        self.assertRegex(label, r"^Reminder · \d\d:\d\d$")
        self.assertEqual((what, button), ("Drink water", "OK"))
        drawn, screen = self.desk.drawn["reminder"], self.guide.screen()
        scale, (left, top, wide, tall) = screen.get("scale") or 1, screen["box"]
        self.assertGreaterEqual(next(shape["size"] for shape in drawn if shape.get("text") == "Drink water"), 36 * scale)
        press, = (shape for shape in drawn if shape.get("close"))
        self.assertGreater(press["w"] * press["h"], 100 * 50 * scale ** 2)
        card = max((shape for shape in drawn if shape["kind"] == "box" and shape.get("line")), key=lambda shape: shape["w"])
        self.assertAlmostEqual(card["x"] + card["w"] / 2, left + wide / 2, delta=2)
        self.assertTrue(top < card["y"] and card["y"] + card["h"] < top + tall * 0.7)
        self.guide.pill("Reading the page", "hint")
        self.guide.wipe()
        self.assertEqual((self.guide.shown, list(self.desk.drawn)), ({"reminder"}, ["reminder"]), "whatever else is cleared, nobody has seen it yet")
        self.guide.remind("Reminder: Call Ana\nReminder: Take the bread out", say)
        self.assertEqual([text for text in self.reminded() if "·" not in text], ["Drink water", "Call Ana", "Take the bread out", "OK"])
        self.guide.wipe("reminder")
        self.assertEqual((self.guide.shown, self.desk.drawn, self.guide.due), (set(), {}, []))
        time.sleep(0.6)
        self.assertEqual(self.desk.drawn, {}, "and it does not come back while it still called")
        self.guide.remind("Recordatorio: Tomar agua", Speech(lang="es"))
        self.assertEqual(self.reminded()[1], "Tomar agua")
        self.guide.remind("Reminder: " + "a very long thing to do " * 40, say)
        self.assertLess(max(shape["y"] + shape.get("h", 0) for shape in self.desk.drawn["reminder"] if shape["kind"] == "box"), top + tall)

    def test_the_small_line(self):
        self.guide.pill("Reading the page", "hint")
        self.assertEqual([shape["text"] for shape in self.desk.drawn["hint"] if shape["kind"] == "text"], ["Reading the page"])
        self.assertEqual(self.guide.shown, set(), "it goes by itself, so nobody has to wait for it")

    def test_where_nothing_can_be_drawn(self):
        def refuse(*_):
            raise Refused("The screen is locked.", "locked")
        self.desk.draw = refuse
        self.guide.pill("Reading the page")
        self.assertFalse(self.guide.remind("Reminder: Drink water", Speech(lang="en")))
        self.desk.able = frozenset(self.desk.able) - {"draw"}
        self.assertFalse(self.guide.remind("Reminder: Drink water", Speech(lang="en")))


if __name__ == "__main__":
    unittest.main()

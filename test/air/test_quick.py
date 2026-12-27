"""What needs no model once it is clear what is meant: a reminder that rings, and the power. Nothing here locks or stops a real computer."""
from datetime import datetime, timedelta
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from pretend import Pretend
from air import reminders
from air.basics import Stopped, Trouble
from air.guide import Guide
from air.owner import Silent
from air.quick import Quick
from air.speech import Speech
from air.store import Store
from air.switches import Switches


class Quickly(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.owner, self.desk, self.power, self.guide = Silent(), Pretend(), [], None
        self.quick = Quick(self.owner, Store(folder.name), lambda: self.desk, lambda: self.guide, Switches([], self.power.append))
        self.addCleanup(self.quick.close)

    def rings_soon(self, what):
        """As core/abilities.py sets it. The real clock and the real thread wait for it here."""
        item = self.quick.remind.list.add(what, datetime.now() + timedelta(seconds=0.05))
        self.quick.remind.bell.own.add(item.number)
        self.quick.remind.bell.begin()

    def test_a_reminder_rings(self):
        self.rings_soon("tea")
        self.assertEqual([what for _, what, _ in self.quick.timers], ["tea"])
        time.sleep(0.4)
        self.assertEqual((self.owner.texts("note"), self.quick.timers), (["Reminder: tea"], []))

    def test_it_stands_on_the_screen(self):
        self.guide = Guide(self.desk)
        self.addCleanup(self.guide.wipe, "reminder")
        self.rings_soon("tea")
        time.sleep(0.4)
        self.assertIn("tea", [shape.get("text") for shape in self.desk.drawn["reminder"]])

    def test_the_next_one_rings_when_the_screen_refuses(self):
        """After a call was ended, or when something is wrong with the card. Both are on the list before, as in the evening for the morning."""
        for refuses in (Stopped(), Trouble("no screen"), ValueError("a mistake in the program")):
            with (self.subTest(refuses=refuses), mock.patch.object(threading, "excepthook") as written,
                  mock.patch.object(reminders, "AFTER", 0.05)):
                owner = Silent()
                quick = Quick(owner, Store(tempfile.mkdtemp(dir=self.folder)), lambda: self.desk, lambda: self.guide, Switches([], self.power.append))
                self.addCleanup(quick.close)
                self.guide = mock.Mock()
                self.guide.remind.side_effect = refuses
                for what, seconds in (("tea", 0.05), ("coffee", 0.4)):
                    quick.remind.bell.own.add(quick.remind.list.add(what, datetime.now() + timedelta(seconds=seconds)).number)
                quick.remind.bell.begin()
                time.sleep(0.9)
                self.assertEqual((owner.texts("note"), quick.timers), (["Reminder: tea", "Reminder: coffee"], []))
                self.assertEqual(written.call_count, isinstance(refuses, ValueError), "a mistake of the program is written down once")

    def test_it_leaves_the_list_after_it_was_told(self):
        waiting = []                # a single command ends as soon as the list is empty
        self.owner.tell = lambda *_, **__: waiting.append(len(self.quick.timers))
        self.rings_soon("tea")
        time.sleep(0.4)
        self.assertEqual((waiting, self.quick.timers), ([1], []))

    def test_the_power_needs_a_yes(self):
        say = Speech(lang="en")
        for value in ("off", "restart", "log out"):
            self.assertEqual(self.quick.wished("power", value, say).outcome, "declined")
        self.assertEqual((len(self.owner.asked), self.power), (3, []))
        self.owner.answers = ["yes"]
        self.assertEqual((self.quick.wished("power", "off", say).outcome, self.power), ("done", ["off"]))
        self.quick.wished("power", "lock", say)         # nothing is lost by locking
        self.assertEqual((len(self.owner.asked), self.power), (4, ["off", "lock"]))


if __name__ == "__main__":
    unittest.main()

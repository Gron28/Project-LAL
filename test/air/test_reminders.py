"""Reminders: the list on the disk, what was missed, and the entry in the system. The clock is one of these tests, nothing
waits, and nothing is registered anywhere."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock
from xml.etree import ElementTree

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
from pretend import Pretend
from air.dates import Again
from air.owner import Silent
from air.quick import Quick
from air.remind import Remind
from air.reminders import Reminders
from air.speech import Speech
from air.store import Store
from air.wakeup import Wakeup

NOW = datetime(2026, 12, 24, 10, 15)            # a Thursday
FIVE = 2026, 12, 24, 17


class Clock:
    def __init__(self, when=NOW):
        self.set(when)

    def set(self, when):
        self.stamp = when.timestamp()

    def __call__(self):
        return self.stamp


class Entry(Wakeup):
    """The system with its entry, as a list of what it was told."""

    def __init__(self, good=True, system="win32", folder=None):
        self.orders, self.good = [], good
        super().__init__(lambda: ["C:/LAL Air/python.exe", "start.py", "call"], system, self.note, folder)

    def able(self):
        return True

    def note(self, arguments):
        self.orders.append(arguments)
        return self.good, "" if self.good else "access is denied"


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.clock = pathlib.Path(folder.name), Clock()
        self.start()

    def start(self, answers=(), wakeup=None):
        """A new LAL Air on the same folder, as after a restart."""
        self.owner, self.desk = Silent(answers), Pretend()
        self.quick = Quick(self.owner, Store(self.home), lambda: self.desk)
        self.quick.remind = self.remind = Remind(self.owner, Store(self.home), self.quick.ring, lambda: self.desk, lambda: (63, False), wakeup,
                                                 self.clock,
                                                 programs=dict)
        self.quick.remind.bell._run = lambda: None          # these tests look at the clock themselves
        self.list = self.remind.list

    def set(self, what, *when, again=None, lang="en"):
        """As core/abilities.py does it. Gives the sentence that says what has to be so that it is told."""
        say, first = Speech(lang=lang), datetime(*when)
        item = self.list.add(what, first, again, (first.hour, first.minute) if again else (), lang)
        self.remind.bell.own.add(item.number)
        return self.remind._kept(item, say)

    def at(self, *when):
        self.clock.set(datetime(*when))
        self.remind.bell.look()
        return self.owner.texts("note")

    def times(self):
        return [(item.what, f"{item.when:%m-%d %H:%M}") for item in self.list.all()]


class Told(Base):
    def test_what_is_told_when_it_is_set(self):
        self.assertEqual(self.set("call Ana", *FIVE), "LAL Air has to be open then.")
        self.assertEqual(self.set("llamar a Ana", *FIVE, lang="es"), "LAL Air tiene que estar abierto en ese momento.")

    def test_in_time_and_once(self):
        self.set("call Ana", *FIVE)
        self.assertEqual(self.at(2026, 12, 24, 16, 59, 59), [])
        self.assertEqual(self.at(2026, 12, 24, 17, 0), ["Reminder: call Ana"])
        self.assertEqual((self.at(2026, 12, 24, 17, 1), self.times()), (["Reminder: call Ana"], []))

    def test_after_a_restart(self):
        self.set("call Ana", 2026, 12, 25, 9)
        self.start()
        self.assertEqual(self.quick.timers, [])             # nobody waits here for what was set on another day …
        self.remind.begin()
        self.assertEqual(self.at(2026, 12, 25, 9, 0), ["Reminder: call Ana"])

    def test_one_command_does_not_tell_what_another_day_has_set(self):
        self.set("call Ana", 2026, 12, 24, 11)
        self.start()
        self.assertEqual((self.at(2026, 12, 24, 12, 0), self.times()), ([], [("call Ana", "12-24 11:00")]))

    def test_what_was_missed_is_told_at_the_next_start(self):
        self.set("call Ana", *FIVE)
        self.set("tomar la pastilla", 2026, 12, 25, 8, again=Again("day"), lang="es")
        self.start()
        self.clock.set(datetime(2026, 12, 27, 12, 0))
        self.remind.begin()
        self.remind.bell.look()
        note, = self.owner.texts("note")
        self.assertIn("call Ana", note)
        self.assertIn("3", note.split("\n")[1])
        self.assertIn("tomar la pastilla", note)
        self.assertEqual(self.times(), [("tomar la pastilla", "12-28 08:00")])

    def test_after_a_sleep_of_the_computer(self):
        self.remind.begin()
        self.set("call Ana", *FIVE)
        note, = self.at(2026, 12, 24, 22, 30)
        self.assertRegex(note, "Missed.*17:00.*call Ana")

    def test_the_clock_is_set_back(self):
        self.set("take the pills", 2026, 12, 25, 8, again=Again("day"))
        self.at(2027, 3, 1, 8, 0)                           # a wrong date for a while
        self.assertEqual(self.times(), [("take the pills", "03-02 08:00")])
        self.at(2026, 12, 25, 7, 0)
        self.assertEqual(self.times(), [("take the pills", "12-25 08:00")])
        self.assertEqual(len(self.at(2026, 12, 25, 8, 0)), 2)

    def test_what_comes_again_keeps_its_hour(self):
        self.set("water the plants", 2026, 12, 25, 8, again=Again("week", days=(4,)))
        for week in range(3):
            self.at(2026, 12, 25, 8, 0) if not week else self.at(2027, 1, 7 * week - 6, 8, 0)
            self.assertEqual(self.times(), [("water the plants", f"01-{7 * week + 1:02} 08:00")])

    def test_two_programs_tell_it_once(self):
        self.set("call Ana", *FIVE)
        other = Reminders(self.home, self.clock)
        self.clock.set(datetime(2026, 12, 24, 17, 0))
        self.assertEqual(len(other.due()), 1)
        with mock.patch("air.reminders.os.getpid", return_value=os.getpid() + 1), mock.patch("air.reminders.running", return_value=True):
            self.assertEqual(self.list.due(), [])           # the other one tells it right now
        with mock.patch("air.reminders.os.getpid", return_value=os.getpid() + 1), mock.patch("air.reminders.running", return_value=False):
            self.assertEqual(len(self.list.due()), 1)       # the other one died before it could

    def test_a_damaged_file_is_kept_and_told(self):
        (self.home / "reminders.json").write_text('{"reminders": [{"numb', encoding="utf-8")
        self.remind.begin()
        kept, = self.home.glob("reminders-damaged-*.json")
        self.assertIn(kept.name, self.owner.texts("note")[0])
        self.set("call Ana", 2026, 12, 25, 9)
        self.assertEqual(self.times(), [("call Ana", "12-25 09:00")])

    def test_nothing_is_promised_when_it_cannot_be_written(self):
        with mock.patch("air.reminders.write_safely", side_effect=OSError(28, "No space left")), self.assertRaisesRegex(Exception, "No space left"):
            self.set("call Ana", 2026, 12, 25, 9)
        self.assertEqual(self.times(), [])

    def test_the_file_can_be_read_by_people(self):
        self.set("sacar la basura de mamá", 2026, 12, 28, 8, again=Again("week", days=(0,)), lang="es")
        saved = json.loads((self.home / "reminders.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["reminders"][0]["what"], saved["reminders"][0]["at"]), ("sacar la basura de mamá", "2026-12-28T08:00:00"))


class Started(Base):
    """The entry that lets the system start LAL Air."""

    def test_the_owner_is_asked_once(self):
        self.start(lambda *_: "yes", entry := Entry())
        for day in (25, 28):
            self.assertIn("computer has to be on", self.set("call Ana", 2026, 12, day, 9))
        self.assertEqual(len(self.owner.asked), 1)
        self.assertEqual([order[:2] for order in entry.orders], [["schtasks", "/Create"]] * 2)
        self.list.drop({item.number for item in self.list.all()})
        self.remind.wake()
        self.assertEqual(entry.orders[-1][:2], ["schtasks", "/Delete"])

    def test_a_no_holds(self):
        self.start((), entry := Entry())
        for day in (25, 28):
            self.assertIn("LAL Air has to be open", self.set("call Ana", 2026, 12, day, 9))
        self.assertEqual((len(self.owner.asked), entry.orders), (1, []))

    def test_a_refusal_of_the_system_is_told(self):
        self.start(lambda *_: "yes", Entry(good=False))
        text = self.set("call Ana", 2026, 12, 25, 9)
        self.assertIn("LAL Air has to be open", text)
        self.assertIn("access is denied", text)

    def test_another_folder_never_gets_an_entry(self):
        self.assertFalse(self.remind.may_wake)
        self.set("call Ana", 2026, 12, 25, 9)
        self.assertEqual(self.owner.asked, [])

    def test_the_task(self):
        self.set("call Ana", 2026, 12, 25, 9)
        self.set("drink", 2026, 12, 24, 12, again=Again("minute", 120, since="2026-12-24T12:00:00"))
        for what, first, again in (("run", (2026, 12, 25, 8), Again("week", days=(0, 4))), ("pay", (2027, 1, 5, 10), Again("month", number=5)),
                                   ("stretch", (2026, 12, 25, 7), Again("day")), ("call", (2027, 5, 5, 9), Again("year", number=5, month=5))):
            self.set(what, *first, again=again)
        space = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"
        task = ElementTree.fromstring(Entry().task(self.list.all()).encode("utf-16"))
        self.assertEqual(sorted(part.tag.removeprefix(space) for part in task.find(space + "Triggers")),
                         ["CalendarTrigger"] * 4 + ["TimeTrigger"] * 2)
        self.assertEqual([day.tag.removeprefix(space) for day in task.iter(space + "DaysOfWeek") for day in day], ["Monday", "Friday"])
        self.assertEqual((task.find(f".//{space}Arguments").text, task.find(f".//{space}RunLevel").text), ("start.py call", "LeastPrivilege"))
        self.assertNotIn("call Ana", ElementTree.tostring(task, "unicode"))         # what it is about stays in the list

    def test_the_timer_of_linux(self):
        entry = Entry(system="linux", folder=self.home)
        self.set("run", 2026, 12, 28, 8, again=Again("week", days=(0,)))
        self.assertEqual(entry.set(self.list.all()), "")
        timer, = (self.home / "systemd" / "user").glob("*.timer")
        self.assertIn("OnCalendar=2026-12-28 08:00:00\nOnCalendar=2027-01-04 08:00:00\n", timer.read_text(encoding="utf-8"))
        self.assertIn("Persistent=true", timer.read_text(encoding="utf-8"))
        entry.set([])
        self.assertEqual(list((self.home / "systemd" / "user").iterdir()), [])


class Dates(unittest.TestCase):
    def test_months_without_that_day(self):
        again, seen, day = Again("month", number=31), [], datetime(2027, 1, 31, 9)
        for _ in range(3):
            day = again.next(day, (9, 0))
            seen.append(f"{day:%m-%d}")
        self.assertEqual(seen, ["02-28", "03-31", "04-30"])


if __name__ == "__main__":
    unittest.main()

"""Work behind the owner's windows, on the pretend desk of the brake: that a covered window is judged by the same brake with the same result, that
nothing goes there past the owner, and that what did not work is told. live_behind.py does it with real windows."""
from dataclasses import replace
import json
import pathlib
import re
import sys
import threading
import types
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[2] / "src"), str(pathlib.Path(__file__).resolve().parent)]
import test_core_conversation                                       # noqa: E402
from core_screen import Screen, click, room, sent                   # noqa: E402
from air.core.behind import BEHIND                                  # noqa: E402
from air.core.brake import Brake                                    # noqa: E402
from air.core.device import Device                                  # noqa: E402
from air.core.kinds import Spot                                     # noqa: E402
from air.core.tools import Toolbox                                  # noqa: E402
from air.desktop.port import Desktop, Refused                       # noqa: E402
from air.guard import Guard                                         # noqa: E402
from air.owner import Silent                                        # noqa: E402

WINDOWS = pathlib.Path(__file__).resolve().parents[2] / "src" / "air" / "desktop" / "windows"
LETTER = (("button", "Send"), ("button", "Delete"), ("button", "Next"), ("field", "Subject"), ("password", "Password"), ("text area", "Notes"))


class Desk(Screen, Desktop):
    """Rooms of which one lies behind the others. `did` is what reached a program; `play` is not there, because nothing here may use a hand."""
    able = frozenset({"look", "act", "behind"})

    def __init__(self, *rooms, **more):
        super().__init__(*rooms, **more)
        self.did, self.number, self.way, self.theirs, self.taken, self.shows, self.refuses, self.then = [], 0, "control", "", False, True, None, None
        self.moves, self.inner = 0, None                # inner: the key of what has the keyboard inside the covered window

    def screens(self):
        return [{"box": (0, 0, 1920, 1080), "scale": 1, "main": True}]

    def room(self, id_):
        return next(one for one in self.rooms if one.window.id == id_)

    def parts(self, id_):
        return [one for one in self.rooms if one.window.id == id_ or one.owner == id_]

    def behind(self, window, longest=0, since=0, change=0.0, most=2.0):
        one, parts = self.room(window), self.parts(window)
        self.number += 1
        changed, self.moves = bool(self.moves and since), 0
        shot = replace(super().shot(longest=longest), panes=[part.pane for part in parts], front=window, size=one.window.box[2:],
                       area=one.window.box)
        return shot, {"number": self.number, "changed": changed, "blank": False, "theirs": self.theirs, "taken": self.taken, "above": False}

    def behind_spot(self, window, x=None, y=None):
        alone = Screen(*self.parts(window), focus=self.inner)
        return alone.spot(x, y) if x is not None or self.inner else Spot(None, self.room(window).pane)

    def behind_act(self, window, pane, what, element=None, at=None, **how):
        if self.then:
            self.then()
        if self.refuses:
            raise self.refuses
        self.did.append((what, element.name if element else "", how))
        if what == "press" and element and element.role in ("field", "text area", "password"):
            return "chosen", False
        self.moves += self.shows
        return self.way, False


class Settings(dict):
    def get(self, name, default=None):
        return "yes" if name == "auto" else super().get(name, default)


class Behind(unittest.TestCase):
    def setUp(self):
        self.work = room("Letter to Ana", *LETTER, app="mail", id="7")
        self.cover = room("My notes", ("document", "Text"), app="notes", id="1", box=(50, 50, 1200, 900))
        self.desk = Desk(self.cover, self.work, focus="1/0")
        self.stop, self.owner = threading.Event(), Silent()
        self.brake = Brake(self.desk, Guard(), self.owner, self.stop, Settings())
        self.brake.clipboard = lambda: ""
        self.brake.begin("write to Ana")
        self.box = Toolbox(Device(self.desk, self.stop), self.brake, self.owner, self.stop)
        self.box.add(BEHIND(self.box))
        self.addCleanup(self.stop.set)

    def call(self, **given):
        self.box.ended = -1e9               # the model has read the answer before; what it writes in one go with a call that fell short is not done
        return self.box.call("behind", given)

    def look(self):
        return self.call(window="7")

    def do(self, *actions, look=True):
        """(name, control or None, more)"""
        if look:
            self.look()
        steps = []
        for name, on, more in actions:
            place = {}
            if on:
                x, y = self.work.find(on).centre
                place = {"coordinate": [x - self.work.window.box[0], y - self.work.window.box[1]]}
            steps.append({"action": name, **place, **more})
        return self.call(window="7", actions=steps)

    def press(self, name, **more):
        return self.do(("left_click", name, more))


class Judged(Behind):
    def test_a_covered_window_is_asked_about_as_one_in_front(self):
        for name in ("Send", "Delete", "Next"):
            with self.subTest(name):
                desk = Screen(self.work, self.cover)
                owner = Silent()
                brake = Brake(desk, Guard(), owner, threading.Event(), Settings())
                brake.clipboard = lambda: ""
                brake.begin("write to Ana")
                front = brake.check(click(self.work.find(name)), desk.shot(), "", "")
                self.owner.asked.clear()
                self.desk.did.clear()
                answer = self.press(name)
                self.assertEqual(self.owner.asked, owner.asked)
                self.assertEqual(answer.ok, front.ok)
                self.assertEqual(bool(self.desk.did), front.ok)
        self.assertEqual([name for _, name, _ in self.desk.did], ["Next"])

    def test_no_and_yes(self):
        for said, times in (("no", 0), ("yes", 1)):
            with self.subTest(said):
                self.setUp()
                self.owner.answers = [said]
                self.press("Send")
                self.assertEqual(len(self.owner.asked), 1)
                self.assertEqual(self.desk.did, [("press", "Send", {"button": "left", "times": 1})] * times)

    def test_the_question_does_not_point_at_what_nobody_sees(self):
        self.press("Send")
        self.desk.rooms.reverse()                           # now nothing covers it
        self.press("Send")
        self.assertEqual(self.owner.near, [None, self.work.find("Send").box])

    def test_what_was_typed_there_is_known_to_the_question_and_to_the_work_in_front(self):
        self.assertTrue(self.do(("type", "Subject", {"text": "see you at nine"})).ok)
        self.assertIn("see you at nine", self.brake.typed["7"])
        self.assertEqual(self.brake.acted, set())
        self.assertIsNone(self.brake.place)
        self.assertIs(self.brake.desk, self.desk)

    def test_the_work_in_front_finds_its_own_again(self):
        self.brake.check(click(self.cover.find("Text")), self.desk.shot())
        self.brake.sent(self.brake.check(click(self.cover.find("Text")), self.desk.shot()), sent(types.SimpleNamespace(events=click((1, 1)))))
        kept = [getattr(self.brake, name) for name in ("shot", "at", "sight", "place", "called", "desk")], set(self.brake.acted)
        self.press("Next")
        self.assertEqual(([getattr(self.brake, name) for name in ("shot", "at", "sight", "place", "called", "desk")], self.brake.acted), kept)

    def test_a_password_is_the_owners(self):
        answer = self.do(("type", "Password", {"text": "hunter2"}))
        self.assertFalse(answer.ok)
        self.assertIn("password", answer.text)
        self.assertNotIn("type", [what for what, _, _ in self.desk.did])

    def test_enter_and_space_on_a_button_are_the_button(self):
        for key in ("enter", "space"):
            with self.subTest(key):
                self.setUp()
                self.desk.inner = self.work.find("Send").key
                self.assertFalse(self.do(("key", None, {"text": key})).ok)
                self.assertEqual((len(self.owner.asked), self.desk.did), (1, []))

    def test_a_key_does_not_go_to_what_was_not_judged(self):
        """The field was only chosen. A key would meet what really has the keyboard there: “Send”."""
        self.desk.inner = self.work.find("Send").key
        answer = self.do(("left_click", "Subject", {}), ("key", None, {"text": "enter"}))
        self.assertFalse(answer.ok)
        self.assertEqual([what for what, _, _ in self.desk.did], ["press"])


class Refusing(Behind):
    def refused(self, answer, words):
        self.assertFalse(answer.ok)
        self.assertRegex(answer.text, words)
        self.assertEqual(self.desk.did, [])

    def test_windows_that_are_left_alone(self):
        for change, words in (({"private": True}, "alone"), ({"higher": True}, "higher rights"), ({"kind": "ours"}, "."), ({"kind": "terminal"}, ".")):
            with self.subTest(change):
                self.setUp()
                self.desk.rooms[1] = replace(self.work, **change)
                self.refused(self.look(), words)
        self.refused(self.call(window="99"), "99")

    def test_the_owner_comes_first(self):
        self.look()
        self.desk.theirs = "The owner has used this window in the last seconds."
        self.refused(self.do(("left_click", "Next", {}), look=False), "The owner has used this window")

    def test_no_combinations(self):
        self.refused(self.do(("key", None, {"text": "ctrl+enter"})), "single keys")

    def test_places_need_a_picture_of_the_same_window(self):
        self.refused(self.do(("left_click", "Next", {}), look=False), "last picture")
        self.look()
        self.work.window = replace(self.work.window, box=(100, 100, 700, 800))
        self.refused(self.do(("left_click", "Next", {}), look=False), "last picture")

    def test_a_window_that_was_moved_keeps_its_places(self):
        self.look()
        self.work.window = replace(self.work.window, box=(160, 130, 1000, 800))
        for i, element in enumerate(self.work.elements):
            x, y, *size = element.box
            self.work.elements[i] = replace(element, box=(x + 60, y + 30, *size))
        self.assertTrue(self.do(("left_click", "Next", {}), look=False).ok)
        self.assertEqual(self.desk.did[0][1], "Next")

    def test_what_a_program_does_not_take(self):
        self.look()
        self.desk.refuses = Refused("This control takes a right click only from the real mouse.", "unsupported")
        self.refused(self.do(("right_click", "Next", {}), ("left_click", "Next", {}), look=False), "real mouse.*use computer")

    def test_a_desk_without_it_refuses(self):
        for what in (lambda desk: desk.behind("7"), lambda desk: desk.behind_spot("7"), lambda desk: desk.behind_act("7", "7", "press")):
            with self.assertRaises(Refused):
                what(Desktop())


class Told(Behind):
    def test_nothing_changed(self):
        self.look()
        self.desk.shows = False
        for way, words in (("message", "does not seem to take this from behind.*not done.*use computer"), ("control", "took it, but nothing")):
            self.desk.way = way
            answer = self.do(("left_click", "Next", {}), ("left_click", "Next", {}), look=False)
            with self.subTest(way):
                self.assertFalse(answer.ok)
                self.assertRegex(answer.text, words)
                self.assertFalse([part for part in answer.parts if isinstance(part, bytes)])
        self.assertEqual(len(self.desk.did), 2)             # the second press of each call was not made

    def test_a_program_that_came_to_the_front_is_left_alone(self):
        self.look()
        self.desk.then = lambda: setattr(self.desk, "taken", True)
        answer = self.do(("left_click", "Next", {}), ("left_click", "Next", {}), look=False)
        self.assertIn("brought its window to the front", answer.text)
        self.assertFalse(self.do(("left_click", "Next", {}), look=False).ok)
        self.assertEqual(len(self.desk.did), 1)

    def test_a_question_that_opens_belongs_to_the_window(self):
        self.look()
        ask = room("Really?", ("button", "Cancel"), id="8", box=(300, 300, 400, 200), owner="7", app="mail")
        self.desk.then = lambda: self.desk.rooms.insert(1, ask) if ask not in self.desk.rooms else None
        self.assertIn("It opened something", self.press("Next").text)

    def test_lines_go_into_a_large_field_as_one_text(self):
        self.assertTrue(self.do(("type", "Notes", {"text": "one\ntwo"})).ok)
        self.assertEqual(self.desk.did[1:], [("type", "Notes", {"text": "one\ntwo", "all": False})])
        self.assertTrue(self.do(("type", "Notes", {"text": "three", "replace": True})).ok)
        self.assertEqual(self.desk.did[-1], ("type", "Notes", {"text": "three", "all": True}))

    def test_stop_and_new_words_end_it(self):
        self.look()
        self.desk.then = self.stop.set
        self.do(("left_click", "Next", {}), ("left_click", "Next", {}), look=False)
        self.assertEqual(len(self.desk.did), 1)
        self.setUp()
        self.look()
        self.desk.then = self.box.cut
        answer = self.do(("left_click", "Next", {}), ("left_click", "Next", {}), look=False)
        self.assertEqual(len(self.desk.did), 1)
        self.assertRegex(answer.text, "^Done behind.*owner is speaking")
        self.assertTrue(self.box.short)


class Offered(test_core_conversation.Air):
    def test_the_model_gets_it_only_where_it_works(self):
        for able, there in ((self.desk.able | {"behind"}, True), (self.desk.able - {"behind"}, False)):
            self.desk.able = able
            self.talk._parts()
            self.assertEqual("behind" in self.talk.toolbox.tools, there)
        self.assertIn("behind", test_core_conversation.conversation.SCREEN)        # and it goes with the others when the screen is switched off


class Quiet(unittest.TestCase):
    def test_the_helper_has_no_hand_there(self):
        """Nothing in this file makes input, moves the pointer, gives a control the keyboard or brings a window to the front."""
        code = re.sub(r"//.*", "", (WINDOWS / "behind.cs").read_text(encoding="utf-8"))
        for word in ("SendInput", "SetCursorPos", "mouse_event", "keybd_event", "SetForegroundWindow", "BringWindowToTop", "SwitchToThisWindow",
                     "AttachThreadInput", "SetFocus", "Play.", "Hand.Send", "Clipboard", "DoDefaultAction"):
            self.assertNotIn(word, code)

    def test_the_description_is_short(self):
        desk = Desk(room("a", id="1"))
        stop = threading.Event()
        box = Toolbox(Device(desk, stop), Brake(desk, Guard(), Silent(), stop, Settings()), Silent(), stop)
        tool = BEHIND(box)
        self.assertLess(len(tool.description) + len(json.dumps(tool.schema)), 1600)


if __name__ == "__main__":
    unittest.main()

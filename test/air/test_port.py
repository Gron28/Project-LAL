"""What desktop/port.py promises: the link to the real helpers and the pretend desktop of the tests have the same actions, and they say no alike."""
import inspect
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.desktop.link import Link, in_spanish
from air.desktop.port import Desktop, Refused
from pretend import Calculator, Notes, Pretend


def asked(action):
    return [(one.name, one.default, one.kind) for one in inspect.signature(action).parameters.values()]


class Promises(unittest.TestCase):
    def assertRefused(self, kind, action, *arguments):
        with self.assertRaises(Refused) as caught:
            action(*arguments)
        said = str(caught.exception)
        self.assertEqual(caught.exception.kind, kind, said)
        self.assertNotEqual(in_spanish(said), said, "no helper says this")

    def test_the_same_actions(self):
        for name, action in inspect.getmembers(Desktop, inspect.isfunction):
            if not name.startswith("_"):
                with self.subTest(name):
                    self.assertIn(name, vars(Link))
                    self.assertEqual(asked(getattr(Link, name)), asked(action))
                    self.assertEqual(asked(getattr(Pretend, name)), asked(action))

    def test_the_pretend_desktop_says_no_as_the_real_ones_do(self):
        """With a desktop that allows more, tests would pass for a program that fails on every real one."""
        desk = Pretend(Notes, Calculator)
        view = desk.look()
        window, button = view.front, next(element for element in view.elements if element.role == "button")
        desk.stop()
        for action, *what in ((desk.press, button), (desk.type, "x"), (desk.keys, "enter"), (desk.bring, window), (desk.shut, window)):
            self.assertRefused("stopped", action, *what)
        desk.go()
        desk.press(button)
        self.assertRefused("unsupported", desk.keys, "ctrl+banana")
        desk.running.reverse()              # the owner goes to the other program
        self.assertRefused("moved", desk.type, "x")
        self.assertEqual(desk.program(Notes).text, "")
        desk.look()
        self.assertRefused("gone", desk.press, button)
        desk.type("x")
        desk.shut(window)
        self.assertRefused("gone", desk.bring, window)


if __name__ == "__main__":
    unittest.main()

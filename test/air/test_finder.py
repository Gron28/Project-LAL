"""Names people say, and the controls they mean."""
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import places
from air.basics import App, Window
from air.finder import app_named, likeness, program_window


class Likeness(unittest.TestCase):
    def test_the_same_thing_in_other_words(self):
        for said, name in (("save", "Save"), ("save", "Save\tCtrl+S"), ("Save as", "Save as…"), ("guardar", "Save"),
                           ("Settings", "Preferences"), ("7", "Seven"), ("*", "Multiply by"), ("equals", "="), ("dark mode", "Modo oscuro"),
                           ("Wi-Fi", "Wi-Fi, connected"), ("Bucnhes", "Bunches"), ("Setings", "Settings"), ("Calcualtor", "Calculator"),
                           ("the save button", "Save")):
            with self.subTest(f"{said} / {name}"):
                self.assertGreaterEqual(likeness(said, name), 0.7)

    def test_other_things(self):
        for said, name in (("Chapter 1", "Chapter 2"), ("on", "Continue"), ("Save", "Safe"), ("Open", "Copen hagen"), ("Print", "Point"),
                           ("Insert", "Invert"), ("1", "10"), ("", "x")):
            with self.subTest(f"{said} / {name}"):
                self.assertLess(likeness(said, name), 0.6)

    def test_the_closest_wins(self):
        self.assertGreater(likeness("Save", "Save"), likeness("Save", "Save as…"))


class WindowsAndPrograms(unittest.TestCase):
    APPS = [App("Calculator", "calc", "calculadora"), App("Firefox", "ff", "web browser, internet"), App("Visual Studio Code", "code"),
            App("Visual Studio 2022", "vs"),
            App("Word", "word"), App("WordPad", "pad")]

    def test_programs(self):
        name = lambda said: getattr(app_named(said, self.APPS)[0], "key", None)
        self.assertEqual(name("calculator"), "calc")
        self.assertEqual(name("Calculadora"), "calc")
        self.assertEqual(name("web browser"), "ff")
        self.assertEqual(name("visual studio code"), "code")
        self.assertEqual(name("word"), "word")
        self.assertIsNone(name("Photoshop"))
        self.assertIsNone(name("visual studio"))
        self.assertEqual(set(app_named("visual studio", self.APPS)[1]), {"Visual Studio Code", "Visual Studio 2022"})

    def test_the_window_of_a_program(self):
        windows = [Window("1", "Inbox – Mail", "mail"), Window("2", "Word of the day", "chrome"), Window("3", "Report.docx - Word", "winword")]
        self.assertEqual([getattr(program_window(name, windows), "id", None) for name in ("mail", "Word", "Spotify")], ["1", "3", None])


class Files(unittest.TestCase):
    def test_what_starts_something(self):
        for name, starts in (("setup.exe", True), ("macro.docm", True), ("disc.iso", True), ("letter.docx", False), ("photo.JPG", False),
                             ("notes.txt", False)):
            with self.subTest(name):
                self.assertEqual(places.runs(name), starts)

    def test_another_computer_is_not_asked(self):
        with mock.patch("pathlib.Path.is_dir", side_effect=AssertionError("asked")):
            self.assertFalse(places.runs(r"\\evil.example\share\a.docx"))
            self.assertTrue(places.runs(r"\\evil.example\share\a.exe"))
        for path, far in ((r"\\evil\share\a.docx", True), ("//evil/share", True), (r"\\?\UNC\evil\share", True), ("file://evil/a", True),
                          (r"C:\a.docx", False), (r"\\?\C:\a.docx", False), ("file:///C:/a.docx", False)):
            with self.subTest(path):
                self.assertEqual(places.far(path), far)


if __name__ == "__main__":
    unittest.main()

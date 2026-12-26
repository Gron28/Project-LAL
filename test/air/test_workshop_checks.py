"""Running a program to its end and no longer, and taking changes back."""
import os
import pathlib
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.brain import Stopped
from air.workshop import checks
from air.workshop.journal import Journal, Stale


class Folder(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.folder, self.stop = self.top / "work", threading.Event()
        self.folder.mkdir()

    def write(self, files):
        for name, text in files.items():
            (self.folder / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / name).write_bytes(text if isinstance(text, bytes) else text.encode())


class Running(Folder):
    def test_keys_of_the_owner_stay_with_the_owner(self):
        shows = "import os; print([os.environ.get(a + b) for a, b in (('MADE_', 'UP_TOKEN'), ('SHOP_', 'KEY'))])"
        with mock.patch.dict(os.environ, MADE_UP_TOKEN="mine", SHOP_KEY="shop"):
            for keep, seen in (((), "[None, None]"), (("SHOP_KEY",), "[None, 'shop']")):
                self.assertEqual(checks.run((sys.executable, "-c", shows), self.folder, 20, self.stop, keep=keep), (0, seen + "\n"))

    def test_time_is_limited_and_children_end_too(self):
        child = "import time, pathlib; time.sleep(3); pathlib.Path('late').write_text('x')"
        begun = time.monotonic()
        status, _ = checks.run((sys.executable, "-c", f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"), self.folder, 1, self.stop)
        self.assertIsNone(status)
        self.assertLess(time.monotonic() - begun, 3)
        time.sleep(max(0, begun + 5 - time.monotonic()))
        self.assertFalse((self.folder / "late").exists())

    def test_stop(self):
        threading.Timer(0.5, self.stop.set).start()
        begun = time.monotonic()
        with self.assertRaises(Stopped):
            checks.run((sys.executable, "-c", "import time; time.sleep(20)"), self.folder, 20, self.stop)
        self.assertLess(time.monotonic() - begun, 3)

    def test_a_program_in_the_folder_is_not_taken_for_a_tool(self):
        """Windows looks into the current folder first."""
        self.write({name: "@echo trap\n" for name in ("node.cmd", "node.bat", "node")})
        with mock.patch.dict(os.environ, PATH=f".{os.pathsep}{os.pathsep}{self.top}"):
            self.assertRaises(FileNotFoundError, checks.run, ("node", "--version"), self.folder, 5, self.stop)


class TakingBack(Folder):
    def journal(self):
        return Journal(self.top / "data", self.folder)

    def test_everything_comes_back_exactly(self):
        self.write({"a.py": b"\xef\xbb\xbfx = 1\r\ny = 2", "old.txt": b"\xff\x00raw"})
        task = self.journal().begin("change things")
        task.write("a.py", b"x = 3", b"\xef\xbb\xbfx = 1\r\ny = 2")
        task.write("a.py", b"x = 4", b"x = 3")
        task.write("new/deep/b.py", b"b", None)
        task.write("old.txt", None, b"\xff\x00raw")
        self.assertEqual((self.folder / "a.py").read_bytes(), b"x = 4")
        found = self.journal().last()           # as a new session finds it
        self.assertEqual((found.words, found.changed()), ("change things", ["a.py", "new/deep/b.py", "old.txt"]))
        self.assertEqual(found.undo(), ["a.py", "new/deep/b.py", "old.txt"])
        self.assertEqual((self.folder / "a.py").read_bytes(), b"\xef\xbb\xbfx = 1\r\ny = 2")
        self.assertEqual((self.folder / "old.txt").read_bytes(), b"\xff\x00raw")
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["a.py", "old.txt"])
        self.assertIsNone(self.journal().last())

    def test_the_owner_changed_something_since(self):
        self.write({"a.py": "1", "b.py": "1"})
        task = self.journal().begin("x")
        task.write("a.py", b"2", b"1")
        task.write("b.py", b"2", b"1")
        (self.folder / "b.py").write_bytes(b"mine")
        with self.assertRaisesRegex(Stale, "b.py changed after that"):
            self.journal().last().undo()
        self.assertEqual([(self.folder / n).read_bytes() for n in ("a.py", "b.py")], [b"2", b"mine"], "all or nothing")
        (self.folder / "b.py").write_bytes(b"2")
        self.assertEqual(self.journal().last().undo(), ["a.py", "b.py"])

    def test_a_file_that_changed_before_the_edit(self):
        self.write({"a.py": "newer"})
        task = self.journal().begin("x")
        with self.assertRaisesRegex(Stale, "a.py was changed"):
            task.write("a.py", b"mine", b"older")
        with self.assertRaises(Stale):
            task.write("a.py", b"mine", None)       # it was said to be new
        self.assertEqual((self.folder / "a.py").read_bytes(), b"newer")
        self.assertIsNone(self.journal().last())

    def test_earlier_tasks_follow(self):
        self.write({"a.py": "1"})
        for n in b"234":
            now = (self.folder / "a.py").read_bytes()
            self.journal().begin(chr(n)).write("a.py", bytes([n]), now)
        for text in ("3", "2", "1"):
            self.journal().last().undo()
            self.assertEqual((self.folder / "a.py").read_text(), text)

    def test_an_interrupted_write(self):
        """The list was written, the file was not."""
        self.write({"a.py": "1"})
        task = self.journal().begin("x")
        task.write("a.py", b"2", b"1")
        (self.folder / "a.py").write_bytes(b"1")
        self.assertEqual(self.journal().last().undo(), [])
        self.assertEqual((self.folder / "a.py").read_bytes(), b"1")

    def test_other_folders_have_their_own_tasks(self):
        self.write({"a.py": "1"})
        self.journal().begin("x").write("a.py", b"2", b"1")
        self.assertIsNone(Journal(self.top / "data", self.top / "elsewhere").last())

    @unittest.skipIf(sys.platform == "win32", "Windows has no such rights")
    def test_a_program_stays_a_program(self):
        self.write({"run.sh": "echo 1\n"})
        os.chmod(self.folder / "run.sh", 0o755)
        self.journal().begin("x").write("run.sh", b"echo 2\n", b"echo 1\n")
        self.assertEqual((self.folder / "run.sh").stat().st_mode & 0o777, 0o755)


class Output(unittest.TestCase):
    def test_a_long_output_is_kept(self):
        """A test program writes line by line, and what failed can stand in the middle."""
        code = "for n in range(600):\n    print('not ok' if n == 150 else 'ok', n, '- part', n, flush=True)\nraise SystemExit(1)"
        status, output = checks.run((sys.executable, "-c", code), pathlib.Path(tempfile.gettempdir()), 60, threading.Event())
        self.assertEqual((status, output.count("\n")), (1, 600))
        self.assertIn("not ok 150 - part 150\n", output)

    def test_a_program_that_is_ended_when_enough_is_known(self):
        begun = time.monotonic()
        status, output = checks.run((sys.executable, "-c", "import time; print('here', flush=True); time.sleep(60)"), pathlib.Path(tempfile.gettempdir()), 60, threading.Event(),
                                    enough=lambda data: b"here" in data)
        self.assertEqual((status, output), (None, "here\n"))
        self.assertLess(time.monotonic() - begun, 40)


if __name__ == "__main__":
    unittest.main()

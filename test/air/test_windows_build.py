"""The screen helper for Windows as a program: it is made on this computer, greets, answers and ends. Nothing is shown, and no window is read."""
import json
import pathlib
import queue
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import Snap, Trouble, Window
from air.desktop import windows
from air.desktop.link import Link, in_spanish
from air.desktop.port import Refused


class Talk:
    """The helper on its pipes. An answer that does not come within ten seconds fails the test."""

    def __init__(self, program):
        self.lines = queue.Queue()
        self.process = subprocess.Popen([str(program)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        for line in self.process.stdout:
            self.lines.put(json.loads(line))
        self.process.stdout.close()

    def read(self):
        return self.lines.get(timeout=10)

    def ask(self, line):
        self.process.stdin.write((line if isinstance(line, str) else json.dumps(line)).encode() + b"\n")
        self.process.stdin.flush()
        return self.read()

    def end(self):
        """Closes the input. What the helper complained about until then."""
        if not self.process.stdin.closed:
            self.process.stdin.close()
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            raise
        finally:
            complaints = self.process.stderr.read().decode()
            self.process.stderr.close()
        return complaints


@unittest.skipUnless(sys.platform == "win32", "only for Windows")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.folder = pathlib.Path(cls.temporary.name)
        cls.old = cls.folder / "desk-000000000000.exe"
        cls.old.write_bytes(b"an earlier version")
        cls.program = windows.build(cls.folder)


class Making(Base):
    def empty(self):
        temporary = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        self.addCleanup(temporary.cleanup)
        return pathlib.Path(temporary.name)

    def trouble(self, folder):
        with self.assertRaises(Trouble) as caught:
            windows.build(folder)
        self.assertEqual(list(folder.glob("*.exe")), [], "nothing half-finished stays behind")
        return caught.exception

    def test_one_program_is_made_and_the_old_one_removed(self):
        self.assertEqual(list(self.folder.glob("*.exe")), [self.program])

    def test_a_second_build_uses_the_first(self):
        with mock.patch.object(windows, "_run", side_effect=AssertionError("something was started again")):
            self.assertEqual(windows.build(self.folder), self.program)

    def test_without_a_compiler(self):
        folder = self.empty()
        with mock.patch.object(windows, "compilers", return_value=[folder / "csc.exe"]):
            trouble = self.trouble(folder)
        self.assertIn(".NET Framework 4 is missing", str(trouble))
        self.assertIn("Turn Windows features on or off", trouble.fix)

    def test_sources_that_do_not_compile(self):
        folder, broken = self.empty(), self.empty()
        (broken / "desk.manifest").write_text((windows.HERE / "desk.manifest").read_text(encoding="utf-8"), encoding="utf-8")
        (broken / "broken.cs").write_text("class Program { static void Main() { missing(); } }", encoding="utf-8")
        with mock.patch.object(windows, "HERE", broken):
            self.assertIn("could not be compiled", str(self.trouble(folder)))

    def test_a_virus_scanner_that_blocks_the_new_program(self):
        folder, run = self.empty(), windows._run

        def blocked(command):
            if len(command) == 1:
                raise OSError(22, "The file contains a virus", None, 225)
            return run(command)
        with mock.patch.object(windows, "_run", blocked):
            trouble = self.trouble(folder)
        self.assertIn("The virus scanner does not let the screen helper start", str(trouble))
        self.assertIn("Windows Security", trouble.fix)


class Talking(Base):
    def start(self):
        talk = Talk(self.program)
        self.addCleanup(lambda: talk.process.poll() is None and talk.process.kill())
        return talk, talk.read()

    def test_the_greeting_and_the_end(self):
        talk, hello = self.start()
        self.assertEqual((hello["event"], hello["protocol"], hello["system"]), ("hello", 1, "windows"))
        self.assertEqual((set(hello["able"]), hello["notes"]), ({"look", "act", "draw", "watch", "behind", "answers"}, []))
        self.assertEqual(talk.end(), "")
        self.assertEqual(talk.process.returncode, 0)

    def test_wrong_requests_are_answered_and_do_no_harm(self):
        talk, _ = self.start()
        for line, number in (({"n": 7, "do": "dance"}, 7), ('{"n": 8, "do": ', 8), ({"n": 9}, 9), ("[1, 2]", None), ("nonsense", None)):
            answer = talk.ask(line)
            self.assertEqual((answer["n"], answer["ok"], answer["kind"]), (number, False, "unsupported"), line)
            self.assertTrue(answer["error"])
        short, long = talk.ask({"n": 10, "do": "measure", "texts": [{"text": "Hi", "size": 14}, {"text": "Hi, how are you?", "size": 14}]})["sizes"]
        self.assertLess(short[0], long[0])
        self.assertEqual(talk.end(), "")

    def test_it_ends_with_the_program_that_uses_it(self):
        """Another program may have inherited our end of the pipe, so that its closing is never noticed."""
        user = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(user.wait)
        self.addCleanup(user.stdin.close)
        self.addCleanup(user.kill)
        talk, _ = self.start()
        self.assertTrue(talk.ask({"n": 1, "do": "begin", "pid": user.pid, "avoid": [], "show": False})["ok"])
        self.assertIsNone(talk.process.poll())
        user.kill()
        self.assertEqual(talk.process.wait(5), 0)
        talk.end()

    def test_through_the_link(self):
        log = self.folder / "desk.log"
        link = Link([self.program, self.folder], threading.Event(), show=False, log=log)
        self.addCleanup(link.close)
        link.start()
        self.assertEqual(link.system, "windows")
        self.assertTrue(all(screen["box"][2] > 0 for screen in link.screens()))
        with self.assertRaises(Refused) as caught:
            link.bring(Window("1", "no such window"))
        self.assertEqual((caught.exception.kind, str(caught.exception)), ("gone", "This window is closed."))
        link.target = "1"
        for wish, kind in ((lambda: link.stroke([[(0, 0), (9, 9)]]), "gone"), (lambda: link.stroke([[(0, 0), (9, 9)]], hold="q"), "unsupported"),
                           (lambda: link.differ(Snap(1)), "gone")):
            with self.assertRaises(Refused) as caught:
                wish()
            self.assertEqual(caught.exception.kind, kind, str(caught.exception))
        link.lang = "es"
        with self.assertRaisesRegex(Refused, "Esa ventana está cerrada."):
            link.bring(Window("1", "no such window"))
        process = link.process
        link.close()
        self.assertIsNotNone(process.poll())
        self.assertEqual(log.read_text(encoding="utf-8"), "")

    def test_what_it_refuses_can_be_said_in_spanish(self):
        """“unsupported” is left out: another way is tried then. The bar has sentences of its own in speech.py."""
        code = "".join(path.read_text(encoding="utf-8") for path in windows.HERE.glob("*.cs") if path.name != "bar.cs")
        said = re.findall(r'new Refused\("(?!unsupported)\w+",\s*"([^"]+)"(?:,\s*"([^"]+)")?\)', code)
        self.assertGreater(len(said), 12)
        self.assertEqual([text for pair in said for text in pair if text and in_spanish(text) == text], [])
        self.assertEqual(in_spanish("“Volume” goes from 0 to 100."), "“Volume” va de 0 a 100.")
        self.assertEqual(in_spanish("“a.txt” could not be started: Access is denied"), "“a.txt” no se pudo abrir: Access is denied")


del Base        # it holds no tests of its own

if __name__ == "__main__":
    unittest.main()

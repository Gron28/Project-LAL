"""Set-up, repair and the launchers. Nothing is downloaded or installed, and Claude Code is never the real one."""
import contextlib
import io
import json
import os
import pathlib
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from air import doctor
from air.basics import Trouble
from air.brain import NotReady
from air.prose import Style
from air.speech import Speech
from air.store import Store

QUIET = {"stdin": subprocess.DEVNULL, "capture_output": True, "timeout": 60}


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.store = Store(self.folder / "home")
        self.store.set("url", "http://127.0.0.1:1")         # no test may ever reach a server for models that runs on this computer
        self.speaks("en")
        self.claude(True)

    def claude(self, good, detail="It asked for my tools."):
        """What a look at Claude Code finds."""
        self.patch("connection", lambda model, say: doctor.Finding("Claude", good, detail))

    def speaks(self, language):
        """The language of the computer. The one of whoever runs the tests must not matter."""
        patch = mock.patch("air.cli.usual", lambda said: Speech(" ".join(said)) if said else Speech(lang=language))
        patch.start()
        self.addCleanup(patch.stop)

    def patch(self, name, value):
        patch = mock.patch.object(doctor, name, value)
        patch.start()
        self.addCleanup(patch.stop)


CONNECTION = doctor.connection


class Findings(Case):
    def desk(self, screen):
        return doctor.desk(self.store, None, screen, doctor.Say(self.store))

    def test_the_settings(self):
        settings = lambda: next(finding for finding in doctor.check(self.store, threading.Event()) if finding.what == "Settings")
        self.assertTrue(settings().good)
        self.store.path.write_text("{broken", encoding="utf-8")
        self.store = Store(self.store.home)
        self.assertFalse(settings().good)
        self.assertIn(str(self.store.path), settings().fix)
        (self.folder / "file").write_text("", encoding="utf-8")
        self.store = Store(self.folder / "file" / "home")       # no folder can be made below a file
        self.assertFalse(settings().good)
        self.assertIn("cannot be written", settings().detail)

    def test_the_screen(self):
        whole = types.SimpleNamespace(able={"look", "act", "draw", "watch"}, notes=())
        part = types.SimpleNamespace(able={"look", "act"}, notes=("Nothing can be drawn here. Turn on the compositor.",))
        self.assertTrue(self.desk(lambda: whole).good)
        found = self.desk(lambda: part)
        self.assertIsNone(found.good)
        self.assertIn("it cannot draw over the screen", found.detail)
        self.assertIn("compositor", found.fix)
        self.assertFalse(self.desk(lambda: None).good)

        def broken():
            raise Trouble("No screen helper.", "Install it.")
        found = self.desk(broken)
        self.assertEqual((found.good, found.detail, found.fix), (False, "No screen helper.", "Install it."))
        self.store.values["screen"] = "no"              # then nothing may even be started
        self.assertIsNone(self.desk(broken).good)

    def test_the_helper_is_closed_again(self):
        """Without a session the check starts the desktop itself. It must leave nothing running, above all not when the start fails."""
        for trouble in (None, Trouble("No screen helper.", "Install it.")):
            done = []

            def start():
                done.append("start")
                if trouble:
                    raise trouble
            ours = types.SimpleNamespace(able={"look", "act", "draw", "watch"}, notes=(), start=start, close=lambda: done.append("close"))
            with mock.patch("air.desktop.choose", lambda *_: ours):
                self.assertEqual(self.desk(None).good, not trouble)
            self.assertEqual(done, ["start", "close"])

    def test_the_sandbox(self):
        def pretend(answer):
            def ready(_):
                if isinstance(answer, Trouble):
                    raise answer
                return answer
            return mock.patch("air.box.Box", type("Box", (), {"__init__": lambda *_, **__: None, "ready": ready, "clean": lambda _: None}))
        with pretend(""):
            self.assertTrue(doctor.box(self.store, None, doctor.Say(self.store)).good)
        with pretend("bwrap cannot start."):
            found = doctor.box(self.store, None, doctor.Say(self.store))
        self.assertEqual((found.good, found.detail), (None, "bwrap cannot start."))
        with pretend(Trouble("bwrap is missing.", "sudo apt install bubblewrap")):
            self.assertIn("bubblewrap", doctor.box(self.store, None, doctor.Say(self.store)).fix)

    def test_talking(self):
        """An extra: whatever is missing for it is told with its repair, and is never a fault."""
        closed = []
        pretend = lambda name, problem: mock.patch(f"air.voice.{name}", lambda *_: types.SimpleNamespace(
            ready=lambda: problem, close=lambda: closed.append(name)))
        for ears, mouth, good, words in (("", "", True, "only during a call"), ("Get it with: air voice", "", None, "air voice"),
                                         ("", "Windows has no voice for Spanish.", None, "no voice")):
            with self.subTest(words), pretend("Ears", ears), pretend("Mouth", mouth):
                found = doctor.talking(self.store, doctor.Say(self.store))
            self.assertIs(found.good, good)
            self.assertIn(words, found.detail)
        self.assertEqual(closed, ["Mouth"] * 3)

    def test_pdf_files(self):
        fine = lambda *_: doctor.Finding("Screen", True, "")
        with mock.patch.object(doctor, "desk", fine), mock.patch.object(doctor, "box", fine), mock.patch.object(doctor, "talking", fine):
            for found, good in (("chrome", True), ("", None)):
                self.patch("browser", lambda found=found: found)
                with mock.patch.object(doctor, "which", lambda _: ""), mock.patch.object(doctor, "programs", lambda _: []):
                    self.assertIs(list(doctor.check(self.store, threading.Event()))[-1].good, good)

    def test_programs_in_the_current_folder(self):
        """A downloaded project may bring a “claude” of its own. It must never be started."""
        ending, good, bad = ".bat" if sys.platform == "win32" else "", self.folder / "good", self.folder / "bad"
        for folder in (good, bad):
            folder.mkdir()
            (folder / f"tool{ending}").write_text("", encoding="utf-8")
            (folder / f"tool{ending}").chmod(0o755)
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(bad)
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join(["", ".", str(good)]), "PATHEXT": ".EXE;.bat"}):
            os.environ.pop("NoDefaultCurrentDirectoryInExePath", None)
            self.assertEqual(pathlib.Path(doctor.which("tool")), good / f"tool{ending}")
            os.environ["PATH"] = "."
            self.assertEqual(doctor.which("tool"), "")
        os.chdir(before)

    def test_the_connection_to_claude(self):
        """With a program that speaks like Claude Code: it is started, asked for nothing, and ended. No question goes to a model."""
        plan, record = self.folder / "plan.json", self.folder / "record.jsonl"
        pretend = [sys.executable, str(pathlib.Path(__file__).with_name("pretend_claude.py"))]
        for about, good, words, lang in (({}, True, "asked for my", "en"), ({}, True, "herramientas", "es"),
                                         ({"auth": False}, False, "not signed in", "en"),
                                         ({"refuses": ["--mcp-config"]}, None, "slower way", "en")):
            with self.subTest(about, lang=lang), mock.patch.dict(os.environ, {"PRETEND_CLAUDE": str(plan)}):
                record.unlink(missing_ok=True)
                plan.write_text(json.dumps({"record": str(record), **about}), encoding="utf-8")
                found = CONNECTION("haiku", doctor.Say(self.store, lang), program=pretend, wait=10)
                self.assertEqual((found.what, found.good), ("Claude", good), found.detail)
                self.assertIn(words, found.detail)
                self.assertNotIn('"user"', record.read_text(encoding="utf-8") if record.exists() else "")

    def test_what_is_looked_at(self):
        fine = lambda *_: doctor.Finding("Screen", True, "")
        for chosen in ("sonnet", "haiku"):
            asked = []
            self.store.set("online_mind", chosen)
            with mock.patch.multiple(doctor, desk=fine, box=fine, talking=fine,
                                     connection=lambda model, say: asked.append(model) or doctor.Finding("Claude", True, "")):
                self.assertIn("Claude", [found.what for found in doctor.check(self.store, threading.Event())])
            self.assertEqual(asked, [chosen])

    def test_a_model_of_the_owners_own(self):
        self.store.set("mind", "seer")
        self.store.set("online_mind", "")
        look = lambda: doctor.thinks(self.store, threading.Event(), doctor.Say(self.store, "en"))
        found = look()
        self.assertEqual((found.what, found.good, found.fix), ("Model", False, ""))
        self.assertIn("Start the program Ollama", found.detail)
        for sees, words in ((True, "seer"), (False, "cannot see pictures")):
            with mock.patch("air.brain.Brain.can_see", return_value=sees):
                self.assertEqual((look().good, words in look().detail), (sees, True))
        with mock.patch("air.brain.Brain.can_see", side_effect=NotReady("The model seer is not installed.\nGet it.")):
            self.assertEqual((look().detail, look().fix), ("The model seer is not installed.", "Get it."))

    def test_the_report_ends_with_a_number(self):
        """Other programs can ask `air doctor` whether something necessary is missing."""
        for good, code, words in ((True, 0, "is ready"), (None, 0, "is ready"), (False, 3, "Something is missing")):
            found = lambda *_, good=good, **__: iter([doctor.Finding("Claude", good, "here", "Get it.")])
            with mock.patch.object(doctor, "check", found), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(doctor.report(self.store, Style(False)), code)
            self.assertIn(words, out.getvalue())


class SetUp(Case):
    """air setup."""

    def run_it(self, *answers):
        """(the number it ends with, everything it said)"""
        self.answers, out = list(answers), io.StringIO()

        def ask(question):
            out.write(question + "\n")
            if not self.answers:
                raise EOFError
            return self.answers.pop(0)
        with contextlib.redirect_stdout(out):
            code = doctor.setup(self.store, Style(False), ask)
        self.assertEqual(self.answers, [], "not every answer was asked for")
        return code, out.getvalue()

    def test_claude_is_here(self):
        code, said = self.run_it()
        self.assertEqual(code, 0)
        self.assertIn("No question goes to Claude for that", " ".join(said.split()))
        self.assertIn("LAL Air is ready", said)
        self.claude(None, "It works in the slower way.")
        self.assertEqual(self.run_it()[0], 0)

    def test_claude_is_not_here(self):
        """Its page is offered where a browser can open it, and only when nothing is installed."""
        self.claude(False, "Claude Code is not installed.")
        self.patch("program", lambda: "")
        for system, display, answers, opened in (("win32", "", [""], 1), ("win32", "", ["no"], 0), ("linux", ":0", ["yes"], 1), ("linux", "", [], 0)):
            with self.subTest(system, display=display, answers=answers), mock.patch.object(doctor.sys, "platform", system), \
                    mock.patch.dict(os.environ, DISPLAY=display, WAYLAND_DISPLAY=""), mock.patch.object(doctor.webbrowser, "open") as page:
                code, said = self.run_it(*answers)
                self.assertEqual((code, page.call_count), (3, opened))
                self.assertIn("not installed", said)
                self.assertIn("Then run: air setup", said)
                self.assertNotIn("is ready", said)

    def test_claude_is_not_signed_in(self):
        self.claude(False, "Claude Code is not signed in.")
        self.patch("program", lambda: "claude")
        code, said = self.run_it()                      # there is nothing to install, so nothing is asked
        self.assertEqual(code, 3)
        self.assertIn("not signed in", said)

    def test_a_model_of_the_owners_own_is_missing(self):
        """What is missing is said, and nothing about Claude."""
        self.store.set("mind", "seer")
        self.store.set("online_mind", "")
        self.patch("program", lambda: "")
        code, said = self.run_it()
        self.assertEqual(code, 3)
        self.assertRegex(" ".join(said.split()), "Start the program Ollama.*Then run: air setup")
        self.assertNotIn("Claude", said)

    def test_nobody_is_there_to_answer(self):
        self.claude(False, "Claude Code is not installed.")
        self.patch("program", lambda: "")
        with mock.patch.object(doctor.sys, "platform", "win32"), mock.patch.object(doctor.webbrowser, "open") as page:
            code, said = self.run_it()
        self.assertEqual((code, page.called), (130, False))
        self.assertIn("Go on at any time with: air setup", said)

    def test_the_entry_on_the_desktop(self):
        """Offered at the end, only on the owner's own computer, and never a second time once it is there."""
        run = self.run_it
        self.assertNotIn("on the desktop", run()[1], "a store of a test never reaches the real desktop")
        self.store.own = True
        self.patch("desk", lambda *_: doctor.Finding("Screen", True, "it can"))
        screen = mock.patch.object(doctor.sys, "platform", "win32")
        with screen, mock.patch("air.shortcut.there", return_value=False), mock.patch("air.shortcut.put", return_value="It is there.") as put:
            code, said = run("no")
            self.assertEqual((code, put.called), (0, False))
            code, said = run("")
            self.assertEqual((code, put.call_count), (0, 1))
            self.assertLess(said.index("It is there."), said.index("LAL Air is ready"))
            put.side_effect = Trouble("The entry could not be written: no room", "Make room.")
            code, said = run("yes")
            self.assertEqual(code, 0)
            self.assertIn("no room", said)
            self.assertIn("LAL Air is ready", said)
            code, said = run()              # nobody is there to answer
            self.assertEqual(code, 0)
            self.assertIn("LAL Air is ready", said)
        with screen, mock.patch("air.shortcut.there", return_value=True), mock.patch("air.shortcut.put") as put:
            self.assertEqual(run()[0], 0)
            self.assertFalse(put.called)
        # Under Wayland the window of the call opens as well, when something stands in for an X11 screen.
        for display in (":0", ""):
            self.patch("desk", lambda *_: doctor.Finding("Screen", None, "not here", "This desktop runs under Wayland."))
            with mock.patch.object(doctor.sys, "platform", "linux"), mock.patch.dict(os.environ, DISPLAY=display, WAYLAND_DISPLAY="wayland-0"), \
                    mock.patch("air.shortcut.there", return_value=False), mock.patch("air.shortcut.put", return_value="It is there.") as put:
                doctor.entry(self.store, mock.Mock(), doctor.Say(self.store))
            self.assertEqual(put.called, bool(display))
        # An entry that opens nothing would be the first thing that somebody sees of LAL Air.
        self.patch("desk", lambda *_: doctor.Finding("Screen", False, "Smart App Control does not let the helper start.", "Allow it."))
        with screen, mock.patch("air.shortcut.there", return_value=False), mock.patch("air.shortcut.put") as put:
            code, said = run()
        self.assertEqual((code, put.called), (0, False))
        self.assertIn("Smart App Control", said)
        self.assertIn("Allow it.", said)
        self.assertIn("LAL Air is ready", said)

    def test_in_spanish(self):
        """On a computer that speaks Spanish, or after the owner has written in Spanish."""
        self.speaks("es")
        self.claude(True, "Pidió mis herramientas.")
        code, said = self.run_it()
        self.assertEqual(code, 0)
        self.assertIn("LAL Air está listo.", said)
        for word in ("This", "the", "is", "Get", "Run", "Looking"):
            self.assertNotRegex(said, rf"\b{word}\b")
        self.speaks("en")
        (self.store.home / "history.jsonl").parent.mkdir(parents=True, exist_ok=True)
        (self.store.home / "history.jsonl").write_text(json.dumps("¿dónde está el botón de guardar?") + "\n", encoding="utf-8")
        self.assertIn("LAL Air está listo.", self.run_it()[1])

    def test_both_languages_say_the_same(self):
        """The same things are filled in; a mistake here would show only on the one computer that needs the sentence."""
        parts = lambda text: {name for _, name, _, _ in string.Formatter().parse(text) if name}
        for name, (english, spanish) in doctor.SENTENCES.items():
            with self.subTest(name):
                self.assertEqual(parts(english), parts(spanish))
                self.assertEqual("air setup" in english, "air setup" in spanish)


class Launchers(unittest.TestCase):
    """The real launchers, in a folder with a difficult name, called from a folder full of traps. The start file only tells what reached it."""
    TELL = "import json, os, sys\nprint(json.dumps([sys.argv[1:], os.getcwd(), sys.path[0]]))\nsys.exit(int(os.environ.get('CODE', 0)))\n"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        top = pathlib.Path(folder.name).resolve()
        self.place, self.here, self.bin = top / "José (100%) & Co!", top / "ñandú folder", top / "bin"
        (self.place / "src").mkdir(parents=True)
        self.here.mkdir()
        self.bin.mkdir()
        (self.place / "src" / "start.py").write_text(self.TELL, encoding="utf-8")
        for name in ("air", "air.cmd"):
            shutil.copy(ROOT / name, self.place / name)
        for trap in ("json", "air", "start", "sitecustomize"):
            (self.here / f"{trap}.py").write_text("raise SystemExit('a trap')\n", encoding="utf-8")

    def run_it(self, command, wanted, code=0, **env):
        env = {**os.environ, "CODE": str(code), "PYTHONIOENCODING": "utf-8", **env}
        env.pop("NODEFAULTCURRENTDIRECTORYINEXEPATH", None)     # some shells for programs set it; the one of an owner does not
        done = subprocess.run(command, cwd=self.here, env=env, **QUIET)
        self.assertEqual((done.returncode, done.stderr), (code, b""))
        words, here, source = json.loads(done.stdout)
        self.assertEqual((words, pathlib.Path(here), pathlib.Path(source)), (wanted, self.here, self.place / "src"))

    @staticmethod
    def shell():
        return shutil.which("sh", path="C:/Program Files/Git/usr/bin" if sys.platform == "win32" else None)

    @unittest.skipUnless(sys.platform == "win32", "for Windows")
    def test_what_is_typed_in_windows(self):
        typed = lambda line, *more: f'cmd.exe /d {" ".join(more)} /s /c ""{self.place / "air.cmd"}" {line}"'
        self.run_it(typed(""), [])
        self.run_it(typed('"what is 15% of 80? stop! cats & dogs | 3 < 5 ^ 2"'), ["what is 15% of 80? stop! cats & dogs | 3 < 5 ^ 2"], 130)
        self.run_it(typed(r'"write \"¿qué tal?\" in Notepad!" --json', "/v:on"), ['write "¿qué tal?" in Notepad!', "--json"], 3)

    @unittest.skipUnless(sys.platform == "win32", "for Windows")
    def test_a_python_behind_a_batch_file(self):
        """Some version managers put a python.bat in front of the real one. Calling it carelessly would end the launcher without a word."""
        (self.bin / "python.bat").write_text(f'@"{sys.executable}" %*\n', encoding="ascii")
        self.run_it(f'cmd.exe /d /s /c ""{self.place / "air.cmd"}" hello"', ["hello"], PATH=f"{self.bin};{os.environ['SystemRoot']}\\System32")

    @unittest.skipUnless(sys.platform == "win32", "for Windows")
    def test_a_python_in_the_current_folder(self):
        """Windows takes a program from the current folder before those in the search path, and a downloaded project may contain anything."""
        call = f'cmd.exe /d /s /c ""{self.place / "air.cmd"}" hello"'
        for name in ("python.cmd", "python.bat", "py.cmd"):
            (self.here / name).write_text("@echo a trap\n", encoding="ascii")
        self.run_it(call, ["hello"])
        for name in ("python.exe", "py.exe", "python3.exe"):        # a program that is content with every argument
            shutil.copy(pathlib.Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe", self.here / name)
        self.run_it(call, ["hello"])

    @unittest.skipUnless(sys.platform == "win32", "for Windows")
    def test_programs_that_are_started_later(self):
        """The real start file sees to it that no part of LAL Air starts a program out of the current folder."""
        shutil.copy(ROOT / "src" / "start.py", self.place / "src" / "start.py")
        (self.place / "src" / "air").mkdir()
        (self.place / "src" / "air" / "__main__.py").write_text(
            "import subprocess\n\ndef main():\n    print(subprocess.run(['hostname'], capture_output=True, text=True).stdout)\n", encoding="utf-8")
        shutil.copy(pathlib.Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", self.here / "hostname.exe")
        env = {key: value for key, value in os.environ.items() if key.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
        done = subprocess.run([sys.executable, str(self.place / "src" / "start.py")], cwd=self.here, env=env, text=True, **QUIET)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertTrue(done.stdout.strip())
        self.assertNotIn("\\", done.stdout)       # whoami would answer COMPUTER\\owner

    @unittest.skipUnless(sys.platform == "win32", "for Windows")
    def test_without_a_python(self):
        nothing = {"PATH": f"{self.bin};{os.environ['SystemRoot']}\\System32", "LOCALAPPDATA": str(self.bin), "ProgramFiles": str(self.bin)}
        done = subprocess.run(f'cmd.exe /d /s /c ""{self.place / "air.cmd"}" hello"', cwd=self.here, env={**os.environ, **nothing}, **QUIET)
        self.assertEqual((done.returncode, done.stdout), (3, b""))
        self.assertIn(b"https://www.python.org/downloads/", done.stderr)

    def test_in_a_shell(self):
        shell = self.shell()
        if not shell:
            self.skipTest("there is no sh")
        words = ['write "¿qué tal?" & it\'s 100% $HOME `x` ! *', "b c"]
        self.run_it([shell, str(self.place / "air"), *words], words, 130)
        if sys.platform != "win32":
            (self.bin / "air").symlink_to(self.place / "air")       # the command may be a link to it
            self.run_it([str(self.bin / "air"), *words], words)

    def test_a_shell_without_a_python(self):
        shell = self.shell()
        if not shell or sys.platform != "win32":
            self.skipTest("the folder with sh has a Python as well")
        nothing = {"PATH": str(pathlib.Path(shell).parent), "HOME": str(self.bin)}
        done = subprocess.run([shell, str(self.place / "air"), "hello"], env=nothing, **QUIET)
        self.assertEqual((done.returncode, done.stdout), (3, b""))
        self.assertIn(b"Python 3.11 or newer", done.stderr)

    def test_the_real_program_starts(self):
        """With the real start file, among modules of the same names and with a search path that somebody made safe."""
        for safe in ("", "1"):
            env = {**os.environ, "PYTHONSAFEPATH": safe}
            done = subprocess.run([sys.executable, str(ROOT / "src" / "start.py"), "--version"], cwd=self.here, env=env, text=True, **QUIET)
            self.assertEqual((done.returncode, done.stdout.split()[:2]), (0, ["LAL", "Air"]), done.stderr)


if __name__ == "__main__":
    unittest.main()

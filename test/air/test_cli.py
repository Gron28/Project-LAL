"""The real program as a child process in pipes, with a pretend Claude Code: how it ends, what goes where, and that it leaves nothing outside
of its own folder. What it does in a console is in live_terminal.py."""
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "src"
sys.path[:0] = [str(HERE), str(SOURCE)]
from air import cli, console  # noqa: E402
from air.basics import Result, Trouble  # noqa: E402
from air.far import brain_for  # noqa: E402
from air.speech import Speech  # noqa: E402
from air.store import Store  # noqa: E402
from run import without_claude  # noqa: E402

JOKE = "Why do bees hum? They forgot the **words**."


NOBODY = "http://127.0.0.1:1"        # no test may ever reach a server for models that runs on this computer


class Place:
    """A computer of its own for one run: an owner's folder, a folder to work in, and the folder of LAL Air."""

    def __init__(self, folder, plan=None, **settings):
        """`plan`: what the pretend Claude Code does, see pretend_claude.py. Without it there is none on this computer."""
        self.folder = Path(folder)
        self.owners, self.work, self.home, temporary, bare = (self.folder / name for name in ("owner", "work", "air", "temporary", "bare"))
        for one in (self.owners, self.work, self.home, temporary, bare):
            one.mkdir(parents=True)
        (self.home / "settings.json").write_text(json.dumps({"screen": "no", "map": "no", "url": NOBODY, **settings}), encoding="utf-8")
        self.record = bare / "record.jsonl"
        self.env = {**{key: value for key, value in os.environ.items() if key not in ("NO_COLOR", "PYTHONSAFEPATH")},
                    "PYTHONPATH": os.pathsep.join(filter(None, (str(SOURCE), os.environ.get("PYTHONPATH")))), "LAL_AIR_HOME": str(self.home), "PATH": without_claude(bare),
                    **{name: str(self.owners) for name in ("HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME")},
                    **{name: str(temporary) for name in ("TEMP", "TMP", "TMPDIR")}}
        if plan is not None:
            (bare / "plan.json").write_text(json.dumps({"record": str(self.record), **plan}), encoding="utf-8")
            self.env["PRETEND_CLAUDE"] = str(bare / "plan.json")

    def notes(self, kind):
        """What the pretend one was given."""
        return [one for one in map(json.loads, self.record.read_text(encoding="utf-8").splitlines()) if one["kind"] == kind]

    def left(self):
        """What lies outside of LAL Air's own folder afterwards."""
        return sorted(str(path.relative_to(self.folder)) for path in self.folder.rglob("*") if self.home not in (path, *path.parents))

    def run(self, *words, given=b"", start=(str(HERE / "pretend_air.py"),)):
        done = subprocess.run([sys.executable, *start, *words], input=given, capture_output=True, cwd=self.work, env=self.env, timeout=60)
        return done.returncode, done.stdout.decode("utf-8").replace("\r\n", "\n"), done.stderr.decode("utf-8").replace("\r\n", "\n")


def with_traps(place):
    """Starts the program in a folder with a file for every module that it loads. Each of them would write its name down if it ran."""
    def loaded(imports):
        shown = "print(*{name.partition('.')[0] for name in sys.modules} - {'air', '__main__'})"
        return subprocess.run([sys.executable, "-c", f"import sys, {imports}; {shown}"], capture_output=True, text=True, env=place.env).stdout.split()
    # For -m Python itself loads a few before anything of ours can run. The launchers therefore do not use -m.
    names, before = loaded("air.cli, air.agent"), loaded("runpy")
    for name in names:
        (place.work / f"{name}.py").write_text(f"open({str(place.home / 'ran')!r}, 'a').write({name + ' '!r})\n", encoding="utf-8")
    found = [place.run("tell me a joke", start=(str(SOURCE / "start.py"),))]
    for name in {*names} & {*before}:
        (place.work / f"{name}.py").unlink()
    found.append(place.run("tell me a joke", start=("-m", "air")))
    return names, found, (place.home / "ran").read_text() if (place.home / "ran").exists() else ""


class Pipes(unittest.TestCase):
    """Every program starts once, several at the same time; each test looks at what its own ones did."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        joke, ask, cls.places = {"turns": [[["say", JOKE]]]}, "tell me a joke", {}
        wanted = {
            "answer": (joke, ["tell", "me", "a", "joke"], b""),
            "quiet": (joke, ["-q", ask], b""),
            "json": (joke, ["--json", ask], b""),
            "words after an option": (joke, ["tell", "me", "--quiet", "a joke"], b""),
            "text": ({}, ["explain this text"], "Las abejas duermen de noche: ñandú 😀".encode()),
            "only a pipe": ({}, [], b"tell me a joke\n"),
            "from an old program": ({}, [], "tell me a joke\r\n".encode("utf-16")),
            "nothing": ({}, [], b""),
            "a picture": ({}, ["what is this?"], b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"),
            "no folder": ({}, ["--folder", "nowhere", ask], b""),
            "a wrong option": ({}, ["what", "does", "ls", "-z", "do"], b""),
            "another model": ({}, ["-m", "qwen", ask], b""),
            "no claude": (None, [ask], b""),
            "no claude, json": (None, ["--json", ask], b""),
            "in Spanish": (None, ["contame un chiste por favor"], b""),
            "signed out": ({"turns": [[["error", "authentication_failed", "Not logged in"]]]}, [ask], b""),
            "help": (None, ["help"], b""),
            "a reminder": ({"turns": [[["call", "reminders", {"do": "add", "what": "call Ana", "minutes": 0.02}], ["say", "I will."]]]},
                           ["remind me in 1 second to call Ana"], b""),
            "broken settings": (joke, [ask], b""),
            "no home": (joke, [ask], b""),
            "for one run": ({}, ["--offline", "--no-screen", "-m", "haiku", ask], b""),
        }
        with ThreadPoolExecutor(6) as pool:
            ran, traps = {}, pool.submit(with_traps, Place(Path(cls.folder.name) / "traps"))
            for name, (plan, words, given) in wanted.items():
                place = cls.places[name] = Place(Path(cls.folder.name) / name, plan)
                if name == "broken settings":
                    (place.home / "settings.json").write_text('{"online": "yes", ', encoding="utf-8")
                if name == "no home":
                    place.env["LAL_AIR_HOME"] = str(place.home / "settings.json")
                ran[name] = pool.submit(place.run, *words, given=given)
        cls.ran, cls.traps = {name: run.result() for name, run in ran.items()}, traps.result()

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_never_shows_the_inside_of_the_program(self):
        for name, (_, out, err) in self.ran.items():
            self.assertNotRegex(out + err, r"Traceback|File \"|Error:", name)

    def test_leaves_nothing_outside_of_its_folder(self):
        for name, place in self.places.items():
            self.assertEqual([one for one in place.left() if not one.startswith("bare")], ["owner", "temporary", "work"], name)

    def test_answers_go_to_the_output_and_the_rest_does_not(self):
        self.assertEqual(self.ran["answer"][:2], (0, JOKE + "\n"))
        self.assertEqual(self.ran["quiet"], (0, JOKE + "\n", ""))
        self.assertEqual(self.ran["words after an option"], (0, JOKE + "\n", ""))

    def test_json_is_one_event_a_line(self):
        code, out, err = self.ran["json"]
        events = [json.loads(line) for line in out.splitlines()]
        self.assertEqual((code, err, events[-1]["kind"], events[-1]["outcome"], events[-1]["text"]), (0, "", "result", "answered", JOKE))
        self.assertEqual("".join(event["text"] for event in events if event["kind"] == "say"), JOKE)
        code, out, err = self.ran["no claude, json"]
        self.assertEqual((code, json.loads(out.splitlines()[-1])["outcome"]), (3, "failed"))

    def test_text_from_a_pipe(self):
        self.assertEqual(self.ran["text"][0], 0)
        told = "\n".join(self.places["text"].notes("user")[0]["content"])
        self.assertTrue("explain this text" in told and "ñandú 😀" in told, told)
        for name in ("only a pipe", "from an old program"):
            self.assertEqual(self.ran[name][1], "Heard: tell me a joke\n", name)

    def test_wrong_use_is_2_and_says_what_is_right(self):
        for name, words in (("nothing", "usage: air"), ("a picture", "no text"), ("no folder", "There is no folder nowhere"),
                            ("a wrong option", "goes into quotes")):
            code, out, err = self.ran[name]
            self.assertEqual((code, out), (2, ""), name)
            self.assertIn(words, err, name)

    def test_what_has_to_be_set_up_is_3_and_says_how(self):
        for name, words in (("no claude", "claude.com/claude-code"), ("in Spanish", "Bajalo de claude.com/claude-code"), ("signed out", "sign in"),
                            ("another model", "Start the program Ollama")):
            code, out, err = self.ran[name]
            self.assertEqual((code, out), (3, ""), (name, err))
            self.assertIn(words, err, name)

    def test_help_needs_no_claude(self):
        code, out, err = self.ran["help"]
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Esc", out)

    def test_a_reminder_is_waited_for(self):
        code, out, err = self.ran["a reminder"]
        self.assertEqual((code, out), (0, "I will.\n"))
        self.assertRegex(err, r"until it rings[\s\S]*Reminder: call Ana")

    def test_broken_settings_are_told_and_do_not_stop_anything(self):
        code, out, err = self.ran["broken settings"]
        self.assertEqual((code, out), (0, JOKE + "\n"))
        self.assertIn("settings.json cannot be read", err)

    def test_a_folder_that_cannot_be_used(self):
        code, out, err = self.ran["no home"]
        self.assertEqual((code, out), (3, ""))
        self.assertIn("LAL_AIR_HOME", err)

    def test_options_for_one_run_are_not_saved(self):
        place = self.places["for one run"]
        self.assertEqual(self.ran["for one run"][0], 0)
        self.assertEqual(place.notes("started")[0]["names"]["--model"], "haiku")
        store = Store(place.home)
        self.assertEqual((store["online"], store["online_mind"]), ("ask", "sonnet"))

    def test_files_in_the_folder_where_it_starts_are_never_run(self):
        names, found, ran = self.traps
        self.assertIn("json", names)
        self.assertEqual(ran, "")
        # The program ran, and has no Claude here, or on Linux the one of run.py that does nothing.
        self.assertTrue(all(code in (1, 3) and "Claude" in f"{said}" for code, *said in found), found)


@unittest.skipUnless(sys.platform == "win32", "Git Bash is a terminal of Windows")
class GitBash(unittest.TestCase):
    """Its terminal looks to programs of Windows like a pipe with a special name."""

    def pipe(self, name):
        import _winapi
        import msvcrt
        path = rf"\\.\pipe\msys-{os.getpid():016x}-pty{id(self)}-{name}"
        ours = _winapi.CreateNamedPipe(path, _winapi.PIPE_ACCESS_DUPLEX, 0, 1, 65536, 65536, 0, 0)
        theirs = _winapi.CreateFile(path, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, 0, _winapi.OPEN_EXISTING, 0, 0)
        return msvcrt.open_osfhandle(ours, 0), msvcrt.open_osfhandle(theirs, 0)

    def talk(self, *words, typed=""):
        """(exit code, what was shown) of a run in such a terminal."""
        with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as folder:
            place, (keys, stdin), (shown, stdout) = Place(Path(folder) / "p", {}), self.pipe("from-master"), self.pipe("to-master")
            process = subprocess.Popen([sys.executable, str(HERE / "pretend_air.py"), *words], stdin=stdin, stdout=stdout, stderr=stdout, cwd=place.work,
                                       env=place.env)
            os.close(stdin)
            os.close(stdout)
            os.write(keys, typed.encode())
            text = b""
            try:
                while piece := os.read(shown, 65536):
                    text += piece
            except OSError:
                pass                        # the other end is gone
            code = process.wait(20)
            os.close(keys)
            os.close(shown)
            return code, text.decode("utf-8").replace("\r\n", "\n")

    def test_a_conversation(self):
        code, shown = self.talk(typed="tell me a joke\n/remember me gusta el té\n/remember\nexit\n")
        self.assertEqual(code, 0, shown)
        self.assertIn("LAL Air", shown)
        self.assertIn("Heard: tell me a joke", shown)
        self.assertRegex(shown, r"- me gusta el té\n")

    def test_one_request_does_not_wait_for_a_pipe(self):
        code, shown = self.talk("tell me a joke")
        self.assertEqual(code, 0, shown)
        self.assertRegex(shown, r"Heard: tell me a joke\n+$")
        self.assertNotIn("pipe", shown)


class Commands(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        home = mock.patch.dict(os.environ, {"LAL_AIR_HOME": folder.name})
        home.start()
        self.addCleanup(home.stop)
        self.addCleanup(setattr, threading, "excepthook", threading.excepthook)
        self.store = Store()
        self.store.set("url", NOBODY)
        self.desk, self.guide = mock.Mock(), mock.Mock()
        self.agent = mock.Mock(desk=self.desk, guide=self.guide)
        self.terminal = mock.Mock(agent=self.agent, say=Speech(lang="en"))
        self.commands = cli.commands(self.store, self.terminal)

    def do(self, name, text=""):
        return self.commands[name][1](text)

    def test_the_button_of_a_headset(self):
        self.assertIn("/headset previous", self.do("headset", ""))
        self.assertIn("previous", self.do("headset", "anterior"))
        self.assertEqual(self.store["headset"], "previous")
        self.do("headset", "volume")
        self.assertEqual(self.store["headset"], "previous", "what does not exist changes nothing")
        self.do("headset", "none")
        self.assertEqual(self.store["headset"], "")

    def saved(self, key):
        return Store(self.store.home)[key]

    def test_settings(self):
        for name, said, meant in (("online", "Yes", "yes"), ("online", "no", "no"), ("screen", "off", "no"),
                                  ("screen", "sí", "yes")):
            self.assertIn(meant, self.do(name, said))
            self.assertEqual(self.saved(name), meant)
        self.assertIn("ask, yes, no", self.do("online", "maybe"))
        self.assertEqual(self.saved("online"), "no")
        self.assertIn("(of: ask, yes, no)", self.do("online"))

    def test_switching_the_screen_off_lets_go_of_it(self):
        self.do("screen")
        self.agent.forget_screen.assert_not_called()
        self.do("screen", "no")
        self.agent.forget_screen.assert_called_once()

    def test_shortcuts(self):
        for said, meant in (("Ctrl + Alt + A", "ctrl+alt+a"), ("control shift espacio", "ctrl+shift+space"), ("windows-f9", "win+f9"),
                            ("a", None), ("shift+a", None), ("ctrl", None), ("ctrl+hello", None), ("none", ""), ("ninguno", "")):
            before = self.saved("shortcut")
            self.do("shortcut", said)
            self.assertEqual(self.saved("shortcut"), before if meant is None else meant, said)

    def test_the_set_up_inside_a_conversation(self):
        for good, told in ((True, "Claude answers and has the tools."), (False, "Open a terminal, write claude, and sign in.")):
            with mock.patch("air.core.claude.check", return_value=[(good, told)]):
                self.assertIn(told, self.do("setup"))

    def test_another_model(self):
        """A Claude by its short name, or one on this computer by its own."""
        brain = self.agent.brain = brain_for(self.store, threading.Event())
        self.assertIn("**Claude Sonnet** (of: haiku, sonnet, opus. On this computer: –)", self.do("model"))
        for said in ("opus", "Claude Haiku"):
            self.do("model", said)
            self.assertEqual((brain.online.name, self.saved("online_mind")), (said.split()[-1].lower(),) * 2)
        self.assertRegex(self.do("model", "seer"), "One of these: haiku, sonnet, opus(.|\n)*Start the program Ollama")
        with mock.patch("air.brain.Brain.installed", return_value=["seer:4b", "small:1b", "small:2b"]):
            self.assertIn("small:1b, small:2b", self.do("model", "small"), "which of them?")
            self.assertEqual(brain.online.name, "haiku")
            self.assertEqual(self.do("model", "seer"), "**seer:4b**")
            self.assertEqual((brain.online, brain.settings.mind, self.saved("online_mind"), self.saved("mind")), (None, "seer:4b", "", "seer:4b"))
            self.assertIn("**seer:4b** (of: haiku", self.do("model"))

    def test_what_to_leave_alone(self):
        self.do("avoid", "KeePass")
        self.desk.leave_alone.assert_called_with(["KeePass"])
        self.assertEqual(self.saved("avoid"), ["KeePass"])
        self.do("avoid", "keepass")
        self.assertEqual(self.saved("avoid"), [])

    def test_in_spanish(self):
        self.terminal.say = Speech(lang="es")
        self.assertIn("Leer páginas web públicas", self.do("online"))
        self.assertTrue(all(len(about) == 2 and all(about) for about, _ in self.commands.values()))
        self.assertIn("Decilo con tus palabras", self.do("help"))

    def bar(self, module, *words):
        """(exit code, what was printed) of `air bar` with this in place of the real one."""
        with mock.patch.dict(sys.modules, {"air.bar": module}), mock.patch("sys.stderr", io.TextIOWrapper(io.BytesIO())) as err:
            code = cli.main([*words, "bar"])
            err.flush()
            return code, err.buffer.getvalue().decode()

    def test_the_request_bar(self):
        code, told = self.bar(None)
        self.assertEqual(code, 3)
        self.assertIn("request bar", told)
        ran = mock.Mock(run=mock.Mock(return_value=None))
        self.assertEqual(self.bar(ran, "-m", "haiku"), (0, ""))
        self.assertEqual(ran.run.call_args.args[0]["online_mind"], "haiku")

    def test_the_call_and_its_place_on_the_desktop(self):
        ran, entry = mock.Mock(run=mock.Mock(return_value=0)), mock.Mock()
        entry.put.return_value, entry.remove.return_value = "It is on the desktop.", "It is gone."
        with mock.patch.dict(sys.modules, {"air.call": ran, "air.shortcut": entry}), \
                mock.patch.object(sys.modules["air"], "shortcut", entry, create=True):
            self.assertEqual(cli.main(["-m", "haiku", "call"]), 0)
            self.assertEqual(ran.run.call_args.args[0]["online_mind"], "haiku")
            for words, told in ((["shortcut"], "It is on the desktop."), (["shortcut", "remove"], "It is gone.")):
                with mock.patch("sys.stdout", io.TextIOWrapper(io.BytesIO())) as out:
                    self.assertEqual(cli.main(words), 0)
                self.assertEqual(out.buffer.getvalue().decode().strip(), told)
        self.assertEqual((entry.put.call_count, entry.remove.call_count), (1, 1))

    @unittest.skipUnless(sys.platform == "win32", "only Windows starts programs without a terminal in this way")
    def test_a_problem_is_seen_without_a_terminal(self):
        import ctypes
        ran = mock.Mock(run=mock.Mock(side_effect=Trouble("The screen helper did not start.", "air doctor")))
        with mock.patch.dict(sys.modules, {"air.call": ran}), mock.patch.object(ctypes, "WinDLL") as windows, mock.patch("sys.stderr", None):
            self.assertEqual(cli.main(["call"]), 3)
        box = windows.return_value.MessageBoxW
        self.assertEqual(box.call_args.args[1:3], ("The screen helper did not start. air doctor", "LAL Air"))

    def test_a_problem_is_seen_on_a_desktop_of_linux(self):
        """The entry starts `air call` without a terminal. What is printed there ends in the journal of the system, where nobody looks."""
        def shown(*there, argument="call", terminal=False):
            screen = mock.Mock(isatty=lambda: terminal)
            with mock.patch.object(cli.sys, "platform", "linux"), mock.patch.object(cli.sys, "argv", ["start.py", argument]), \
                    mock.patch("sys.stderr", screen), mock.patch("sys.stdin", screen), \
                    mock.patch("air.cli.which", lambda name: name if name in there else ""), mock.patch("subprocess.Popen") as started:
                cli.complain("GTK is missing.\x07")
            return started.call_args and started.call_args.args[0]
        self.assertEqual(shown("xmessage", "zenity"), ["zenity", "--error", "--no-markup", "--title=LAL Air", "--text=GTK is missing."])
        self.assertEqual(shown("xmessage"), ["xmessage", "-center", "GTK is missing."])
        for nothing in (shown(), shown("zenity", terminal=True), shown("zenity", argument="doctor")):
            self.assertIsNone(nothing)

    def test_speaking_instead_of_typing(self):
        ears = mock.Mock()
        ears.missing.return_value, ears.fetch.return_value, ears.listen.return_value = "It is missing.", False, "open the calculator"
        with mock.patch("air.voice.Ears", return_value=ears):
            self.assertIn("got nothing", self.do("voice"))
            ears.listen.assert_not_called()                     # nobody said yes, so the microphone stays closed
            ears.missing.return_value = ""
            self.assertEqual(self.do("voice"), "")
            self.agent.handle.assert_called_once_with("open the calculator")
            self.assertLess([call[0] for call in self.agent.mock_calls].index("hush"), [call[0] for call in self.agent.mock_calls].index("handle"))
            ears.listen.return_value = ""
            self.assertIn("heard nothing", self.do("voice"))
            ears.listen.side_effect = Trouble("There is no microphone.")
            self.assertEqual(self.do("voice"), "There is no microphone.")
        self.agent.handle.assert_called_once()

    def test_getting_what_hearing_needs(self):
        for fetched, problem, code in ((False, "", 1), (True, "", 0), (True, "There is no microphone.", 3)):
            ears = mock.Mock()
            ears.fetch.return_value, ears.ready.return_value = fetched, problem
            with mock.patch("air.voice.Ears", return_value=ears), mock.patch("sys.stderr", io.TextIOWrapper(io.BytesIO())) as err:
                self.assertEqual(cli.main(["voice"]), code)
                err.flush()
                self.assertEqual(err.buffer.getvalue().decode().strip(), problem)
            ears.listen.assert_not_called()

    def test_reading_aloud(self):
        self.agent.mouth.return_value.ready.return_value = "Windows has no voice for English."
        self.assertIn("no voice", self.do("aloud", "yes"))
        self.assertEqual(self.saved("aloud"), "yes")
        self.assertNotIn("no voice", self.do("aloud", "no"))

    def test_failures_become_one_sentence(self):
        self.agent.command.side_effect = Trouble("There is no folder x.", "Choose another.")
        self.assertEqual(self.do("folder", "x"), "There is no folder x. Choose another.")
        self.agent.command.side_effect = KeyError("x")
        self.assertIn("(KeyError: 'x')", self.do("new"))

        def run(store):
            thread = threading.Thread(target=lambda: 1 / 0)
            thread.start()
            thread.join()
        self.assertEqual(self.bar(mock.Mock(run=run)), (0, ""))         # not into the middle of a conversation
        journals = "".join(path.read_text(encoding="utf-8") for path in self.store.home.rglob("*.jsonl"))
        self.assertIn("KeyError", journals)
        self.assertIn("ZeroDivisionError", journals)

    def test_the_empty_device_is_nobody(self):
        with open(os.devnull) as nothing:
            self.assertFalse(console.somebody_at(nothing))

    def test_what_goes_with_the_program_is_kept(self):
        agent = mock.Mock(parts={}, guide=None)
        self.assertEqual(cli.keeps(None), ())
        self.assertEqual(cli.keeps(agent), ())
        agent.guide = mock.Mock(shown={"card"})
        self.assertEqual(cli.keeps(agent), ("drawing stays", True))
        agent.guide.shown = set()
        self.assertEqual(cli.keeps(agent), ())
        agent.parts["quick"] = mock.Mock(timers=[1])
        self.assertEqual(cli.keeps(agent), ("timer stays", False))

    def test_a_drawing_stays_for_a_while_without_a_terminal(self):
        agent, owner = mock.Mock(parts={}, guide=mock.Mock(shown={"card"})), mock.Mock(say=Speech(lang="en"))
        with mock.patch.object(cli, "STAYS", 0.5):
            began = time.monotonic()
            cli.stay(agent, owner, person=False)
        self.assertGreater(time.monotonic() - began, 0.45)
        owner.tell.assert_called_once_with("note", "The drawing stays for 0.5 seconds.")
        threading.Timer(0.3, agent.guide.shown.clear).start()       # its × was pressed
        began = time.monotonic()
        cli.stay(agent, owner, person=False)
        self.assertLess(time.monotonic() - began, 2)

    def test_ends(self):
        for outcome, code in (("done", 0), ("answered", 0), ("partial", 1), ("failed", 1), ("declined", 1), ("stopped", 130)):
            self.assertEqual(cli.end_of(Result(outcome, "")), code, outcome)
        self.assertEqual((cli.end_of(None), cli.end_of(Result("failed", "", data={"setup": True}))), (130, 3))


if __name__ == "__main__":
    unittest.main()

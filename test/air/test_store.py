"""Settings and the journal on the disk."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.basics import Trouble
from air.store import DEFAULTS, SESSIONS, Store


class Settings(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = pathlib.Path(folder.name) / "new" / "home"

    def test_they_are_kept(self):
        Store(self.home).set("aloud", "yes")
        self.assertEqual(Store(self.home)["aloud"], "yes")
        self.assertRaises(KeyError, Store(self.home).set, "colour", "red")

    def test_for_one_session_only(self):
        store = Store(self.home)
        store.for_now("online", "no")
        store.for_now("online", "yes")
        store.set("aloud", "yes")           # writes the file
        self.assertEqual((store["online"], Store(self.home)["online"], Store(self.home)["aloud"]), ("yes", DEFAULTS["online"], "yes"))
        store.set("online", "no")           # now the owner has decided it for good
        self.assertEqual(Store(self.home)["online"], "no")

    def write(self, text):
        self.home.mkdir(parents=True, exist_ok=True)
        (self.home / "settings.json").write_text(text, encoding="utf-8")

    def test_a_file_that_nobody_can_read(self):
        for text in ("{ not json", '["a list"]', '{"avoid": ["KeePass"], "screen": "yes", "online": "yes"'):
            self.write(text)
            with self.subTest(text):
                store = Store(self.home)
                self.assertEqual((store["screen"], store["online"], store["aloud"]), ("no", "no", "no"))     # what was to be left alone is not known
                self.assertIn("settings.json", store.problem)
                store.remember("Answer briefly")
                kept = [path.read_text(encoding="utf-8") for path in self.home.glob("settings-damaged-*.json")]
                self.assertIn(text, kept)
                store = Store(self.home)
                self.assertEqual((store["screen"], store["instructions"], store.problem), ("no", ["Answer briefly"], ""))
                store.set("screen", "yes")
                self.assertEqual(Store(self.home)["screen"], "yes")

    def test_a_file_that_another_program_holds(self):
        self.write('{"screen": "yes", "online": "yes", "avoid": ["KeePass"]}')
        read, times = pathlib.Path.read_text, [3]

        def held(path, *args, **more):
            if path.name == "settings.json" and times[0]:
                times[0] -= 1
                raise PermissionError(13, "Permission denied")
            return read(path, *args, **more)
        with mock.patch.object(pathlib.Path, "read_text", held):
            store = Store(self.home)                                            # for a moment only
            self.assertEqual((store["screen"], store["online"], store.problem), ("yes", "yes", ""))
            times[0] = 10 ** 9
            with mock.patch("air.store.patiently", lambda job: job()):          # for a long time
                store = Store(self.home)
                self.assertEqual((store["screen"], store["online"], "settings.json" in store.problem), ("no", "no", True))
                self.assertRaises(Trouble, store.set, "aloud", "yes")
            times[0] = 0
            store.refresh()                                                     # it is free again, and as it was
        self.assertEqual((store["screen"], store["online"], store["avoid"], store.problem), ("yes", "yes", ["KeePass"], ""))
        self.assertEqual([path.name for path in self.home.iterdir()], ["settings.json"])

    def test_writing_waits_until_the_file_is_free(self):
        replace, times = os.replace, [3]

        def held(old, new):
            if times[0]:
                times[0] -= 1
                raise PermissionError(13, "Permission denied")
            replace(old, new)
        with mock.patch("os.replace", held):
            Store(self.home).set("aloud", "yes")
        self.assertEqual((Store(self.home)["aloud"], len(list(self.home.iterdir()))), ("yes", 1))

    def test_the_folder_is_for_the_owner_alone(self):
        self.home.mkdir(parents=True)
        self.home.chmod(0o755)
        with mock.patch("sys.platform", "linux"), mock.patch.object(pathlib.Path, "chmod") as chmod:
            Store(self.home).set("aloud", "yes")            # the settings are the first thing that is written there
        chmod.assert_called_with(0o700)

    def test_a_value_that_makes_no_sense(self):
        for text, key, value, screen in (('{"online_mind": "qwen"}', "online_mind", "sonnet", "yes"), ('{"screen": false}', "screen", "no", "no"),
                                         ('{"avoid": "KeePass"}', "avoid", [], "no"), ('{"online": "never"}', "online", "no", "yes"),
                                         ('{"aloud": "yes", "new in the next version": 3}', "aloud", "yes", "yes")):
            self.write(text)
            with self.subTest(text):
                store = Store(self.home)
                self.assertEqual((store[key], store["screen"]), (value, screen))
                self.assertEqual(key in store.problem, key != "aloud")
        store.set("aloud", "no")
        self.assertIn("new in the next version", (self.home / "settings.json").read_text(encoding="utf-8"))

    def test_two_windows(self):
        one, other = Store(self.home), Store(self.home)
        one.set("avoid", ["KeePass"])
        one.remember("Answer briefly")
        other.remember("Use metres")
        self.assertEqual((Store(self.home)["avoid"], Store(self.home)["instructions"]), (["KeePass"], ["Answer briefly", "Use metres"]))
        self.assertEqual(other["avoid"], ["KeePass"])
        one.refresh()
        self.assertEqual(one["instructions"], ["Answer briefly", "Use metres"])
        one.values["folder"] = "elsewhere"
        other.set("aloud", "yes")
        one.refresh()
        self.assertEqual((one["aloud"], one["folder"]), ("yes", "elsewhere"))

    def test_instructions(self):
        store = Store(self.home)
        for text in ("Answer  briefly", "Answer briefly", "Use metres"):
            store.remember(text)
        self.assertEqual(Store(self.home)["instructions"], ["Answer briefly", "Use metres"])
        self.assertEqual((store.forget("METRES"), store.forget("nothing")), (["Use metres"], []))

    def test_only_some_journals_are_kept(self):
        folder = Store(self.home).data("sessions")
        for i in range(SESSIONS + 5):
            (folder / f"2020-01-01_00-00-{i:03}.jsonl").write_text("{}")
        store = Store(self.home)
        store.write_down("request", text="¿Sí?")
        journals = sorted(folder.glob("*.jsonl"))
        self.assertEqual(len(journals), SESSIONS + 1)
        self.assertEqual(json.loads(journals[-1].read_text(encoding="utf-8"))["text"], "¿Sí?")

    def test_an_interrupted_request(self):
        folder = Store(self.home).data("sessions")
        lines = [{"kind": "request", "text": "tidy up"}, {"kind": "act", "ok": True, "text": "Moved a.txt."}]
        text = "\n".join(map(json.dumps, lines)) + '\n{"kind": "act", "te'                 # the power failed while this was written
        gone = subprocess.Popen([sys.executable, "-c", ""])
        gone.wait()
        (folder / f"2030-01-01_00-00-00_{gone.pid}.jsonl").write_text(text, encoding="utf-8")
        self.assertEqual(Store(self.home).unfinished(), ("tidy up", ["Moved a.txt."]))
        busy = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        try:
            (folder / f"2030-01-01_00-00-01_{busy.pid}.jsonl").write_text(text, encoding="utf-8")
            self.assertIsNone(Store(self.home).unfinished())                                 # another window is just doing it
        finally:
            busy.communicate(b"\n")

    def test_what_an_interrupted_request_did_on_the_screen(self):
        folder = Store(self.home).data("sessions")
        lines = [{"kind": "request", "text": "find the prices and open the notes"}, {"kind": "way", "ability": "research"},
                 {"kind": "act", "ok": True, "text": "Searched the web."}, {"kind": "way", "ability": "operate"},
                 {"kind": "act", "ok": True, "text": "Opened “Notes”.\u2028"}]
        (folder / "2030-01-01_00-00-00_x.jsonl").write_text("\n".join(json.dumps(line, ensure_ascii=False) for line in lines), encoding="utf-8")
        self.assertEqual(Store(self.home).unfinished(), ("find the prices and open the notes", ["Opened “Notes”.\u2028"]))

    def test_forgetting(self):
        store, kept = Store(self.home), ("settings.json", "tips/mine.txt", "voice/model.bin", "desk/helper.exe")
        store.write_down("request", text="HIV test result.pdf")
        for name in ("history.jsonl", "map/names.txt", "ways/notes.json", "logs/desk.log", "study/pages.db", "study/library.db", "clerk/1.json",
                     "workshop/2030-01-01/task.json", "workshop/2030-01-01/0", *kept):
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.home / name).write_text("HIV test result.pdf")
        unlink = pathlib.Path.unlink

        def held(path, **more):
            if path.name == "desk.log":
                raise PermissionError(13, "Permission denied")
            unlink(path, **more)
        with mock.patch.object(pathlib.Path, "unlink", held):
            self.assertEqual(store.forget_past(), 10)
        full = [path.relative_to(self.home).as_posix() for path in self.home.rglob("*") if path.is_file() and path.stat().st_size]
        self.assertEqual(sorted(full), sorted(kept))
        (self.home / "history.jsonl").write_text("x")
        with mock.patch.object(pathlib.Path, "unlink", side_effect=PermissionError), mock.patch("os.truncate", side_effect=PermissionError):
            with self.assertRaisesRegex(Trouble, "history.jsonl"):
                store.forget_past()

    def test_what_was_read_is_not_kept(self):
        store = Store(self.home)
        store.write_down("act", text="“Sign in” shows: Your new password is hunter2", ok=True, how="done")
        store.write_down("result", outcome="answered", text="The file says:\nthe code is hunter2")
        store.write_down("act", text="Pressed button “Save”.", ok=True)
        store.write_down("result", outcome="failed", text="It did not work: the disk is full.")
        text = store.journal.read_text(encoding="utf-8")
        self.assertNotIn("hunter2", text)
        for kept in ("“Sign in” shows", "Pressed button “Save”.", "the disk is full"):
            self.assertIn(kept, text)

    def test_long_texts_are_not_kept(self):
        store = Store(self.home)
        store.write_down("act", text="x" * 3000)
        store.write_down("request", text="y" * 3000)
        lines = store.journal.read_text(encoding="utf-8").splitlines()
        self.assertLess(len(lines[0]), 500)
        self.assertGreater(len(lines[1]), 3000)
        self.assertEqual((store.forget_past(), list(self.home.rglob("*.jsonl"))), (1, []))


if __name__ == "__main__":
    unittest.main()

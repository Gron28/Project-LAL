"""The record of the core, with real files: it must be there after a crash, stay small, hold no secret, and be gone when the owner says so."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "src"
sys.path[:0] = [str(SOURCE), str(pathlib.Path(__file__).resolve().parent)]
from air.basics import Window
from air.core.kinds import Pane, Shot
from air.core.record import FILES, HIDDEN, PICTURES, Record, code

PICTURE = b"\xff\xd8\xff\xe0 a picture"


def shot(private=False, front="1", panes=None, picture=PICTURE):
    lies = [Pane(Window("1", "Notes")), Pane(Window("2", "Bank"), private=private)]
    return Shot(picture, (800, 600), (0, 0, 800, 600), 0, lies if panes is None else panes, front)


class Written(unittest.TestCase):
    def setUp(self):
        self.kept = tempfile.TemporaryDirectory()
        self.addCleanup(self.kept.cleanup)
        self.folder = pathlib.Path(self.kept.name) / "record"

    def lines(self):
        return [json.loads(line) for path in sorted(self.folder.glob("*.jsonl")) for line in path.read_text(encoding="utf-8").splitlines()]

    def test_one_line_per_step(self):
        record = Record(self.folder)
        record.step("tool", name="computer", arguments={"actions": [{"action": "type", "text": "añó 🙂"}]}, ok=True, seconds=0.2)
        record.step("sent", done=3, of=4, over=(1, "w", ""), found={"b"}, data=b"12345", other=Window("1", "Notes"))
        began, tool, sent = self.lines()
        self.assertEqual((began["kind"], began["code"], began["folder"]), ("began", code(), str(SOURCE / "air")),
            "which code ran stands in the first line")
        self.assertRegex(began["code"], r"^[0-9a-f]{12}$")
        self.assertEqual(tool["arguments"]["actions"][0]["text"], "añó 🙂")
        self.assertEqual((sent["over"], sent["found"], sent["data"]), ([1, "w", ""], ["b"], "5 bytes"))
        self.assertIn("Notes", sent["other"])
        self.assertAlmostEqual(tool["at"], time.time(), delta=5)

    def test_a_line_survives_the_end_of_the_process(self):
        """The program is killed right after a step, as when the owner ends it because it does something wrong."""
        script = ("import sys, time; sys.path.insert(0, sys.argv[1]); from air.core.record import Record\n"
                  "record = Record(sys.argv[2]); record.step('press', name='the last one'); print('written', flush=True); time.sleep(60)")
        process = subprocess.Popen([sys.executable, "-c", script, str(SOURCE), str(self.folder)], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(process.stdout.readline().strip(), "written")
        finally:
            process.kill()
            process.wait()
            process.stdout.close()
        self.assertEqual(self.lines()[-1]["name"], "the last one")

    def test_only_the_last_pictures_and_files_stay(self):
        record = Record(self.folder)
        names = [record.picture(shot()) for _ in range(PICTURES + 1)]
        self.assertEqual(len(set(names)), PICTURES + 1)
        self.assertEqual(sorted(path.name for path in self.folder.glob("*.jpg")), sorted(names[1:]))
        self.assertEqual((self.folder / names[-1]).read_bytes(), PICTURE)
        self.assertTrue(record.picture(shot(picture=b"\x89PNG..")).endswith(".png"))
        self.assertEqual(len([*self.folder.glob("*.jpg"), *self.folder.glob("*.png")]), PICTURES)
        for number in range(FILES + 5):
            (self.folder / f"20200101-0000{number:02}-1.jsonl").write_text("{}\n")
        Record(self.folder).step("x")
        files = sorted(path.name for path in self.folder.glob("*.jsonl"))
        self.assertEqual(len(files), FILES)
        self.assertGreater(files[-1], "2026")

    def test_no_picture_of_what_is_private(self):
        record = Record(self.folder)
        self.assertEqual(record.picture(shot(private=True, front="2")), "")
        self.assertEqual(record.picture(shot(panes=[])), "", "nobody knows what is in it")
        self.assertEqual(record.picture(shot(picture=b"")), "")
        self.assertEqual(list(self.folder.glob("*")) if self.folder.exists() else [], [])
        self.assertTrue(record.picture(shot(private=True)), "it lies behind, and it is painted over")

    def test_no_secret_in_any_byte(self):
        # Put together here, so that no program that looks for keys in this repository finds one
        known = "correct horse battery"
        secrets = ["gh" + "p_" + "a1B2" * 9, "sk" + "-ant-" + "x9" * 20, "AK" + "IA" + "Q7" * 8, "ey" + "Jhbg" * 4 + "." + "ab12" * 5 + "." + "zz",
            "4111 1111 1111 1111",
                   "hunter2!", "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\n-----END RSA " + "PRIVATE KEY-----"]
        record = Record(self.folder)
        record.secret(known)
        record.step("tool", text=f"I typed {known} there", deep=[{"a": (known,)}], **{known.replace(" ", "_"): 1})
        for secret in secrets:
            record.step("tool", text=f"password: {secret} and more", plain=f"see {secret} here" if secret != "hunter2!" else "", names={secret: 1}
                if secret != "hunter2!" else {})
        record.step("tool", address="https://ana:s3cret@example.org/x", error=ValueError(known))
        record.began(model=known, card="4111-1111-1111-1111")
        written = b"".join(path.read_bytes() for path in self.folder.glob("*"))
        for secret in [known, *secrets, "s3cret", "MIIabc"]:
            self.assertNotIn(secret.encode(), written, secret[:6])
        self.assertIn(HIDDEN.encode(), written)

    def test_a_password_that_was_said(self):
        record = Record(self.folder)
        for text, secret in (("type my password is Gatito", "Gatito"), ("la contraseña es gatito", "gatito"),
                ("mi clave es: caballo azul", "caballo"), ("the password for the wifi is montevideo", "montevideo"),
                ("la contraseña del wifi es montevideo", "montevideo"),
                ("the pin is 4821, go on", "4821"), ("el código es 482193", "482193"), ("my password's gatito", "gatito")):
            record.step("words", who="owner", text=text)
            self.assertNotIn(secret, self.lines()[-1]["text"])
            self.assertIn(HIDDEN, self.lines()[-1]["text"])
        record.secret("Sup3rS3cret!")
        record.step("tool", name="computer", arguments={"actions": [{"action": "type", "text": "Sup3rS3cret!"}]}, ok=False)
        self.assertNotIn(b"Sup3rS3cret!", b"".join(path.read_bytes() for path in self.folder.glob("*")))

    def test_ordinary_words_stay(self):
        record = Record(self.folder)
        for text in ("the password field is empty", "Where is my secret garden?", "call 341 555 0199 at 20:15", "It costs 1200.50 on 2026-12-25",
                "a token of love", "the password is wrong", "la contraseña es incorrecta", "the token is spent", "the code is broken",
                "the password is not saved", "la clave es muy corta", "the pin is in the drawer",
                "The password is typed by the owner. Tell them that the field is ready", "la contraseña es escrita por vos",
                "14 files, 1366 768 1920 1080", "pythagoras-and-the-skeleton-of-a-very-long-word"):
            record.step("words", text=text)
            self.assertEqual(self.lines()[-1]["text"], text)

    def test_forget(self):
        record = Record(self.folder)
        record.step("words", text="something private")
        record.picture(shot())
        self.assertEqual(record.forget(), [])
        self.assertEqual(list(self.folder.glob("*")), [])
        record.step("words", text="new")
        self.assertEqual([line["kind"] for line in self.lines()], ["began", "words"], "it goes on, in a new file with its first line")
        self.assertEqual(Record(self.folder / "never made").forget(), [])

    @unittest.skipUnless(sys.platform == "win32", "elsewhere a file that is open can be deleted")
    def test_forget_while_another_program_reads(self):
        record = Record(self.folder)
        record.step("words", text="something private")
        script = "import sys, time; file = open(sys.argv[1]); print('open', flush=True); time.sleep(60)"
        process = subprocess.Popen([sys.executable, "-c", script, str(next(self.folder.glob("*.jsonl")))], stdout=subprocess.PIPE, text=True)
        try:
            process.stdout.readline()
            left = record.forget()
            self.assertEqual(len(left), 1)
            self.assertEqual((self.folder / left[0]).read_bytes(), b"", "it is empty at least")
        finally:
            process.kill()
            process.wait()
            process.stdout.close()

    def test_a_full_disk_stops_nothing(self):
        record = Record(self.folder)
        record.step("one")
        with mock.patch("builtins.open", side_effect=OSError(28, "No space left on device")):
            record.step("two")
        with mock.patch.object(pathlib.Path, "write_bytes", side_effect=OSError(28, "No space left on device")):
            self.assertEqual(record.picture(shot()), "")
        record.step("three")
        self.assertEqual([line["kind"] for line in self.lines()], ["began", "one", "three"])
        self.assertEqual(record.lost, 2)
        (pathlib.Path(self.kept.name) / "file").write_text("x")
        nowhere = Record(pathlib.Path(self.kept.name) / "file" / "record")
        nowhere.step("one")
        self.assertEqual((nowhere.picture(shot()), nowhere.forget()), ("", []))
        loop = []
        loop.append(loop)
        record.step("four", loop=loop)
        record.step("five")
        self.assertEqual(self.lines()[-1]["kind"], "five")

    def test_the_owner_can_read_what_was_said_and_done(self):
        record = Record(self.folder)
        self.assertIsNone(record.readable("You", "yes"), "nothing was said yet")
        record.step("words", who="Owner", text="Delete the old plan.")
        record.step("tool", name="change_files", arguments={"do": "delete"}, ok=True, seconds=0.2)
        record.step("question", text="May I delete “Plan.txt”?", answer="yes", seconds=2)
        record.step("words", who="Done", text="change_files: Put 1 file into the recycle bin.")
        record.step("words", who="Done", text="computer: Sent 1 of 1: wait.")
        record.step("words", who="Done", text="find_files: 8 found in C:/Plans.")
        record.step("words", who="Done", text="edit_file: Changed 1 place in C:/Plans/a.txt. Around line 3 it says now:")
        record.step("words", who="Air", text="It is\ngone.")
        path = record.readable("Vos", "sí")
        day, *lines = path.read_text("utf-8").split("\n\n")
        self.assertTrue(day.startswith("LAL Air, 2"), day)
        self.assertEqual([line.strip().partition("  ")[2] for line in lines], ["Vos: Delete the old plan.", "LAL Air: May I delete “Plan.txt”? – sí",
            "– Put 1 file into the recycle bin.", "– Changed 1 place in C:/Plans/a.txt.", "LAL Air: It is gone."])
        self.assertEqual(record.forget(), [])
        self.assertFalse(path.exists(), "it is forgotten with the rest")

    def test_many_threads(self):
        record = Record(self.folder)
        threads = [threading.Thread(target=lambda n=n: [record.step("x", n=n, text="y" * 500) for _ in range(40)]) for n in range(8)]
        [thread.start() for thread in threads]
        [thread.join() for thread in threads]
        lines = self.lines()
        self.assertEqual(len([line for line in lines if line["kind"] == "x"]), 320)
        self.assertEqual(lines[0]["kind"], "began")
        self.assertEqual([line["kind"] for line in lines].count("began"), 1)

    def test_it_is_quick(self):
        record = Record(self.folder)
        record.step("x")
        began = time.perf_counter()
        for _ in range(200):
            record.step("tool", name="computer", answer="z" * 2000)
        self.assertLess((time.perf_counter() - began) / 200, 0.02, "seconds for one line")
        self.assertLess(max(len(json.dumps(line)) for line in self.lines()), 5000)
        record.step("long", text="w" * 100_000)
        self.assertLess(os.path.getsize(next(self.folder.glob("*.jsonl"))), 1_000_000)


if __name__ == "__main__":
    unittest.main()

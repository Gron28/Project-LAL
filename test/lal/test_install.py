"""The installation, into a home that is not real."""
import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from pretend import Case
from lal import VERSION, air, here, install, server

ROOT = Path(__file__).resolve().parents[2]


class Install(Case):
    def setUp(self):
        super().setUp()
        here.desktop().mkdir(parents=True, exist_ok=True)
        source = self.home / "download"
        for name, text in (("src/lal/__init__.py", "new"), ("src/lal/__pycache__/x.pyc", ""), ("src/air/basics.py", ""), ("src/start_lal.py", ""), ("lal", "#!/bin/sh"), ("lal.cmd", "@echo off"), ("air", "#!/bin/sh"), ("air.cmd", "@echo off"), ("README.md", "")):
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            (source / name).write_text(text)
        self.program, self.word, self.entry = self.places = self.home / "Programs/LAL", self.home / "bin/lal.cmd", self.home / "menu/LAL.lnk"
        self.made = []
        for change in (mock.patch.object(install, "SOURCE", source), mock.patch.object(install, "places", lambda: self.places),
                       mock.patch.object(here, "make_shortcut", lambda name, start, icon, place: self.made.append((place, start)))):
            change.start()
            self.addCleanup(change.stop)

    def run_it(self, *words, says=""):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), mock.patch("builtins.input", lambda _: says):
            return install.main(list(words)), out.getvalue()

    def test_a_first_installation_and_an_update(self):
        code, said = self.run_it("--yes")
        self.assertEqual(code, 0, said)
        self.assertEqual((self.program / "src/lal/__init__.py").read_text(), "new")
        self.assertFalse(list(self.program.rglob("__pycache__")))
        self.assertEqual({place for place, _ in self.made}, {here.shortcut("LAL"), self.entry})
        (self.program / "src/lal/left over.py").write_text("")
        (self.program / "parts").mkdir()
        self.assertEqual(self.run_it("--yes")[0], 0)
        self.assertFalse((self.program / "src/lal/left over.py").exists())
        self.assertEqual(sorted(p.name for p in self.program.iterdir()), sorted(["src", "parts", *(("lal.cmd", "air.cmd") if install.WINDOWS else ("lal", "air"))]))

    def test_without_a_yes_nothing_changes(self):
        self.assertEqual(self.run_it(says="n")[0], 1)
        self.assertFalse(self.program.exists())
        with mock.patch("builtins.input", side_effect=EOFError), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(install.main([]), 1)
        self.assertFalse(self.program.exists())

    def test_a_failure_leaves_the_old_one(self):
        self.run_it("--yes")
        (self.program / "src/lal/__init__.py").write_text("old")
        with mock.patch.object(install.shutil, "copytree", side_effect=OSError("disk full")):
            code, said = self.run_it("--yes")
        self.assertEqual(code, 1)
        self.assertIn("disk full", said)
        self.assertEqual((self.program / "src/lal/__init__.py").read_text(), "old")
        rename = Path.rename
        with mock.patch.object(Path, "rename", lambda self_, to: (_ for _ in ()).throw(OSError("in use")) if self_.name == "src.new" else rename(self_, to)):
            self.assertEqual(self.run_it("--yes")[0], 1)
        self.assertEqual((self.program / "src/lal/__init__.py").read_text(), "old")

    def test_a_command_of_another_program_stays(self):
        self.word.parent.mkdir()
        self.word.write_text("@echo something else")
        code, said = self.run_it("--yes")
        self.assertEqual((code, self.word.read_text()), (0, "@echo something else"))
        self.assertIn("Another program has the name lal", said)


    def test_what_a_power_cut_left_is_the_only_lal(self):
        self.run_it("--yes")
        (self.program / "src").rename(self.program / "src.old")
        with mock.patch.object(install.shutil, "copytree", side_effect=OSError("disk full")):
            self.assertEqual(self.run_it("--yes")[0], 1)
        self.assertTrue((self.program / "src/lal/__init__.py").exists())

    def test_without_a_desktop(self):
        here.desktop().rmdir()
        code, said = self.run_it("--yes")
        self.assertEqual((code, [place for place, _ in self.made]), (0, [self.entry]), said)
        self.assertIn("among your programs", said)

    def test_a_lal_that_runs_is_ended_first_unless_it_is_busy(self):
        run = threading.Thread(target=server.run, args=(lambda _: None, 30))
        with contextlib.redirect_stdout(io.StringIO()):
            run.start()
            while not server._open_already():
                time.sleep(.02)
        with mock.patch.object(type(server.JOBS), "busy", lambda _: True):
            code, said = self.run_it("--yes")
        self.assertEqual((code, run.is_alive(), self.program.exists()), (1, True, False))
        self.assertIn("something to finish", said)
        self.assertEqual(self.run_it("--yes")[0], 0)
        run.join(5)
        self.assertFalse(run.is_alive())


class Real(Case):
    def test_air_can_be_installed_out_of_an_installed_lal(self):
        program = self.home / "Programs/LAL"
        program.mkdir(parents=True)
        install.copy(program)
        homes = {name: str(self.home / name) for name in ("LOCALAPPDATA", "APPDATA", "HOME", "XDG_DATA_HOME")}
        Path(homes["HOME"]).mkdir()
        with mock.patch.dict(os.environ, homes), mock.patch.object(air, "OURS", program / "src"):
            plan = air.plan()
        self.assertEqual((plan["version"], plan["here"]), (air.version(program / "src"), ""))
        self.assertIn("voices", str(plan["parts"]))


class Launchers(unittest.TestCase):
    def test_the_launcher_of_this_system_starts_lal_from_any_folder(self):
        with tempfile.TemporaryDirectory() as away:
            (Path(away) / "json.py").write_text("raise SystemExit('the wrong folder was searched')")
            line = [str(ROOT / "lal.cmd"), "version"] if sys.platform == "win32" else ["sh", str(ROOT / "lal"), "version"]
            said = subprocess.run(line, cwd=away, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(said.stdout.strip(), f"LAL {VERSION}", said.stderr)


if __name__ == "__main__":
    unittest.main()

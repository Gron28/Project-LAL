"""The installer in a pretend home: small stand-ins for the large parts, and a shop of its own for the downloads. Nothing of the real computer is used."""
import contextlib
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from air import install, shortcut  # noqa: E402
from air.basics import VERSION, Trouble  # noqa: E402
from air.voice import better, kit  # noqa: E402

facts = lambda data: (len(data), hashlib.sha256(data).hexdigest())
LIBRARY = {"sherpa/lib/one.dll": b"library one " * 9000, "sherpa/lib/two.dll": b"library two"}
HEARS = {"encoder.onnx": b"encoder " * 200_000, "words.txt": b"words"}
SPEAKS = {"ten": {"voice.onnx": b"ten voices " * 50_000, "LICENSE": b"free"}, "breeze": {"model.onnx": b"breeze " * 60_000, "LICENSE": b"free too"}}


class Shop(http.server.BaseHTTPRequestHandler):
    goods, asked, breaks = {}, [], []

    def do_GET(self):
        data, begins = self.goods[self.path[1:]], int(self.headers.get("Range", "bytes=0-")[6:-1])
        self.asked.append((self.path[1:], begins))
        self.send_response(206 if begins else 200)
        self.send_header("Content-Length", str(len(data) - begins))
        self.end_headers()
        if self.breaks:
            self.breaks.pop()
            self.wfile.write(data[begins:len(data) // 2])
            self.connection.close()
            return
        self.wfile.write(data[begins:])

    def log_message(self, *_):
        pass


class Home(unittest.TestCase):
    tried = False           # whether the new copy is really started once, which takes seconds

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        names = {"LOCALAPPDATA": "local", "APPDATA": "roaming", "HOME": "", "USERPROFILE": "", "XDG_DATA_HOME": "share", "TEMP": "temporary"}
        for name in names.values():
            (self.folder / name).mkdir(exist_ok=True)
        self.enterContext(mock.patch.dict(os.environ, {name: str(self.folder / place) for name, place in names.items()}))
        os.environ.pop("LAL_AIR_HOME", None)
        self.program, self.data = install.where(), install.home()
        for place in (self.program, self.data):
            self.assertTrue(place.is_relative_to(self.folder))
        self._parts()
        self.enterContext(mock.patch("air.desktop.windows.build", lambda folder: self.made.append(folder)))
        self.made = []
        if not self.tried:
            few = [file for file in install.files() if file[0].parent != install.HERE or file[0].name in ("basics.py", "__init__.py")][:40]
            few += [file for file in install.files() if file[0].name in ("basics.py", "lal-air.ico", "lal-air.png")]
            self.enterContext(mock.patch.object(install, "files", lambda: few))
            self.enterContext(mock.patch.object(install, "_try"))

    def _parts(self):
        """The same kinds of packages and files as the real ones, but small."""
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, "w") as package:
            for name, data in LIBRARY.items():
                package.writestr(name, data)
        Shop.goods, Shop.asked, Shop.breaks = {"library.whl": wheel.getvalue(), **HEARS}, [], []
        Shop.goods.update({f"breeze/{name}": data for name, data in SPEAKS["breeze"].items()})
        models = {}
        for model, files in (("ten", SPEAKS["ten"]),):
            made = io.BytesIO()
            with tarfile.open(fileobj=made, mode="w:bz2") as package:
                for name, data in files.items():
                    entry = tarfile.TarInfo(f"{model}/{name}")
                    entry.size = len(data)
                    package.addfile(entry, io.BytesIO(data))
            Shop.goods[f"{model}.tar.bz2"] = data = made.getvalue()
            models[model] = f"{model}.tar.bz2", *facts(data), {name: facts(data) for name, data in files.items()}
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        here = f"http://127.0.0.1:{server.server_port}/"
        models["breeze"] = here + "breeze/", 0, "", {name: facts(data) for name, data in SPEAKS["breeze"].items()}
        library = "library.whl", *facts(wheel.getvalue()), {name: facts(data) for name, data in LIBRARY.items()}
        for thing, name, value in ((kit, "WHEELS", here), (kit, "MODELS", here), (better, "FROM", here), (better, "MODELS", models),
                                   (kit, "FILES", {kit.MODEL: {name: facts(data) for name, data in HEARS.items()}, better.TEN_VOICES: {}}),
                                   (kit, "LIBRARIES", {system: library for system in kit.LIBRARIES})):
            self.enterContext(mock.patch.object(thing, name, value))

    def old(self, version="0.1.0"):
        """An Air that was installed before."""
        place = self.program / "src" / "air"
        place.mkdir(parents=True)
        (place / "basics.py").write_text(f'VERSION = "{version}"\n', encoding="utf-8")
        (self.program / "src" / "start.py").write_text("import time; time.sleep(30)", encoding="utf-8")

    def run_it(self, *arguments):
        """(exit code, what it wrote)."""
        heard = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with contextlib.redirect_stdout(heard):
            code = install.main(list(arguments))
        heard.seek(0)
        return code, [json.loads(line) for line in heard.read().splitlines()]

    def beside(self):
        return sorted(path.name for path in self.program.parent.iterdir())

    def fails(self, words, *arguments):
        code, told = self.run_it(*arguments)
        self.assertEqual((code, set(told[-1])), (1, {"trouble"}), told)
        self.assertRegex(told[-1]["trouble"], words)
        self.assertNotIn("\n", told[-1]["trouble"])
        self.assertEqual((install.version_in(self.program), self.beside()), ("0.1.0", [self.program.name]), "the one before is there and whole")


class Whole(Home):
    tried = True

    def test_on_an_empty_computer(self):
        code, told = self.run_it()
        self.assertEqual((code, told[-1]), (0, {"ok": True, "version": VERSION, "waits": False}))
        self.assertTrue(all(set(one) == {"say", "done", "all"} and one["done"] <= one["all"] for one in told[:-1]), told)
        self.assertEqual([one["say"] for one in told[:-1] if one["done"] == one["all"]],
                         ["Copying files", "Downloading speech recognition", "Downloading voices", "Finishing"])
        self.assertEqual([one.get("say") for one in told].count("Unpacking voices"), 1)
        self.assertEqual((install.version_in(self.program), self.beside()), (VERSION, [self.program.name]))
        for path, name in install.files():
            self.assertEqual((self.program / name).read_bytes(), path.read_bytes(), name)
        self.assertEqual(self.made, [self.data / "desk"] if install.WINDOWS else [])
        for one in (*kit.Kit(self.data / "voice").files(), *better.Voices(self.data / "voice").files()):
            self.assertTrue(kit.whole([one], thorough=True), one)
        self.assertEqual([path for path in (self.data / "voice").rglob("*") if path.suffix in (".part", ".bz2", ".whl", ".new")], [])

    def test_a_new_version_that_does_not_start(self):
        self.old()
        real = install._copy

        def copy(to, progress):
            real(to, progress)
            (to / "src" / "air" / "heed.py").write_text("import nothing_of_that_name\n", encoding="utf-8")
        with mock.patch.object(install, "_copy", copy):
            self.fails("nothing was changed: ModuleNotFoundError")


class Updating(Home):
    tried = True

    def start(self, python=sys.executable):
        """What the program says that starts now."""
        told = self.folder / "told.txt"
        told.unlink(missing_ok=True)
        with open(told, "wb") as output:
            subprocess.run([python, str(self.program / "src" / "start.py"), "--version"], stdin=subprocess.DEVNULL, stdout=output,
                           stderr=subprocess.STDOUT, cwd=self.folder, timeout=60)
        return told.read_text(encoding="utf-8").strip()

    def test_the_next_start_is_the_new_version(self):
        self.old()
        shutil.copy(ROOT / "src" / "start.py", self.program / "src" / "start.py")
        air = self.program / "src" / "air"
        (air / "__init__.py").touch()
        (air / "__main__.py").write_text("from .basics import VERSION\n\n\ndef main():\n    print('the old one', VERSION)\n", encoding="utf-8")
        windowed = Path(sys.executable).with_name("pythonw.exe")                    # the icon on the desktop starts it with this one
        self.assertEqual(self.start(), "the old one 0.1.0")
        self.data.mkdir(parents=True, exist_ok=True)
        with open(self.data / "call.lock", "ab") as lock:
            self.assertTrue(install.held(lock))
            self.assertTrue(self.run_it()[1][-1]["waits"])
            self.assertEqual(self.start(), "the old one 0.1.0", "a call goes on, so nothing changes")
        self.assertIn(VERSION, self.start(windowed if windowed.exists() else sys.executable))
        self.assertEqual(self.beside(), [self.program.name, f"{self.program.name} (before {VERSION})"])
        self.assertIn(VERSION, self.start())


class Installing(Home):
    def test_the_command_and_the_entry_in_the_menu(self):
        self.run_it()
        if install.WINDOWS:
            command = self.folder / "local/Microsoft/WindowsApps/air.cmd"
            self.assertEqual(command.read_text(), '@"%LOCALAPPDATA%\\Programs\\LAL Air\\air.cmd" %*\n')
            entry = self.folder / "roaming/Microsoft/Windows/Start Menu/Programs/LAL Air.lnk"
            start = shortcut._read(entry)
            self.assertEqual(start["arguments"], subprocess.list2cmdline([str(self.program / "src" / "start.py"), "call"]))
            self.assertEqual(Path(start["icon"]), self.program / "src" / "air" / "icon" / "lal-air.ico")
            for path in (command, entry):
                path.write_text("of another program")
            self.run_it()
            self.assertEqual((command.read_text(), entry.read_text()), ("of another program",) * 2)
        else:
            self.assertEqual(os.readlink(self.folder / ".local/bin/air"), str(self.program / "air"))
            self.assertIn(str(self.program / "src" / "start.py"), (self.folder / "share/applications/lal-air.desktop").read_text(encoding="utf-8"))

    def test_the_one_before_is_kept_and_the_same_one_is_not(self):
        self.old()
        self.assertEqual(self.run_it()[0], 0)
        kept = self.program.with_name(f"{self.program.name} (before {VERSION})")
        self.assertEqual((install.version_in(self.program), install.version_in(kept)), (VERSION, "0.1.0"))
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(self.beside(), sorted([self.program.name, kept.name]), "not a second copy of the same")
        self.assertEqual(install.version_in(kept), "0.1.0")

    def test_nothing_is_fetched_twice(self):
        self.run_it()
        Shop.asked.clear()
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(Shop.asked, [])
        name, size, _ = next(file for file in kit.Kit(self.data / "voice").files() if file[0].name == "encoder.onnx")
        name.write_bytes(bytes(size))                                       # as large as it should be, and damaged
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(Shop.asked, [("encoder.onnx", 0)])

    def test_a_download_goes_on_where_it_broke_off(self):
        Shop.breaks.append(1)
        with mock.patch.object(kit, "TRIES", 1):
            self.old()
            code, told = self.run_it()
        self.assertEqual((code, set(told[-1])), (1, {"trouble"}))
        self.assertEqual((install.version_in(self.program), self.beside()), ("0.1.0", [self.program.name]))
        half = len(Shop.goods["library.whl"]) // 2
        Shop.asked.clear()
        self.assertEqual(self.run_it()[0], 0)
        self.assertEqual(Shop.asked[0], ("library.whl", half))

    def test_a_shelf_with_packages_or_with_files(self):
        shelf = self.folder / "shelf" / "deep"
        shelf.mkdir(parents=True)
        for number, data in enumerate((Shop.goods["library.whl"], *HEARS.values(), Shop.goods["ten.tar.bz2"], *SPEAKS["breeze"].values(), b"else")):
            (shelf / f"thing {number}").write_bytes(data)
        self.assertEqual(self.run_it("--parts", str(shelf.parent))[0], 0)
        self.assertEqual(Shop.asked, [])
        self.assertTrue(better.Voices(self.data / "voice").there)

    def test_what_is_wrong_on_the_shelf_is_fetched(self):
        shelf = self.folder / "shelf"
        shelf.mkdir()
        (shelf / "encoder.onnx").write_bytes(b"x" * len(HEARS["encoder.onnx"]))
        self.assertEqual(self.run_it("--parts", str(shelf))[0], 0)
        self.assertIn(("encoder.onnx", 0), Shop.asked)


class Failing(Home):
    def test_every_step_leaves_the_old_one_as_it_was(self):
        self.old()
        no = lambda what: mock.Mock(side_effect=what)
        for name, problem, words in (("_copy", OSError(28, "No space left on device"), "No space left"), ("_try", Trouble("It does not start."), "not start"),
                                     ("_get", Trouble("The internet is gone."), "internet"), ("_room", Trouble("No room."), "No room"),
                                     ("_copy", KeyboardInterrupt(), "stopped")):
            with self.subTest(name), mock.patch.object(install, name, no(problem)):
                self.fails(words)
        with mock.patch("air.desktop.windows.build", no(Trouble("The virus scanner took it.", "Allow it."))) if install.WINDOWS else contextlib.nullcontext():
            if install.WINDOWS:
                self.fails("virus scanner took it. Allow it.")

    def test_the_last_step_is_taken_back(self):
        self.old()
        real, seen = os.rename, []

        def rename(old, new):
            seen.append(Path(new).name)
            if Path(old).name.endswith("(new)"):
                raise PermissionError(13, "in use")
            real(old, new)
        with mock.patch.object(install.os, "rename", rename), mock.patch.object(install, "SWAPS", 0.1):
            self.fails("Something still uses the folder")
        self.assertEqual((seen[0], seen[-1]), (f"{self.program.name} (old)", self.program.name))

    def test_a_computer_that_went_off_between_the_halves(self):
        self.old()
        os.rename(self.program, self.program.with_name(f"{self.program.name} (old)"))
        with mock.patch.object(install, "_copy", mock.Mock(side_effect=OSError("no"))):
            self.fails("did not work")

    def test_no_internet(self):
        self.old()
        with mock.patch.object(kit, "TRIES", 1), mock.patch.object(kit, "urlopen", side_effect=kit.URLError("getaddrinfo failed")):
            self.fails("internet could not be reached")
            self.fails("no hay conexión", "--lang", "es")

    def test_while_a_call_is_open(self):
        self.old()
        self.data.mkdir(parents=True, exist_ok=True)
        with open(self.data / "call.lock", "ab") as lock:
            self.assertTrue(install.held(lock))
            self.waits()
            install.finish(install.Say("en"), ())
            self.assertEqual(install.version_in(self.program), "0.1.0", "the open one is left alone")
        found = self.run_it("--what")[1][0]
        self.assertEqual((found["open"], found["waits"]), (False, True))
        install.finish(install.Say("en"), ())
        self.assertEqual((install.version_in(self.program), len(self.beside())), (VERSION, 2))
        self.assertFalse(self.run_it("--what")[1][0]["waits"])

    def test_while_a_terminal_is_open(self):
        self.old()
        other = subprocess.Popen([sys.executable, str(self.program / "src" / "start.py")], stdin=subprocess.DEVNULL)
        try:
            self.waits()
            install.finish(install.Say("en"), {other.pid})
            self.assertEqual(install.version_in(self.program), VERSION, "the program that asks for it does not count")
        finally:
            other.kill()
            other.wait()

    def test_an_update_that_waits_is_replaced_by_the_next_one(self):
        self.old()
        with mock.patch.object(install, "is_open", return_value=True):
            self.waits()
            with mock.patch.object(install, "_try", mock.Mock(side_effect=Trouble("It does not start."))):
                self.fails("not start")
            self.waits()

    def waits(self):
        """It is installed while Air is open."""
        code, told = self.run_it()
        self.assertEqual((code, told[-1]), (0, {"ok": True, "version": VERSION, "waits": True}))
        self.assertEqual((install.version_in(self.program), self.beside()), ("0.1.0", [self.program.name, f"{self.program.name} (new)"]))
        self.assertTrue(self.run_it("--what")[1][0]["open"])

    def test_not_out_of_the_installed_folder(self):
        self.old()
        with mock.patch.object(install, "HERE", self.program / "src" / "air"):
            self.fails("installed Air itself")

    def test_a_small_disk(self):
        self.old()
        with mock.patch.object(install.shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            self.fails(r"0\.[3-9] GB have to be free")


class Telling(Home):
    def test_what_would_be_done(self):
        self.old()
        with mock.patch("air.claude.program", lambda: ""):
            code, told = self.run_it("--what")
        self.assertEqual((code, len(told)), (0, 1))
        found = told[0]
        self.assertEqual((found["version"], found["to"], found["open"], found["here"]), (VERSION, str(self.program), False, "0.1.0"))
        parts = {part["name"]: part for part in found["parts"]}
        self.assertEqual(set(parts) - {"screen helper"}, {"program", "speech library", "speech recognition", "voices", "Claude Code"})
        for part in parts.values():
            self.assertEqual((set(part), part["here"], type(part["mb"])), ({"name", "mb", "here", "why"}, False, int))
            self.assertGreater(len(part["why"]), 20)
        self.assertEqual(parts["speech recognition"]["mb"], 2)
        self.assertFalse(self.data.exists())
        self.run_it()
        found = self.run_it("--what")[1][0]
        self.assertEqual((found["here"], {part["here"] for part in found["parts"] if part["name"] not in ("Claude Code", "screen helper")}), (VERSION, {True}))

    def test_as_a_program(self):
        """As another program starts it. It writes nothing, and “air install Blender” is still a wish."""
        before = sorted(self.folder.rglob("*"))
        done = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "start.py"), "install", "--what", "--lang", "es"], stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=60)
        self.assertEqual((done.returncode, done.stderr), (0, b""))
        found = json.loads(done.stdout)
        self.assertEqual((found["version"], found["here"], found["to"]), (VERSION, "", str(self.program)))
        self.assertEqual(sorted(self.folder.rglob("*")), before)
        with mock.patch.object(sys, "argv", ["air", "install", "Blender"]), mock.patch("air.cli.main", return_value=7):
            from air.__main__ import main
            self.assertEqual(main(), 7)


if __name__ == "__main__":
    unittest.main()

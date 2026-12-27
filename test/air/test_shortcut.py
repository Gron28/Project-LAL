"""The entry on the desktop, in pretend folders. What it says is read back the way the system reads it."""
import configparser
import os
import pathlib
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import shortcut
from air.basics import Trouble
from air.store import Store

SOURCE = pathlib.Path(shortcut.__file__).resolve().parent


class Pretend(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="lal-air-")
        self.addCleanup(folder.cleanup)
        self.home = pathlib.Path(folder.name)
        self.desktop = self.home / "Escritorio de Ana, 100 % ñ"
        self.desktop.mkdir()
        self.enterContext(mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(self.home / "share")}))
        # Whoever asks for the real desktop in a test gets this one.
        self.enterContext(mock.patch.object(shortcut, "known_folder", lambda name: self.desktop if name == "desktop" else None))


@unittest.skipUnless(sys.platform == "win32", "a .lnk is written by Windows itself")
class OnWindows(Pretend):
    def test_a_double_click_starts_the_call_without_a_console(self):
        said = shortcut.put()
        self.assertEqual([p.name for p in self.desktop.iterdir()], ["LAL Air.lnk"])
        entry = shortcut._read(self.desktop / "LAL Air.lnk")
        program = pathlib.Path(entry["program"])
        self.assertEqual((program.name, program.is_file()), ("pythonw.exe", True))
        self.assertEqual(entry["arguments"], subprocess.list2cmdline([str(SOURCE.parent / "start.py"), "call"]))
        self.assertTrue(pathlib.Path(entry["icon"]).is_file())
        self.assertIn("double click", said)

    def test_what_it_starts_is_lal_air(self):
        """The same command, only with the word “help”, which opens no window."""
        shortcut.put("help")
        entry = shortcut._read(self.desktop / "LAL Air.lnk")
        console = pathlib.Path(entry["program"]).with_name("python.exe")
        Store(self.home / "air").set("screen", "no")
        done = subprocess.run(f'"{console}" {entry["arguments"]}', capture_output=True, stdin=subprocess.DEVNULL, timeout=60, cwd=entry["folder"],
                              env={**os.environ, "LAL_AIR_HOME": str(self.home / "air")})
        self.assertEqual(done.returncode, 0, done.stderr.decode(errors="replace"))
        self.assertIn(b"Esc", done.stdout)

    def test_it_replaces_and_removes_its_own_entry(self):
        shortcut.put("bar")
        shortcut.put()
        self.assertTrue(shortcut._read(self.desktop / "LAL Air.lnk")["arguments"].endswith("call"))
        self.assertIn("no longer", shortcut.remove())
        self.assertEqual(list(self.desktop.iterdir()), [])
        self.assertIn("no entry", shortcut.remove())

    def test_an_entry_of_somebody_else_stays(self):
        path = self.desktop / "LAL Air.lnk"
        shortcut.put()
        with mock.patch.object(shortcut, "MARK", "The game that Ana likes"):        # a real .lnk, but not ours
            path.unlink()
            shortcut.put()
        for content in (path.read_bytes(), b"notes", b""):
            path.write_bytes(content)
            with self.assertRaises(Trouble) as told:
                shortcut.put(lang="es")
            self.assertIn("LAL Air.lnk", str(told.exception))
            self.assertTrue(told.exception.fix)
            self.assertIn("ninguna entrada", shortcut.remove(lang="es"))
            self.assertEqual(path.read_bytes(), content)


class OnLinux(Pretend):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(shortcut.sys, "platform", "linux"))
        self.enterContext(mock.patch.object(shortcut.sys, "executable", "/opt/my python $1/50 %/python3"))
        self.enterContext(mock.patch.object(shortcut.shutil, "which", lambda name: None))
        self.menu = self.home / "share" / "applications" / "lal-air.desktop"

    def read(self, path):
        entry = configparser.RawConfigParser(strict=True, delimiters="=")
        entry.optionxform = str
        entry.read(path, encoding="utf-8")
        return dict(entry["Desktop Entry"])

    def test_the_same_entry_on_the_desktop_and_in_the_menu(self):
        shortcut.put()
        for path in (self.desktop / "lal-air.desktop", self.menu):
            entry = self.read(path)
            self.assertEqual((entry["Type"], entry["Name"], entry["Terminal"]), ("Application", "LAL Air", "false"))
            # As a desktop reads it: first the rules for values in the file, then %, then the rules for words in quotes.
            line = entry["Exec"].replace("\\\\", "\\").replace("%%", "%")
            words = [re.sub(r"\\(.)", r"\1", word) for word in re.findall(r'"((?:[^"\\]|\\.)*)"', line)]
            self.assertEqual(words, [str(pathlib.Path(shortcut.sys.executable)), str(SOURCE.parent / "start.py"), "call"])
            self.assertEqual(len(re.findall(r"(?<!\\)[$`]", line)), 0, "a shell must not fill in anything")
            self.assertTrue(pathlib.Path(entry["Icon"]).is_file())
            self.assertNotIn(b"\r", path.read_bytes())

    def test_both_go_and_nothing_else(self):
        (self.menu.parent).mkdir(parents=True)
        other = self.menu.with_name("other.desktop")
        other.write_text("[Desktop Entry]\nName=LAL Air\n", encoding="utf-8")
        shortcut.put()
        shortcut.remove()
        self.assertEqual((list(self.desktop.iterdir()), list(self.menu.parent.iterdir())), ([], [other]))

    def test_an_entry_of_somebody_else_stays(self):
        path = self.desktop / "lal-air.desktop"
        path.write_text("[Desktop Entry]\nName=LAL Air\nExec=something\n", encoding="utf-8")
        with self.assertRaises(Trouble):
            shortcut.put()
        shortcut.remove()
        self.assertIn("something", path.read_text(encoding="utf-8"))
        self.assertFalse(self.menu.exists())

    def test_it_is_marked_as_trusted_where_the_desktop_asks(self):
        asked = []
        with mock.patch.object(shortcut.shutil, "which", lambda name: "/usr/bin/" + name), \
                mock.patch.object(shortcut.subprocess, "run", lambda command, **_: asked.append(command)):
            shortcut.put()
        self.assertEqual([c[5] for c in asked], ["metadata::trusted", "metadata::xfce-exe-checksum"])
        self.assertEqual({tuple(c[:2]) for c in asked}, {("/usr/bin/gio", "set")})
        self.assertTrue(all(c[4] == str(self.desktop / "lal-air.desktop") for c in asked))


class Anywhere(Pretend):
    def test_without_a_desktop_folder_it_says_so(self):
        with self.assertRaises(Trouble) as told:
            shortcut.put(folder=self.home / "nowhere")
        self.assertIn("nowhere", str(told.exception))

    def test_an_installed_package_is_started_as_a_module(self):
        with mock.patch.object(shortcut, "HERE", self.home / "site-packages" / "air"):
            (self.home / "site-packages").mkdir()
            (self.home / "site-packages" / "start.py").write_text("# of another package\n", encoding="utf-8")
            self.assertEqual(shortcut._start("call")[1], ["-m", "air", "call"])


class Icon(unittest.TestCase):
    def test_a_new_icon_leaves_all_others_alone(self):
        """On 26 December every icon of the desktop went blank for a moment, because Windows had been told that all of them may have changed."""
        for path in (SOURCE / "shortcut.py", SOURCE.parent / "lal" / "here.py"):
            code = path.read_text("utf-8")
            self.assertIn("SHChangeNotify(0x2000,", code)
            self.assertNotRegex(code, r"SHChangeNotify\(0x0?8000000|ie4uinit")

    def test_every_size_of_the_icon_can_be_read(self):
        data = (SOURCE / "icon" / "lal-air.ico").read_bytes()
        count, sizes = struct.unpack_from("<HHH", data)[2], []
        for i in range(count):
            wide, tall, _, _, _, bits, size, at = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
            part = data[at:at + size]
            self.assertEqual((wide, bits, len(part)), (tall, 32, size))
            if part[:4] == b"\x89PNG":
                self.assertEqual(struct.unpack(">II", part[16:24]), (wide or 256,) * 2)
            else:
                self.assertEqual(struct.unpack_from("<Iii", part), (40, wide, 2 * wide))
                self.assertGreater(len(set(part[40:40 + 4 * wide * wide])), 8, "a picture, and not one colour")
            sizes.append(wide or 256)
        self.assertLessEqual({16, 24, 32, 48, 256}, set(sizes))

    def test_the_picture_for_linux(self):
        data = (SOURCE / "icon" / "lal-air.png").read_bytes()
        self.assertEqual((data[:8], struct.unpack(">II", data[16:24])), (b"\x89PNG\r\n\x1a\n", (256, 256)))
        start = data.index(b"IDAT")
        zlib.decompress(data[start + 4:start + 4 + struct.unpack(">I", data[start - 4:start])[0]])

    def seen(self, path, size):
        """The picture of this size as rows of (red, green, blue, cover)."""
        data = path.read_bytes()
        at = next(struct.unpack_from("<I", data, 6 + 16 * i + 12)[0] for i in range(data[4]) if data[6 + 16 * i] == size) + 40
        return [[(data[k + 2], data[k + 1], data[k], data[k + 3]) for k in range(at + 4 * size * y, at + 4 * size * (y + 1), 4)] for y in range(size)][::-1]

    def test_the_logos_stand_on_nothing_and_are_seen_on_every_ground(self):
        def light(c):
            return sum(k * ((v / 255 + .055) / 1.055) ** 2.4 for k, v in zip((.2126, .7152, .0722), c))
        web = SOURCE.parent / "lal" / "web"
        for path in (SOURCE / "icon" / "lal-air.ico", web / "lal-dark.ico", web / "lal.ico"):
            for size in (16, 24, 32, 48, 64):
                picture = self.seen(path, size)
                corners = [picture[y][x][3] for y in (0, -1) for x in (0, -1)]
                filled = [c for row in picture for c in row if c[3] > 200]
                self.assertEqual(corners, [0] * 4, f"{path.name} {size}: no tile")
                self.assertTrue(.07 < len(filled) / size ** 2 < .6, f"{path.name} {size}: {len(filled) / size ** 2:.2f}")
                if path.name == "lal-air.ico":              # a dark task bar is about .01, so this is a contrast of 5 and more
                    self.assertGreater(sum(light(c) > .25 for c in filled) / len(filled), .7, f"{path.name} {size}: too dark")

    def test_air_is_yellow_and_lal_is_green(self):
        green = []
        for path in (SOURCE / "icon" / "lal-air.ico", SOURCE.parent / "lal" / "web" / "lal-dark.ico"):
            filled = [c for row in self.seen(path, 64) for c in row if c[3] > 200]
            green.append(sum(g > r * 1.15 for r, g, _, _ in filled) / len(filled))
        self.assertLess(green[0], .2)
        self.assertGreater(green[1], .35)

    def test_lal_has_the_logo_of_its_file(self):
        """The icons and the window have the colours that lal.svg gives, with its white line on a dark ground and its black one on a light ground."""
        web, given = SOURCE.parent / "lal" / "web", (SOURCE / "icon" / "lal.svg").read_text("utf-8")
        for name, line in (("lal-dark.ico", 255), ("lal.ico", 0)):
            picture = self.seen(web / name, 64)
            for what, (x, y), colour in (("the top", (327, 100), (0xe2, 0xcf, 0)), ("the foot", (190, 366), (0x43, 0x7c, 0x65)), ("the line", (250, 259), (line,) * 3)):
                found = picture[int((y - 12) / 540 * 64)][int((x - 54) / 540 * 64)]
                self.assertLess(max(abs(a - b) for a, b in zip(found, colour)), 24, f"{name}, {what}: {found}")
        shown = re.findall(r'<path (?:class="drop" )?fill="[^"]+" d="([^"]+)"', (web / "parts.js").read_text("utf-8"))
        self.assertEqual(len(shown), 4)
        self.assertLessEqual(set(shown), set(re.findall(r'<path d="([^"]+)"', given)))

    def test_the_window_has_the_same_logo(self):
        """There it is a line through five points that can move. In the icon the same line has to lie in the logo."""
        code = (SOURCE / "desktop" / "windows" / "sign.cs").read_text(encoding="utf-8")
        numbers = [float(one) for one in re.search(r"\bLogo = \{([^}]*)\}", code)[1].split(",")]
        picture, each = self.seen(SOURCE / "icon" / "lal-air.ico", 64), list(zip(numbers[::2], numbers[1::2]))
        filled = [(x, y) for y, row in enumerate(picture) for x, c in enumerate(row) if c[3] > 200]
        self.assertEqual(len(each), 5)
        unit, middle = (max(x for x, _ in filled) - min(x for x, _ in filled)) / 2.35, 32
        top = min(y for _, y in filled) + .18 * unit
        for (x, y), (u, v) in zip(each, each[1:]):
            for part in (.3, .5, .7):
                place = int(middle + (x + (u - x) * part) * unit), int(top + (1.12 - (y + (v - y) * part)) * unit)
                self.assertGreater(picture[place[1]][place[0]][3], 200, place)


if __name__ == "__main__":
    unittest.main()

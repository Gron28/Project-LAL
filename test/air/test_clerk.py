"""The file clerk, on made-up folders only. No model, no network, no window. The real recycle bin is not used: a pretend one lies beside the made-up
home."""
import datetime
import hashlib
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air import places, scans, trash
from air.basics import Trouble, plain
from air.clerk import Clerk, disk, doing
from air.clerk.orders import Order
from air.owner import Silent
from air.store import Store

scans.read = mock.Mock(side_effect=scans.Unread("no reader"))        # no program reads the pictures of these tests; test_scans.py does that

WINDOWS = sys.platform == "win32"
TEMP = os.path.normcase(os.path.realpath(tempfile.gettempdir()))
DAY = datetime.datetime


def put(path, content=b"x", when=None):
    """A file with this content; `when` is a date, or how many days ago it was changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    if when is not None:
        moment = (when if isinstance(when, DAY) else DAY.now() - datetime.timedelta(when)).timestamp()
        os.utime(path, (moment, moment))
    return path


def state(folder):
    """What is in a folder: {name: hash}, so that two states can be compared exactly."""
    found = {}
    for path in sorted(pathlib.Path(folder).rglob("*")):
        name = path.relative_to(folder).as_posix()
        found[name] = "folder" if path.is_dir() else (hashlib.sha256(path.read_bytes()).hexdigest(), int(path.stat().st_mtime))
    return found


def difference(before, after):
    """(files that are gone, files that are new), folders left out."""
    return tuple({name for name, what in one.items() if what != "folder" and other.get(name) != what}
                 for one, other in ((before, after), (after, before)))


class Home:
    """A made-up home with the usual folders. While it is in use, nothing outside of the folder for temporary files can be changed."""

    def __init__(self, later, answers=None, filled=True):
        """`later` is the addCleanup of a test or the addClassCleanup of its class."""
        box = tempfile.TemporaryDirectory()
        later(box.cleanup)
        self.box = pathlib.Path(os.path.realpath(box.name))
        self.root = self.box / "home"
        names = ("Downloads", "Desktop", "Documents", "Pictures", "Music", "Videos")
        self.downloads, self.desktop, self.documents, self.pictures, self.music, self.videos = (self.root / name for name in names)
        for name in names:
            (self.root / name).mkdir(parents=True)

        def known(name):
            kind = places.NAMES.get(plain(name).removeprefix("my "), "")
            return None if not kind else self.root if kind == "home" else self.root / kind.capitalize()

        def fenced(name, count):
            real = getattr(os, name)

            def act(*paths, **more):
                for path in paths[:count]:
                    if more.get("dir_fd") is not None:          # shutil.rmtree goes down from folder to folder like this on Linux
                        path = os.path.join(os.readlink(f"/proc/self/fd/{more['dir_fd']}"), path)
                    if not os.path.normcase(os.path.realpath(os.fspath(path).removeprefix("\\\\?\\"))).startswith(TEMP + os.sep):
                        raise AssertionError(f"{name} outside of the test: {path}")
                return real(*paths, **more)
            return act

        fence = [mock.patch.object(os, name, fenced(name, count)) for name, count in (("rename", 2), ("unlink", 1), ("rmdir", 1), ("mkdir", 1))]
        for what in (mock.patch.object(places, "known_folder", known), mock.patch.object(pathlib.Path, "home", lambda: self.root), *fence):
            what.start()
            later(what.stop)
        self.owner = Silent(answers if answers is not None else lambda question, options, detail: options[0] if options else "")
        self.stop = threading.Event()
        if filled:
            self.fill()
        self.clerk = self.new()

    def new(self, folder=None):
        """A clerk as after a start of the program. The journal and the bin are the old ones."""
        found = Clerk(self.owner, Store(self.box / "data"), self.stop, folder or self.root)
        found.trash = trash.Linux(self.box / "bin")
        return found

    def fill(self):
        put(self.downloads / "invoice march.pdf", b"%PDF march", 20)
        put(self.downloads / "invoice april.pdf", b"%PDF april", 3)
        put(self.downloads / "setup_old.exe", b"MZ" * 900, 200)
        put(self.downloads / "player-setup.exe", b"MZ" * 1000, 5)
        put(self.downloads / "song.mp3", b"ID3" * 700, 30)
        put(self.downloads / "notes.txt", "Meeting with Rosario on Monday", 0)
        put(self.downloads / "beach.jpg", b"\xff\xd8 beach", DAY(2023, 7, 1, 12))
        put(self.downloads / "half.crdownload", b"...", 0)
        put(self.downloads / "Trip" / "ticket.pdf", b"%PDF ticket", 40)
        with zipfile.ZipFile(self.downloads / "pack.zip", "w") as box:
            box.writestr("one.txt", "1")
            box.writestr("sub/two.txt", "22")
        put(self.desktop / "Screenshot 2024-03-01 101010.png", b"s1", DAY(2024, 3, 1))
        put(self.desktop / "Captura de pantalla 2025-01-05 101010.png", b"s333", DAY(2025, 1, 5))
        put(self.desktop / "report draft.docx", b"doc", 1)
        put(self.desktop / "letter Draft.docx", b"doc2", 2)
        put(self.desktop / "Browser.lnk", b"lnk", 100)
        put(self.desktop / "video disc.iso", b"i" * 300000, 60)
        put(self.documents / "budget.xlsx", b"budget", 15)
        put(self.documents / "recipe.md", "Pasta para Rosário", 33)
        put(self.documents / "Taxes" / "taxes 2022.pdf", b"%PDF 2022", DAY(2022, 5, 1))
        (self.documents / "Empty" / "Inner").mkdir(parents=True)
        put(self.documents / "Project" / "package.json", "{}", 5)
        put(self.documents / "Project" / "index.js", "1", 5)
        for n, day in ((1, 3), (2, 1), (3, 2)):
            put(self.pictures / "Holiday" / f"IMG_{n}.jpg", b"\xff\xd8" + bytes([n]) * 500 * n, DAY(2023, 7, day, 12))
        put(self.pictures / "cat.jpg", b"\xff\xd8 cat", DAY(2023, 2, 1))
        put(self.pictures / "cat (2).jpg", b"\xff\xd8 cat", DAY(2023, 2, 2))
        put(self.pictures / "old" / "cat copy.jpg", b"\xff\xd8 cat", DAY(2023, 2, 3))
        put(self.videos / "Birthday" / "party.mp4", b"v" * 70000, 300)

    def do(self, do, *paths, to="", names=()):
        """One change, as core/abilities.py asks for it."""
        clerk, order = self.clerk.begin(0), Order(things=[str(path) for path in paths], do=do, to=str(to))
        if do == "rename":
            return clerk._rename(order, list(zip([disk.item(str(path)) for path in paths], names)))
        return getattr(clerk, f"_{do}")(order)

    def find(self, *kinds, here=(), **conditions):
        """The names of what is found, and what was left out."""
        clerk = self.clerk.begin(0)
        items, _ = clerk._find(Order([str(path) for path in here], list(kinds), **conditions))
        return sorted(item.name for item in items), clerk._notes()


class Finding(unittest.TestCase):
    """Looking changes nothing and asks nothing."""

    def setUp(self):
        self.home = Home(self.addCleanup)
        self.before = state(self.home.root)

    def tearDown(self):
        self.assertEqual((state(self.home.root), self.home.owner.asked), (self.before, []))

    def test_what_is_meant(self):
        home = self.home
        for kinds, here, conditions, names in (
                (["pdf"], [home.downloads], {"deep": False}, ["invoice april.pdf", "invoice march.pdf"]),
                (["pdf"], [home.downloads], {}, ["invoice april.pdf", "invoice march.pdf", "ticket.pdf"]),
                (["all"], [], {"names": ["budget"]}, ["budget.xlsx"]),
                (["folders"], [home.documents], {"names": ["tax"]}, ["Taxes"]),
                (["photos"], [], {"begin": DAY(2023, 7, 1), "end": DAY(2023, 8, 1)}, ["IMG_1.jpg", "IMG_2.jpg", "IMG_3.jpg", "beach.jpg"]),
                (["files"], [], {"least": 200 << 10}, ["video disc.iso"]),
                (["duplicates"], [home.pictures], {}, ["cat (2).jpg", "cat copy.jpg"]),
                (["empty folders"], [home.documents], {}, ["Empty"]),
                (["screenshots"], [home.desktop], {}, ["Captura de pantalla 2025-01-05 101010.png", "Screenshot 2024-03-01 101010.png"]),
                (["*.md"], [], {}, ["recipe.md"]),
                (["files"], [home.music], {}, []),
                (["pdf"], [home.downloads], {"end": DAY(1951, 1, 1)}, []),                # Windows has no moment for it, and nothing is so old
                (["pdf"], [home.downloads], {"begin": DAY(1951, 1, 1)}, ["invoice april.pdf", "invoice march.pdf", "ticket.pdf"])):
            with self.subTest(kinds=kinds, conditions=conditions):
                self.assertEqual(home.find(*kinds, here=here, **conditions)[0], names)

    def test_projects_are_left_alone(self):
        found, notes = self.home.find("files", here=[self.home.documents])
        self.assertEqual(found, ["budget.xlsx", "recipe.md", "taxes 2022.pdf"])
        self.assertIn("1 folder with programs or software projects", notes)

    def test_words_in_files_of_many_kinds(self):
        """In a Word file a word may be cut into pieces; text comes in several encodings; PDF files are read by another part."""
        from air.study import page
        home = Home(self.addCleanup, filled=False)
        for name, inside, text in (("a.docx", "word/document.xml", "<w:p><w:t>Rosa</w:t><w:t>rio 7</w:t></w:p>"),
                                   ("b.xlsx", "xl/sharedStrings.xml", "<sst><si><t>Rosario 7</t></si></sst>"),
                                   ("no.docx", "word/document.xml", "<w:p><w:t>Rosa</w:t></w:p><w:p><w:t>rio 7</w:t></w:p>")):
            with zipfile.ZipFile(home.documents / name, "w") as box:
                box.writestr(inside, text)
        put(home.documents / "c.txt", "Rosário 7".encode("utf-16"))
        put(home.documents / "d.txt", "Ros\xe1rio 7".encode("cp1252"))
        put(home.documents / "e.html", "<p>Ros&aacute;rio 7</p>")
        put(home.documents / "f.rtf", r"{\rtf1 Ros\'e1rio 7}")
        put(home.documents / "g.pdf", "%PDF")
        put(home.documents / "no.bin", b"\0\1Rosario 7")
        with mock.patch.object(page, "pdf", lambda path, stop: page.Page(text="In Rosario\n7 people")):
            self.assertEqual({name[0] for name in home.find("files", inside="rosario 7")[0]}, set("abcdefg"))

    def test_links_are_not_followed(self):
        outside = self.home.box / "outside"
        put(outside / "secret.pdf")
        link = self.home.downloads / "link"
        if WINDOWS:
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)], check=True, capture_output=True, stdin=subprocess.DEVNULL)
            self.addCleanup(os.rmdir, link)
        else:
            link.symlink_to(outside, target_is_directory=True)
            self.addCleanup(link.unlink)
        self.before = state(self.home.root)
        self.assertEqual(self.home.find("pdf", here=[self.home.downloads])[0], ["invoice april.pdf", "invoice march.pdf", "ticket.pdf"])

    @unittest.skipUnless(WINDOWS, "the mark for files in the cloud is one of Windows")
    def test_files_in_the_cloud_are_not_read(self):
        import ctypes
        path = put(self.home.documents / "far.txt", "Rosario")
        self.addCleanup(path.unlink)
        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x1000)
        self.before = state(self.home.root)
        real = open
        def opened(file, *more, **others):
            self.assertNotIn("far.txt", str(file))
            return real(file, *more, **others)
        with mock.patch("builtins.open", opened):
            self.assertIn("1 file only in the cloud", self.home.find("files", here=[self.home.documents], inside="Rosario")[1])
            for change in (("copy", self.home.documents), ("zip", self.home.documents)):
                text = self.home.do(*change, to=self.home.desktop if change[0] == "copy" else "").text
                self.assertIn("1 file only in the cloud", text)
                self.assertEqual(self.home.clerk.undo().outcome, "done")
            self.home.owner.asked.clear()


class Care(unittest.TestCase):
    """What goes wrong on real computers."""

    def test_nothing_is_replaced(self):
        home = Home(self.addCleanup, filled=False)
        put(home.downloads / "a.txt", "new", 1)
        put(home.downloads / "Sub" / "a.txt", "deep", 1)
        put(home.documents / "a.txt", "old", 1)
        before = state(home.root)
        result = home.do("move", home.downloads / "a.txt", home.downloads / "Sub" / "a.txt", to=home.documents)
        self.assertIn("I added a number: “a (2).txt” and “a (3).txt”", result.text)
        self.assertEqual((home.documents / "a.txt").read_text(), "old")
        self.assertEqual({(home.documents / name).read_text() for name in ("a (2).txt", "a (3).txt")}, {"new", "deep"})
        home.clerk.undo()
        self.assertEqual(state(home.root), before)
        (home.desktop / "Sub").mkdir()
        self.assertIn("I added a number: “Sub (2)”", home.do("copy", home.downloads / "Sub", to=home.desktop).text)

    def test_chains_and_rings_of_names(self):
        for old, new in ((("1", "2", "3"), ("2", "3", "4")), (("a", "b"), ("b", "a")), (("a", "b", "c", "d"), ("b", "c", "a", "D")),
                         (("x",), ("X",))):
            with self.subTest(old=old, new=new):
                home = Home(self.addCleanup, filled=False)
                for name in old:
                    put(home.desktop / name, name)
                before = state(home.root)
                result = home.do("rename", *(home.desktop / name for name in old), names=new)
                self.assertEqual(result.data["count"], len(old))
                self.assertEqual({path.name: path.read_text() for path in home.desktop.iterdir()}, dict(zip(new, old)))
                self.assertEqual(home.clerk.undo().outcome, "done")
                self.assertEqual(state(home.root), before)

    def test_a_file_vanishes_after_the_question(self):
        home = Home(self.addCleanup)

        def answer(question, options, detail):
            os.unlink(home.downloads / "invoice march.pdf")
            return "yes"
        home.owner.answers = answer
        result = home.do("move", home.downloads / "invoice march.pdf", home.downloads / "invoice april.pdf", to=home.documents / "Taxes")
        self.assertEqual(result.outcome, "partial")
        self.assertIn("“invoice march.pdf” could not be moved: it is no longer there", result.text)
        self.assertTrue((home.documents / "Taxes" / "invoice april.pdf").exists())

    @unittest.skipUnless(WINDOWS, "only Windows locks open files")
    def test_an_open_file(self):
        home = Home(self.addCleanup)
        with open(home.downloads / "invoice march.pdf", "rb"):
            result = home.do("move", home.downloads / "invoice march.pdf", home.downloads / "invoice april.pdf", to=home.documents / "Taxes")
        self.assertEqual(result.outcome, "partial")
        self.assertIn("“invoice march.pdf” could not be moved: it is open in another program", result.text)
        with open(home.documents / "Taxes" / "invoice april.pdf", "rb"):
            self.assertEqual(home.clerk.undo().outcome, "failed")
        self.assertEqual(home.clerk.undo().outcome, "done")         # closed now, and still remembered

    def test_read_only_files(self):
        home = Home(self.addCleanup, filled=False)
        path = put(home.downloads / "a.txt", "a", 1)
        path.chmod(stat.S_IREAD)
        self.addCleanup(lambda: [p.chmod(stat.S_IWRITE | stat.S_IREAD) for p in home.box.rglob("a*.txt")])
        for do, to in (("copy", home.desktop), ("move", home.documents), ("delete", "")):
            before = state(home.root)
            self.assertEqual(home.do(do, path, to=to).outcome, "done", do)
            self.assertNotEqual(state(home.root), before)
            self.assertEqual(home.clerk.undo().outcome, "done", do)
            self.assertEqual(state(home.root), before)

    def test_another_disk(self):
        """When a file cannot simply get another name, it is copied, compared, and only then taken away."""
        import errno
        home = Home(self.addCleanup)
        real = os.rename

        def far(path, to):
            if ("Downloads" in str(path)) != ("Downloads" in str(to)):
                raise OSError(errno.EXDEV, "another disk", str(path))
            real(path, to)
        before = state(home.root)
        with mock.patch.object(os, "rename", far):
            result = home.do("move", *home.downloads.iterdir(), to=home.music)
            self.assertEqual(result.outcome, "done", result.text)
            self.assertEqual(state(home.downloads), {})
            self.assertTrue((home.music / "Trip" / "ticket.pdf").exists())
            self.assertEqual(home.clerk.undo().outcome, "done")
        self.assertEqual(state(home.root), before)

    def test_a_name_that_is_no_text(self):
        """From an old disc or a zip file of another system. Such a name must not end the work, and an answer must be one that can be shown."""
        for do, left, more in (("delete", 0, {}), ("zip", 3, {"to": "all.zip"}), ("rename", 2, {"names": ["Note 1.txt", "Note 2.txt"]})):
            home = Home(self.addCleanup, filled=False)
            for name in ("caf\udce9 menu.txt", "plain.txt" if WINDOWS else "long " * 48 + ".txt"):
                put(home.downloads / name)
            result = home.do(do, *home.downloads.iterdir(), **more)
            self.assertEqual(result.outcome, "done", do)
            for text in (result.text, *(f"{question} {detail}" for question, _, detail in home.owner.asked)):
                text.encode("utf-8")
            self.assertEqual(len(list(home.downloads.iterdir())), left, do)
            if not left:
                self.assertEqual(home.clerk.undo().outcome, "done")
                self.assertEqual(len(list(home.downloads.iterdir())), 2, "both come back")

    def test_a_name_cannot_write_lines_of_its_own_into_the_list(self):
        """On Linux a file may be called “a.txt⏎- b.txt, 2 bytes, today”. What the owner says yes to has one line for each file."""
        home = Home(self.addCleanup, filled=False, answers=["no"])
        names = "a.txt\n- b.txt, 2 bytes, today 10:00\n\nNothing else is touched", "c\u2028- d.txt"
        items = [disk.Item(os.path.join(home.downloads, name), 5, time.time_ns()) for name in names]
        with mock.patch.object(Clerk, "_find", lambda clerk, order: (items, [str(home.downloads)])):
            home.do("delete")
            [(question, _, detail)] = home.owner.asked
        self.assertIn("2 ", question)
        self.assertEqual([line[:3] for line in detail.splitlines() if line.startswith("- ")], ["- a", "- c"], detail)

    def test_a_link_to_another_place_is_not_moved_to_another_disk(self):
        """What lies behind it would be taken away there, and a folder that only holds a link would be left half moved."""
        import errno
        real = os.rename

        def far(path, to):
            if ("stick" in str(path)) != ("stick" in str(to)):
                raise OSError(errno.EXDEV, "another disk", str(path))
            real(path, to)
        home = Home(self.addCleanup, filled=False)
        put(home.box / "elsewhere" / "thesis.docx", "years of work")
        put(home.documents / "Papers" / "letter.docx")
        for link in (home.documents / "Work", home.documents / "Papers" / "Work"):
            if WINDOWS:
                subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(home.box / "elsewhere")], check=True, capture_output=True,
                               stdin=subprocess.DEVNULL)
                self.addCleanup(os.rmdir, link)
            else:
                link.symlink_to(home.box / "elsewhere", target_is_directory=True)
        (home.box / "stick").mkdir()
        before = state(home.box / "elsewhere"), state(home.documents)
        with mock.patch.object(os, "rename", far):
            for name in ("Work", "Papers"):
                result = home.do("move", home.documents / name, to=home.box / "stick")
                self.assertIn("in another place", result.text, name)
                self.assertNotEqual(result.outcome, "done", name)
        self.assertEqual((state(home.box / "elsewhere"), state(home.documents)), before)
        self.assertEqual(list((home.box / "stick").iterdir()), [])

    @unittest.skipUnless(WINDOWS, "the note is one of Windows")
    def test_what_came_from_the_internet_stays_marked(self):
        home = Home(self.addCleanup, filled=False)
        mark = lambda path: pathlib.Path(f"{path}:Zone.Identifier")
        put(home.downloads / "order.docm")
        with zipfile.ZipFile(home.downloads / "pack.zip", "w") as box:
            for name in ("tool.xyz", "readme.txt"):
                box.writestr(name, "x")
        for name in ("order.docm", "pack.zip"):
            mark(home.downloads / name).write_text("[ZoneTransfer]\nZoneId=3\n")
        self.assertEqual(home.do("unzip", home.downloads / "pack.zip").outcome, "done")
        self.assertEqual(home.do("copy", home.downloads / "order.docm", to=home.documents).outcome, "done")
        for path in (home.downloads / "pack" / "tool.xyz", home.documents / "order.docm"):
            self.assertIn("ZoneId=3", mark(path).read_text())
        self.assertTrue(places.runs(home.downloads / "pack" / "tool.xyz"))
        put(home.downloads / "mine.txt")
        home.do("copy", home.downloads / "mine.txt", to=home.documents)
        self.assertFalse(mark(home.documents / "mine.txt").exists())

    def test_no_room(self):
        home = Home(self.addCleanup)
        before = state(home.root)
        with mock.patch.object(shutil, "disk_usage", lambda path: mock.Mock(free=100)), self.assertRaisesRegex(Trouble, "not enough room"):
            home.do("copy", home.downloads / "invoice march.pdf", home.downloads / "invoice april.pdf", to=home.documents / "Taxes")
        self.assertEqual(state(home.root), before)

    def test_the_disk_is_full(self):
        """A plan that cannot be written changes nothing. When only the end of it cannot be written, the change is told and can still be undone."""
        real = doing.write_safely
        for good in (0, 1):
            home = Home(self.addCleanup)
            before, left = state(home.root), [good]

            def write(path, text):
                if not left[0]:
                    raise OSError(28, "No space left on device")
                left[0] -= 1
                real(path, text)
            with self.subTest(good=good), mock.patch.object(doing, "write_safely", write):
                if not good:
                    self.assertRaises(OSError, home.do, "move", home.downloads / "invoice march.pdf", home.downloads / "invoice april.pdf", to=home.documents / "Taxes")
                    self.assertEqual(state(home.root), before)
                    continue
                result = home.do("move", home.downloads / "invoice march.pdf", home.downloads / "invoice april.pdf", to=home.documents / "Taxes")
                self.assertEqual((result.outcome, result.data["count"]), ("done", 2))
                self.assertIn("“undo” may not take back everything", result.text)
                self.assertEqual(home.clerk.undo().outcome, "done")
                self.assertEqual(state(home.root), before)

    def test_long_paths_and_unusual_names(self):
        home = Home(self.addCleanup, filled=False)
        deep = home.documents
        for n in range(7):
            deep = deep / (f"{n}" * 45)
        os.makedirs(disk.exact(str(deep)))
        for name in ("ñandú 😀 日本.txt", "a" * 60 + ".txt"):
            with open(disk.exact(str(deep / name)), "w", encoding="utf-8") as file:
                file.write(name)
        self.assertGreater(len(str(deep)), 300)
        found = [str(deep / name) for name in home.find("text", here=[home.documents])[0]]
        self.assertEqual(len(found), 2)
        self.assertEqual(home.do("move", *found, to=home.desktop).outcome, "done")
        self.assertTrue((home.desktop / "ñandú 😀 日本.txt").exists())
        self.assertEqual(home.clerk.undo().outcome, "done")
        self.assertEqual(len(home.find("text", here=[home.documents])[0]), 2)
        shutil.rmtree(("\\\\?\\" if WINDOWS else "") + str(home.documents / ("0" * 45)))

    @unittest.skipUnless(WINDOWS, "other systems allow nearly every name")
    def test_names_that_the_system_does_not_take(self):
        home = Home(self.addCleanup)
        for change, part in ((("make", home.desktop / "What?"), "?"), (("make", home.desktop / "CON"), "system"), (("rename", "a|b.xlsx"), "|")):
            before = state(home.root)
            with self.subTest(change), self.assertRaisesRegex(Trouble, "cannot be a name") as trouble:
                home.do("make", to=change[1]) if change[0] == "make" else home.do("rename", home.documents / "budget.xlsx", names=change[1:])
            self.assertIn(part, str(trouble.exception))
            self.assertEqual(state(home.root), before)

    def test_the_system_is_not_touched(self):
        home = Home(self.addCleanup)
        put(home.root / "System" / "a.dll")
        before = state(home.root)
        with mock.patch.object(disk, "system_folders", lambda: [str(home.root / "System")]), \
                mock.patch.object(tempfile, "gettempdir", lambda: "/nowhere"):
            for do, path, to in (("delete", home.root / "System" / "a.dll", ""), ("delete", home.root, ""), ("delete", home.documents, ""),
                                 ("move", home.downloads, home.music), ("move", home.documents / "budget.xlsx", home.root / "System"),
                                 ("make", "", home.root / "System" / "New")):
                with self.subTest(do=do, path=path), self.assertRaises(Trouble):
                    home.do(do, *filter(None, [path]), to=to)
        self.assertEqual((state(home.root), home.owner.asked), (before, []))
        for path in (os.path.abspath(os.sep), str(home.root), str(home.root.parent)):
            with self.subTest(path), self.assertRaises(Trouble):
                home.clerk._guard(path)

    def test_a_folder_on_a_disk_that_is_not_there(self):
        """“a:b” is no name. Looking for what lies above it never ended."""
        home = Home(self.addCleanup)
        for do, to in (("move", "a:b"), ("copy", "Q: rent"), ("make", "a:b")):
            with self.subTest(do), self.assertRaises(Trouble):
                home.do(do, *[home.documents / "budget.xlsx"][:do != "make"], to=to)

    def test_stop_in_the_middle(self):
        home = Home(self.addCleanup, filled=False)
        for n in range(40):
            put(home.downloads / f"{n}.txt", str(n))
        before, real = state(home.root), home.owner.tell

        def tell(kind, text="", **data):
            real(kind, text, **data)
            if text.startswith("5 of 40"):
                home.stop.set()
                home.owner.tell = real
        home.owner.tell = tell
        with mock.patch.object(time, "monotonic", iter(range(10 ** 6)).__next__):     # every status is told
            result = home.do("move", *home.downloads.iterdir(), to=home.documents)
        moved = len(list(home.documents.iterdir()))
        self.assertEqual((result.outcome, result.data["count"]), ("stopped", moved))
        self.assertTrue(0 < moved < 40)
        home.stop.clear()
        self.assertEqual(home.clerk.undo().outcome, "done")
        self.assertEqual(state(home.root), before)


class Undo(unittest.TestCase):
    def test_what_changed_since_is_left_alone(self):
        home = Home(self.addCleanup)
        home.do("move", home.downloads / "invoice march.pdf", home.downloads / "invoice april.pdf", to=home.documents / "Taxes")
        put(home.documents / "Taxes" / "invoice april.pdf", "written since")
        result = home.clerk.undo()
        self.assertEqual(result.outcome, "partial")
        self.assertIn("1 file is where it was", result.text)
        self.assertIn("1 file changed since then", result.text)
        self.assertEqual((home.documents / "Taxes" / "invoice april.pdf").read_text(), "written since")
        self.assertTrue((home.downloads / "invoice march.pdf").exists())

    def test_the_old_place_is_taken(self):
        home = Home(self.addCleanup)
        home.do("delete", home.downloads / "invoice april.pdf")
        put(home.downloads / "invoice april.pdf", "another one")
        result = home.clerk.undo()
        self.assertEqual(result.outcome, "failed")
        self.assertIn("another file with this name", result.text)
        self.assertEqual((home.downloads / "invoice april.pdf").read_text(), "another one")
        os.unlink(home.downloads / "invoice april.pdf")
        self.assertEqual(home.clerk.undo().outcome, "done")
        self.assertEqual((home.downloads / "invoice april.pdf").read_bytes(), b"%PDF april")

    def test_a_copy_that_became_the_only_one_stays(self):
        home = Home(self.addCleanup)
        home.do("copy", home.documents / "budget.xlsx", to=home.desktop)
        os.unlink(home.documents / "budget.xlsx")
        result = home.clerk.undo()
        self.assertEqual(result.outcome, "failed")
        self.assertIn("1 file changed since then", result.text)
        self.assertTrue((home.desktop / "budget.xlsx").exists())

    def test_step_by_step_and_then_nothing(self):
        home = Home(self.addCleanup)
        first = state(home.root)
        home.do("move", home.downloads / "song.mp3", home.downloads / "beach.jpg", to=home.music)
        second = state(home.root)
        home.do("rename", home.desktop / "report draft.docx", names=["report final.docx"])
        home.clerk.undo()
        self.assertEqual(state(home.root), second)
        home.clerk.undo()
        self.assertEqual(state(home.root), first)
        self.assertIn("no change", home.clerk.undo().text)

    def test_after_a_sudden_end(self):
        """The plan is on the disk before the first file moves, so a change that was cut off can be taken back too."""
        home = Home(self.addCleanup)
        before, real, moved = state(home.root), os.rename, []

        def rename(path, to):
            if str(path).endswith((".pdf", ".txt", ".mp3")):
                moved.append(path)
                if len(moved) == 3:
                    raise KeyboardInterrupt
            real(path, to)
        with mock.patch.object(os, "rename", rename), self.assertRaises(KeyboardInterrupt):
            home.do("move", *home.downloads.iterdir(), to=home.documents / "Sorted")
        self.assertNotEqual(state(home.root), before)
        self.assertEqual(home.new().undo().outcome, "done")
        self.assertEqual(state(home.root), before)


class ZipFiles(unittest.TestCase):
    def test_nothing_leaves_the_folder(self):
        home = Home(self.addCleanup, filled=False)
        with zipfile.ZipFile(home.downloads / "bad.zip", "w") as box:
            for name in ("../../evil.txt", "/abs.txt", "C:/drive.txt", "a/../../b.txt", "ok.txt"):
                box.writestr(name, name)
        self.assertEqual(home.do("unzip", home.downloads / "bad.zip").outcome, "done")
        inside = [path for path in home.box.rglob("*") if path.is_file() and path.suffix == ".txt"]
        self.assertEqual(len(inside), 5)
        self.assertTrue(all(home.downloads / "bad" in path.parents for path in inside), inside)

    def test_a_small_zip_that_becomes_huge_is_asked(self):
        home = Home(self.addCleanup, answers=["no"], filled=False)
        with zipfile.ZipFile(home.downloads / "bomb.zip", "w", zipfile.ZIP_DEFLATED) as box:
            box.writestr("zeros.txt", bytes(60 << 20))
        self.assertEqual(home.do("unzip", home.downloads / "bomb.zip").outcome, "declined")
        self.assertIn("(60 MB)" if WINDOWS else "(62.9 MB)", home.owner.asked[0][0])

    def test_what_cannot_be_unpacked(self):
        home = Home(self.addCleanup, filled=False)
        put(home.downloads / "broken.zip", b"PK\x03\x04 and then nothing")
        put(home.downloads / "other.rar", b"Rar!")
        with zipfile.ZipFile(home.downloads / "locked.zip", "w") as box:
            box.writestr("a.txt", "a")
        raw = bytearray((home.downloads / "locked.zip").read_bytes())
        raw[raw.rindex(b"PK\x01\x02") + 8] |= 1
        put(home.downloads / "locked.zip", bytes(raw))
        before = state(home.root)
        for name, part in (("broken.zip", "damaged"), ("other.rar", "only unpack zip"), ("locked.zip", "password")):
            with self.subTest(name), self.assertRaisesRegex(Trouble, part):
                home.do("unzip", home.downloads / name)
        self.assertEqual(state(home.root), before)


class Bin(unittest.TestCase):
    """The trash as the desktops of Linux keep it. It works with any folder, so it is tested on every system."""

    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = pathlib.Path(os.path.realpath(box.name))
        self.bin = trash.Linux(self.box / "Trash")

    def throw(self, *paths):
        told = {}
        self.bin.throw([str(path) for path in paths], lambda path, place, error: told.update({path: (place, error)}), threading.Event())
        return [told[str(path)] for path in paths]

    def test_there_and_back(self):
        one, two = put(self.box / "a" / "ñ 100%.txt", "one"), put(self.box / "b" / "ñ 100%.txt", "two")
        (first, error), (second, _) = self.throw(one, two)
        self.assertIsNone(error)
        self.assertNotEqual(first, second)
        self.assertFalse(one.exists() or two.exists())
        info = (self.box / "Trash" / "info" / (pathlib.Path(first).name + ".trashinfo")).read_text(encoding="utf-8")
        self.assertRegex(info, r"\A\[Trash Info\]\nPath=\S+/a/%C3%B1%20100%25\.txt\nDeletionDate=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\n\Z")
        self.bin.fetch(first, one)
        self.bin.fetch(second, two)
        self.assertEqual((one.read_text(), two.read_text()), ("one", "two"))
        self.assertEqual([path for path in (self.box / "Trash").rglob("*") if path.is_file()], [])

    def test_a_missing_file_leaves_no_note(self):
        (place, error), = self.throw(self.box / "missing.txt")
        self.assertIsInstance(error, FileNotFoundError)
        self.assertEqual(list((self.box / "Trash").rglob("*.trashinfo")), [])

    def test_nothing_is_replaced(self):
        path = put(self.box / "a.txt", "old")
        (place, _), = self.throw(path)
        put(path, "new")
        with self.assertRaises(FileExistsError):
            self.bin.fetch(place, path)
        self.assertEqual(path.read_text(), "new")


if __name__ == "__main__":
    unittest.main()

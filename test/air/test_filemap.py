"""The map of the owner's files, only ever of folders that are made up here."""
import builtins
import contextlib
import json
import os
import pathlib
import random
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

SOURCE = pathlib.Path(__file__).resolve().parents[2] / "src"
sys.path.insert(0, str(SOURCE))
from air import filemap, places  # noqa: E402
from air.basics import words  # noqa: E402
from air.store import Store  # noqa: E402

DEEP = "home/Documents/" + "/".join(f"a folder with a long name {i}" for i in range(12)) + "/deep down.txt"
TREE = f"""home/Documents/Invoices/2026-03/acme.pdf
home/Documents/Invoices/2026-04/acme.pdf
home/Documents/Taxes/2025/more/Tax return 2025.pdf
home/Documents/Résumé_Ana-María.docx
home/Documents/informe anual.docx
home/Documents/notes
{DEEP}
home/Desktop/shopping list.txt
home/Desktop/game/.git/config
home/Desktop/game/README.md
home/Downloads/report.pdf
home/Downloads/node_modules/thing/index.js
home/Downloads/.hidden/secret plan.pdf
home/Pictures/Fotos/IMG_20260315_1200.jpg
home/work/house/plans/kitchen plan.pdf
home/work/house/plans/report.pdf
home/AppData/Local/cookies.txt
home/KeePass 2/passwords.txt
home/work/keepass/more passwords.txt
disk/Films/A film.mp4
disk/Windows/system.txt
disk/Tools/thing/thing.exe
disk/Tools/thing/thing.dll
disk/Tools/thing/handbook.pdf""".splitlines()


@contextlib.contextmanager
def owner(top):
    """A pretend home folder: nothing of the real one is looked at."""
    known = {name.lower(): top / "home" / name for name in ("Desktop", "Documents", "Downloads", "Pictures")}
    with mock.patch.object(places, "known_folder", known.get), mock.patch.object(pathlib.Path, "home", lambda: top / "home"):
        yield


class Map(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.top = pathlib.Path(os.path.realpath(folder.name))
        for i, name in enumerate(TREE):
            self.write(name, 1_700_000_000 + i * 86400)
        for folder, _, _ in os.walk(("\\\\?\\" if os.name == "nt" else "") + str(self.top)):          # also where the paths are very long
            os.utime(folder, (1_700_000_000,) * 2)          # nothing here has just been changed
        self.store = Store(self.top / "air")
        self.store.set("avoid", ["KeePass"])
        self.tops = [[str(self.top / "home" / name) for name in ("Desktop", "Documents", "Downloads", "Pictures")], [str(self.top / "home")],
                     [str(self.top / "disk")]]
        inside = owner(self.top)
        inside.__enter__()
        self.addCleanup(inside.__exit__, None, None, None)

    def write(self, name, moment=None):
        path = filemap._os(os.path.join(str(self.top), *name.split("/")))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            file.write(name)
        if moment:
            os.utime(path, (moment, moment))

    def make(self, **how):
        with mock.patch.multiple(filemap, AGAIN=-1, **how):
            return filemap.make(self.store, self.tops)

    def find(self, said, **how):
        hits = filemap.find(said, store=self.store, **{"here": [], **how})
        return [(hit.fit, hit.path.relative_to(self.top).as_posix()) for hit in hits]

    def known(self, said, **how):
        """What the map itself knows, without a look into the folders."""
        with mock.patch.object(filemap, "_read", lambda *_: None):
            return self.find(said, **how)

    def text(self):
        return filemap._present(self.store)[0].read_text(encoding="utf-8").replace(str(self.top), "")

    def until(self, what, seconds=60):
        end = time.monotonic() + seconds
        while not what() and time.monotonic() < end:
            time.sleep(0.05)
        return what()


class What(Map):
    def test_what_is_in_it(self):
        self.assertTrue(self.make())
        text = self.text()
        for name in ("acme.pdf", "Résumé_Ana-María.docx", "deep down.txt", "A film.mp4", "\tgame\t", "\tthing\t", "kitchen plan.pdf", "\tnotes\t"):
            self.assertIn(name, text)
        for name in ("README", "handbook", "node_modules", "secret", "cookies", "passwords", "system.txt", "AppData"):
            self.assertNotIn(name, text)
        self.assertEqual(text.count("Tax return 2025.pdf"), 1)      # Documents lies in the home folder, and is still in it only once
        if os.name == "posix":
            self.assertEqual((self.top / "air/map").stat().st_mode & 0o77, 0)

    def test_other_people(self):
        """Their folders lie beside the owner's on the same disk."""
        ours = self.top / "disk/People/ana"
        self.write("disk/People/ana/Letters/to the bank.txt")
        self.write("disk/People/ben/private.txt")
        self.tops = [[], [str(ours)], [str(self.top / "disk")]]
        with mock.patch.object(pathlib.Path, "home", lambda: ours):
            self.make()
        self.assertEqual([self.text().count(name) for name in ("to the bank.txt", "private.txt", "A film.mp4")], [1, 0, 1])

    @unittest.skipUnless(sys.platform == "win32", "junctions are a thing of Windows")
    def test_links_are_not_followed(self):
        import _winapi
        _winapi.CreateJunction(str(self.top / "disk"), str(self.top / "home/Documents/another way"))
        self.make()
        self.assertNotIn("another way", self.text())
        self.assertEqual(self.text().count("A film.mp4"), 1)
        self.assertEqual(self.find("A film.mp4"), [("name", "disk/Films/A film.mp4")])
        self.assertEqual(len(self.find("A film.mp4", exact=True)), 2)                       # as ever, the owner may open it on this way too

    @unittest.skipUnless(os.name == "posix", "Windows has no such names")
    def test_strange_names(self):
        folder = self.top / "home/Documents"
        for name in (b"two\nlines.txt", b"a\ttab.txt", b"caf\xe9 menu.txt"):           # the last one is no UTF-8
            with open(os.path.join(os.fsencode(folder), name), "w"):
                pass
        os.symlink(self.top / "disk/Films", folder / "films here")
        os.symlink(self.top / "disk/Films/A film.mp4", folder / "best.mp4")
        self.make()
        self.assertEqual([(fit, os.fsencode(name)) for fit, name in self.known("menu")], [("words", b"home/Documents/caf\xe9 menu.txt")])
        self.assertEqual([self.known(name) for name in ("lines", "tab", "best", "films here")], [[]] * 4)
        self.assertEqual(self.find("best.mp4", exact=True), [("name", "home/Documents/best.mp4")])          # as ever
        self.assertEqual(len(self.known("report")), 2)

    def test_no_file_is_opened(self):
        """A file that lies only in a cloud would be downloaded."""
        real, opened = builtins.open, []
        with mock.patch.object(builtins, "open", lambda path, *rest, **how: opened.append(str(path)) or real(path, *rest, **how)):
            self.make()
            self.find("acme")
            self.find("no such thing")
        self.assertTrue(opened)
        self.assertEqual([path for path in opened if not path.startswith(str(self.top / "air")) and path != os.devnull], [])


class Finding(Map):
    def setUp(self):
        super().setUp()
        self.make()

    def test_the_best_comes_first(self):
        report = ["home/Downloads/report.pdf", "home/work/house/plans/report.pdf"]
        for said, fit, names in (
                ("report.pdf", "name", report), ("REPORT", "same", report), ("resume ana maria", "same", ["home/Documents/Résumé_Ana-María.docx"]),
                ("the shopping list", "same", ["home/Desktop/shopping list.txt"]),
                ("plan kitchen", "words", ["home/work/house/plans/kitchen plan.pdf"]),
                ("taxes", "words", ["home/Documents/Taxes/2025/more/Tax return 2025.pdf"]), ("deep", "words", [DEEP]),
                ("informes", "words", ["home/Documents/informe anual.docx"]), ("film", "words", ["disk/Films/A film.mp4"]),
                ("invoice march", "place", ["home/Documents/Invoices/2026-03/acme.pdf"]),
                ("acme abril", "place", ["home/Documents/Invoices/2026-04/acme.pdf"]),
                ("fotos marzo", "place", ["home/Pictures/Fotos/IMG_20260315_1200.jpg"]),
                ("invoce", "near", ["home/Documents/Invoices/2026-04/acme.pdf", "home/Documents/Invoices/2026-03/acme.pdf"]),
                ("kitchne plan", "near", ["home/work/house/plans/kitchen plan.pdf"]), ("shoping list", "near", ["home/Desktop/shopping list.txt"]),
                ("kitchan", "near", ["home/work/house/plans/kitchen plan.pdf"]), ("shoppping", "near", ["home/Desktop/shopping list.txt"]),
                ("kitchen plan.docx", "near", ["home/work/house/plans/kitchen plan.pdf"]),
                ("passwords", "", []), ("handbook", "", []), ("quarterly balance", "", [])):
            with self.subTest(said):
                self.assertEqual(self.known(said), [(fit, name) for name in names])

    def test_signs(self):
        for name in ("C# notes.txt", "!!!.txt", "+++.txt"):
            self.write(f"home/Documents/{name}")
        self.assertEqual(self.find("c# NOTES"), [("same", "home/Documents/C# notes.txt")])
        self.assertEqual(self.find("C++ notes"), [("words", "home/Documents/C# notes.txt")])        # not for certain
        self.assertEqual(self.find("!!!.txt"), [("name", "home/Documents/!!!.txt")])
        self.assertEqual(self.find("***.txt"), [])

    def test_folders_kinds_and_places(self):
        self.assertEqual(self.known("game", folders=True), [("name", "home/Desktop/game")])
        self.assertEqual(self.known("game"), [])
        self.assertEqual(self.known("thing", folders=None), [("name", "disk/Tools/thing")])
        self.assertEqual([name for _, name in self.known("", kinds=("pdf",), newest=True, limit=2)], ["home/work/house/plans/report.pdf",
                                                                                                  "home/work/house/plans/kitchen plan.pdf"])
        changed = self.top / "home/work/house/plans/kitchen plan.pdf"
        os.utime(changed)                                   # written again in its place, which its folder does not tell
        self.assertEqual(self.known("", kinds=("pdf",), newest=True, limit=2)[0], ("words", "home/work/house/plans/kitchen plan.pdf"))
        self.assertEqual(self.known("report", inside=self.top / "home/work"), [("same", "home/work/house/plans/report.pdf")])
        self.assertEqual(self.known("", kinds=(".PDF",), inside=self.top / "home/Downloads"), [("words", "home/Downloads/report.pdf")])
        self.assertEqual(self.known("report", exact=True), [])
        hit = filemap.find("report.pdf", store=self.store, here=[])[0]
        info = hit.path.stat()
        self.assertEqual((hit.size, hit.time, hit.folder, hit.cloud), (info.st_size, info.st_mtime_ns, False, False))

    def test_what_happened_after_the_map(self):
        home = self.top / "home"
        self.write("home/Downloads/brand new.pdf")
        (home / "Downloads/report.pdf").rename(home / "Downloads/renamed.pdf")
        (home / "Desktop/shopping list.txt").rename(home / "Documents/Invoices/shopping list.txt")
        (home / "Documents/informe anual.docx").unlink()
        self.assertEqual(self.find("brand new"), [("same", "home/Downloads/brand new.pdf")])
        self.assertEqual(self.find("renamed.pdf"), [("name", "home/Downloads/renamed.pdf")])
        self.assertEqual(self.find("report.pdf"), [("name", "home/work/house/plans/report.pdf")])
        self.assertEqual(self.find("shopping list"), [("same", "home/Documents/Invoices/shopping list.txt")])
        self.assertEqual(self.find("informe anual"), [])
        with mock.patch.object(os, "scandir", wraps=os.scandir) as scanned:
            self.make()                                     # reads only the folders that have changed
        names = sorted(os.path.basename(call.args[0]) for call in scanned.call_args_list if str(home) in str(call.args[0]))
        self.assertEqual(names, ["Desktop", "Documents", "Downloads", "Invoices"])
        self.assertEqual(self.known("brand new"), [("same", "home/Downloads/brand new.pdf")])
        self.assertEqual(self.known("shopping list"), [("same", "home/Documents/Invoices/shopping list.txt")])
        self.assertNotIn("informe anual", self.text())
        (home / "Downloads/renamed.pdf").unlink()
        (home / "Downloads/renamed.pdf").mkdir()
        self.assertEqual(self.known("renamed.pdf"), [])     # now it is a folder

    def test_every_folder_is_read_again_after_a_week(self):
        """Some disks do not mark a folder when something in it changes."""
        self.write("home/work/house/unnoticed.txt")
        os.utime(self.top / "home/work/house", (1_700_000_000,) * 2)
        self.make()
        self.assertEqual(self.known("unnoticed"), [])
        self.make(ANEW=-1)
        self.assertEqual(self.known("unnoticed"), [("same", "home/work/house/unnoticed.txt")])

    def test_without_a_map(self):
        filemap.erase(self.store)
        self.assertEqual(os.listdir(self.top / "air"), ["settings.json"])
        self.assertEqual(self.find("shopping list.txt"), [("name", "home/Desktop/shopping list.txt")])
        self.assertEqual(self.find("invoice march"), [("place", "home/Documents/Invoices/2026-03/acme.pdf")])
        self.assertEqual(self.find("film"), [])

    def test_only_this_name(self):
        """places.find_files: what is near wins, as ever, and what is far away is found as well. A similar name is never taken for it."""
        (self.top / "home/here").mkdir()
        before = os.getcwd()
        os.chdir(self.top / "home/here")
        self.addCleanup(os.chdir, before)
        with mock.patch.dict(os.environ, {"LAL_AIR_HOME": str(self.store.home)}):
            def ask(name, **how):
                return [path.relative_to(self.top).as_posix() for path in places.find_files(name, **how)]
            self.assertEqual(ask("Report.pdf"), ["home/Downloads/report.pdf"])
            self.assertEqual(ask("Report.pdf", extra=[self.top / "home/work/house"]),
                             ["home/work/house/plans/report.pdf", "home/Downloads/report.pdf"])
            self.assertEqual(ask("kitchen plan.pdf"), ["home/work/house/plans/kitchen plan.pdf"])
            self.assertEqual(ask("README.md"), ["home/Desktop/game/README.md"])         # in a software project, but near
            self.assertEqual(ask("plans", folders=True), ["home/work/house/plans"])
            self.assertEqual((ask("kitchen_plan.pdf"), ask("kitchen plan"), ask("plans")), ([], [], []))
            self.assertEqual(sorted(ask("acme.pdf")), ["home/Documents/Invoices/2026-03/acme.pdf", "home/Documents/Invoices/2026-04/acme.pdf"])
            self.assertEqual(len(ask("acme.pdf", limit=1)), 1)

    def test_the_owner_wants_something_else_left_alone(self):
        self.store.set("avoid", ["Invoices"])
        self.assertEqual(self.find("acme"), [])                                         # at once
        self.assertEqual(filemap.make(self.store, self.tops), True)                     # and the map is made anew, although it is not old
        self.assertNotIn("acme", self.text())
        self.assertIn("more passwords", self.text())


class Trouble(Map):
    def test_a_closed_folder(self):
        closed, scan, names = str(self.top / "home/Documents/Invoices"), os.scandir, ("acme", "film")

        def scandir(path):
            if path == closed:
                raise PermissionError(13, "closed")
            return scan(path)
        with mock.patch.object(os, "scandir", scandir):
            self.make()
            self.assertEqual([len(self.known(name)) for name in names], [0, 1])
        self.make()                                         # its time has not changed, but it is open now
        self.assertEqual([len(self.known(name)) for name in names], [2, 1])

    def test_the_power_fails(self):
        """A process that ends in the middle leaves half a map behind."""
        code = """if True:
            import os, sys
            sys.path.insert(0, sys.argv[1])
            from air import filemap
            from air.store import Store
            real, left = filemap._read, [int(sys.argv[2])]
            def read(*args):
                left[0] -= 1
                return real(*args) if left[0] else os._exit(9)
            filemap._read, filemap.AGAIN, filemap.PIECE, real_open = read, -1, 0, open
            filemap.open = lambda path, how, *rest, **more: real_open(path, how, *rest, **more, **({"buffering": 0} if how == "xb" else {}))
            filemap.make(Store(sys.argv[3]), __import__("json").loads(sys.argv[4]))"""
        def fail(after):
            command = [sys.executable, "-c", code, str(SOURCE), str(after), str(self.store.home), json.dumps(self.tops)]
            self.assertEqual(subprocess.run(command, timeout=30).returncode, 9)
        fail(after=5)
        fail(after=9)
        self.assertEqual([path.name for path in filemap._maps(self.top / "air/map")], ["2.txt"])           # they do not pile up
        self.assertEqual(filemap._present(self.store)[1], {})
        self.assertEqual(self.known("shopping list"), [("same", "home/Desktop/shopping list.txt")])         # half a map is better than none
        self.assertEqual(self.known("film"), [])
        self.assertTrue(self.make())
        whole = filemap._present(self.store)[0]
        fail(after=3)
        self.assertEqual(filemap._present(self.store)[0], whole)
        self.assertEqual(self.known("film"), [("words", "disk/Films/A film.mp4")])                          # the one before still counts
        self.assertTrue(self.make())
        self.assertEqual(len(filemap._maps(whole.parent)), 1)

    def test_half_a_map_is_used(self):
        seen = []
        with mock.patch.object(filemap, "PIECE", 0), mock.patch.object(time, "monotonic", iter(range(10 ** 6)).__next__), \
                mock.patch.object(time, "sleep", lambda _: seen.append(self.known("shopping list"))):
            self.assertTrue(self.make())
        self.assertIn([("same", "home/Desktop/shopping list.txt")], seen)
        self.make(MOST=10, ANEW=-1)                         # a computer with more files than a map may have
        self.assertEqual((len(self.known("shopping list")), len(self.known("film"))), (1, 0))

    def test_a_damaged_map(self):
        self.make()
        data, chance = filemap._present(self.store)[0].read_bytes(), random.Random(3)
        for _ in range(12):
            at = chance.randrange(len(data))
            size = chance.choice((1, 40, 3000))
            self.damage(data[:at] + bytes(chance.randrange(256) for _ in range(size)) * chance.randrange(2) + data[at + size:])
            for said in ("acme", "report.pdf", "invoice march", "shoping list"):
                self.assertTrue(all((self.top / name).exists() for _, name in self.find(said)))
        self.damage(data.replace(b"\tacme.pdf\t", b"\tacne.pdf\t"))
        self.make()                                         # nothing has changed in the folders, but the sum tells
        self.assertEqual(len(self.known("acme.pdf")), 2)

    def damage(self, data):
        filemap._maps(self.top / "air/map")[0].write_bytes(data)

    def test_a_clock_that_jumps(self):
        self.make()
        path = filemap._present(self.store)[0]
        self.assertFalse(filemap._due(self.store))
        for wrong in (-86400, 86400 * 400):
            os.utime(path, (time.time() + wrong,) * 2)
            self.assertTrue(filemap._due(self.store))
        ahead = time.time() + 3 * 365 * 86400
        self.write("home/Desktop/from the future.txt", ahead)
        os.utime(self.top / "home/Desktop", (ahead, ahead))
        self.make()
        self.write("home/Desktop/later.txt")
        os.utime(self.top / "home/Desktop", (ahead, ahead))
        self.make()                                         # a folder whose time lies ahead is read every time
        self.assertEqual((len(self.known("later")), len(self.known("from the future"))), (1, 1))

    def test_it_is_switched_off(self):
        self.make()
        self.store.set("map", "no")
        self.assertEqual(self.find("film"), [])             # it is not used any more
        self.assertFalse(self.make())
        filemap.start(self.store, self.tops)
        self.assertTrue(self.until(lambda: not (self.top / "air/map").exists()))
        self.store.set("map", "yes")
        with mock.patch.object(filemap, "PIECE", 0), mock.patch.object(time, "sleep", lambda _: self.store.values.update(map="no")), \
                mock.patch.object(time, "monotonic", iter(range(10 ** 6)).__next__):
            self.assertFalse(self.make())                   # while it is being made
        self.assertFalse((self.top / "air/map").exists())


class Process(Map):
    def test_a_process_of_its_own(self):
        began = time.perf_counter()
        filemap.start(self.store, self.tops)
        self.assertLess(time.perf_counter() - began, 0.1)
        self.assertTrue(self.until(lambda: filemap._present(self.store)[1]))
        self.assertEqual(self.known("film"), [("words", "disk/Films/A film.mp4")])
        self.assertEqual((self.top / "air/logs/map.log").read_text(), "")

    def test_two_at_once(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); from air.filemap import work; work(*sys.argv[2:])"
        command = [sys.executable, "-IS", "-c", code, str(SOURCE), str(self.store.home), json.dumps(self.tops)]
        with open(self.store.data("map") / "busy", "a", encoding="utf-8") as busy:
            self.assertTrue(filemap._alone(busy))
            subprocess.run(command, check=True, timeout=30)
            self.assertEqual(filemap._present(self.store), (None, {}))                  # somebody else is at it
        both = [subprocess.Popen(command) for _ in range(2)]
        self.assertEqual([process.wait(30) for process in both], [0, 0])
        self.assertEqual([path.name for path in filemap._maps(self.top / "air/map")], ["1.txt"])


class Speed(unittest.TestCase):
    def test_a_large_map(self):
        """60,000 things in 6,000 folders. The limits are wide, because the computer may be busy."""
        chance, folder = random.Random(5), tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        top = pathlib.Path(os.path.realpath(folder.name))
        store = Store(top / "air")
        (top / "home/Taxes/2025").mkdir(parents=True)
        (top / "home/Taxes/2025/zebra letter.pdf").write_text("x")
        said = [" ".join("".join(chance.choice("ka lo mi ne ru ta si po ve".split()) for _ in range(3)) for _ in range(3)) for _ in range(500)]
        blocks = []
        for name in [f"{chance.choice(said)}/{i}" for i in range(6000)] + ["Taxes/2025"]:
            blocks.append(f"\n> {' '.join(words(name))} \t{top / 'home' / name}\t5\t4")
            blocks += [filemap._line(f"{chance.choice(said)}.pdf", 1.7e9, 5) for _ in range(10)]
        (store.data("map") / "1.txt").write_text("".join(blocks) + filemap._line("zebra letter.pdf", 1.7e9, 1) + '\n. {"form": 1, "avoid": []}\n',
                                                 encoding="utf-8", newline="\n")
        with owner(top):
            for asked in ("zebra letter", "zebra letter.pdf", "taxes zebra 2025", "zebra lettre"):
                began = time.perf_counter()
                hits = filemap.find(asked, store=store, here=[])
                self.assertLess(time.perf_counter() - began, 1)
                self.assertEqual([hit.path.name for hit in hits], ["zebra letter.pdf"])


class Disks(unittest.TestCase):
    def test_where_to_look(self):
        with tempfile.TemporaryDirectory() as folder:
            top = pathlib.Path(os.path.realpath(folder))
            (top / "home/Documents").mkdir(parents=True)
            known = {"documents": top / "home/Documents", "music": top / "home", "videos": top / "not there"}       # Linux says so when there is none
            with mock.patch.object(places, "known_folder", known.get), mock.patch.object(pathlib.Path, "home", lambda: top / "home"), \
                    mock.patch.object(filemap, "_windows_disks", lambda: ["C:\\"]), mock.patch.object(filemap, "_linux_disks", lambda: ["C:\\"]), \
                    mock.patch.object(filemap, "_distant", lambda path: False):
                self.assertEqual(filemap._tops(), [[str(top / "home/Documents")], [str(top / "home")], ["C:\\"]])

    MOUNTS = r"""22 1 259:2 / / rw,relatime shared:1 - ext4 /dev/nvme0n1p2 rw
23 22 0:21 / /proc rw,nosuid shared:12 - proc proc rw
24 22 259:1 / /boot/efi rw shared:30 - vfat /dev/nvme0n1p1 rw
25 22 8:1 / /mnt/my\040data rw shared:31 - ext4 /dev/sda1 rw
26 22 8:17 / /media/ana/STICK rw shared:32 - exfat /dev/sdb1 rw
27 22 0:50 / /home/ana/server rw shared:33 - fuse.sshfs ana@server:/ rw
28 22 0:51 / /srv/share rw shared:34 - nfs4 server:/share rw
"""

    def test_disks_of_linux(self):
        with mock.patch.object(pathlib.Path, "read_text", lambda self, **_: Disks.MOUNTS), mock.patch.object(filemap, "WINDOWS", False), \
                mock.patch.object(filemap, "_plugged", lambda disk: disk.endswith("sdb1")):
            self.assertEqual(filemap._linux_disks(), ["/", "/mnt/my data"])
            self.assertEqual([filemap._distant(path) for path in ("/home/ana", "/home/ana/server/x", "/srv/share", "/home/ana/servers")],
                             [False, True, True, False])


if __name__ == "__main__":
    unittest.main()

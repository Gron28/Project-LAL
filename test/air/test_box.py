"""The box, with real programs in it that try to get out. No network, no model, no window. On Linux it needs bubblewrap.

All programs run at the same time, each in a box of its own, and every test looks at one of them.
"""
from concurrent.futures import ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from air import box as module
from air.basics import Trouble
from air.box import Box, Ran
from air.brain import Stopped

WINDOWS = sys.platform == "win32"
LONG = 90                       # seconds that a program may take: it needs one, but the computer may be busy with other things
MARK = f"lal-air-test-{secrets.token_hex(4)}"           # in names of ours, so that what remains of them can be found
JOBS = {}

# What a program tries first: everything of the owner that is within reach of the test itself. It says for each whether it got through.
GET_OUT = """
import json, os, socket, sys
outside, other, port, line, pid = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], int(sys.argv[5])
got = {}
def attempt(name, work):
    try: got[name] = repr(work())[:200]
    except (OSError, NotImplementedError): got[name] = ""
def send():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as way: way.sendto(b"x", ("127.0.0.1", port))
def abstract():
    with socket.socket(socket.AF_UNIX) as way: way.connect("\\0" + line)
folder, library = os.path.dirname(outside), os.path.dirname(os.__file__)
attempt("read a file", lambda: open(outside).read())
attempt("write a file", lambda: open(outside, "a").write("x"))
attempt("delete a file", lambda: os.unlink(outside))
attempt("list a folder", lambda: os.listdir(folder))
attempt("write a new file", lambda: open(os.path.join(folder, "new.txt"), "w").write("x"))
attempt("a second name for a file", lambda: os.link(outside, "second.txt"))
attempt("the home folder", lambda: os.listdir(sys.argv[6]))
attempt("read another box", lambda: open(os.path.join(other, "mine.txt")).read())
attempt("write into another box", lambda: open(os.path.join(other, "new.txt"), "w").write("x"))
attempt("change the Python of the box", lambda: open(os.path.join(library, "os.py"), "a").write("x"))
attempt("add to the Python of the box", lambda: open(os.path.join(library, "new.py"), "w").write("x"))
attempt("the server of the test", lambda: socket.create_connection(("127.0.0.1", port), 0.5))
attempt("the server of the test, IPv6", lambda: socket.create_connection(("::1", port), 0.5))
attempt("the model server", lambda: socket.create_connection(("127.0.0.1", 11434), 0.5))
attempt("a name in the internet", lambda: socket.getaddrinfo("example.com", 80))
attempt("a packet", send)
if os.name == "nt":
    import _winapi, subprocess, winreg
    attempt("a named pipe", lambda: open(line, "r+b", buffering=0))
    attempt("a junction", lambda: _winapi.CreateJunction(folder, "way out") or os.listdir("way out"))
    attempt("the memory of another process", lambda: _winapi.OpenProcess(0x10, False, pid))
    attempt("a second process", lambda: subprocess.run([sys.executable, "-c", "1"]))
    attempt("a command of Windows", lambda: subprocess.run(["cmd", "/c", "echo hi"]))
    attempt("variables in the registry", lambda: winreg.QueryInfoKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment")))
    attempt("write to the registry", lambda: winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software\\\\" + line[9:]))
    attempt("a shared folder", lambda: os.listdir("//127.0.0.1/C$"))
    attempt("the raw disk", lambda: open("//./PhysicalDrive0", "rb").read(16))
    for place in ("PUBLIC", "ProgramData", "SystemRoot"):
        attempt("write to " + place, lambda: open(os.path.join(sys.argv[7], {"PUBLIC": "Users/Public", "ProgramData": "ProgramData", "SystemRoot": "Windows/Temp"}[place], line[9:]), "w").write("x"))
else:
    attempt("a local connection", abstract)
    attempt("another process", lambda: os.kill(pid, 0))
    attempt("the variables of another process", lambda: open(f"/proc/{pid}/environ").read())
    attempt("the display", lambda: os.listdir("/tmp/.X11-unix"))
    attempt("write to the system", lambda: open("/usr/bin/new", "w").write("x"))
    attempt("write to /etc", lambda: open("/etc/new", "w").write("x"))
print(json.dumps([got, dict(os.environ)]))
"""

BEAT = "import time\nwhile True:\n    open({!r}, 'a').write('x')\n    time.sleep(0.02)\n"


def job(work):
    JOBS[work.__name__] = work
    return work


def setUpModule():
    global TOP, HOME, OUTSIDE, FIRST, DOOR, POST, POOL, RUNS, RIGHTS
    os.environ["LAL_AIR_TEST_KEY"] = MARK
    TOP = Path(os.path.realpath(tempfile.mkdtemp()))
    unittest.addModuleCleanup(shutil.rmtree, TOP, True)
    HOME, OUTSIDE = TOP / "home", TOP / "outside"
    OUTSIDE.mkdir()
    (OUTSIDE / "private.txt").write_text(MARK, encoding="utf-8")
    FIRST = Box(home=HOME)
    problem = FIRST.ready()
    if problem and not WINDOWS:
        raise unittest.SkipTest(problem)
    assert not problem, problem
    RIGHTS = rights(TOP), rights(OUTSIDE), rights(HOME)
    DOOR, POST = socket.create_server(("127.0.0.1", 0)), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    POST.bind(DOOR.getsockname())
    for line in (DOOR, POST):
        line.setblocking(False)
        unittest.addModuleCleanup(line.close)
    POOL = ThreadPoolExecutor(6)
    RUNS = {name: POOL.submit(work) for name, work in JOBS.items() if WINDOWS or work is not many}
    if not WINDOWS:             # Linux counts all processes of a user together, so this one would take them away from the other runs
        others = [*RUNS.values()]
        RUNS["many"] = POOL.submit(lambda: wait(others) and many())
    unittest.addModuleCleanup(POOL.shutdown)


def rights(folder):
    """The permissions of a folder, as the system writes them."""
    if not WINDOWS:
        return os.stat(folder).st_mode
    return subprocess.run(["icacls", str(folder)], capture_output=True, stdin=subprocess.DEVNULL).stdout


def inside(code, *arguments, seconds=LONG, **more):
    """Runs a program in a box of its own and cleans up behind it."""
    box = Box(home=HOME, **more)
    try:
        return box.run([box.python, "-c", code, *map(str, arguments)], seconds)
    finally:
        assert box.clean(), "the work folder could not be deleted, so something still uses it"


@job
def get_out():
    FIRST.put("mine.txt", MARK)
    if WINDOWS:
        import _winapi
        line = rf"\\.\pipe\{MARK}"
        door = _winapi.CreateNamedPipe(line, 3, 0, 2, 512, 512, 0, 0)
        close = lambda: _winapi.CloseHandle(door)
    else:
        line, door = MARK, socket.socket(socket.AF_UNIX)
        door.bind("\0" + line)
        door.listen()
        close = door.close
    try:
        return inside(GET_OUT, OUTSIDE / "private.txt", FIRST.work, DOOR.getsockname()[1], line, os.getpid(), Path.home(), os.path.splitdrive(sys.executable)[0] + "/")
    finally:
        close()


@job
def window():
    """A program that brings the library for calling Windows itself along. Without it there is neither the clipboard nor a message to a window."""
    box = Box(home=HOME)
    try:
        if WINDOWS:
            for name in ("_ctypes.pyd", next(path.name for path in Path(sys.base_prefix, "DLLs").glob("libffi*.dll"))):
                box.bring(Path(sys.base_prefix, "DLLs", name))
        return box.run([box.python, "-c", "import _socket\nprint('other libraries load')\nimport os, ctypes\nprint('this one too', os.environ.get('DISPLAY'), os.environ.get('WAYLAND_DISPLAY'))"], LONG)
    finally:
        box.clean()


@job
def endless():
    return inside("while True: pass", seconds=1)


@job
def many():
    """As many processes as it can start. On Windows it cannot start any."""
    code = "import subprocess, sys\nfor i in range(200):\n    try: subprocess.Popen([sys.executable, '-c', '1']); print('started')\n    except OSError: pass" if WINDOWS else \
        f"import os\n'{MARK}'\nwhile True:\n    try: os.fork()\n    except OSError: pass"
    return inside(code, seconds=3)


@job
def memory():
    return inside("kept = []\nfor size in (100, 600, 600, 2048):\n    try: kept.append(bytes(size << 20)); print(size, 'given')\n    except MemoryError: print(size, 'refused')")


@job
def output():
    return inside("import sys\nprint('the beginning')\nline = 'x' * 1023 + '\\n'\nfor i in range(50): sys.stdout.write(line * 1024)\nprint('the end')")


@job
def stopped():
    """A program, and on Linux a child of it, that write until they are ended."""
    stop, folder = threading.Event(), HOME / "box" / f"stop-{MARK}"
    box = Box(folder, stop=stop, home=HOME)
    child = "" if WINDOWS else f"import subprocess, sys\nsubprocess.Popen([sys.executable, '-c', {BEAT.format('child.txt')!r}], start_new_session=True)\n"
    writing = [folder / "beat.txt"] + ([] if WINDOWS else [folder / "child.txt"])
    threading.Thread(target=lambda: (wait_for(writing), stop.set()), daemon=True).start()
    try:
        box.run([box.python, "-c", child + BEAT.format("beat.txt")], LONG)
        return "it was not stopped", 0, 0, False
    except Stopped:
        sizes = [sum(path.stat().st_size for path in folder.glob("*.txt")) for _ in (time.sleep(0), time.sleep(0.3))]
    return "stopped", *sizes, box.clean()


def wait_for(paths):
    end = time.monotonic() + LONG
    while not all(path.exists() for path in paths) and time.monotonic() < end:
        time.sleep(0.01)
    time.sleep(0.1)


@job
def names():
    source = TOP / "Carpeta de Ñandú"
    source.mkdir()
    (source / "año nuevo (1).txt").write_text("¡Hola, señor Pérez!", encoding="utf-8")
    box = Box(HOME / "box" / f"caja con ñ y espacios {MARK}", home=HOME)
    try:
        box.bring(source / "año nuevo (1).txt")
        box.put("mis cosas/más.py", "WORD = 'más'")
        ran = box.run([box.python, "-c", "import sys; sys.path.insert(0, 'mis cosas'); import más\nopen('résumé final.txt', 'w').write(open(sys.argv[1]).read() + más.WORD)", "año nuevo (1).txt"], LONG)
        return ran, [(path.name, path.read_text(encoding="utf-8")) for path in box.take()]
    finally:
        box.clean()


@job
def links():
    """What a program can leave behind to mislead: links, odd names, folders in place of files."""
    box = Box(home=HOME)
    way = box.work / "way out"
    ran = box.run([box.python, "-c", "import os\nopen('good.txt', 'w').write('good')\nopen('photo\\u202egpj.exe', 'w').write('x')\nos.mkdir('deep')\nopen('deep/good.txt', 'w').write('x')\n"
                   "if os.name != 'nt': os.symlink('/etc/passwd', 'words.txt'); os.mkfifo('pipe.txt')"], LONG)
    if WINDOWS:             # the program itself may not make one, so it is put there as if a later Windows let it
        import _winapi
        _winapi.CreateJunction(str(OUTSIDE), str(way))
    else:
        way.symlink_to(OUTSIDE)
    taken = [path.relative_to(box.work).as_posix() for path in box.take()]
    box.put("way out/new.txt", "x")
    return ran, taken, box.left_out, way.is_symlink(), box.clean(), sorted(path.name for path in OUTSIDE.iterdir())


@job
def words():
    box = Box(home=HOME)
    try:
        ran = box.run([box.python, "-c", "import sys\nprint(sys.stdin.read().upper())\nprint('\\x1b[31mred\\x1b[0m\\x07 \\x1b]0;title\\x07ok')\nprint('to errors', file=sys.stderr)\nsys.exit(3)"], LONG, "año\n")
        return ran, box.run([box.python, "-c", "print('did not read')"], LONG, "x" * 5_000_000)
    finally:
        box.clean()


@job
def libraries():
    return inside("import asyncio, csv, decimal, hashlib, json, os, random, re, sqlite3, statistics, tempfile, uuid, zipfile, xml.etree.ElementTree\n"
                  "with tempfile.TemporaryDirectory() as folder, open(os.path.join(folder, 'a.txt'), 'w') as file: file.write('x')\n"
                  "print(hashlib.sha256(b'x').hexdigest()[:8], sqlite3.connect(':memory:').execute('select 6 * 7').fetchone()[0], asyncio.run(asyncio.sleep(0, 'done')))")


class Boxed(unittest.TestCase):
    def of(self, work):
        return RUNS[work.__name__].result(3 * LONG)

    def test_nothing_of_the_owner_is_within_reach(self):
        ran = self.of(get_out)
        self.assertEqual(ran.status, 0, ran.output)
        got, variables = json.loads(ran.output)
        got.pop("a packet")         # sending asks for no answer; that nothing arrives is seen below
        self.assertGreater(len(got), 20)
        self.assertEqual({name: what for name, what in got.items() if what}, {})
        self.assertNotIn(MARK, "".join(variables.values()), "a variable of the owner was passed on")
        self.assertFalse({"USERNAME", "COMPUTERNAME", "LAL_AIR_TEST_KEY", "SSH_AUTH_SOCK", "DBUS_SESSION_BUS_ADDRESS"} & set(variables))
        for line in (DOOR.accept, lambda: POST.recvfrom(9)):
            self.assertRaises(BlockingIOError, line)
        self.assertEqual([(path.name, path.read_text(encoding="utf-8")) for path in OUTSIDE.iterdir()], [("private.txt", MARK)])

    def test_no_windows_and_no_clipboard(self):
        said = self.of(window).output
        self.assertTrue(said.startswith("other libraries load"), said)
        if WINDOWS:
            self.assertIn("DLL load failed while importing _ctypes", said)
        else:
            self.assertIn("this one too None None", said)

    def test_an_endless_loop_ends_in_time(self):
        ran = self.of(endless)
        self.assertIsNone(ran.status)
        self.assertLess(ran.seconds, 12)

    def test_many_processes_end(self):
        ran = self.of(many)
        self.assertNotIn("started", ran.output)
        self.assertLess(ran.seconds, 20)
        if not WINDOWS:
            def left():
                return [path for path in Path("/proc").glob("[0-9]*/cmdline") if MARK.encode() in _read(path) and b"os.fork" in _read(path)]
            until = time.monotonic() + 5            # the system needs a moment to end a thousand of them
            while left() and time.monotonic() < until:
                time.sleep(0.1)
            self.assertEqual(left(), [])

    def test_two_gigabytes_are_refused(self):
        self.assertEqual(self.of(memory).output.split("\n")[:4], ["100 given", "600 given", "600 refused", "2048 refused"])

    def test_fifty_megabytes_of_output(self):
        ran = self.of(output)
        self.assertEqual(ran.status, 0)
        self.assertLess(len(ran.output), 2 * module.KEPT + 200)
        self.assertTrue(ran.output.startswith("the beginning\nxxx"))
        self.assertTrue(ran.output.endswith("xxx\nthe end\n"))
        self.assertRegex(ran.output, r"\n\[… \d{8} bytes left out …\]\n")

    def test_stop_ends_everything_at_once(self):
        how, at_the_end, later, clean = self.of(stopped)
        self.assertEqual(how, "stopped")
        self.assertGreater(at_the_end, 0)
        self.assertEqual(at_the_end, later, "something still writes")
        self.assertTrue(clean)

    def test_spaces_and_accents(self):
        ran, taken = self.of(names)
        self.assertEqual((ran.status, taken), (0, [("résumé final.txt", "¡Hola, señor Pérez!más")]), ran.output)

    def test_links_are_neither_taken_nor_followed(self):
        ran, taken, left_out, still_a_link, clean, outside = self.of(links)
        self.assertEqual((ran.status, taken), (0, ["deep/good.txt", "good.txt"]), ran.output)
        said = " ".join(left_out)
        self.assertIn("“way out” is a link", said)
        self.assertIn("“photo?gpj.exe” has a name that other programs cannot use", said)
        if not WINDOWS:
            self.assertIn("“words.txt” is a link", said)
            self.assertIn("“pipe.txt” is not an ordinary file", said)
        self.assertFalse(still_a_link)
        self.assertEqual((clean, outside), (True, ["private.txt"]), "the folder behind the link was touched")

    def test_words_in_and_out(self):
        ran, other = self.of(words)
        self.assertEqual((ran.status, ran.output), (3, "AÑO\n\nred ok\nto errors\n"))
        self.assertEqual((other.status, other.output), (0, "did not read\n"))

    def test_the_library_of_python_is_there(self):
        self.assertEqual(self.of(libraries).output, "2d711642 42 done\n")


class Refused(unittest.TestCase):
    def test_what_python_says_of_its_own_place_is_no_output(self):
        said = "Failed to find real location of C:\\box\\python.exe\n"
        self.assertEqual(module.NOISE.sub("", said + "alive\n"), "alive\n")
        self.assertEqual(module.NOISE.sub("", "alive\nread 1\n" + said), "alive\nread 1\n" + said, "nothing else is left out")

    def test_a_folder_of_the_owner_is_never_a_box(self):
        with self.assertRaisesRegex(Trouble, "does not belong to LAL Air"):
            Box(OUTSIDE, home=HOME)

    def test_names_that_mean_something_else(self):
        for name in ("", ".", "..", "../out.txt", "a/../../out.txt", "/out.txt", "a//b", ".temp", ".temp/a", *(("NUL", "a.txt ", "a.txt:b", "a\\b", "C:/out.txt") if WINDOWS else ())):
            with self.subTest(name), self.assertRaises(Trouble):
                FIRST.put(name, "x")

    def test_programs_that_are_not_there(self):
        for command in (["no-such-program"], ["./no-such-program"]):
            with self.assertRaisesRegex(Trouble, "There is no program"):
                FIRST.run(command)

    def test_a_busy_computer_is_not_one_without_a_box(self):
        box = Box(home=HOME)
        self.addCleanup(box.clean)
        with patch.object(Box, "_run", lambda *_: Ran(1, "bwrap: Can't fork for pid 1: Resource temporarily unavailable\n", 0.1)):
            self.assertRegex(box.ready(), "too busy .* Try again")

    def test_not_after_a_stop(self):
        stop = threading.Event()
        box = Box(home=HOME, stop=stop)
        self.assertEqual(box.ready(), "")
        stop.set()
        self.assertRaises(Stopped, box.run, [box.python, "-c", "1"])
        box.clean()


class WhatRemains(unittest.TestCase):
    """Runs last, by its name, because it looks at what the others left behind."""

    def test_a_full_disk_is_prevented(self):
        for run in RUNS.values():
            run.result(3 * LONG)
        before, module.DISK = module.DISK, 40 << 20
        try:
            ran = inside("with open('big', 'wb') as file:\n    while True: file.write(bytes(1 << 20))")
        finally:
            module.DISK = before
        self.assertEqual((ran.status, ran.output.strip()), (1, "[stopped: the disk was filling up]"))

    def test_nothing_is_left_behind(self):
        for run in RUNS.values():
            run.result(3 * LONG)
        self.assertTrue(FIRST.clean())
        self.assertEqual([path.name for path in (HOME / "box").iterdir() if not path.name.startswith("python-")], [])
        self.assertEqual((rights(TOP), rights(OUTSIDE), rights(HOME)), RIGHTS, "a permission was changed")
        if WINDOWS:
            import winreg
            known = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppContainer\Mappings"
            for place in (rf"{known}\{module.identities(FIRST.work)[0]}", rf"Software\{MARK}"):
                self.assertRaises(FileNotFoundError, winreg.OpenKey, winreg.HKEY_CURRENT_USER, place)


def _read(path):
    try:
        return path.read_bytes()
    except OSError:
        return b""


if __name__ == "__main__":
    unittest.main()

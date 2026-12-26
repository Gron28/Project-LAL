"""How a program that Claude wrote is tried: pages in a hidden browser, Python programs and their windows in the closed box."""
from concurrent.futures import ThreadPoolExecutor
import os
import pathlib
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "src"))
from air.box import Box
from air.doctor import browser
from air.workshop import trial

BROWSER = threading.Lock()          # one at a time: a browser takes a lot of memory
HOME = tempfile.TemporaryDirectory()        # one for the boxes of all tests, because each home gets a Python of its own
trial.WORK, trial.IDLE = 2, 3       # the programs here need a fraction of a second
# Small programs that are right. The tests put one mistake into each of them.
GAME = """<h1>Snake</h1><p>Use the arrow keys.</p><canvas id=field width=200 height=200></canvas><p id=end></p><button id=go>Start</button>
<script>
const pen = field.getContext("2d");
let at, way, timer;
const draw = () => { pen.clearRect(0, 0, 200, 200); pen.fillRect(at.x * 10, at.y * 10, 9, 9); };
function step() {
  at = { x: at.x + way.x, y: at.y + way.y };
  if (at.x < 0 || at.y < 0 || at.x > 19 || at.y > 19) { clearInterval(timer); end.textContent = "Game over"; return; }
  draw();
}
go.onclick = () => { at = { x: 4, y: 10 }; way = { x: 1, y: 0 }; end.textContent = ""; clearInterval(timer); timer = setInterval(step, 100); draw(); };
addEventListener("keydown", event => { way = { ArrowUp: { x: 0, y: -1 }, ArrowDown: { x: 0, y: 1 }, ArrowLeft: { x: -1, y: 0 }, ArrowRight: { x: 1, y: 0 } }[event.key] || way; });
</script>"""
TIMER = """<h1>Pomodoro</h1><p id=left>25:00</p><button id=go>Start</button><button id=hold>Pause</button><button id=back>Reset</button>
<script>
let seconds = 1500, timer = 0;
const show = () => { left.textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`; };
const halt = () => { clearInterval(timer); timer = 0; };
go.onclick = () => { timer ||= setInterval(() => { seconds--; show(); if (!seconds) halt(); }, 1000); };
hold.onclick = halt;
back.onclick = () => { halt(); seconds = 1500; show(); };
</script>"""
SUMS = """<h1>Calculator</h1><p id=shown>0</p>""" + "".join(f"<button>{key}</button>" for key in "789÷456×123−0.=+C") + """
<script>
let sum = "", done = false;
const signs = { "÷": "/", "×": "*", "−": "-" };
document.querySelectorAll("button").forEach(button => button.onclick = () => {
  const key = button.textContent;
  if (key === "C") sum = "";
  else if (key === "=") sum = String(eval(sum));
  else sum = (done && /[\\d.]/.test(key) ? "" : sum) + (signs[key] || key);
  done = key === "=";
  shown.textContent = sum || "0";
});
</script>"""
TK_GAME = """import tkinter as tk
root = tk.Tk()
field = tk.Canvas(root, width=200, height=200)
field.pack()
at, way = [4, 10], (1, 0)
def begin(event=None):
    at[:] = [4, 10]
def step():
    at[0], at[1] = at[0] + way[0], at[1] + way[1]
    field.delete("all")
    if min(at) < 0 or max(at) > 19:
        field.create_text(100, 100, text="Game over")
    else:
        field.create_oval(at[0] * 10, at[1] * 10, at[0] * 10 + 9, at[1] * 10 + 9)
    root.after(100, step)
def turn(event):
    global way
    way = {"Up": (0, -1), "Down": (0, 1)}.get(event.keysym, way)
root.bind("<Key>", turn)
root.bind("<Return>", begin)
step()
root.mainloop()
"""
TK_TIMER = """import tkinter as tk
from datetime import datetime, timedelta
root = tk.Tk()
left, job, end = 1500, None, None
shown = tk.Label(root, text="25:00")
shown.pack()
def tick():
    global left, job
    left = max(0, round((end - datetime.now()).total_seconds()))
    shown.config(text=f"{left // 60}:{left % 60:02}")
    job = root.after(200, tick)
def go():
    global end
    end = datetime.now() + timedelta(seconds=left)
    tick()
def halt():
    root.after_cancel(job)
tk.Button(root, text="Start", command=go).pack()
tk.Button(root, text="Pause", command=halt).pack()
root.mainloop()
"""
SCRIPT = '''"""Renames photos by date.

Start it with: python rename.py FOLDER --yes"""
import argparse
from datetime import datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Renames photos by date.")
    parser.add_argument("folder", type=Path, help="where the photos are")
    parser.add_argument("--yes", action="store_true", help="really rename them")
    args = parser.parse_args()
    for path in sorted(args.folder.glob("*.[jJ][pP][gG]")):
        day = datetime.fromtimestamp(path.stat().st_mtime)
        if path.name.startswith(f"{day:%Y-%m-%d}"):
            continue
        new, n = path.with_name(f"{day:%Y-%m-%d}{path.suffix}"), 1
        while new.exists():
            n += 1
            new = path.with_name(f"{day:%Y-%m-%d}-{n}{path.suffix}")
        print(path.name, "->", new.name)
        if args.yes:
            path.rename(new)


if __name__ == "__main__":
    main()
'''
NO_BOX = Box(home=HOME.name).ready()       # without a box nothing is started that a model wrote, and there is nothing to see


class Together(unittest.TestSuite):
    """Runs tests side by side. Each has a folder of its own, and most of the time it waits for another program."""

    def run(self, result, debug=False):
        def one(test):
            test.run(mine := unittest.TestResult())
            return mine
        with ThreadPoolExecutor(4) as pool:
            for mine in pool.map(one, self):
                result.testsRun += mine.testsRun
                for kind in ("failures", "errors", "skipped"):
                    getattr(result, kind).extend(getattr(mine, kind))
        return result


def flat(suite):
    for test in suite:
        yield from flat(test) if isinstance(test, unittest.TestSuite) else [test]


def load_tests(loader, tests, pattern):
    return Together(flat(tests))


class Tried(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.folder, self.stop = self.top / "work", threading.Event()
        self.folder.mkdir()

    def program(self, text, task="", **more):
        if NO_BOX:
            self.skipTest(NO_BOX)
        return trial.program("a.py", {"a.py": text.encode()}, task, HOME.name, self.stop, **more)

    def wrong(self, text, *words, task=""):
        ran = self.program(text, task)
        self.assertTrue(ran.failing, ran)
        for word in words:
            self.assertIn(word, ran.output)

    def test_a_script_gets_fitting_arguments(self):
        text = SCRIPT
        ran = self.program(text)
        self.assertEqual((ran.good, ran.facts["given"]), (True, ["sample", "--yes"]), ran)
        self.assertIn("IMG_1.jpg -> 2024-05-17-2.jpg", ran.output)

    def test_what_a_script_does_with_files(self):
        """It is started without --yes, where it may only show what it would do, and then with it."""
        text = SCRIPT
        self.wrong(text.replace("if args.yes:", "if path:"), "Without --yes it has changed sample/")
        self.assertTrue(self.program(text.replace("if args.yes:", "if args.yes or input('Really? [y/N] ') == 'y':")).good, "it asked before")
        self.wrong(text.replace("path.rename(new)", "path.rename('new-' + path.name)"), "sample/Año nuevo.jpg is now new-Año nuevo.jpg, so it has left its folder")
        self.wrong(text.replace("path.rename(new)", "path.rename(path.with_name('one.jpg')) if new else path.renam()").replace("path.rename(path", "path.replace(path"), "Files were lost")
        self.wrong(text.replace("{day:%Y-%m-%d}{path", "{path.read_bytes()[6:10]}{path"), "It shows “b'")

    def test_a_script_does_what_was_asked_and_only_that(self):
        text, photos = SCRIPT, "write a script that renames photos by date"
        self.wrong(text.replace("path.rename(new)", "pass"), "It has changed nothing: after it ran, all files are as they were. In the folder it was given are sample/", task=photos)
        self.wrong(text.replace('"*.[jJ][pP][gG]"', '"*.*"'), "It has changed sample/", ", too, and that was not asked for. Only files with these endings are meant: jpg, ", task=photos)
        again = "        if path.name.startswith(f\"{day:%Y-%m-%d}\"):\n            continue\n"
        self.assertIn(again, text)
        self.wrong(text.replace(again, ""), "Started a second time, it renames what it has renamed already: sample/2024-05-17", task=photos)
        moves = "import sys\nfrom pathlib import Path\nfor path in sorted(Path(sys.argv[1]).glob('*.@')):\n    (path.parent / 'all').mkdir(exist_ok=True)\n    path.rename(path.parent / 'all' / path.name)\n"
        self.assertTrue(self.program(moves.replace("@", "pdf"), "escribí un script que mueva los pdf a una carpeta").good, "there are PDF files for it to find")
        self.wrong(moves.replace("@", "PDF."), "It has changed nothing", task="escribí un script que mueva los pdf a una carpeta")
        for task, advice in (("write a script that deletes photos older than ten years", "none changed"), ("write a script that converts miles to kilometres", "judge")):
            self.assertEqual(self.program("import sys\nprint(sys.argv[1])\n", task).facts["advice"], advice, "that is no mistake, but it is said")

    def test_what_a_wish_does_with_files(self):
        for task, makes in (("escribí un script que cuente las palabras de una carpeta", False), ("un script que una los csv", True), ("a script that joins csv files", True)):
            self.assertEqual(bool(trial.MAKES.search(task)), makes, task)

    def test_what_a_program_without_a_usage_gets(self):
        for text, given in (("float(sys.argv[1])", ["3"]), ("for path in Path(sys.argv[1]).iterdir():", ["sample"]), ("name = sys.argv[1]\nprint(name)", ["Ana"]),
                            ("text = open(sys.argv[1]).read()\nmany = int(sys.argv[2])", ["sample/notes.txt", "3"]), ("path = sys.argv[1]\nopen(path)", ["sample/notes.txt"])):
            self.assertEqual(trial._positions(text), given, text)

    def test_files_that_get_lost(self):
        self.wrong("from pathlib import Path\nfor path in [*Path('sample').glob('*.jpg')]:\n    path.replace(path.with_name('photo.jpg'))\n", "Files were lost")
        self.assertTrue(self.program("from pathlib import Path\nfor path in [*Path('sample').glob('*.jpg')]:\n    path.unlink()\n", "delete all photos").good)

    def test_mistakes_are_told_with_their_line(self):
        self.wrong("def run():\n    return 1 / 0\n\n\nrun()\n", "line 2, in run", "ZeroDivisionError")
        self.wrong("n = 0\nwhile True:\n    n += 1\n", "line ", "never comes to an end")

    def test_questions_are_answered(self):
        ran = self.program("name = input('Your name? ')\nage = int(input('Your age? '))\nprint(name, age)\n")
        self.assertEqual((ran.good, ran.facts["asked"]), (True, 2), ran)

    def test_what_is_closed_is_no_mistake(self):
        ran = self.program("import urllib.request\nprint(urllib.request.urlopen('http://example.org').read())\n")
        self.assertFalse(ran.failing)
        self.assertIn("the internet", ran.trouble)

    def test_a_program_that_waits_holds_nobody_up(self):
        begun = time.monotonic()
        ran = self.program("import http.server\n\nhttp.server.HTTPServer(('127.0.0.1', 0), http.server.SimpleHTTPRequestHandler).serve_forever()\n")
        self.assertEqual((ran.failing, ran.trouble), (frozenset(), "it started, and then waited for something from outside (line 3)"))
        self.assertLess(time.monotonic() - begun, 60)

    def test_windows(self):
        try:
            import tkinter  # noqa: F401
        except ImportError:
            self.skipTest("this Python has no tkinter")
        window = "import tkinter as tk\nroot = tk.Tk()\nshown = tk.StringVar()\ntk.Label(root, textvariable=shown).pack()\ntk.Button(root, text='Go', command=lambda: {}).pack()\n{}\n"
        ran = self.program(window.format("shown.set('gone')", "root.mainloop()"))
        self.assertEqual((ran.good, ran.check.name), (True, "window"), ran)
        self.wrong(window.format("shown.put('gone')", "root.mainloop()"), "has no attribute 'put'")
        self.wrong(window.format("shown.set('gone')", ""), "mainloop() is never called")

    def test_a_window_does_what_it_is_for(self):
        """The same program runs with and without its keys, and what must be different is compared. The clock is the same for all of them."""
        try:
            import tkinter  # noqa: F401
        except ImportError:
            self.skipTest("this Python has no tkinter")
        for text, old, new, words in (
                (TK_GAME, "", "", ["over", "arrows"]), (TK_TIMER, "", "", ["clock"]),
                (TK_GAME, "event.keysym", "event.char", "The arrow keys change nothing"),
                (TK_GAME, 'root.bind("<Return>", begin)', "", "The game cannot be started again: “Game over” stays"),
                (TK_GAME, "way = {", "way = (0, 0) if not event.char else {", "After a few arrow keys everything stands still"),
                (TK_TIMER, "total_seconds()", "total_seconds() * 2", "The time does not run like that of a clock"),
                (TK_TIMER, "command=halt", "command=print", "“Pause” does not stop the time.")):
            with self.subTest(mistake=new):
                self.assertIn(old, text)
                ran = self.program(text.replace(old, new) if old else text)
                self.assertIn(words, ran.output) if old else self.assertEqual((ran.failing, ran.trouble, ran.facts["seen"]), (frozenset(), "", words))

    @unittest.skipUnless(browser(), "there is no Chrome or Edge")
    def test_a_page(self):
        text = "<h1>Hi</h1>\n<button onclick=\"go()\">Go</button>\n<script>\nfunction go() {\n  document.querySelector('h1').textContent = missing;\n}\n</script>\n"
        with BROWSER:
            ran = trial.page("a.html", text, self.folder, HOME.name, self.stop)
        self.assertEqual(ran.output, "a.html:5: Uncaught ReferenceError: missing is not defined")
        with BROWSER:
            self.assertTrue(trial.page("a.html", text.replace("missing", "'Bye'"), self.folder, HOME.name, self.stop).good)

    @unittest.skipUnless(browser(), "there is no Chrome or Edge")
    def test_a_game_that_stands_still(self):
        text = "<button id=start>Start</button>\n<p id=place>0</p>\n<script>\nlet x = 0, last = 0;\nfunction step(time) {\n  if (time - last < 100) @@\n" \
               "  last = time;\n  place.textContent = ++x % 50;\n  requestAnimationFrame(step);\n}\nstart.onclick = () => requestAnimationFrame(step);\n</script>\n"
        with BROWSER:
            ran = trial.page("a.html", text.replace("@@", "return;"), self.folder, HOME.name, self.stop)
        self.assertIn("Everything stands still after the first step, because step() returned without asking for the next frame.", ran.output)
        with BROWSER:
            ran = trial.page("a.html", text.replace("@@", "return requestAnimationFrame(step);"), self.folder, HOME.name, self.stop)
        self.assertTrue(ran.good, ran)

    @unittest.skipUnless(browser(), "there is no Chrome or Edge")
    def test_a_page_does_what_it_is_for(self):
        """The same page runs with and without its keys, and what must be different is compared."""
        for text, old, new, words in (
                (GAME, "", "", ["over", "arrows"]), (TIMER, "", "", ["clock"]), (SUMS, "", "", []),
                (GAME, "[event.key]", "[event.keyCode]", "The arrow keys change nothing"),
                (GAME, '"Game over"; return;', '"Game over"; go.disabled = true; return;', "The game cannot be started again: “Game over” stays"),
                (TIMER, "}, 1000)", "}, 100)", "The time does not run like that of a clock: within 10 seconds it goes from "),
                (SUMS, 'if (key === "C") sum = "";', 'if (key === "C") return;', "The button C changes nothing")):
            with self.subTest(mistake=new), BROWSER:
                self.assertIn(old, text)
                ran = trial.page("a.html", text.replace(old, new) if old else text, self.folder, HOME.name, self.stop)
                if ran.trouble:
                    self.skipTest(ran.trouble)
                self.assertIn(words, ran.output) if old else self.assertEqual((ran.output, ran.facts["seen"], ran.facts.get("sums", 0)), ("", words, 6 * (text == SUMS)))

    def test_what_the_keys_change(self):
        still, freezes = {"looks": [*range(21)], "seen": ["over"]}, [*range(8), *[9] * 13]
        for keys, words in (({"looks": [*range(5), *range(105, 121)]}, ""), ({"looks": still["looks"]}, "The arrow keys change nothing"),
                            ({"looks": freezes}, "After a few arrow keys everything stands still"), ({"looks": freezes, "over": 2100}, "")):
            lines, seen = trial._played("event.key === 'ArrowUp'", still, keys)
            self.assertEqual(("".join(lines)[:len(words) or 99], "arrows" in seen), (words, not words))
        self.assertIn("The game is over after 0.3 seconds when nobody presses a key", trial._played("", {**still, "over": 300}, {"looks": []})[0][0])
        self.assertEqual(trial._played("pack(side='left')", still, still), ([], ["over"]), "it does not speak of keys at all")

    @unittest.skipUnless(browser(), "there is no Chrome or Edge")
    def test_a_page_that_runs_for_ever(self):
        with BROWSER:
            ran = trial.page("a.html", "<p>Hi</p>\n<script>\nwhile (true) {}\n</script>\n", self.folder, HOME.name, self.stop, seconds=4)
        if "busy" in ran.trouble:
            self.skipTest(ran.trouble)
        self.assertIn("a.html does not come to rest", ran.output)

    @unittest.skipUnless(browser(), "there is no Chrome or Edge")
    def test_a_page_reaches_nobody_and_leaves_nothing(self):
        home = self.top / "home of its own"
        with socket.create_server(("127.0.0.1", 0)) as server:
            server.settimeout(0.1)
            port = server.getsockname()[1]
            text = f"<img src='http://127.0.0.1:{port}/a.png'>\n<script>\nfetch('http://127.0.0.1:{port}/b').catch(() => 0);\nnew WebSocket('ws://127.0.0.1:{port}/c');\n</script>\n"
            with BROWSER:
                ran = trial.page("a.html", text, self.folder, home, self.stop)
            self.assertRaises(TimeoutError, server.accept)
        self.assertIn("a.png", ran.output, "the page was not opened at all")
        self.assertEqual([*(home / "box").iterdir()], [])

    def test_what_a_script_is_given(self):
        for usage, given in (("a.py [-h] [--yes] [folder]", ["sample"]), ("a.py [-h] files [files ...]", ["sample/IMG_1.jpg"]), ("a.py [files ...]", ["sample/IMG_1.jpg"]),
                             ("a.py [-h] [--size N] [--out [OUT]] --count N folder", ["--count", "3", "sample"]), ("a.py source target", ["sample", "sample/result.txt"])):
            self.assertEqual(trial.arguments(usage, "*.jpg"), given, usage)


if __name__ == "__main__":
    unittest.main()

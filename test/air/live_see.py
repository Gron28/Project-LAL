"""The bare eyes on real windows: does the picture show what is there, and nothing that must not be seen? Windows only. No model.

    python test/air/live_see.py             with windows of its own on a desktop that nobody sees; about two minutes
    python test/air/live_see.py --crowd    the same on a desktop as busy as that of somebody who works, with what --real expects
    python test/air/live_see.py --real      for the owner to start: the same questions on the real screen, 20 seconds; it first says what it does

On the unseen desktop the picture is put together from the windows, because Windows copies no screen that is not shown. Only --real tests that copy.
"""
from __future__ import annotations

import base64
import contextlib
import itertools
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
PLACE = 100, 100, 1090, 740      # where the windows of the test are
SECRET = "geheim"       # on the list of what is left alone
RED, GREEN, BLUE, LIME, PINK, YELLOW = "#e01010", "#108030", "#204080", "#40e040", "#e040e0", "#f0e020"
PAGE = f"""<!doctype html><title>Air login</title><body style="font: 16px sans-serif; background: white">
<h1>Air login</h1><p>Write something here:</p><label>Name <input></label><p><label>Password
<input id=p type=password value=geheimnis style="background: {PINK}; border: 1px solid {PINK}; width: 300px; height: 30px"></label>
<p style="background: {GREEN}; width: 90px; height: 60px"></p>
<script>setTimeout(() => setInterval(() => p.type = p.type == "text" ? "password" : "text", 700), 4000)</script>"""
AROUND = """This opens a few small windows of its own on your screen, for about 20 seconds, and looks at them with the eyes of LAL Air.
It presses nothing, types nothing and keeps no picture: a picture is only searched for the colours of its own windows, and then forgotten.
Please leave the mouse and the keyboard alone meanwhile. Press Enter to begin, or Ctrl+C to leave it."""


class Panes:
    """practice/panes/panes.cs: windows that do what they are told."""

    def __init__(self, folder, name="panes"):
        from air.desktop import windows
        program = folder / f"{name}.exe"
        if not program.exists():
            compiler = next(path for path in windows.compilers() if path.exists())
            done = windows._run([compiler, "-nologo", "-codepage:65001", "-target:winexe", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll",
                                 f"-out:{program}", HERE / "practice" / "panes" / "panes.cs"])
            if done.returncode:
                raise RuntimeError(done.stdout.decode(errors="replace"))
        self.process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        self.lock = threading.Lock()

    def __call__(self, *line):
        with self.lock:
            self.process.stdin.write("\t".join(map(str, line)) + "\n")
            self.process.stdin.flush()
            answer = self.process.stdout.readline().strip()
        if answer.startswith("error"):
            raise RuntimeError(f"{line[:2]}: {answer}")
        return answer

    def find(self, picture, ink, near=40, part=()):
        """How many pixels of a picture have a colour, their middle, and the box around them; `part`: only in this box of the picture."""
        parts = self("find", base64.b64encode(picture).decode(), ink, near, *part).split()
        return int(parts[0]), (float(parts[1]), float(parts[2])), tuple(int(n) for n in parts[3:])

    def box(self, *line):
        return tuple(int(n) for n in self("control", *line).split())

    def close(self):
        self.process.kill()
        self.process.wait(10)


class Test:
    def __init__(self, link, one, two, real):
        self.link, self.one, self.two, self.real, self.failed, self.count, self.around = link, one, two, real, [], 0, None
        self.lines, self.shade = [], False

    def check(self, what, good, more=""):
        self.count += 1
        if not good:
            self.failed.append(what)
        self.lines.append(f"{'ok  ' if good else 'FAIL'} {what}{'' if more == '' else f': {more}'}")

    def say(self):
        """Between the parts and not in them: on the real screen the terminal that shows these lines is a part of what is looked at."""
        print("\n".join(self.lines), flush=True)
        self.lines.clear()
        if self.around:             # the terminal of the owner moves up
            self.shade = not self.shade
            self.around("mark", "terminal", 0, 60, 600, 1000, "#101010" if self.shade else "#202020")
        time.sleep(0.4)

    def open(self, name, *box, how=""):
        """A window of the test. On a screen in use it lies above the others, or a terminal in front would hide it."""
        return self.one("open", name, *box, f"{how} above" if self.real else how)

    def seen(self, shot, ink, near=40, box=PLACE):
        """As Panes.find, only where the test has its windows: on a screen in use, icons and other programs have the same colours."""
        left, top, width, height = shot.area
        x0, y0 = shot.of_picture(max(box[0], left), max(box[1], top))
        x1, y1 = shot.of_picture(min(box[0] + box[2], left + width) - 1, min(box[1] + box[3], top + height) - 1)
        return self.one.find(shot.picture, ink, near, (int(x0) + 1, int(y0) + 1, max(1, int(x1 - x0) - 2), max(1, int(y1 - y0) - 2)))

    def stir(self, *how):
        return self.link.stir(*how, box=PLACE) if self.real else self.link.stir(*how)

    def crowd(self, around):
        """What the screen of somebody who works looks like: a terminal in front that shows what this test prints, icons with the same colours as
        the windows of the test, and a program that films the screen and keeps its own bar out of pictures."""
        around("open", "icons", 0, 0, 1300, 1140, "#ffffff")
        for at in range(300):       # small, and everywhere, as on a full desktop
            ink = (RED, LIME, BLUE, PINK, YELLOW, GREEN, "#ffffff")[at % 7]
            around("mark", "icons", 20 + 64 * (at % 20), 20 + 74 * (at // 20), 4, 4, ink)
        around("open", "terminal", 1302, 0, 618, 1140, "#101010", "framed above")
        around("open", "Recording toolbar", 793, 0, 333, 89, "#303030", "above")
        around("keep", "Recording toolbar", 17)
        around("top", "terminal")
        around("blink", "terminal", 530, 40, 1080, 2, 22, "#f0f0f0", 0)
        time.sleep(0.5)
        self.around = around

    @contextlib.contextmanager
    def windows(self, *names):
        try:
            yield
        finally:
            self.one("still")
            for name in names:
                with contextlib.suppress(RuntimeError):
                    self.one("close", name)

    def timed(self, what, *parts, **more):
        began = time.perf_counter()
        return what(*parts, **more), time.perf_counter() - began

    # What the picture shows -------------------------------------------------------------------------------------------

    def picture(self):
        one, link = self.one, self.link
        with self.windows("low", "high", "words"):
            self.open("low", 100, 100, 600, 400, BLUE)
            self.open("high", 300, 200, 300, 200, "#c0c0c0")
            self.open("words", 750, 120, 420, 160, "#ffffff", how="framed")
            one("title", "words", "שלום 👋 مرحبا ünïcödé")
            one("control", "words", "label", 10, 10, 380, 60, "שלום עולם 👋🏽 مرحبا بالعالم")
            marks = {RED: ("low", 7, 9), LIME: ("low", 570, 372), PINK: ("high", 11, 13), YELLOW: ("high", 271, 167)}
            corner, middles = {"low": (100, 100), "high": (300, 200)}, {}
            for ink, (name, x, y) in marks.items():
                one("mark", name, x, y, 17, 17, ink)
                middles[ink] = corner[name][0] + x + 8, corner[name][1] + y + 8
            one("mark", "low", 250, 150, 20, 20, "#00ffff")        # under the other window
            link.shot(longest=1300)
            shot, took = self.timed(link.shot, longest=1300)
            wide, high = shot.area[2:]
            self.check("a picture of the asked size", max(shot.size) == min(1300, wide) and one("size", base64.b64encode(shot.picture).decode())
                       == f"{shot.size[0]} {shot.size[1]}", f"{shot.size}, {took * 1000:.0f} ms, {len(shot.picture) // 1024} KB")
            off = {}
            for ink, middle in middles.items():
                many, at, _ = self.seen(shot, ink)
                found = shot.desktop(*at)
                off[ink] = max(abs(found[0] - middle[0]), abs(found[1] - middle[1])) if many else 999
            self.check("every mark leads back to its place, at most 2 pixels off", max(off.values()) <= 2, list(off.values()))
            self.check("what lies under a window is not seen", self.seen(shot, "#00ffff")[0] == 0)
            titles = [pane.window.title for pane in shot.panes if pane.window.app == "panes" and pane.window.title != "sheet"]
            self.check("the windows, the highest first", titles == ["שלום 👋 مرحبا ünïcödé", "high", "low"], titles)
            low = next(pane.window for pane in shot.panes if pane.window.title == "low")
            self.check("the place of a window", low.box == (100, 100, 600, 400), low.box)
            self.check("something has the keyboard",
                       bool(shot.front) and (self.real or any(p.window.front and p.window.id == shot.front for p in shot.panes)))
            only = link.shot(longest=0)
            # On a screen in use, hints and other small things without a name come and go.
            lists = [[pane.window.title for pane in one.panes if pane.kind != "menu" or not self.real] for one in (shot, only)]
            self.check("the list alone", only.picture == b"" and lists[0] == lists[1] and only.size == (0, 0), (len(only.picture), only.size, lists))
            near = link.shot(box=(300, 200, 100, 60), longest=800)
            many, at, box = one.find(near.picture, PINK)
            found = near.desktop(*at)
            self.check("a part of it, four times as large",
                       near.size == (400, 240) and max(abs(found[0] - 319), abs(found[1] - 221)) <= 1, (near.size, found))
            self.check("and as sharp as that", abs(box[2] - box[0] + 1 - 68) <= 2 and abs(box[3] - box[1] + 1 - 68) <= 2, box)
            if not self.real:
                x, y = shot.pointer
                black = [one.find(link.shot(box=(x - 5, y - 5, 40, 40), longest=160, pointer=on).picture, "#000000", 20)[0] for on in (True, False)]
                self.check("the pointer is drawn in, or not", black[0] > 30 and black[1] == 0 and shot.cursor == "arrow", black)

    def private(self):
        one, link = self.one, self.link
        with self.windows("diary", "over", "low"):
            self.open("low", 100, 100, 600, 400, BLUE)
            self.open("diary", 200, 150, 300, 200, RED)
            one("title", "diary", f"My {SECRET} diary")
            self.open("over", 350, 150, 300, 90, GREEN)
            time.sleep(0.6)
            shot = link.shot(longest=1300)
            pane = next(pane for pane in shot.panes if pane.private)
            self.check("a private window is painted over", self.seen(shot, RED, 60)[0] == 0 and "What is left alone" in shot.why,
                       (self.seen(shot, RED, 60)[0], shot.why))
            self.check("and nothing is told of it", (pane.window.title, pane.window.app) == ("private", "") and SECRET not in repr(shot))
            self.check("what lies above it is seen", self.seen(shot, GREEN)[0] > 5000)
            spot = link.spot(250, 300)
            self.check("a place in it tells no control", spot.pane.private and spot.element is None and spot.pane.window.title == "private")
            near = link.shot(box=(210, 260, 60, 60), longest=240)
            self.check("nor does a closer look", one.find(near.picture, RED, 60)[0] == 0 and near.size == (240, 240))
        with self.windows("low", "diary"):
            self.open("low", 100, 100, 600, 400, BLUE)
            self.open("diary", 200, 150, 300, 200, RED)
            one("title", "diary", SECRET)
            ended, turns = threading.Event(), itertools.count()

            def tick():
                while not ended.wait(0.12):
                    one("title", "diary", f"{SECRET} {next(turns)}")
            ticker = threading.Thread(target=tick)
            ticker.start()
            time.sleep(0.7)
            for where in ("in sight", "minimised"):
                if where == "minimised":
                    one("small", "diary")
                    time.sleep(0.6)
                shots = [link.shot(longest=1300) for _ in range(3)]
                self.check(f"a private window whose title changes all the time, {where}", all(shot.picture for shot in shots)
                           and not any(self.seen(shot, RED, 60)[0] for shot in shots),
                           [(self.seen(shot, RED, 60), shot.why) for shot in shots])
            ended.set()
            ticker.join()
        # It comes, goes, moves and changes its name while pictures are taken all the time.
        ended, seen, taken = threading.Event(), [], [0, 0]

        def watch():
            while not ended.is_set():
                shot = link.shot(longest=1300)
                taken[0] += 1
                taken[1] += bool(shot.picture)
                if shot.picture and (found := self.seen(shot, RED, 60))[0]:
                    seen.append((found, shot.why))
        watcher = threading.Thread(target=watch)
        with self.windows("diary", "low"):
            self.open("low", 100, 100, 600, 400, BLUE)
            watcher.start()
            until, turn = time.monotonic() + (4 if self.real else 9), 0
            while time.monotonic() < until:
                turn += 1
                self.open("diary", 200, 150, 300, 200, GREEN)
                time.sleep(0.03 * (turn % 4))
                one("title", "diary", SECRET)
                one("mark", "diary", 0, 0, 300, 200, RED)
                time.sleep(0.05 * (turn % 5))
                one("place", "diary", 200 + 40 * (turn % 6), 150, 300, 200)
                time.sleep(0.02)
                if turn % 3 == 0:           # as a page does it: first the page, then its title
                    one("mark", "diary", 0, 0, 300, 200, GREEN)
                    one("title", "diary", "a page")
                    time.sleep(0.03)
                one("close", "diary")
                time.sleep(0.7 if turn % 4 == 0 else 0.05)
            ended.set()
            watcher.join()
        self.check("never seen while it comes, goes and moves", not seen and taken[1] > 2,
                   f"{turn} times, {taken[1]} pictures of {taken[0]} looks, {len(seen)} with it {seen[:2]}")

    def passwords(self):
        """A field for a password is grey in every picture, also when its text is shown, and none of its text is told. All else stays as it is."""
        one, link = self.one, self.link
        with self.windows("login", "over", "other"):
            self.open("login", 200, 150, 400, 240, "#ffffff", how="framed")
            field = one.box("login", "password", 60, 60, 220, 24, "geheimnis")
            one("ink", "login", PINK)
            one("mark", "login", 60, 120, 40, 30, GREEN)
            shots = [link.shot(longest=1300) for _ in range(3)]
            self.check("a field for a password is painted over at once", not any(self.seen(shot, PINK)[0] for shot in shots),
                       [self.seen(shot, PINK)[0] for shot in shots])
            self.check("and the model is told so", all("password is painted over" in shot.why for shot in shots), shots[0].why)
            self.check("the rest of the window is there", self.seen(shots[0], GREEN)[0] > 400, self.seen(shots[0], GREEN)[0])
            place = field[0] + 20, field[1] + 8
            spot = link.spot(*place)
            self.check("a place in it tells the field and not the text", spot.element and spot.element.role == "password" and not spot.element.value,
                       spot.element)
            window = spot.pane.window.id
            for state in ("hidden", "shown"):
                if state == "shown":
                    one("eye", "login", "off")          # .NET makes a new box for that
                shots = [link.shot(longest=1300) for _ in range(4)]
                pink = [self.seen(shot, PINK)[0] for shot in shots]
                self.check(f"{state}: painted over", not any(pink), pink)
                view, spot = link.look(window=window), link.spot(*place)
                texts = [link.text(e, 1000) for e in view.elements] + [link.text(limit=1000)]
                self.check(f"{state}: its text is told nowhere", "geheimnis" not in repr((view, spot, texts, shots)), (spot.element, texts))
            one("eye", "login", 20, 140)
            shots = [link.shot(longest=1300) for _ in range(3)]
            pink = [self.seen(shot, PINK)[0] for shot in shots]
            self.check("it moves, and the grey goes with it", not any(pink), pink)
            self.open("over", 230, 280, 80, 80, BLUE)       # above a part of it
            shot = link.shot(longest=1300)
            self.check("what lies above it is seen", self.seen(shot, BLUE)[0] > 80 * 80 * 0.9 * (shot.size[0] / shot.area[2]) ** 2
                       and not self.seen(shot, PINK)[0], (self.seen(shot, BLUE)[0], self.seen(shot, PINK)[0]))
            self.open("over", 150, 100, 500, 340, BLUE)     # above all of it, for the picture of a window behind the others
            shot = link.behind(window, longest=1300)[0]
            pink, green = (one.find(shot.picture, ink, 40, (0, 0, *shot.size))[0] for ink in (PINK, GREEN))
            self.check("from behind it is painted over as well", not pink and green > 400 and "password is painted over" in shot.why,
                       (pink, green, shot.why))
            one("close", "over")
            one("close", "login")
            shot = link.shot(longest=1300)
            self.check("nothing is grey when it has gone", "password" not in shot.why, shot.why)
            self.open("other", 200, 150, 400, 240, "#ffffff", how="framed")
            one("control", "other", "field", 60, 60, 220, 24, "a name")
            one("ink", "other", PINK)
            time.sleep(0.3)             # a new window has to draw itself first
            shot = link.shot(longest=1300)
            self.check("another field is not painted over", self.seen(shot, PINK)[0] > 1000 and "password" not in shot.why,
                       (self.seen(shot, PINK)[0], shot.why))
            slower = []
            for _ in range(12):
                slower.append(self.timed(link.shot, longest=1300)[1] * 1000)
            self.lines.append(f"     a picture takes {sorted(slower)[6]:.0f} ms")

    def keepers(self):
        """Programs that keep passwords are left alone without a word on the owner's list, and by that nothing else becomes careful for ever."""
        from air.desktop.link import Link
        folder = Path(os.environ["LAL_AIR_HOME"])
        link = Link([self.link.command[0], folder], show=False, log=folder / "keepers.log")
        keeper = Panes(folder, "KeePassXC")
        try:
            link.start()
            for name, title in (("a program", "Database"), ("a page", "Bitwarden - Harbour Browser"), ("a small window", "1Password"),
                                ("a Spanish one", "Administrador de contraseñas")):
                who = keeper if name == "a program" else self.one
                self.open("low", 100, 100, 600, 400, BLUE)
                who("open", title, 200, 150, 300, 200, RED, "")
                time.sleep(0.7)
                shot, spot = link.shot(longest=1300), link.spot(250, 200)
                self.check(f"{name} that keeps passwords is left alone", shot.picture and not self.seen(shot, RED, 60)[0]
                           and "What is left alone" in shot.why and spot.pane.private and spot.element is None and title not in repr((shot, spot)),
                           (self.seen(shot, RED, 60)[0], shot.why))
                who("close", title)
                self.one("close", "low")
            for title in ("Password rules - Harbour Notes", "passwords.txt - Notes", "Keeper of the Lighthouse", "Reset your password"):
                self.open("other", 200, 150, 300, 200, RED)
                self.one("title", "other", title)
                time.sleep(0.2)
                shot = link.shot(longest=1300)
                self.check(f"“{title}” is not", self.seen(shot, RED, 60)[0] > 5000 and not any(pane.private for pane in shot.panes))
                self.one("close", "other")
        finally:
            link.close()
            keeper.close()

    def page(self):
        """The same on a page in a browser, whose button with the eye is pressed all the time."""
        import practice
        folder = Path(os.environ["LAL_AIR_HOME"])
        (folder / "login.html").write_text(PAGE, encoding="utf-8")
        browser = subprocess.Popen([practice.browser(), f"--user-data-dir={folder / 'profile'}", "--no-first-run", "--no-default-browser-check",
                                    "--disable-sync", "--disable-extensions", "--disable-component-update", "--disable-background-networking",
                                    "--do-not-de-elevate", "--mute-audio", "--window-position=100,100", "--window-size=900,640",
                                    f"--app={(folder / 'login.html').as_uri()}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            until, window = time.monotonic() + 20, None
            while time.monotonic() < until and not window:
                time.sleep(0.3)
                window = next((pane.window for pane in self.link.shot(longest=0).panes if pane.window.title.startswith("Air login")), None)
            self.check("a browser shows the page", window)
            counts, took = [], []
            for _ in range(45):
                shot, seconds = self.timed(self.link.shot, longest=1300)
                counts.append((self.seen(shot, PINK)[0], "password is painted over" in shot.why))
                took.append(seconds * 1000)
                time.sleep(0.15)
            if keep := os.environ.get("AIR_KEEP"):
                Path(keep, "login.jpg").write_bytes(shot.picture)
            # The browser begins to tell about its page when it is asked for the first time. Until then dots are seen, and never the text.
            late = next((number for number, (_, told) in enumerate(counts) if told), 99)
            shown = [many for many, _ in counts[:late]]
            self.check("the field is grey after a few pictures", late - shown.count(0) < 6, shown)
            self.check("and stays so, whether or not its text is shown", all(told and not many for many, told in counts[late:]), counts)
            self.check("the page around it is seen", self.seen(shot, GREEN, 60)[0] > 1000, self.seen(shot, GREEN, 60)[0])
            told = []
            for _ in range(8):
                view = self.link.look(window=window.id)
                fields = [self.link.text(e, 1000) for e in view.elements if e.role in ("password", "field")]
                told.append(repr((view, self.link.text(limit=5000), fields)))
                time.sleep(0.3)
            self.check("its text is told nowhere", not any("geheimnis" in each for each in told) and "Write something" in told[-1],
                       [each.count("geheimnis") for each in told])
            self.lines.append(f"     a picture takes {sorted(took)[15]:.0f} ms, at most {max(took):.0f}")
        finally:
            subprocess.run(["taskkill", "/PID", str(browser.pid), "/T", "/F"], capture_output=True)

    def unseen(self):
        one, link = self.one, self.link
        with self.windows("low", "shy"):
            self.open("low", 100, 100, 600, 400, BLUE)
            self.open("shy", 200, 150, 300, 200, RED)
            for how in (1, 17):
                one("keep", "shy", how)
                time.sleep(0.15)        # until the system has a picture of new windows
                shot, spot = link.shot(longest=1300), link.spot(300, 250)
                pane = next(pane for pane in shot.panes if pane.window.title == "shy")
                self.check(f"a window that keeps itself out of pictures ({how})", pane.unseen and "“shy” keeps itself out" in shot.why
                           and self.seen(shot, RED, 60)[0] == 0 and self.seen(shot, BLUE)[0] > 5000,
                           (self.seen(shot, RED, 60)[0], self.seen(shot, BLUE), shot.why))
                grey = one.find(link.shot(box=(260, 200, 100, 100), longest=100).picture, "#808080", 4)[0]
                self.check("is grey there, and takes the press", grey == 10000 and spot.pane.unseen and spot.pane.window.title == "shy", grey)

    def ours(self):
        one, link = self.one, self.link
        with self.windows("low"):
            self.open("low", 100, 100, 700, 700, BLUE)
            one("mark", "low", 101, 101, 40, 40, LIME)
            button = one.box("low", "button", 300, 300, 120, 40, "Save")
            link.draw("test", [{"kind": "box", "x": 150, "y": 150, "w": 200, "h": 200, "fill": "#e040e0"}])
            time.sleep(0.4)
            shot = link.shot(longest=1300)
            many, at, _ = self.seen(shot, LIME)
            self.check("a drawing of ours is not in the picture, what is under it is", many > 400 and self.seen(shot, PINK)[0] == 0
                       and max(abs(a - b) for a, b in zip(shot.desktop(*at), (221, 221))) <= 1, (many, shot.why))
            self.check("but it is told", any(pane.kind == "ours" for pane in shot.panes), shot.panes)
            spot = link.spot(200, 200)
            self.check("a place under it is that of the window there",
                       spot.pane and spot.pane.window.title == "low", spot.pane and spot.pane.window.title)
            link.wipe()
            link.call(lambda *what: None)
            until, phone = time.monotonic() + 8, None
            while not phone and time.monotonic() < until:
                time.sleep(0.2)
                phone = next((pane for pane in link.shot(longest=0).panes if pane.kind == "ours" and pane.window.box[3] > 100), None)
            self.check("the window of the call is open", bool(phone))
            if phone:
                x, y, width, height = phone.window.box
                one("place", "low", x - 100, y - 100, min(width, 500) + 200, min(height, 500) + 200)
                one("mark", "low", 160, 160, 40, 40, RED)
                button = one.box("low", "button", 200, 250, 120, 40, "Behind")
                shot = link.shot(longest=1300)
                many, at, _ = self.seen(shot, RED, box=(x - 100, y - 100, min(width, 500) + 200, min(height, 500) + 200))
                self.check("what lies under the call is seen",
                           many > 400 and max(abs(a - b) for a, b in zip(shot.desktop(*at), (x + 80, y + 80))) <= 1, many)
                count = sum(pane.kind == "ours" for pane in shot.panes)
                self.check("no other window of our process counts as ours", count == 1, count)
                spot = link.spot(button[0] + 20, button[1] + 15)
                self.check("and can be asked for", spot.pane.window.title == "low" and spot.element and spot.element.name == "Behind",
                           (spot.pane.window.title, spot.element and spot.element.name))

    # What lies at a place ---------------------------------------------------------------------------------------------

    def places(self):
        one, link = self.one, self.link
        with self.windows("form", "veil", "asks"):
            self.open("form", 100, 100, 700, 500, "#f0f0f0", how="framed")
            boxes = {kind: one.box("form", kind, 30, 30 + 50 * at, 200, 34, words)
                     for at, (kind, words) in enumerate([("button", "Save"), ("password", "abc123"), ("field", "Ana"), ("box", "Keep me signed in"),
                                                         ("label", "Name of the guest")])}
            boxes["area"] = one.box("form", "area", 300, 30, 300, 200, "one⏎two")

            def spot(kind):
                left, top, width, height = boxes[kind]
                return link.spot(left + 20, top + height // 2)
            link.spot(*boxes["button"][:2])
            found = {}
            for kind in boxes:
                got, took = self.timed(spot, kind)
                found[kind] = got.element
                self.check(f"{kind}: its window and what it is", got.pane.window.title == "form" and got.element is not None,
                           f"{got.element and (got.element.role, got.element.name, got.element.value)}, {took * 1000:.0f} ms")
            self.check("a button", found["button"] and (found["button"].role, found["button"].name) == ("button", "Save"))
            self.check("the place of a control",
                       found["button"] and found["button"].box == boxes["button"], (found["button"] and found["button"].box, boxes["button"]))
            self.check("a password is known as one and not read",
                       found["password"] and found["password"].role == "password" and "abc" not in repr(found["password"]))
            self.check("a field with its text", found["field"] and (found["field"].role, found["field"].value) == ("field", "Ana"))
            self.check("many lines",
                       found["area"] and found["area"].role in ("text area", "document") and "two" in found["area"].value,
                       found["area"] and found["area"].value)
            self.check("what has the keyboard", self.real or link.spot().pane.window.title == "form")
            self.open("veil", 100, 100, 700, 500, YELLOW, how="through above")
            got = spot("button")
            self.check("through a veil that lets presses through", got.pane.window.title == "form" and got.element and got.element.name == "Save")
            self.check("which is no window to press", all(pane.window.title != "veil" for pane in link.shot(longest=0).panes))
            one("open", "asks", 200, 250, 300, 200, GREEN, "off above" if self.real else "off", "form")
            got = link.spot(300, 300)
            self.check("a window that is switched off still lies there",
                       got.pane.window.title == "asks" and got.pane.owner, got.pane and got.pane.window.title)
            self.check("nothing at an empty place", link.spot(5, 5).pane is None or self.real)
            self.check("nobody was late", not any(link.spot(*boxes[kind][:2]).late for kind in ("label", "box")))
            one("small", "asks")
            pane = next((pane for pane in link.shot(longest=0).panes if pane.window.title == "asks"), None)
            self.check("a minimised window is told as put away", pane is None or pane.away, pane)
        with self.windows("lazy"):
            self.open("lazy", 100, 100, 500, 300, "#f0f0f0")
            left, top, width, height = one.box("lazy", "slow700", 30, 30, 200, 40, "Send")
            link.spot(300, 350)
            spot, took = self.timed(link.spot, left + 20, top + 20)
            self.check("a program that is too slow: nobody knows what is there", spot.late and spot.element is None and spot.pane and took < 1.6,
                       f"{spot.late}, {spot.element}, {took:.2f} s")
            spot, took = self.timed(link.spot, left + 20, top + 20)
            self.check("and whoever asks once more is told", not spot.late and spot.element and spot.element.name == "Send",
                       f"{spot.late}, {spot.element}, {took:.2f} s")
        with self.windows("heavy"):
            self.open("heavy", 100, 100, 500, 300, "#f0f0f0")
            left, top, width, height = one.box("heavy", "slow150+", 30, 30, 200, 40, "Pay")
            asks = [self.timed(link.spot, left + 20, top + 20) for _ in range(3)]
            self.check("a program that is slow each time is told at the second or third time",
                       any(spot.element and spot.element.name == "Pay" for spot, _ in asks),
                       [(s.late, s.element, round(took, 2)) for s, took in asks])
        with self.windows("inside"):
            one("kind", "inside", "Windows.UI.Core.CoreWindow", 100, 100, 300, 200, "")
            seen = any(pane.window.title == "inside" for pane in link.shot(longest=0).panes)
            one("cloak", "inside")
            hidden = [pane for pane in link.shot(longest=0).panes if pane.window.title == "inside"]
            self.check("what Windows only keeps ready is no window", seen and not hidden, (seen, hidden))

    def menus(self):
        one, link = self.one, self.link
        with self.windows("form"):
            number = self.open("form", 100, 100, 500, 400, "#f0f0f0")
            one("menu", "form", 40, 60, "Copy", "Paste", "Delete")
            until, menu = time.monotonic() + 3, None
            while not menu and time.monotonic() < until:
                time.sleep(0.05)
                # A desktop without a taskbar shows the language of the keyboard in a window of its own, at the lower right.
                menu = next((pane for pane in link.shot(longest=0).panes if pane.kind == "menu" and pane.window.box[0] < 600), None)
            # Whose it is, an old menu tells only when its window is in front, and on a screen in use that is another one.
            self.check("an open menu is a window of its own", menu and (menu.owner == number or self.real), menu)
            if menu:
                left, top, width, height = menu.window.box
                spot = link.spot(left + width // 2, top + height // 2)
                self.check("and tells its entries", spot.pane.kind == "menu" and spot.element and spot.element.name == "Paste", spot.element)
                shot = link.shot(longest=1300)
                link.stir(0, 0.25, 1)
                self.check("and stays open while it is looked at",
                           any(pane.kind == "menu" for pane in link.shot(longest=0).panes) and bool(shot.picture))

    # Whether something stirs --------------------------------------------------------------------------------------------

    def rest(self):
        one, link = self.one, self.link
        with self.windows("page", "film"):
            self.open("page", 100, 100, 900, 700, "#ffffff")
            time.sleep(0.6)
            link.shot(longest=1300)
            stir, took = self.timed(self.stir, 0, 0.25, 3)
            self.check("nothing happens: over at once", not stir.changed and stir.still and stir.box is None and took < 0.4, f"{stir}, {took:.2f} s")
            stir, took = self.timed(self.stir, 0.5, 0.25, 3)
            one("mark", "page", 30, 40, 60, 60, GREEN)
            one("mark", "page", 700, 500, 90, 30, GREEN)
            stir = self.stir(0, 0.1, 1)
            self.check("two things at two places", sorted(stir.parts) == [(130, 140, 60, 60), (800, 600, 90, 30)]
                       and stir.box == (130, 140, 760, 490), stir.parts)
            self.check("and nothing of it afterwards", self.stir(0, 0.1, 1).parts == ())
            stir, took = self.timed(self.stir, 0.5, 0.25, 3)
            self.check("nothing happens although something is waited for", not stir.changed and stir.still and 0.45 < took < 0.9, f"{took:.2f} s")
            for wait, wide in ((100, 60), (600, 600)):
                one("mark", "page", 30, 40, wide, wide, "#ffffff")
                link.shot(longest=1300)
                one("soon", "page", wait, 30, 40, wide, wide, BLUE)
                stir, took = self.timed(self.stir, 0.9, 0.25, 3)
                self.check(f"a change after {wait} ms",
                           stir.changed and stir.still and stir.box == (130, 140, wide, wide) and wait / 1000 < took < wait / 1000 + 0.95,
                           f"{stir.box}, {took:.2f} s")
            one("mark", "page", 30, 40, 600, 600, "#ffffff")
            link.shot(longest=1300)
            one("blink", "page", 530, 200, 200, 1, 24, "#000000", 0)
            stir, took = self.timed(self.stir, 0.9, 0.25, 3)
            self.check("the line where text goes in is no change", not stir.changed and stir.still and took < 1.3, f"{stir}, {took:.2f} s")
            one("soon", "page", 50, 194, 200, 10, 24, "#303030")
            stir, took = self.timed(self.stir, 0.9, 0.25, 3)
            self.check("a letter beside it is one", stir.changed and stir.still and took < 1.6, f"{stir.box}, {took:.2f} s")
            one("still")
            one("film", "page", 60, 500, 100, 24, 24)        # never the same twice: with two looks, slow copies could see only one of them
            link.shot(longest=1300)
            stirs = [self.timed(self.stir, 0.2, 0.25, 3) for _ in range(3)]
            self.check("a wheel that turns is not waited for for ever", stirs[0][1] < 2 and stirs[-1][0].still and not stirs[-1][0].changed
                       and stirs[-1][0].restless and stirs[-1][1] < 0.8, [f"{s.changed} {s.still} {s.restless} {t:.2f}" for s, t in stirs])
            one("soon", "page", 200, 30, 40, 200, 200, BLUE)
            stir, took = self.timed(self.stir, 0.9, 0.25, 3)
            self.check("a page changes beside it",
                       stir.changed and stir.still and stir.box == (130, 140, 200, 200) and stir.restless, f"{stir}, {took:.2f} s")
            one("still")
            self.open("film", 150, 150, 800, 600, "#000000")
            time.sleep(0.2)
            one("film", "film", 40, 0, 0, 800, 600)
            link.shot(longest=1300)
            stirs = [self.timed(self.stir, 0, 0.25, 3) for _ in range(3)]
            self.check("a film costs a second once, and then nothing",
                       # Only a film in front is told as a change each time, and on a screen in use the terminal is in front.
                       stirs[0][1] < 2.2 and all(s.restless and t < 0.7 and (self.real or not s.still and s.changed) for s, t in stirs[1:]),
                       [f"{s.changed} {s.still} {s.restless} {t:.2f}" for s, t in stirs])
            began = threading.Timer(0.5, link.cut)
            began.start()
            one("still")
            one("blink", "page", 5000, 1, 1, 9, 9, "#808080", 0)
            stir, took = self.timed(self.stir, 5, 0.25, 6)
            self.check("cut ends the watching", took < 0.8 and not stir.still, f"{took:.2f} s")

    def hanging(self):
        one, two, link = self.one, self.two, self.link
        with contextlib.suppress(RuntimeError):
            one("close", "sheet")       # nobody knows whether the window of another program comes to lie above it
        with self.windows("low"):
            self.open("low", 100, 100, 600, 400, BLUE)
            two("open", "busy", 720, 150, 300, 300, GREEN, "above" if self.real else "")       # beside the other one
            two("control", "busy", "button", 20, 20, 100, 30, "Go")
            link.shot(longest=1300)
            link.spot(760, 185)
            two("later", 6000)
            time.sleep(0.2)
            shot, took = self.timed(link.shot, longest=1300)
            self.check("a picture while a program hangs",
                       bool(shot.picture) and took < 1.5 and self.seen(shot, BLUE)[0] > 5000, f"{took:.2f} s, {shot.why[-80:]}")
            spot, took = self.timed(link.spot, 760, 185)
            self.check("a place in it", spot.pane.window.title == "busy" and spot.element is None and took < 0.6,
                       (spot.pane.window.title, spot.element, spot.late, f"{took:.2f} s"))
            spot, took = self.timed(link.spot, 150, 150)
            self.check("a place beside it", spot.pane.window.title == "low" and took < 0.6, f"{took:.2f} s")
            if not self.real:
                stir, took = self.timed(link.stir, 0, 0.25, 1)
                self.check("it is not at rest", not stir.still and 0.9 < took < 1.9, f"{took:.2f} s")

    def reading(self):
        one, link = self.one, self.link
        with self.windows("below", "above"):
            number = self.open("below", 100, 100, 600, 400, "#f0f0f0", how="framed")
            one("control", "below", "button", 30, 30, 100, 34, "Underneath")
            self.open("above", 90, 90, 640, 440, GREEN, how="framed")
            one("control", "above", "button", 30, 30, 100, 34, "On top")
            names = [element.name for element in link.look(picture=0, window=number).elements]
            self.check("the controls of a window that is not in front", "Underneath" in names and "On top" not in names, names)
            front = [element.name for element in link.look(picture=0).elements]
            self.check("and of the front one as before", self.real or "On top" in front and "Underneath" not in front, front)
        with self.windows("page", "console", "above"):
            text = "⏎".join(f"line {i}" for i in range(400))
            page = one("kind", "page", "SomeEditor", 100, 100, 600, 400, text)
            console = one("kind", "console", "ConsoleWindowClass", 150, 150, 600, 400, text + "⏎⏎⏎")
            self.open("above", 90, 90, 740, 540, GREEN, how="framed")
            link.look(window=page)
            whole, some = link.read(), link.read(limit=1000)
            self.check("a whole text behind another window", whole == (text.replace("⏎", "\n"), ""), (len(whole[0]), whole[1]))
            self.check("or its beginning, and it is said", some[0].startswith("line 0\nline 1\n") and len(some[0]) <= 1000 and some[1] == "end",
                       some[1])
            link.look(window=console)
            some = link.read(limit=1000)
            self.check("a console from its end", some[0].endswith("line 398\nline 399") and len(some[0]) <= 1000 and some[1] == "start",
                       (some[0][-20:], some[1]))
            self.check("all of it", link.read()[1] == "" and link.read()[0].startswith("line 0\n"))


def tests(real, crowd=False):
    from air.desktop import windows
    from air.desktop.link import Link
    folder = Path(os.environ["LAL_AIR_HOME"])
    if real:
        program = windows.build(folder / "desk")
    else:
        from practice import unseen
        program = unseen.build(folder)
    one, two, link = Panes(folder), Panes(folder), Link([program, folder], avoid=[SECRET], show=False, log=folder / "desk.log")
    test, around = Test(link, one, two, real or crowd), Panes(folder, "crowd") if crowd else None
    wanted = [name for name in sys.argv[1:] if not name.startswith("-")] or [
        "picture", "private", "passwords", "keepers", "page", "unseen", "places", "menus", "rest", "reading", "ours", "hanging"]
    try:
        link.start()
        if crowd:
            test.crowd(around)
        if test.real:           # nothing of the owner shows between the windows of the test: their icons have the same colours
            test.open("sheet", PLACE[0] - 20, PLACE[1] - 20, PLACE[2] + 40, PLACE[3] + 40, "#ffffff")
            time.sleep(0.3)
        for name in wanted:
            print(f"— {name}", flush=True)
            try:
                getattr(test, name)()
            except Exception as error:
                import traceback
                test.check(name, False, "".join(traceback.format_exception(error))[-900:])
            test.say()
    finally:
        link.close()
        one.close()
        two.close()
        if around:
            around.close()
    log = (folder / "desk.log").read_text(encoding="utf-8", errors="replace").strip() if (folder / "desk.log").exists() else ""
    print(f"{test.count - len(test.failed)} of {test.count} are right." + (f"\nThe helper says:\n{log[-3000:]}" if log else ""))
    return 1 if test.failed else 0


def main():
    if sys.platform != "win32":
        sys.exit("This test needs Windows.")
    sys.stdout.reconfigure(encoding="utf-8")
    from practice import unseen
    if unseen.here():
        return tests(False, "--crowd" in sys.argv)
    with tempfile.TemporaryDirectory(prefix="lal-air-see-", ignore_cleanup_errors=True) as folder:
        os.environ["LAL_AIR_HOME"] = folder
        if "--real" in sys.argv:
            input(AROUND)
            return tests(True)
        text, status = unseen.run([__file__, *sys.argv[1:]], 200, folder)
        print(text)
        return status


if __name__ == "__main__":
    sys.exit(main())

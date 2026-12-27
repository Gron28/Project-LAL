"""Drawings that grow as if a hand made them, with the real screen helper of Windows, on a desktop of its own that nobody sees.

    python test/air/live_pen.py [FOLDER]        the pictures, half drawn and complete, on white and on black, go to FOLDER

No key, no click but one message to a button of our own, no sound. How long a picture takes there says nothing about a graphics card.
"""
import ctypes
from ctypes import wintypes
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from unittest import mock
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
from air.canvas import shapes  # noqa: E402
from air.desktop import windows  # noqa: E402
from air.desktop.link import Link  # noqa: E402
from air.desktop.port import Refused  # noqa: E402
from practice import unseen  # noqa: E402

HWND, UINT, ANY = wintypes.HWND, wintypes.UINT, ctypes.c_void_p
user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
EACH = ctypes.WINFUNCTYPE(ctypes.c_bool, HWND, wintypes.LPARAM)
for name, back, takes in (("GetWindowDC", wintypes.HDC, [HWND]), ("PrintWindow", wintypes.BOOL, [HWND, wintypes.HDC, UINT]),
                          ("GetWindowThreadProcessId", wintypes.DWORD, [HWND, ANY]), ("GetWindowLongW", ctypes.c_long, [HWND, ctypes.c_int]),
                          ("GetWindowRect", wintypes.BOOL, [HWND, ANY]), ("PostMessageW", wintypes.BOOL, [HWND, UINT, ANY, ANY]),
                          ("ReleaseDC", ctypes.c_int, [HWND, wintypes.HDC])):
    getattr(user, name).restype, getattr(user, name).argtypes = back, takes
gdi.CreateCompatibleDC.restype, gdi.CreateCompatibleDC.argtypes = wintypes.HDC, [wintypes.HDC]
gdi.CreateCompatibleBitmap.restype, gdi.CreateCompatibleBitmap.argtypes = wintypes.HBITMAP, [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi.SelectObject.argtypes = [wintypes.HDC, ANY]
gdi.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, UINT, UINT, ANY, ANY, UINT]

# The windows do not stay out of pictures here, and the time that each picture takes is written down.
SEEN = [("draw.cs", "Win.SetWindowDisplayAffinity(Handle, 0x11);", ""),
        ("draw.cs", "foreach (Easel easel in easels) easel.Go();",
         'var took = Stopwatch.StartNew(); foreach (Easel easel in easels) easel.Go(); '
         'if (easels.Count > 0) Program.Log("frame " + took.Elapsed.TotalMilliseconds.ToString("0.00", CultureInfo.InvariantCulture));')]
STILL = [("call.cs", "return !SystemParametersInfoW(0x1042, 0, out on, 0) || on;", "return false;")]
INK, YELLOW, GREEN = "#1B1E1C", "#E2CF00", "#648D50"
results = []


def expect(what, true, detail=""):
    results.append(bool(true))
    print(f"{'ok  ' if true else 'FAIL'} {what}" + (f"\n     {detail}" if detail != "" and not true else ""), flush=True)


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if value := true():
            return value
        time.sleep(0.01)
    return None


class Helper:
    def __init__(self, folder, changes=SEEN):
        source, self.log = Path(folder) / "source", Path(folder) / "helper.log"
        shutil.copytree(windows.HERE, source, ignore=shutil.ignore_patterns("__pycache__"))
        for name, old, new in changes:
            code = (source / name).read_text(encoding="utf-8")
            if old not in code:
                raise SystemExit(f"{name} has changed: {old}")
            (source / name).write_text(code.replace(old, new), encoding="utf-8")
        with mock.patch.object(windows, "HERE", source):
            program = windows.build(Path(folder) / "made")
        (Path(folder) / "home").mkdir()
        self.link = Link([program, Path(folder) / "home"], show=False, log=self.log)
        self.link.start()

    def windows(self):
        """[(window, box, whether clicks go through it)] of the drawings that can be seen, the highest first."""
        found = []

        def look(window, _):
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(window, ctypes.byref(owner))
            style = user.GetWindowLongW(window, -20)
            if owner.value == self.link.process.pid and user.IsWindowVisible(window) and style & 0x80000:
                box = wintypes.RECT()
                user.GetWindowRect(window, ctypes.byref(box))
                found.append((window, (box.left, box.top, box.right - box.left, box.bottom - box.top), bool(style & 0x20)))
            return True
        user.EnumWindows(EACH(look), 0)
        return found

    def picture(self):
        """(width, height, blue green red and a fourth byte of each pixel) of the sheet with the drawings, on black, or None."""
        sheet = next((one for one in self.windows() if one[2]), None)
        if not sheet:
            return None
        window, (_, _, wide, tall), _ = sheet
        screen = user.GetWindowDC(window)
        memory, paper = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, wide, tall)
        gdi.SelectObject(memory, paper)
        user.PrintWindow(window, memory, 2)
        head = (ctypes.c_uint32 * 10)(40, wide, 2 ** 32 - tall, 1 | 32 << 16, 0, 0, 0, 0, 0, 0)
        data = ctypes.create_string_buffer(wide * tall * 4)
        gdi.GetDIBits(memory, paper, 0, tall, data, head, 0)
        gdi.DeleteObject(ANY(paper))
        gdi.DeleteDC(ANY(memory))
        user.ReleaseDC(window, screen)
        return wide, tall, data.raw

    def frames(self):
        """Milliseconds of each picture since the last time."""
        text = self.log.read_text(encoding="utf-8", errors="replace")
        found = [float(number) for number in re.findall(r"frame ([\d.]+)", text)]
        fresh, self.told = found[getattr(self, "told", 0):], len(found)
        return fresh

    def close(self):
        self.link.close()
        rest = [line for line in self.log.read_text(encoding="utf-8", errors="replace").splitlines() if " frame " not in line and line.strip()]
        expect("the helper reports no error", not rest, "\n".join(rest[:20]))


def save(path, picture):
    wide, tall, data = picture
    raw = bytearray(wide * tall * 3)
    for i in range(3):
        raw[i::3] = data[2 - i::4]
    rows = b"".join(b"\0" + raw[y * wide * 3:(y + 1) * wide * 3] for y in range(tall))

    def part(name, content):
        return len(content).to_bytes(4, "big") + name + content + zlib.crc32(name + content).to_bytes(4, "big")
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", wide.to_bytes(4, "big") + tall.to_bytes(4, "big") + bytes((8, 2, 0, 0, 0)))
                           + part(b"IDAT", zlib.compress(bytes(rows), 1)) + part(b"IEND", b""))


def covered(picture):
    """How many pixels are not black."""
    return sum(picture[2][i:i + 3] != b"\0\0\0" for i in range(0, len(picture[2]), 4)) if picture else 0


def scene(x, y):
    """An explanation as the owner wishes them: a word in a box, an arrow, a round thing and a sentence."""
    return [shapes.box(x, y, 420, 260, r=18, fill="#FFFFFFF2"),
            shapes.box(x + 24, y + 30, 130, 60, r=12, line=INK, width=2.5),
            shapes.text(x + 89, y + 47, "Your voice", size=18, align="middle", color=INK),
            shapes.path([(x + 164, y + 60), (x + 200, y + 50), (x + 236, y + 60)], smooth=True, line=GREEN, width=3),
            shapes.path([(x + 226, y + 50), (x + 238, y + 61), (x + 223, y + 66)], line=GREEN, width=3),
            shapes.oval(x + 250, y + 22, 140, 76, fill="#E2CF0040", line=YELLOW, width=3),
            shapes.text(x + 320, y + 47, "Words", size=18, align="middle", color=INK, bold=True),
            shapes.path([(x + 30, y + 130), (x + 390, y + 130)], line="#AEB421", width=2, dash=8),
            shapes.text(x + 28, y + 150, "Primero escucho, después escribo lo que dijiste.", size=16, color=INK),
            shapes.text(x + 28, y + 180, "Then I do it: Ana's file, 100 % ready.", size=16, color=INK),
            shapes.text(x + 28, y + 212, "ñandú, jag, fly", size=22, mono=True, color="#648D50")]


def there(folder):
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as work:
        one = Path(work) / "one"
        one.mkdir()
        helper = Helper(one)
        link, everything = helper.link, scene(200, 200)
        link.draw("card", everything)
        whole = until(helper.picture)
        expect("the drawing can be seen", covered(whole) > 1000, covered(whole))
        save(folder / "whole.png", whole)
        link.wipe("card")

        began = time.monotonic()
        link.draw("card", everything, grow=4)
        expect("the answer does not wait for the hand", time.monotonic() - began < 0.5, time.monotonic() - began)
        steps = []
        for part in (5, 15, 25, 35, 50, 65, 80, 92):
            time.sleep(max(0, began + 4 * part / 100 - time.monotonic()))
            now = helper.picture()
            steps.append(now)
            save(folder / f"grown {part:02}.png", now)
        expect("more and more is there", all(a[2] != b[2] for a, b in zip(steps, steps[1:])))
        waits = []
        for _ in range(3):
            start = time.perf_counter()
            link.measure([{"text": "Hello"}])
            waits.append(round(1000 * (time.perf_counter() - start), 1))
        expect("other requests are answered meanwhile", max(waits) < 100, waits)
        time.sleep(max(0, began + 4.3 - time.monotonic()))
        end = helper.picture()
        save(folder / "grown 100.png", end)
        expect("at the end it is the same as without a hand", end == whole, f"{end[:2]} and {whole[:2]}")
        times = helper.frames()
        print(f"     {len(times)} pictures of a card in 4 s, middle {sorted(times)[len(times) // 2]} ms, longest {max(times)} ms")
        time.sleep(0.3)
        expect("nothing is painted afterwards", not helper.frames())
        link.wipe()

        for name, colour, ink in (("white", "#FFFFFF", INK), ("black", "#000000", "#FFFFFF")):
            link.draw("ground", [shapes.box(150, 150, 520, 360, fill=colour)])
            # On black without the light paper.
            link.draw("card", [{**s, **{key: ink for key in ("line", "color") if s.get(key) == INK}} for s in everything[name == "black":]], grow=1)
            time.sleep(0.62)
            save(folder / f"on {name}.png", helper.picture())
            link.wipe()
        helper.frames()

        letters(link, helper, folder)
        limits(link, helper)
        large(link, helper, folder)
        refusals(link, helper)
        helper.close()

        two = Path(work) / "two"
        two.mkdir()
        helper = Helper(two, SEEN + STILL)
        helper.link.draw("card", everything, grow=30)
        at_once = until(helper.picture)
        expect("without animations everything stands there at once", at_once and at_once[2] == whole[2])
        helper.close()
    raise SystemExit(0 if results and all(results) else 1)


def inked(picture, x):
    """Whether something stands in this column."""
    wide, tall, data = picture
    return any(data[4 * (y * wide + x) + 1] > 40 for y in range(tall))


def letters(link, helper, folder):
    """A text does not jump while it is written: what stands there is what will stand there."""
    for align in ("left", "middle", "right"):
        text = shapes.text(600, 300, "Affable AVA writes fjords, quickly.", size=26, align=align, color=YELLOW)
        link.draw("text", [text], grow=1.6)
        pictures = []
        for _ in range(12):
            time.sleep(0.11)
            pictures.append(helper.picture())
        time.sleep(0.6)
        end = helper.picture()
        wide, tall, _ = end
        save(folder / f"text {align}.png", pictures[6])
        save(folder / f"text {align} end.png", end)
        wrong, reached = [], []
        for now in pictures:
            columns = [x for x in range(wide) if inked(now, x)]
            if not columns:
                continue
            safe = columns[-1] - 26 // 2 - 12            # before the dot, and before the letter that is cut off where the next one begins
            wrong.append(sum(now[2][4 * (y * wide + x) + 1] != end[2][4 * (y * wide + x) + 1] for y in range(tall) for x in range(max(0, safe))))
            reached.append(columns[-1])
        expect(f"no letter moves in a text that is {align}", len(wrong) > 5 and not any(wrong), wrong)
        expect("and it goes on and on", reached == sorted(reached) and len(set(reached)) > 5, reached)
        link.wipe()


def limits(link, helper):
    """`seconds` counts from the end of the growing, and a new drawing takes the place of a half finished one."""
    mark = shapes.box(100, 100, 200, 100, line=GREEN, width=4)
    link.draw("a", [mark], seconds=0.5, grow=0.6)
    time.sleep(0.85)
    expect("it stays after the last line", helper.windows())
    expect("and goes after its time", until(lambda: not helper.windows(), 0.8))
    link.draw("a", [mark], grow=20)
    link.draw("a", [shapes.box(100, 100, 200, 100, fill=YELLOW)])
    time.sleep(0.15)
    helper.frames()
    time.sleep(0.15)
    expect("a new drawing of the layer stands there at once", covered(helper.picture()) >= 200 * 100 and not helper.frames())
    link.draw("b", [shapes.box(400, 100, 100, 100, fill="#FFFFFF"), mark, shapes.oval(470, 110, 20, 20, fill=INK, close=True)], grow=0.5)
    expect("clicks go through, and a button whose turn has not come takes none", all(through for _, _, through in helper.windows()))
    button = until(lambda: next((window for window, _, through in helper.windows() if not through), None), 2)
    expect("then it is there", button)
    told = []
    link.on_closed = told.append
    user.PostMessageW(button, 0x202, None, None)
    expect("and takes the layer away", until(lambda: len(helper.windows()) == 1))
    link.draw("c", [mark], grow=20)
    link.wipe()
    time.sleep(0.1)
    helper.frames()
    time.sleep(0.15)
    expect("wiped is wiped, and the hand rests", not helper.windows() and not helper.frames())


def large(link, helper, folder):
    """What one picture costs with thirty shapes over a full HD area."""
    wide, tall = user.GetSystemMetrics(0), user.GetSystemMetrics(1)
    many = [shapes.box(4, 4, min(wide, 1920) - 8, min(tall, 1080) - 8, r=30, fill="#FFFFFFE0", line=YELLOW, width=5)]
    for i in range(29):
        x, y = 60 + 290 * (i % 6), 60 + 190 * (i // 6)
        many.append([shapes.box(x, y, 220, 120, r=14, fill="#E2CF0030", line=INK, width=3), shapes.oval(x, y, 200, 120, line=GREEN, width=4),
                     shapes.text(x, y, "Thirty things at once", size=20, color=INK),
                     shapes.path([(x + 20 * j, y + 40 * (j % 3)) for j in range(11)], smooth=True, line=GREEN, width=3)][i % 4])
    helper.frames()
    link.draw("many", many, grow=3)
    time.sleep(1.5)
    save(folder / "large.png", helper.picture())
    time.sleep(1.8)
    times = helper.frames()
    middle = sorted(times)[len(times) // 2]
    print(f"     {len(times)} pictures of 30 shapes over {min(wide, 1920)} x {min(tall, 1080)} in 3 s: middle {middle} ms, longest {max(times)} ms")
    expect("a picture takes less than 12 ms", middle < 12, times)
    link.wipe()


def refusals(link, helper):
    """What cannot be drawn is refused at once, not when its turn comes."""
    link.draw("a", [shapes.box(100, 100, 50, 50, fill=YELLOW)])
    try:
        link.draw("a", [shapes.box(300, 300, 50, 50, line=INK), shapes.box(1, 1, 9, 9, line="yellow")], grow=5)
        expect("a colour that is none is refused", False)
    except Refused as why:
        expect("a colour that is none is refused", "yellow" in str(why), why)
    expect("and nothing has changed", covered(helper.picture()) >= 50 * 50)
    link.wipe()


if __name__ == "__main__":
    user.SetProcessDpiAwarenessContext(ANY(-4))
    folder = Path(next(iter(sys.argv[1:]), Path(tempfile.gettempdir()) / "lal-air-pen"))
    folder.mkdir(parents=True, exist_ok=True)
    if unseen.here():
        there(folder)
    text, status = unseen.run([Path(__file__).resolve(), folder], 100, folder)
    print(text, end="")
    print(f"The pictures are in {folder}.")
    raise SystemExit(status)

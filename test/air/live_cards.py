"""The window of the cards that wait for a yes, with the real screen helper of Windows and the real approvals.py behind it.

    python test/air/live_cards.py [FOLDER] [walk] [looks]
        on a desktop of its own that nobody sees; without a word all parts. The pictures of every state go to FOLDER.

Every control is pressed there and back, and after each press the window has to stand where it stood, as large as it was. That the hand of LAL Air
can work behind it is in live_play.py, under “call”.
"""
from ctypes import wintypes
import os
from pathlib import Path
import struct
import sys
import tempfile
import threading
import time
import zlib

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src"), str(HERE / "linux")]
import live_call_window as call  # noqa: E402
from live_call_window import ANY, EACH, Hand, STRONG, Window, box_of, class_of, expect, fingers, picture, scaled, shown, text_of, until, user  # noqa: E402
from air.approvals import Approvals, STATUS  # noqa: E402
from practice import unseen  # noqa: E402

ENTER, ESCAPE = 0x0D, 0x1B
user.WindowFromPoint.restype = wintypes.HWND
user.CreateWindowExW.restype = wintypes.HWND


def drawing(path, wide, tall, ground, parts):
    """A picture as a PNG: rectangles (x, y, width, height, colour) on a ground."""
    rows = [bytearray(bytes(ground) * wide) for _ in range(tall)]
    for x, y, w, h, colour in parts:
        for row in rows[max(0, y):y + h]:
            row[x * 3:(x + w) * 3] = bytes(colour) * (min(wide, x + w) - x)
    kinds = ((b"IHDR", struct.pack(">IIBBBBB", wide, tall, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(b"".join(b"\0" + bytes(row) for row in rows))),
             (b"IEND", b""))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"".join(struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
                                                    for kind, data in kinds))


def page(path, fresh, tall=800):
    grey, ink, green = (225, 228, 226), (60, 66, 62), (150, 190, 40)
    parts = [(0, 0, 1280, 70, (245, 246, 244)), (40, 25, 120, 20, ink)] + [(900 + 110 * i, 28, 80, 14, grey) for i in range(3)]
    parts += [(40, 120, 1200, 260, (236, 243, 214)), (90, 190, 480, 34, ink), (90, 250, 360, 16, grey), (90, 300, 150, 46, green)] if fresh else [
        (40, 120, 560, 24, ink), (40, 160, 1100, 14, grey), (40, 190, 1000, 14, grey)]
    parts += [(40 + 410 * i, 420 + 330 * j, 380, 300, grey) for i in range(3) for j in range((tall - 420) // 330 + 1)]
    drawing(path, 1280, tall, (255, 255, 255), [part for part in parts if part[1] < tall])


def leave(folder, name, text, pictures=(), page_too=False, tall=800):
    card = folder / name
    card.mkdir(parents=True)
    for which in pictures:
        page(card / f"{which}.png", which == "after", tall)
    if page_too:
        (card / "card.html").write_text("<!doctype html><title>A card</title>", encoding="utf-8")
    (card / STATUS).write_text("waiting\n" + text, encoding="utf-8")
    return card


SHOP = ("project: Garden shop\ntitle: New front page with the offers at the top\nstage: mockup\nchanges: The offers stand first, with one button\n"
        "changes: The long text below the menu is gone\nrecommendation: Approve, it is the smaller change\n"
        "checked: Opens on a phone and on a large screen\nchecked: All links lead somewhere\nnot checked: How it reads aloud\n")
LONG = ("project: Garden shop\ntitle: The page for orders shows what is still missing before anybody can send it, and says so beside each field\nstage: result\n"
        + "changes: Each field says what is missing, right beside it and in plain words that everybody understands at once\n" * 4
        + "checked: 48 paths there and back on three sizes of the screen, with the mouse and with the keyboard alone\n" * 3
        + "not checked: Old browsers, and what happens when the connection breaks in the middle of an order\n" * 3)


class Desk:
    """The window of the cards, and what stands behind it."""

    def __init__(self, folder, changes=(), lang="en", hears=True):
        self.w = Window(folder, [*changes, *fingers(folder)], lang)
        self.folder, self.said, self.known, self.pages, self.hears = Path(folder) / "approvals", [], [], [], hears
        self.link, self.hand, self.lang = self.w.link, Hand(self.w, folder), lang
        self.approvals = Approvals(self.folder, self.shows, lambda name, **parts: self.said.append((name, parts)), self.known.append, self.pages.append)
        self.over, self.states = threading.Event(), []
        self.thread = threading.Thread(target=self.runs, daemon=True)
        self.thread.start()

    def shows(self, state):
        self.states.append(state)
        self.link.call_cards(state and {**state, "hears": self.hears})

    def runs(self):
        """What call.py does all the time."""
        while not self.over.wait(0.03):
            for told in list(self.w.told):
                self.w.told.remove(told)
                if told[0] == "card":
                    self.approvals.did(told[1], told[2])
            self.approvals.look()
            self.approvals.tick()

    @property
    def window(self):
        return next((one for one in shown(self.link) if text_of(one).startswith("LAL Air: ")), None)

    def parts(self):
        found = []

        def look(part, _):
            if user.IsWindowVisible(part):
                found.append((part, text_of(part), class_of(part), box_of(part)))
            return True
        if self.window:
            user.EnumChildWindows(self.window, EACH(look), 0)
        return found

    def part(self, text):
        return next((part for part in self.parts() if part[1] == text), None)

    def small_ones(self):
        """The buttons without words in the upper row, from left to right: the card before, the next one, and the one that makes it small."""
        left, top, _, _ = box_of(self.window)
        return [part[0] for part in sorted(self.parts(), key=lambda part: part[3][0]) if part[2] == "BUTTON" and part[1] == "" and part[3][1] < top + 60]

    def pictures(self):
        """From left to right."""
        return [part[0] for part in sorted(self.parts(), key=lambda part: part[3][0]) if part[1] == "" and part[3][3] - part[3][1] > 120]

    def press(self, part):
        time.sleep(0.5)                                     # whoever reads what it says is not faster
        self.hand.to(part)
        self.hand.presses()
        time.sleep(0.25)

    def close(self):
        self.over.set()
        self.thread.join()
        self.w.close()


def first_line(card):
    return (card / STATUS).read_text(encoding="utf-8").splitlines()[0]


def walk(folder, _):
    d = Desk(folder, scaled(1))
    d.link.call_state("listening", seconds=1)
    time.sleep(0.8)
    expect("nothing is there as long as nothing waits", d.window is None)
    behind = user.CreateWindowExW(0, "EDIT", "somebody writes here", 0x10CF0000, 100, 700, 300, 100, None, None, None, None)
    user.SetForegroundWindow(behind)
    keyboard = user.GetForegroundWindow() == behind
    if not keyboard:
        print("     This desktop does not know which window has the keyboard. That is not checked here.")
    one = leave(d.folder, "a-shop", SHOP, ("before", "after"), page_too=True)
    expect("a card that comes opens the window by itself", until(lambda: d.window))
    time.sleep(0.8)
    home = box_of(d.window)
    stays = lambda what: expect(f"{what}: the window has not moved", box_of(d.window) == home, (home, box_of(d.window)))

    def writes(what, true=lambda: user.GetForegroundWindow() == behind):
        """Only on a desktop that knows it. A check that cannot be made is not one that went well."""
        if keyboard:
            expect(what, until(true, 2))
    quiet = lambda what: writes(f"{what}: the keyboard is still where somebody writes")
    quiet("it opens")
    expect("it lies above all others and never takes the keyboard by itself", user.GetWindowLongW(d.window, -20) & 0x08000008 == 0x08000008)
    expect("with one card there is no “1 of 1”", len(d.small_ones()) == 1 and not d.part("1 of 1"), [p[1] for p in d.parts()])

    leave(d.folder, "b-orders", LONG, ("before", "after"), tall=3200)
    leave(d.folder, "c-text", "question: Shall the letters be called Notes?\nchanges: Only the name in the menu\n", page_too=True)
    expect("two more only change the count", until(lambda: d.part("1 of 3")), [p[1] for p in d.parts()])
    stays("more cards")
    title = lambda: d.approvals.card.title
    first = title()
    earlier, later, less = d.small_ones()
    d.press(earlier)
    expect("there is none before the first one", title() == first)
    d.press(later)
    expect("the next card", d.part("2 of 3") and title() != first)
    stays("the next card")
    d.press(earlier)
    expect("and back", d.part("1 of 3") and title() == first)
    d.press(later)
    d.press(later)
    expect("the last one", d.part("3 of 3") and not d.pictures())
    d.press(later)
    expect("and none after it", d.part("3 of 3"))
    stays("the last one")
    d.press(earlier)
    d.press(earlier)

    before, after = d.pictures()
    d.press(before)
    expect("a picture that is pressed is large", len(d.pictures()) == 1 and d.part("Back to both") and d.approvals.big == "before")
    stays("a large picture")
    d.press(d.part("After")[0])
    expect("the other one, large", d.approvals.big == "after")
    d.press(d.part("Before")[0])
    expect("and back to the first one", d.approvals.big == "before")
    d.press(d.part("Back to both")[0])
    expect("both again", len(d.pictures()) == 2 and not d.approvals.big)
    d.press(d.pictures()[1])
    d.press(d.pictures()[0])
    expect("a press on the large one does the same", len(d.pictures()) == 2)
    stays("both pictures again")
    d.press(d.part("Open full page")[0])
    expect("the whole page is opened", d.pages == [str(one / "card.html")], d.pages)

    d.press(less)
    time.sleep(0.5)
    small = box_of(d.window)
    expect("small, in the same corner", small[2] == home[2] and small[1] == home[1] and small[3] - small[1] < 60 and d.part("3 wait for your OK"),
           (home, small))
    d.press(d.part("3 wait for your OK")[0])
    time.sleep(0.5)
    stays("large again")

    d.press(d.part("Send back")[0])
    field = lambda: next(part[0] for part in d.parts() if part[2] == "EDIT")
    expect("sending back asks for a reason", d.part("Cancel") and until(field, 1) and d.said[-1][0] == "card why")
    quiet("it asks for a reason")
    stays("a reason is asked for")
    d.press(d.part("Cancel")[0])
    expect("cancelled, and nothing has happened", d.part("Approve") and first_line(one) == "waiting")
    d.press(d.part("Send back")[0])
    d.press(d.part("Send back")[0])
    expect("without a reason nothing is sent", d.said[-1][0] == "card needs why" and d.part("Cancel"))
    d.press(field())
    writes("a press on the field gives it the keyboard", lambda: user.GetForegroundWindow() == d.window)
    for letter in "The button is too small":
        user.PostMessageW(field(), 0x102, ord(letter), 1)
    user.PostMessageW(field(), 0x100, ESCAPE, 1)
    expect("Escape takes it back", until(lambda: d.part("Approve"), 2))
    quiet("taken back")
    d.press(d.part("Send back")[0])
    expect("what was written is not lost", text_of(field()) == "The button is too small", text_of(field()))
    d.press(field())
    time.sleep(0.5)
    user.PostMessageW(field(), 0x100, ENTER, 1)
    expect("Enter sends it", until(lambda: d.part("Sent back: The button is too small"), 2), [p[1] for p in d.parts()])
    quiet("sent back")
    stays("sent back")
    expect("and it is not written down yet", first_line(one) == "waiting")
    d.press(d.part("Undo")[0])
    expect("undone, with the words still there", d.part("Cancel") and text_of(field()) == "The button is too small", [p[1] for p in d.parts()])
    d.approvals.heard("The letters are too small", "the letters are too small")
    time.sleep(0.3)
    expect("nothing that is said after Undo is taken for a reason", d.part("Cancel"), [p[1] for p in d.parts()])
    d.press(d.part("Cancel")[0])
    d.approvals.heard("Send it back, because the letters are too small", "send it back because the letters are too small")
    expect("said instead of pressed", until(lambda: d.part("Sent back: the letters are too small"), 2), [p[1] for p in d.parts()])
    d.press(d.part("Undo")[0])
    expect("undone, with what was said and not with what was written before", text_of(field()) == "the letters are too small", text_of(field()))
    d.press(d.part("Cancel")[0])

    d.hand.to(d.part("Approve")[0])
    time.sleep(0.5)
    d.hand.presses()
    d.hand.presses()
    time.sleep(0.2)
    expect("two quick presses on “Approve” do not hit “Undo”", d.approvals.foot == "done" and d.part("Approved"), [p[1] for p in d.parts()])
    stays("approved")
    d.press(d.part("Undo")[0])
    expect("undone", d.part("Approve") and first_line(one) == "waiting")
    d.press(d.part("Approve")[0])
    expect("after six seconds it is written down", until(lambda: first_line(one) == "approved", 8), (one / STATUS).read_text(encoding="utf-8"))
    expect("the rest of the file is as it was", (one / STATUS).read_text(encoding="utf-8") == "approved\n" + SHOP)
    expect("and the next one stands there", until(lambda: d.part("1 of 2"), 2))
    stays("the next one")

    left, top, right, _ = box_of(d.window)
    d.hand.goes(left + 200, top + 20)
    d.hand.holds()
    for i in range(1, 6):
        d.hand.goes(left + 200 - 30 * i, top + 20 + 20 * i)
    d.hand.lets_go()
    time.sleep(0.4)
    moved = box_of(d.window)
    expect("it can be put somewhere else", (moved[0] - left, moved[1] - top) == (-150, 100), (home, moved))
    expect("as large as before", (moved[2] - moved[0], moved[3] - moved[1]) == (home[2] - home[0], home[3] - home[1]), (home, moved))
    d.approvals.did("next", d.approvals.card.number)
    time.sleep(0.4)
    expect("and stays there", box_of(d.window) == moved, (moved, box_of(d.window)))
    for card in (d.folder / "b-orders", d.folder / "c-text"):
        (card / STATUS).write_text("approved\n", encoding="utf-8")
    expect("answered somewhere else, it goes", until(lambda: d.window is None, 3), d.window)
    user.DestroyWindow(ANY(behind))
    d.close()


def looks(folder, pictures):
    for name, lang, changes, larger in (("en", "en", scaled(1), 0), ("es", "es", scaled(1.25), 0), ("strong", "en", scaled(1) + STRONG, 0),
                                        ("large letters", "en", scaled(1.5), 3)):
        (Path(folder) / name).mkdir()
        d = Desk(Path(folder) / name, changes, lang)
        d.link.call_state("listening", seconds=1)
        for _ in range(larger):
            user.PostMessageW(next(p[0] for p in d.w.parts() if p[1] == "A+"), 0xF5, None, None)
        leave(d.folder, "a-shop", SHOP, ("before", "after"), page_too=True)
        leave(d.folder, "b-orders", LONG, ("before", "after"), tall=3200)
        leave(d.folder, "c-one", "title: Only one picture\nchecked: Nothing yet\n", ("after",))
        leave(d.folder, "d-text", "question: Shall the letters be called Notes?\nchanges: Only the name in the menu\n", page_too=True)
        broken = leave(d.folder, "e-broken", "question: A picture that is none\n")
        (broken / "before.png").write_bytes(b"no picture")
        until(lambda: d.window)
        size, sees = None, set()

        def look(what, do=None, text=""):
            nonlocal size
            if do:
                d.approvals.did(f"{do} {text}".strip(), d.approvals.card.number)
            time.sleep(0.75)
            box = box_of(d.window)
            sees.add((box[2] - box[0], box[3] - box[1]))
            colours = picture(d.window, Path(pictures) / f"{name} {what}.png")
            expect(f"{name}: {what} is drawn", colours > 5, colours)
        look("1 both")
        look("2 large", "after")
        look("3 why", "back")
        look("4 sent back", "send", "The button is too small, and the letters below it cannot be read on a phone")
        d.approvals.did("undo", d.approvals.card.number)
        look("5 approved", "approve")
        d.approvals.did("undo", d.approvals.card.number)
        look("6 long", "next")
        look("7 long and large", "before")
        large, ends = max(d.pictures(), key=lambda one: box_of(one)[3] - box_of(one)[1]), []
        for wheel in (-120, 120):
            for _ in range(40):
                user.PostMessageW(large, 0x20A, (wheel & 0xffff) << 16, 0)
            time.sleep(0.3)
            path = Path(pictures) / f"{name} turned {'down' if wheel < 0 else 'up'}.png"
            picture(d.window, path)
            ends.append(path.read_bytes())
        first = (Path(pictures) / f"{name} 7 long and large.png").read_bytes()
        expect(f"{name}: the wheel turns a long picture down and up again", ends[0] != first and ends[1] == first)
        look("8 one picture", "next")
        look("9 no picture", "next")
        look("10 broken picture", "next")
        expect(f"{name}: it always has the same size", len(sees) == 1, sees)
        look("11 small", "less")
        d.close()


def there(folder, wanted):
    os.environ["AIR_SEEN"] = "1"
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as work:
        for part in (walk, looks):
            if not wanted or part.__name__ in wanted:
                (Path(work) / part.__name__).mkdir()
                part(Path(work) / part.__name__, folder)
    raise SystemExit(0 if call.results and all(call.results) else 1)


if __name__ == "__main__":
    user.SetProcessDpiAwarenessContext(ANY(-4))
    parts = [word for word in sys.argv[1:] if word in ("walk", "looks")]
    folder = Path(next((word for word in sys.argv[1:] if word not in parts), Path(tempfile.gettempdir()) / "lal-air-cards"))
    folder.mkdir(parents=True, exist_ok=True)
    if unseen.here():
        there(folder, parts)
    text, status = unseen.run([Path(__file__).resolve(), folder, *parts], 150, folder)
    print(text, end="")
    print(f"The pictures are in {folder}.")
    raise SystemExit(status)

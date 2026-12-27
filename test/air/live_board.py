"""What the model writes and draws over the screen, with the real screen helper of Windows, on a desktop of its own that nobody sees.

    python test/air/live_board.py [FOLDER]        the pictures, half drawn and complete, over a light and a dark program, go to FOLDER

No key, no click, no sound and no model: the items are written here as a model writes them. Look at the pictures; what is checked by itself is little.
"""
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]
from air.canvas import shapes  # noqa: E402
from air.core.board import Board  # noqa: E402
from air.core.kinds import Shot  # noqa: E402
from air.core.tools import Toolbox  # noqa: E402
from air.owner import Silent  # noqa: E402
from live_pen import ANY, Helper, expect, results, save, until, user  # noqa: E402
from practice import unseen  # noqa: E402

WIDE, TALL = 1280, 720          # of the picture that the model has seen; the drawings are checked in this part of the desktop


def program(dark):
    """Something that looks like a program: a bar with buttons, lines of a text, and a button at the lower right."""
    paper, ink, pale = ("#16181D", "#E8E8E8", "#2A2E36") if dark else ("#FFFFFF", "#222222", "#ECEEF1")
    made = [shapes.box(0, 0, WIDE, TALL, fill=paper), shapes.box(0, 0, WIDE, 56, fill=pale)]
    for number, name in enumerate(("File", "Edit", "Insert", "Layout", "Share")):
        made.append(shapes.text(40 + 90 * number, 17, name, size=16, color=ink))
    for number in range(12):
        made.append(shapes.text(60, 100 + 40 * number, "The committee will meet on the first Tuesday of March to look at the plans once more.",
                                size=18, color=ink))
    return [*made, shapes.box(1090, 640, 140, 44, r=6, fill="#3B6FD4"), shapes.text(1160, 651, "Send", size=16, color="#FFFFFF", align="middle")]


POINTING = [{"kind": "circle", "region": [390, 10, 450, 46]},
            {"kind": "note", "at": [600, 90], "text": "This is where you share it. Everybody with the link can read the page, "
                                                       "and nobody can change it."},
            {"kind": "arrow", "points": [[600, 120], [500, 110], [440, 58]], "smooth": True},
            {"kind": "highlight", "region": [60, 180, 740, 206]},
            {"kind": "line", "points": [[60, 290], [400, 290]]},
            {"kind": "text", "at": [830, 330], "text": "Two dates, and they differ", "size": "large"},
            {"kind": "box", "region": [1090, 640, 1230, 684], "color": "red"},
            {"kind": "arrow", "points": [[1000, 560], [1100, 630]], "color": "red"},
            {"kind": "note", "at": [820, 500], "text": "**Not yet**: the attachment is missing"},
            {"kind": "path", "points": [[850, 390], [900, 375], [950, 395], [1000, 378], [1050, 396], [1100, 380]], "smooth": True, "color": "blue"}]

EXPLAINING = [{"kind": "box", "region": [160, 60, 1120, 660], "fill": "white"},
              {"kind": "text", "region": [160, 80, 1120, 140], "text": "How a letter reaches you", "size": "title"},
              {"kind": "box", "region": [220, 200, 420, 290], "text": "You write it"},
              {"kind": "box", "region": [540, 200, 740, 290], "text": "The post office sorts it by town"},
              {"kind": "box", "region": [860, 200, 1060, 290], "text": "A train at night"},
              {"kind": "box", "region": [860, 430, 1060, 520], "text": "The carrier of your street", "fill": "light yellow"},
              {"kind": "circle", "region": [530, 410, 750, 540], "text": "Your door", "fill": "light green", "color": "green"},
              {"kind": "arrow", "points": [[320, 245], [640, 245]]},
              {"kind": "arrow", "points": [[640, 245], [960, 245]]},
              {"kind": "arrow", "points": [[960, 245], [960, 475]], "text": "5 a.m."},
              {"kind": "arrow", "points": [[960, 475], [640, 475]]},
              {"kind": "line", "points": [[640, 475], [320, 420], [320, 245]], "smooth": True, "color": "gray", "text": "the answer"},
              {"kind": "text", "at": [220, 590], "text": "Each step takes one night at most, so it is with you after two days.", "size": "small"}]


def tools(link, scale=1.0):
    """The Toolbox with a device that has seen a picture of the first 1280 x 720 pixels at this scaling."""
    area = 0, 0, round(WIDE * scale), round(TALL * scale)
    device = SimpleNamespace(desk=link, shot=Shot(b"seen", (WIDE, TALL), area), screens=[{"box": area, "scale": scale}], held=threading.Event(),
                             go=lambda: None, cut=lambda: None)
    box = Toolbox(device, None, Silent(), threading.Event(), log=print)
    board = Board(box)
    box.add(board.tool())
    return box, board


def there(folder):
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as work:
        helper = Helper(work)
        link = helper.link
        box, board = tools(link)
        for name, dark in (("light", False), ("dark", True)):
            link.draw("aground", program(dark))
            for what, items in (("pointing", POINTING), ("explaining", EXPLAINING)):
                began = time.monotonic()
                answer = box.call("draw_on_screen", {"items": items, "clear": True})
                took = time.monotonic() - began
                print(f"     {took:.2f} s: {answer.text}")
                expect(f"{what} over a {name} program is taken at once", answer.ok and took < 1, answer.text)
                if not dark:
                    for part in (1, 2, 3, 4):
                        time.sleep(max(0, began + part - time.monotonic()))
                        save(folder / f"{what} after {part} s.png", helper.picture())
                time.sleep(max(0, began + took + 5.3 - time.monotonic()))
                save(folder / f"{what} over {name}.png", helper.picture())
        before = helper.picture()
        answer = box.call("draw_on_screen", {"items": [{"kind": "note", "at": [170, 300], "text": "And this one came later."}], "seconds": 20})
        time.sleep(1.2)
        save(folder / "added.png", helper.picture())
        link.draw("grows", [shapes.path([(100, 700), (1100, 700)], line="#000000", width=4)], seconds=9, grow=2)
        time.sleep(0.5)
        link.draw("grows", [shapes.path([(100, 700), (1100, 700)], line="#000000", width=4)], seconds=9, stay=True)
        half = helper.picture()[2]
        time.sleep(1)
        expect("another time for what grows does not finish it", half != helper.picture()[2])
        link.wipe("grows")
        time.sleep(0.2)
        expect("what is added leaves the rest as it was", len(board.sheets) == 2 and helper.picture()[2] != before[2], answer.text)
        box.halt()
        board.leave()
        link.wipe("aground")
        expect("a stop takes everything away", until(lambda: not helper.windows(), 2))
        if user.GetSystemMetrics(0) >= WIDE * 1.25:         # the same drawing on a monitor with larger letters, as far as it fits on this one
            box, board = tools(link, 1.25)
            link.draw("aground", shapes.moved([shapes.box(0, 0, 1600, 900, fill="#16181D")], 0, 0))
            box.call("draw_on_screen", {"items": EXPLAINING[:7] + [{"kind": "note", "at": [20, 660], "text": "ñandú, ¿qué?"}]})
            time.sleep(5)
            save(folder / "larger.png", helper.picture())
        link.wipe()
        helper.close()
    raise SystemExit(0 if results and all(results) else 1)


if __name__ == "__main__":
    user.SetProcessDpiAwarenessContext(ANY(-4))
    folder = Path(next(iter(sys.argv[1:]), Path(tempfile.gettempdir()) / "lal-air-board"))
    folder.mkdir(parents=True, exist_ok=True)
    if unseen.here():
        there(folder)
    text, status = unseen.run([Path(__file__).resolve(), folder], 100, folder)
    print(text, end="")
    print(f"The pictures are in {folder}.")
    raise SystemExit(status)

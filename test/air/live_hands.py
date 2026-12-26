"""The bare hands with the real mouse and the real keyboard. Windows only. For the owner to start: it uses the screen for about half a minute.

    python test/air/live_hands.py           in a practice window of its own
    python test/air/live_hands.py front     types two lines of text into the window that is in front five seconds later

No model is asked, and nothing is opened, saved, sent or deleted. Before anything moves it says what it will do and waits for Enter. The same hands
on a desktop that nobody sees: live_play.py.
"""
from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
from air.core import gestures  # noqa: E402
from air.core.device import Device  # noqa: E402
from air.desktop import windows  # noqa: E402
from air.desktop.link import Link  # noqa: E402
from live_play import Program, check, click, failed, over  # noqa: E402

OWN = """This opens a practice window. In that window only, the real mouse clicks, draws and scrolls, and the real keyboard types.
It takes about half a minute. Leave the mouse and the keyboard alone meanwhile. If you move the mouse, it stops at once: that is a test, too.
At the end the window closes by itself.

Press Enter to begin, or Ctrl+C to leave: """
FRONT = """After you press Enter here, you have five seconds to click into an EMPTY page of the program that you want to try, for example a new note.
Then the real keyboard types about 530 letters there, in one paragraph. It presses no Enter, saves nothing and sends nothing; the text stays there.
Do not choose a chat, a password or anything that matters. If you move the mouse or press a key, it stops at once.

Press Enter to begin, or Ctrl+C to leave: """
SENTENCES = ("The quick brown fox jumps over the lazy dog. Is it so? Yes! (1 + 2 = 3)", "¿Mañana? El pingüino comió piñas — “ricas”, 100 % 👍")
LONG = " ".join(f"{i}. every word of this has to arrive, in its order;" for i in range(1, 9))


def told(sent):
    return f"{sent.done} of {sent.of} events in {sent.took:.1f} s" + (f", ended: {sent.why}: {sent.text}" if sent.why else "")


def own(device, folder):
    """Everything that can be seen in the practice window, which writes down what arrives."""
    program = Program(folder)
    try:
        form = program.form
        x, y = program.middle("canvas")
        since = lambda number: [(what, a, b) for _, who, what, a, b in program.events()[number:] if who == "canvas"]

        for name, button, times, wanted in (("a click", "left", 1, ["left down", "left up"]),
                                            ("a double click", "left", 2, ["left down", "left up", "left twice", "left up"]),
                                            ("the right button", "right", 1, ["right down", "right up"])):
            before = len(program.events())
            events, place = click((x, y), form, button, times)
            sent = device.play(events, over=place)
            time.sleep(0.6)
            got = [(what, a, b) for what, a, b in since(before) if what != "move"]
            good = [what for what, _, _ in got] == wanted and all((a, b) == (x, y) for _, a, b in got)
            check(f"{name} arrives at its place", good, (told(sent), got))

        before, ring = len(program.events()), [(x + round(90 * math.cos(i / 6)), y + round(90 * math.sin(i / 6))) for i in range(39)]
        events = gestures.drag(ring)
        sent = device.play(events, over=over(events, form))
        time.sleep(0.2)
        got = since(before)
        # Windows tells the place of the mouse once more after a button is let go. That is no part of the drag.
        while got and got[-1][0] == "move":
            got.pop()
        way = [(a, b) for what, a, b in got if what == "move"]
        far = max((min(math.dist(point, one) for one in way) for point in ring), default=999) if way else 999
        presses = [what for what, _, _ in got if what != "move"]
        check("a circle is drawn through all its places", sent.why == "" and far <= 3 and presses == ["left down", "left up"],
              (told(sent), far, got[-3:]))

        before, events = len(program.events()), gestures.wheel((x, y), 0, 3)
        sent = device.play(events, over=over(events, form))
        time.sleep(0.3)
        turns = [int(what.split()[1]) for what, _, _ in since(before) if what.startswith("wheel ")]
        check("the wheel turns three notches down", sum(turns) == -360, (told(sent), turns))

        for name, text in (("a sentence", SENTENCES[0]), ("letters that no key makes", SENTENCES[1]), ("two lines", "one\ntwo"),
                           ("a long text", LONG)):
            program.fill("text")
            events, place = click(program.middle("text"), form)
            sent = device.play([*events, ["wait", 0.1], ["text", text]], form, place)
            time.sleep(0.3)
            shown = program.text("text")
            check(f"{name}: every letter", shown == text, (told(sent), shown))
            check(f"{name}: it is known to be right", sent.heard in ("same", "unknown") and sent.why == "", (told(sent), sent.heard))
            print(f"        {len(text)} letters, {told(sent)}, the program shows: {sent.heard}")

        program.fill("text", "to be replaced")
        events, place = click(program.middle("text"), form)
        sent = device.play([*events, *gestures.press("ctrl+a"), ["text", "new"]], form, place)
        time.sleep(0.2)
        check("Ctrl+A and a new text", program.text("text") == "new", (told(sent), program.text("text")))

        events, place = click(program.middle("secret"), form)
        sent = device.play([*events, ["text", "never"]], form, place)
        time.sleep(0.2)
        check("a field for a password stays empty", program.text("secret") == "" and sent.why == "refused", told(sent))

        threading.Timer(0.6, device.cut).start()
        events = [["move", x - 80, y, 0], ["down", "left"], ["move", x + 80, y, 3], ["up", "left"]]
        began = time.monotonic()
        sent = device.play(events, over=over(events, form))
        check("a drag can be ended in the middle", sent.why == "cut" and time.monotonic() - began < 2.5, told(sent))
        check("no key and no button stays down", not still_down(), still_down())
    finally:
        program.end()


def still_down():
    """The numbers of the keys and buttons that Windows takes for pressed."""
    return [code for code in (1, 2, 4, 5, 6, 0x10, 0x11, 0x12, 0x5B, 0x5C, ord("A")) if ctypes.windll.user32.GetAsyncKeyState(code) & 0x8000]


def front(device, _):
    for left in range(5, 0, -1):
        print(f"{left} ", end="", flush=True)
        time.sleep(1)
    print()
    pane = device.spot().pane
    if not pane or pane.kind != "window" or pane.private:
        check("there is a window to type into", False, pane and pane.kind)
        return
    print(f"  typing into “{pane.window.title}”")
    for text in (SENTENCES[0] + " " + SENTENCES[1] + " ", LONG + " "):
        sent = device.play([["text", text]], pane.window.id)
        check(f"{len(text)} letters went out", sent.why == "", told(sent))
        print(f"        {told(sent)}, the program shows: {sent.heard}")
        if sent.why:
            break
    check("no key stays down", not still_down(), still_down())
    print(f"\nCompare it yourself: this is what should stand there.\n\n{SENTENCES[0]} {SENTENCES[1]} {LONG}\n")


def tests(what, program, folder):
    """`program` is the helper that is to be used."""
    ctypes.windll.user32.SetProcessDPIAware()
    link = Link([program, folder], show=False, log=Path(folder) / "desk.log")
    link.start()
    try:
        what(Device(link, link.stopped), folder)
    finally:
        link.close()
    print(f"{len(failed)} wrong" + "".join(f"\n  {one}" for one in failed))
    return 1 if failed else 0


def main():
    if sys.platform != "win32":
        sys.exit("This test needs Windows.")
    sys.stdout.reconfigure(encoding="utf-8")
    what = front if "front" in sys.argv[1:] else own
    input(FRONT if what is front else OWN)
    with tempfile.TemporaryDirectory(prefix="lal-air-hands-", ignore_cleanup_errors=True) as folder:
        os.environ["LAL_AIR_HOME"] = folder
        return tests(what, windows.build(Path(folder) / "desk"), folder)


if __name__ == "__main__":
    sys.exit(main())

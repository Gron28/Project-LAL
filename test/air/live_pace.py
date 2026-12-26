"""How long the hands need for everyday work, and whether each step still lands: the real toolbox, brake and helper with a window like any other.

    python test/air/live_pace.py [part ...]         parts: pace lands board. Together one minute. Windows only.

It runs on a desktop that nobody sees, with a pretended mouse and keyboard, and without a model. It says how long one copy of
the screen takes there, because most of the waiting is made of such copies.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
from practice import unseen  # noqa: E402

PARTS = ("pace", "lands", "board")
failed = []


def check(what, good, more=""):
    print(("  ok    " if good else "  WRONG ") + what + (f": {more}" if more and not good else ""), flush=True)
    if not good:
        failed.append(what)


class Settings(dict):
    home = "C:/nowhere/lal-air"


class Room:
    """The practice window with a toolbox of its own. `spent`: seconds for each kind of work in the last call."""

    def __init__(self, folder, link, **whims):
        from air.core.brake import Brake
        from air.core.device import Device
        from air.core.tools import Toolbox
        from air.guard import Guard
        from air.owner import Silent
        self.folder = Path(tempfile.mkdtemp(dir=folder))
        self.process = subprocess.Popen([str(folder / "everyday.exe"), str(self.folder), *(f"{name}={value}" for name, value in whims.items())])
        while not (there := {who: at for _, who, what, at, _ in self.events() if what == "window"}).get("form"):
            time.sleep(0.05)
        time.sleep(0.4)
        self.windows, self.link, self.stop, self.spent, self.count = there, link, threading.Event(), {}, {}
        self.device = Device(link, self.stop)
        self.device.patience = 1
        self.brake = Brake(link, Guard(), Silent([], self.stop), self.stop, Settings(auto="yes"))
        self.brake.begin("fill in this window")
        self.box = Toolbox(self.device, self.brake, Silent(), self.stop)
        self.brake.check = self._timed("the brake", self.brake.check)
        self.wire, link._ask = link._ask, self._ask
        self.do(("screenshot", {}))

    def _ask(self, what, **data):
        return self._timed(f"“{what}”", self.wire)(what, **data)

    def _timed(self, name, does):
        def timed(*given, **more):
            began = time.perf_counter()
            try:
                return does(*given, **more)
            finally:
                self.spent[name] = self.spent.get(name, 0) + time.perf_counter() - began
                self.count[name] = self.count.get(name, 0) + 1
        return timed

    def events(self):
        try:
            return [json.loads(line) for line in (self.folder / "events.txt").read_text(encoding="utf-8").splitlines() if line.endswith("]")]
        except FileNotFoundError:
            return []

    def since(self):
        found = self.events()
        return [one[1:] for one in found[self.before:]]

    def at(self, name, across=0.5, down=0.5):
        """A place of a control, as the model reads it from the picture."""
        rect = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(wintypes.HWND(self.windows[name]), ctypes.byref(rect))
        return self.seen(rect.left + (rect.right - rect.left) * across, rect.top + (rect.bottom - rect.top) * down)

    def seen(self, x, y):
        return list(self.device.shot.of_picture(round(x), round(y)))

    def text(self, name):
        window = wintypes.HWND(self.windows[name])
        size = ctypes.windll.user32.SendMessageW(window, 0x0E, 0, 0) + 1
        found = ctypes.create_unicode_buffer(size)
        ctypes.windll.user32.SendMessageW(window, 0x0D, size, found)
        return found.value.replace("\r\n", "\n")

    def do(self, *actions):
        self.spent, self.count, self.before, began = {}, {}, len(self.events()), time.perf_counter()
        answer = self.box.call("computer", {"actions": [dict(action=name, **more) for name, more in actions]})
        self.took = time.perf_counter() - began
        time.sleep(0.15)
        return answer

    def end(self):
        self.link._ask = self.wire
        self.process.kill()
        self.process.wait()


def click(place, **more):
    return "left_click", {"coordinate": place, **more}


def everyday(room):
    """What people do all day, as series of steps."""
    things = "Bread", "Cheese", "Coffee", "Flour", "Honey", "Lentils", "Rice", "Salt"
    row = lambda number: room.at("Files", 0.2, (38 + 17 * number) / 180)
    return {
        "eight presses": [click(room.at(name)) for name in things],
        "a form: press, write, press, write": [click(room.at("Customer")), ("type", {"text": "Marta Núñez"}),
                                                click(room.at("Street")), ("type", {"text": "Calle 9, 14"})],
        "a form with tab": [click(room.at("Customer")), ("type", {"text": "Ana"}), ("key", {"text": "Tab"}), ("type", {"text": "Lima 3"}),
                            ("key", {"text": "Tab"}), ("type", {"text": "Ring the bell"})],
        "a slider with 35 keys": [click(room.at("Discount", 0.05)), ("key", {"text": "Home"}), ("key", {"text": "Right", "repeat": 35})],
        "through three pages": [click(room.at("Page 3")), click(room.at("Page 1")), click(room.at("Page 2"))],
        "three files with ctrl": [click(row(1)), click(row(2), text="ctrl"), click(row(3), text="ctrl")],
        "a file into a folder": [("left_click_drag", {"start_coordinate": row(4), "coordinate": row(0)})],
        "scroll and press": [("scroll", {"scroll_direction": "down", "scroll_amount": 2, "coordinate": row(2)}), click(room.at("Bread"))],
        "write in a document": [click(room.at("Document", 0.5, 0.5)), ("key", {"text": "ctrl+End"}),
                                ("type", {"text": "\nThe second line has some more words.\nAnd a third."}), ("key", {"text": "shift+Home"})],
        "eight presses on a map": [click(room.at("Board", 0.1 + 0.1 * n, 0.3 + 0.3 * (n % 2))) for n in range(8)],
        "two lines on a sheet": [("left_click_drag", {"path": [room.at("Board", 0.1, 0.8), room.at("Board", 0.4, 0.6), room.at("Board", 0.6, 0.9)]}),
                                 ("left_click_drag", {"start_coordinate": room.at("Board", 0.7, 0.8), "coordinate": room.at("Board", 0.9, 0.8)})],
        "one press": [click(room.at("Bread"))],
    }


def pace(folder, link):
    from air.desktop.link import lasting
    room = Room(folder, link)
    times = []
    for _ in range(15):
        began = time.perf_counter()
        link.stir(0, 0, 0)
        times.append(time.perf_counter() - began)
        time.sleep(0.05)
    print(f"  one copy of this screen: {sorted(times)[7] * 1000:.0f} ms")
    names, rows = ["the brake", "“play”", "of it: events", "“stir”", "“shot”", "other"], []
    for name, steps in everyday(room).items():
        read = room.box._read([dict(action=one, **more) for one, more in steps], room.device.shot)[0]
        tries = []
        for _ in range(2):          # other programs may keep the computer busy, so the quickest one counts
            time.sleep(0.4)
            answer = room.do(*steps)
            check(f"{name}: all was sent", f"Sent {len(steps)} of {len(steps)}" in answer.text, answer.text[:300])
            tries.append((room.took, dict(room.spent), dict(room.count)))
        took, spent, count = min(tries, key=lambda one: one[0])
        inside = {**spent, "of it: events": sum(lasting(step.events) for step in read)}
        inside["other"] = took - sum(spent.get(one, 0) for one in ("the brake", "“play”", "“stir”", "“shot”"))
        rows.append([name, len(steps), took / len(steps), took, *(inside.get(one, 0) for one in names),
                     count.get("“play”", 0), count.get("“stir”", 0)])
    print(f"\n{'':36}steps  s/step   whole   brake    play  (events)  stir    shot   other   plays stirs")
    for name, count, each, *times, plays, stirs in rows:
        print(f"{name:36}{count:5}{each:8.2f}{''.join(f'{one:8.2f}' for one in times)}{plays:6}{stirs:6}")
    told = room.since()
    room.end()
    return told


def lands(folder, link):
    """Each step meets what the one before it has made of the window, also when the program is late and things light up under the pointer."""
    for whims in ({}, {"hover": 1}, {"late": 120, "hover": 1}, {"late": 250, "hover": 1}, {"late": 350}):
        room = Room(folder, link, **whims)
        what = ", ".join(f"{name}={value}" for name, value in whims.items()) or "a quick program"
        answer = room.do(click(room.at("Page 2")), click(room.at("Option 1")), click(room.at("Option 2")))
        done = [who for who, what_, *_ in room.since() if what_ == "done"]
        check(f"{what}: an option that comes with its page ({room.took:.2f} s)", done == ["Page 2", "Option 1", "Option 2"],
              (done, answer.text[:400]))
        room.do(click(room.at("Customer")), ("type", {"text": "Ana Díaz"}), ("key", {"text": "Tab"}), ("type", {"text": "Lima 3"}),
                click(room.at("Note")), ("type", {"text": "Ring twice"}))
        texts = [room.text(one) for one in ("Customer", "Street", "Note")]
        check(f"{what}: a form ({room.took:.2f} s)", texts == ["Ana Díaz", "Lima 3", "Ring twice"], texts)
        room.end()


def board(folder, link):
    """A place that a program draws itself may look at the mouse only 30 times a second, or need long for each move."""
    for whims in ({}, {"poll": 30}, {"stall": 25}):
        room = Room(folder, link, **whims)
        what = ", ".join(f"{name}={value}" for name, value in whims.items()) or "a quick program"
        places = [(0.1 + 0.11 * n, 0.3 + 0.3 * (n % 2)) for n in range(8)]
        wanted = [room.device.shot.desktop(*room.at("Board", *place)) for place in places]
        room.do(*(click(room.at("Board", *place)) for place in places))
        time.sleep(0.5)
        begun = [(x, y) for who, what_, x, y in room.since() if (who, what_) == ("Board", "begin")]
        check(f"{what}: eight presses ({room.took:.2f} s)", begun == wanted, (len(begun), begun, wanted))
        corners = [(0.1, 0.2), (0.9, 0.2), (0.9, 0.8), (0.1, 0.8), (0.1, 0.25)]
        room.do(("left_click_drag", {"path": [room.at("Board", *place) for place in corners]}))
        time.sleep(1.5 if "stall" in whims else 0.3)
        way = [(x, y) for who, what_, x, y in room.since() if who == "Board"]
        wanted = [room.device.shot.desktop(*room.at("Board", *place)) for place in corners]
        off = [min(abs(x - a) + abs(y - b) for x, y in way) if way else 999 for a, b in wanted]
        check(f"{what}: a stroke goes over all its corners ({room.took:.2f} s, {len(way)} places)", max(off) <= 3, (off, way[:3]))
        room.end()


def inside(parts, folder):
    from air.desktop import windows
    from air.desktop.link import Link
    ctypes.windll.user32.SetProcessDPIAware()
    compiler = next(path for path in windows.compilers() if path.exists())
    done = windows._run([compiler, "-nologo", "-target:winexe", "-codepage:65001", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll",
                         f"-out:{folder / 'everyday.exe'}", HERE / "practice" / "hands" / "everyday.cs"])
    if done.returncode:
        raise RuntimeError(done.stdout.decode(errors="replace"))
    # The way for new programs waits for three pictures of the screen each time. This window needs it not, and then a copy takes 10 to 20 ms, as is
    # guessed for a real screen, which cannot be copied here.
    with mock.patch.dict(unseen.REAL, {"see.cs": {"Win.PrintWindow(one.Handle, dc, 2)": "Win.PrintWindow(one.Handle, dc, 0)"}}):
        made = unseen.build(folder, hands=True)
    link = Link([made, folder], log=folder / "desk.log")
    unseen.order(folder)
    link.start()
    try:
        for part in parts:
            print(part, flush=True)
            globals()[part](folder, link)
    finally:
        link.close()
    print(f"{len(failed)} wrong" + "".join(f"\n  {what}" for what in failed))
    return 1 if failed else 0


def main():
    if sys.platform != "win32":
        sys.exit("This test needs Windows.")
    parts = [part for part in sys.argv[1:] if part in PARTS] or list(PARTS)
    if unseen.here():
        return inside(parts, Path(os.environ["AIR_PACE"]))
    sys.stdout.reconfigure(encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="lal-air-pace-", ignore_cleanup_errors=True) as folder:
        os.environ["AIR_PACE"] = folder
        os.environ["LAL_AIR_HOME"] = str(Path(folder) / "home")
        text, status = unseen.run([__file__, *parts], 150, folder)
    print(text)
    return status


if __name__ == "__main__":
    sys.exit(main())

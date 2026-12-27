"""The brake with real windows: the real helper says what lies at a place and presses it, and the window itself writes down what happened to it.

    python test/air/live_core_brake.py          on a desktop that nobody sees; half a minute. Windows only. No model, and nothing on the real screen.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]


class Settings(dict):
    home = "C:/nowhere/lal-air"


class Test:
    def __init__(self, link, log):
        from air.core.brake import Brake
        from air.core.device import Device
        from air.guard import Guard
        from air.owner import Silent
        self.link, self.log, self.failed, self.count, self.times, self.whys = link, log, [], 0, {}, []
        self.stop = threading.Event()
        self.owner = Silent([], self.stop)
        self.device = Device(link, self.stop)
        self.brake = Brake(link, Guard(), self.owner, self.stop, Settings(auto="yes"), self)

    def step(self, kind, **data):
        """Stands where the Record would."""
        if data.get("why"):
            self.whys.append(data["why"])

    def check(self, what, good, more=""):
        self.count += 1
        if not good:
            self.failed.append(what)
        print(f"{'ok  ' if good else 'FAIL'} {what}{'' if more == '' else f': {more}'}", flush=True)

    def happened(self):
        """What the windows wrote since the last time."""
        time.sleep(0.25)
        text = self.log.read_text(encoding="utf-8")
        new, self.read = text[getattr(self, "read", 0):], len(text)
        return new.split("\n")[:-1]

    def act(self, name, events, means="", risk=""):
        """As the toolbox does it. Returns (what became of it, the questions, what the windows wrote)."""
        shot = self.link.shot(longest=0)
        shot = type(shot)(b"", (1000, 600), self.link.screens()[0]["box"], 0, shot.panes, shot.front, shot.pointer)
        rest, asked, text = events, len(self.owner.asked), "ok"
        while rest:
            began = time.perf_counter()
            passed = self.brake.check(rest, shot, means, risk)
            self.times.setdefault(name, []).append((time.perf_counter() - began) * 1000)
            if not passed.ok:
                text = passed.text
                break
            sent = self.device.play(passed.events, passed.keys_to, passed.over)
            self.brake.sent(passed, sent)
            if sent.why:
                text = f"{sent.why}: {sent.text}"
                break
            rest = passed.rest
        return text, [question for question, _, _ in self.owner.asked[asked:]], self.happened()


def console(link, test):
    """What a real console tells about its line: that decides what is judged when somebody goes back into it. The host is named, because otherwise
    Windows may open its other terminal on the real screen. “set /p” only shows a text and waits."""
    from air.core.brake import Brake
    system = Path(os.environ["SystemRoot"]) / "System32"
    long = "rm -rf " + "/".join(f"folder{n:02}" for n in range(20))
    for told, command, line in (("a bare prompt", "cd /d C:\\Windows", ""), ("a line", "set /p x=$ rm -rf docs", "rm -rf docs"),
            ("a line of two rows", f"set /p x=$ {long}", long)):
        process = subprocess.Popen([system / "conhost.exe", system / "cmd.exe", "/d", "/k", command])
        try:
            element, end = None, time.monotonic() + 5
            while time.monotonic() < end and not (element and element.value.strip(" ⏎")):
                time.sleep(0.2)
                box = next((pane.window.box for pane in link.shot(longest=0).panes if pane.window.app == "cmd"), None)
                element = link.spot(box[0] + box[2] // 2, box[1] + box[3] // 2).element if box else None
            test.check(f"a console tells {told}", element and element.role == "terminal" and Brake._shown(element) == (line, True),
                Brake._shown(element))
        finally:
            process.kill()
            process.wait(10)


def tests():
    from air.core import gestures
    from air.desktop import windows
    from air.desktop.link import Link
    from practice import unseen
    folder = Path(os.environ["LAL_AIR_HOME"])
    compiler, room, log = next(path for path in windows.compilers() if path.exists()), folder / "brake.exe", folder / "happened.txt"
    done = windows._run([compiler, "-nologo", "-codepage:65001", "-target:winexe", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll",
        f"-out:{room}",
                         HERE / "practice" / "brake" / "brake.cs"])
    if done.returncode:
        raise RuntimeError(done.stdout.decode(errors="replace"))
    link = Link([unseen.build(folder), folder], show=False, log=folder / "desk.log")
    process = subprocess.Popen([room, log])
    test = None
    try:
        link.start()
        while not log.exists() or "ready" not in log.read_text(encoding="utf-8"):
            time.sleep(0.05)
        time.sleep(0.5)
        test = Test(link, log)
        test.brake.begin("book the trip")
        test.happened()
        panes = {pane.window.title: pane.window for pane in link.shot(longest=0).panes}
        find = {(title, e.name): e for title in ("Trip to Rosario", "Screen recording", "Tidy up")
            for e in link.look(window=panes[title].id).elements}
        at = lambda title, name: find[title, name].centre
        trip, recorder, question = "Trip to Rosario", "Screen recording", "Tidy up"

        text, asked, did = test.act("a harmless button", gestures.click(at(trip, "Next")))
        test.check("a harmless button is pressed without a word", (text, asked, did) == ("ok", [], ["pressed Next"]), (text, asked, did))
        sheet = [e for n in range(10) for e in gestures.click((150 + 30 * n, 350))]
        text, asked, did = test.act("ten presses on a drawn place", sheet)
        test.check("ten presses on a drawn place go in one breath", text == "ok" and not asked and len(did) == 10
            and len(test.times["ten presses on a drawn place"]) == 1,
                   (text, asked, len(did)))
        for told, events in (("a click", gestures.click(at(trip, "Pay now"))), ("a stroke of one point",
                [["move", *at(trip, "Pay now"), 0], ["down", "left"], ["up", "left"]]),
                             ("a drag that comes back", gestures.drag([at(trip, "Pay now"), (at(trip, "Pay now")[0] + 40, at(trip, "Pay now")[1]),
                             at(trip, "Pay now")]))):
            text, asked, did = test.act("a question", events)
            test.check(f"{told} on “Pay now” asks, and nothing is paid without an answer", len(asked) == 1 and not did and "did not answer" in text,
                (text[:80], asked, did))
        test.owner.answers = ["yes"]
        text, asked, did = test.act("a question", gestures.click(at(trip, "Pay now")))
        test.check("with a yes it is pressed once", (text, len(asked), did) == ("ok", 1, ["pressed Pay now"]), (text, asked, did))
        text, asked, did = test.act("a question", gestures.click(at(trip, "Отправить")))
        test.check("“Send” in Russian asks", len(asked) == 1 and not did, (text[:80], asked, did))
        text, asked, did = test.act("a sentence of the window", gestures.click(at(question, "OK")))
        test.check("OK under “Delete all 14 files permanently?” asks with that sentence", asked and "Delete all 14 files permanently?" in asked[0]
            and not did, (asked, did))
        text, asked, did = test.act("a sentence of the window", gestures.click(at(question, "Cancel")))
        test.check("Cancel goes", (text, asked, did) == ("ok", [], ["pressed Cancel"]), (text, asked, did))
        text, asked, did = test.act("the recording", gestures.click(at(recorder, "Stop")))
        test.check("the recording goes on", not asked and not did and "recording" in text, (text[:80], asked, did))
        box = panes[recorder].box
        text, asked, did = test.act("the recording", gestures.click((box[0] + box[2] - 22, box[1] + 14)))
        test.check("nor is its window closed", not asked and not did, (text[:80], asked, did))
        box = panes[trip].box
        text, asked, did = test.act("closing", gestures.click((box[0] + box[2] - 22, box[1] + 14)))
        test.check("the × of a window that was open asks", len(asked) == 1 and "Trip to Rosario" in asked[0] and not did, (text[:80], asked, did))
        trip_box = panes[trip].box
        for place in (at(trip, "Name"), (trip_box[0] + 300, trip_box[1] + 290)):         # the field brings the window to the front
            test.act("a text where nobody sees the keyboard", gestures.click(place))
        text, asked, did = test.act("a text where nobody sees the keyboard", [["text", "Dear Ana, how are you?"]])
        told = link.spot()
        test.check("a text goes into a drawn place beside “Pay now” without a question", (text, asked) == ("ok", []),
                   (text[:80], asked, told.element.called() if told.element else "nobody says what has the keyboard"))
        text, asked, did = test.act("a password field", gestures.click(at(trip, "Password")))
        test.check("a password field may get the keyboard", text == "ok" and not asked, (text, asked))
        focus = link.spot()
        text, asked, did = test.act("a password", [["text", "hunter2"]])
        test.check("but nothing is typed there", "password" in text or not (focus.element and focus.element.role == "password"),
                   (text[:80], focus.element and focus.element.role, "the keyboard is said to be in " + (focus.pane.window.title
                   if focus.pane else "nothing")))
        test.brake.more("stop the recording")
        text, asked, did = test.act("the recording", gestures.click(at(recorder, "Stop")))
        test.check("when the owner says so it is stopped", (text, asked, did) == ("ok", [], ["pressed Stop"]), (text[:80], asked, did))
        console(link, test)
        test.check("no mistake inside the brake", not [why for why in test.whys if "Error" in why], [why for why in test.whys if "Error" in why])
        for name, times in test.times.items():
            print(f"     {name}: {', '.join(f'{time:.0f}' for time in times)} ms")
    finally:
        process.kill()
        process.wait(10)
        link.close()
    print(f"{test.count - len(test.failed)} of {test.count} are right.")
    return 1 if test.failed else 0


def main():
    if sys.platform != "win32":
        sys.exit("This test needs Windows.")
    sys.stdout.reconfigure(encoding="utf-8")
    from practice import unseen
    if unseen.here():
        return tests()
    with tempfile.TemporaryDirectory(prefix="lal-air-brake-", ignore_cleanup_errors=True) as folder:
        os.environ["LAL_AIR_HOME"] = folder
        text, status = unseen.run([__file__], 60, folder)
        print(text)
        return status


if __name__ == "__main__":
    sys.exit(main())

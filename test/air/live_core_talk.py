"""The whole way of a request with real parts: a process that speaks like Claude Code calls our tools over the real server; the real toolbox, brake,
device and helper do it in a real window; and the picture goes all the way back.

    python test/air/live_core_talk.py           on a desktop that nobody sees; under a minute. Windows only. There is no model, and nothing here can
                                                reach the real screen, mouse or keyboard.
"""
from __future__ import annotations

import ctypes
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
sys.stdout.reconfigure(encoding="utf-8")


class Whole:
    def __init__(self, link, folder):
        from air.core.brake import Brake
        from air.core.device import Device
        from air.core.talk import ClaudeTalk
        from air.core.tools import Toolbox
        from air.guard import Guard
        from air.owner import Silent
        from air.speech import Speech
        self.folder, self.lines, self.failed, self.count, self.stop = folder, [], [], 0, threading.Event()
        self.owner = Silent([], self.stop)
        self.device = Device(link, self.stop)
        self.brake = Brake(link, Guard(), self.owner, self.stop)
        self.box = Toolbox(self.device, self.brake, self.owner, self.stop, log=self.lines.append)
        self.record, self.read = folder / "record", 0
        self.record.touch()
        self.plan([])
        os.environ["PRETEND_CLAUDE"] = str(folder / "plan")
        self.talk = ClaudeTalk(self.box, Speech("", "en"), self.owner.tell, self.stop, log=self.lines.append,
                               program=[sys.executable, str(HERE / "pretend_claude.py")])

    def plan(self, turns):
        (self.folder / "plan").write_text(json.dumps({"record": str(self.record), "persists": True, "turns": turns}), encoding="utf-8")

    def check(self, what, good, more=""):
        self.count += 1
        if not good:
            self.failed.append(what)
        print(f"{'ok  ' if good else 'FAIL'} {what}{'' if more == '' else f': {more}'}", flush=True)

    def ask(self, words, *calls):
        """One request, for which the pretended Claude makes these calls. Returns the Result and the answers that it got for them. It is a new program
        every time, so it looks at the screen first, as it has to."""
        self.talk.close()
        self.talk.closed = False
        self.plan([[*(["call", name, given] for name, given in (computer(("screenshot", {})), *calls)), ["say", "That is all."]]])
        self.box.begin()
        self.brake.begin(words)
        result = self.talk.ask(words)
        notes = [json.loads(line) for line in self.record.read_text(encoding="utf-8").splitlines()]
        new, self.read = notes[self.read:], len(notes)
        return result, ["\n".join(note["texts"]) for note in new if note["kind"] == "answer"][1:]


def computer(*actions):
    return "computer", {"actions": [dict(action=name, **more) for name, more in actions]}


def tests():
    from air.desktop.link import Link
    from live_play import Program, until
    from practice import unseen
    ctypes.windll.user32.SetProcessDPIAware()           # or Windows tells this process other places than the helper
    folder = Path(os.environ["LAL_AIR_HOME"])
    link = Link([unseen.build(folder, hands=True), folder], show=False, log=folder / "desk.log")
    program = test = None
    try:
        link.start()
        program = Program(folder)
        until(lambda: any(pane.window.title == "Hands" for pane in link.shot(longest=0).panes), "the helper does not see the window")
        test = Whole(link, folder)
        test.check("the program is started and asks for the tools", test.talk.start() == "" and test.talk.server.listed.is_set())
        shot = test.device.look()
        test.check("there is a picture", bool(shot.picture), (shot.size, len(shot.picture), shot.why))
        id_ = next(pane.window.id for pane in shot.panes if pane.window.title == "Hands")
        at = lambda name: list(shot.of_picture(*program.middle(name)))
        done = lambda who: [what for _, one, what, *_ in program.events() if one == who and what not in ("window", "move")]

        # Nobody can say on this desktop which control has the keyboard. Then a letter could press the button “Send”, so the owner is asked.
        text, test.owner.answers = "Hello from the talk.\nSecond line: ñ, é, “so”.", lambda *question: "yes"
        result, (answer,) = test.ask("Write a greeting", computer(("left_click", {"coordinate": at("text")}), ("type", {"text": text})))
        test.check("a click and the first line arrive in the window, and the answer tells it exactly", program.text("text") == text.split("\n")[0]
                   and "Sent 1 of 2: left_click. Broken off: type, after 20 of 45 letters." in answer and "(image image/" in answer
                   and result.outcome == "answered", (program.text("text"), result.outcome, answer))
        # A line break is the Enter key, and beside a button that sends the model has to say that it does not send here.
        test.ask("Go on", computer(("type", {"text": text[20:], "risk": "none"})))
        test.check("the rest arrives, too", program.text("text").replace("\r", "") == text, program.text("text"))

        result, (answer,) = test.ask("What stands there?", ("read", {"id": id_}))
        test.check("the text can be read without a picture", "Second line: ñ" in answer, answer[:300])

        long = " ".join(f"word{n}" for n in range(200))
        test.ask("Go on", computer(("left_click", {"coordinate": at("line")}), ("type", {"text": long, "risk": "none"})))
        result, (answer, listed) = test.ask("What stands there?", ("read", {"id": id_}), ("read", {"id": id_, "text": 0}))
        test.check("a long text is read to its end", long in answer and "with a long text" in listed,
            (len(program.text("line")), answer[:400], listed[:200]))
        test.ask("Go on", computer(("key", {"text": "ctrl+a"}), ("key", {"text": "Delete"})))

        across, down = at("canvas")
        circle = [[round(across + 60 * math.cos(n / 10), 1), round(down + 60 * math.sin(n / 10), 1)] for n in range(64)]
        before = len(done("canvas"))
        moves = sum(what == "move" and who == "canvas" for _, who, what, *_ in program.events())
        result, (answer,) = test.ask("Draw a circle", computer(("left_click_drag", {"path": circle})))
        after = sum(what == "move" and who == "canvas" for _, who, what, *_ in program.events())
        test.check("a circle is one stroke with many places", done("canvas")[before:] == ["left down", "left up"] and after - moves >= 60,
                   (done("canvas")[before:], after - moves, answer))

        record = Path(link.command[0]).parent / "strokes.txt"
        strokes = lambda: [json.loads(line)[1:] for line in record.read_text(encoding="utf-8").splitlines()]
        before = len(strokes())
        x, y = at("canvas")
        result, (answer,) = test.ask("A straight line",
            computer(("key_down", {"text": "shift"}), ("left_click_drag", {"path": [[x - 40, y], [x + 40, y]]}),
                                                                 ("key_up", {"text": "shift"})))
        order = [what for what, *_ in strokes()[before:] if not what.startswith("move")]
        test.check("a key stays down while the mouse draws", "Sent 3 of 3" in answer and order == ["key down", "down left", "up left", "key up"],
            (order, answer[:200]))

        for said, clicks in (("no", 0), ("yes", 1)):
            test.owner.answers, asked = [said], len(test.owner.asked)
            result, (answer,) = test.ask("Fill in the form", computer(("left_click", {"coordinate": at("send"), "target": "Send", "risk": "send"})))
            time.sleep(0.2)
            test.check(f"“Send” asks the owner, and a {said} counts",
                       len(test.owner.asked) == asked + 1 and done("send").count("click") == clicks,
                       (test.owner.asked[asked:], done("send"), answer))

        hold = computer(("left_click", {"coordinate": at("line")}), ("hold_key", {"text": "shift", "duration": 20}), ("type", {"text": "never"}))
        for what, does in (("words of the owner", lambda: test.talk.hear("Wait, not that")),
                           ("a stop", lambda: (test.stop.set(), test.box.halt(), test.talk.halt()))):
            timer, began = threading.Timer(3.0, does), time.monotonic()
            timer.start()
            result, answers = test.ask("Hold it", hold)
            timer.join()
            took, down = time.monotonic() - began, test.device.desk.shot(longest=0) and program.text("line")
            test.check(f"{what} end a long series at once", took < 8 and "never" not in down
                and result.outcome == ("stopped" if what == "a stop" else "answered"),
                       (round(took, 1), result.outcome, down, answers))
            test.stop.clear()
        down = set()
        for what, _, _, code, *_ in strokes():
            {"key down": down.add, "key up": down.discard}.get(what, lambda one: None)(code)
        test.check("no key is left down", not down and any(what == "key down" for what, *_ in strokes()), down)
        result, (answer,) = test.ask("Go on", computer(("key", {"text": "Escape"})))
        test.check("and the next request works", "Sent 1 of 1" in answer and result.outcome == "answered", answer)
        token = "\n".join(test.lines)
        test.check("no mistake in the log", "broke down" not in token and "Error" not in token,
            [line for line in test.lines if "rror" in line or "broke" in line])
    finally:
        if test:
            test.stop.clear()
            test.talk.close()
        if program:
            program.end()
        link.close()
    print(f"{test.count - len(test.failed)} of {test.count} are right.")
    return 1 if test.failed else 0


def main():
    if sys.platform != "win32":
        sys.exit("This test needs Windows.")
    from practice import unseen
    if unseen.here():
        return tests()
    with tempfile.TemporaryDirectory(prefix="lal-air-talk-", ignore_cleanup_errors=True) as folder:
        os.environ["LAL_AIR_HOME"] = folder
        text, status = unseen.run([__file__], 90, folder)
        print(text)
        return status


if __name__ == "__main__":
    sys.exit(main())

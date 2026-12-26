"""Work behind the owner's windows with real windows: the real helper, the real brake, the tool as the model calls it.

    python test/air/live_behind.py [forms|wpf|page]      on a desktop that nobody sees; about a minute. Windows only. No model, no real screen.

One window lies over another, and its text box has the keyboard. Everything is done in the lower one, which writes down what happened to it. At the end
of every step the pointer, the order of the windows and the keyboard of the upper one have to be as they were, and no input may have been made at all.
A desktop that is not shown has no window in front, so “in front” is here the highest one (practice/unseen.py).
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src"), str(HERE)]
INPUT = "input.txt"


class Gui(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), *((name, wintypes.HWND) for name in ("active", "focus", "capture", "menu", "move",
                "caret")), ("box", wintypes.RECT)]


def keyboard(window):
    """The control that has the keyboard in the program of a window."""
    user, gui = ctypes.windll.user32, Gui(size=ctypes.sizeof(Gui))
    user.GetGUIThreadInfo(user.GetWindowThreadProcessId(wintypes.HWND(int(window)), None), ctypes.byref(gui))
    return gui.focus


class Test:
    def __init__(self, link, folder):
        from air.core.behind import BEHIND
        from air.core.brake import Brake
        from air.core.device import Device
        from air.core.tools import Toolbox
        from air.guard import Guard
        from air.owner import Silent
        self.link, self.folder, self.stop, self.failed, self.count, self.places = link, folder, threading.Event(), [], 0, {}
        self.owner = Silent([], self.stop)
        self.brake = Brake(link, Guard(), self.owner, self.stop, {"auto": "yes"})
        self.box = Toolbox(Device(link, self.stop), self.brake, self.owner, self.stop)
        self.box.add(BEHIND(self.box))
        self.brake.begin("work in the other window")
        if os.environ.get("AIR_DEBUG"):
            self.brake._note = lambda kind, **data: print("      ", kind, data) if not data.get("ok", True) else None
        self.read, self.known, self.raised = 0, {}, []
        act = link.behind_act

        def noted(*given, **how):
            way, raised = act(*given, **how)
            self.raised.append(raised)
            return way, raised

        link.behind_act = noted

    def call(self, name, given):
        self.box.ended = -1e9               # the model has read the answer before; what it writes in one go with a call that fell short is not done
        return self.box.call(name, given)

    def check(self, what, good, more=""):
        self.count += 1
        if not good:
            self.failed.append(what)
        print(f"{'ok  ' if good else 'FAIL'} {what}{'' if more == '' else f': {more}'}", flush=True)

    def window(self, title):
        return next((pane.window for pane in self.link.shot(longest=0).panes if pane.window.title.startswith(title)), None)

    def still(self):
        """What must not change: the pointer, the highest window with a title, its keyboard, and that nobody used mouse or keyboard."""
        shot, made = self.link.shot(longest=0), self.folder / INPUT
        return shot.pointer, shot.front, keyboard(shot.front), made.read_text() if made.exists() else ""

    def happened(self):
        """What the window itself has written down since the last time."""
        time.sleep(0.15)
        lines, values = self.source()
        new, self.read = lines[self.read:], len(lines)
        new += [f"{name}: {value}" for name, value in values.items() if self.known.get(name, value) != value]
        self.known = values
        return new

    def page(self):
        """What the controls of the page say: its own record lies too far down to be seen."""
        return [], {f"{e.role} {e.name}": " ".join([e.value, *sorted(e.states - {"focused"})]).strip()
                    for e in self.link.look(window=self.id, limit=400).elements if e.role not in ("text", "document")}

    def at(self, id_, name, role=""):
        """The place of a control in the picture that the model has of this window. “Song*”: the first one that begins so."""
        for pane in self.link.behind(id_)[0].panes:
            for element in self.link.look(window=pane.window.id).elements:
                if (element.name == name or name.endswith("*") and element.name.startswith(name[:-1])) and (not role or element.role == role):
                    return self.of(element.centre)
        raise LookupError(name)

    def of(self, place):
        from air.core.device import fit
        left, top, wide, high = self.link.behind(self.id)[0].area
        size = fit(wide, high)
        return [(place[0] - left + 0.5) * size[0] / wide - 0.5, (place[1] - top + 0.5) * size[1] / high - 0.5]

    def place(self, at):
        from air.core.device import fit
        left, top, wide, high = self.link.behind(self.id)[0].area
        size = fit(wide, high)
        return left + (at[0] + 0.5) * wide / size[0], top + (at[1] + 0.5) * high / size[1]

    def do(self, what, *actions, asked=0, expect=None, says="", good=True):
        """Calls the tool and compares: what the window wrote, how often the owner was asked, what the answer says, and that nothing else changed."""
        self.call("behind", {"window": self.id})
        try:
            actions = [{**one, "coordinate": self.at(self.id, *one["on"])} if one.get("on") else one for one in actions]
        except LookupError as error:
            return self.check(what, False, f"{error} is not there")
        actions = [{key: value for key, value in one.items() if key != "on"} for one in actions]
        if os.environ.get("AIR_DEBUG") == what:
            shot = self.link.behind(self.id)[0]
            print([(pane.kind, pane.window.id, pane.window.title, pane.window.box) for pane in shot.panes], shot.area)
            print(self.link.behind_spot(self.id, *self.place(actions[0]["coordinate"])) if actions[0].get("coordinate") else "")
            for pane in shot.panes:
                for e in self.link.look(window=pane.window.id).elements:
                    if e.name and e.name in str(os.environ.get("AIR_NAME")):
                        print(pane.window.id, e, self.link.behind_spot(self.id, *e.centre))
        before, asks, began = self.still(), len(self.owner.asked), time.perf_counter()
        answer = self.call("behind", {"window": self.id, "actions": actions})
        took, after, did = time.perf_counter() - began, self.still(), self.happened()
        fine = good in (answer.ok, None) and (expect is None or did == expect) and says in answer.text and len(self.owner.asked) - asks == asked
        self.check(f"{what} ({took:.1f} s)", fine, "" if fine else (answer.text, did, self.owner.asked[asks:]))
        way = answer.text.split("(")[-1].split(")")[0] if "Done" in answer.text else "-"
        if os.environ.get("AIR_DEBUG"):
            print(answer.text)
        print(f"       {way} | {did} | pictures {sum(isinstance(part, bytes) for part in answer.parts)}", flush=True)
        if before != after:
            self.check(f"{what}: pointer, front window, keyboard and input are as before", False, (before, after))
        return answer


def click(name, *role, action="left_click", **more):
    return {"action": action, "on": (name, *role), **more}


def room(folder):
    from air.desktop import windows
    compiler, room = next(path for path in windows.compilers() if path.exists()), folder / "room.exe"
    done = windows._run([compiler, "-nologo", "-codepage:65001", "-target:winexe", "-r:System.Windows.Forms.dll", "-r:System.Drawing.dll",
                         f"-out:{room}", HERE / "practice" / "behind" / "behind.cs"])
    if done.returncode:
        raise RuntimeError(done.stdout.decode(errors="replace"))
    return room


def ready(log):
    end = time.monotonic() + 15
    while not log.exists() or "ready" not in log.read_text(encoding="utf-8"):
        if time.monotonic() > end:
            raise RuntimeError(f"{log.name}: the window did not open")
        time.sleep(0.05)


def classic(test):
    say = lambda text, **more: {"action": "type", "text": text, **more}
    key = lambda name: {"action": "key", "text": name}
    test.do("a button", click("Next"), expect=["pressed Next"])
    test.do("“Send” asks and is not pressed without an answer", click("Send"), asked=1, expect=[], good=False, says="did not answer")
    test.do("“Delete all” asks", click("Delete all"), asked=1, expect=[], good=False)
    test.owner.answers = ["yes"]
    test.do("“Send” with a yes", click("Send"), asked=1, expect=["pressed Send"])
    test.do("a button that is off", click("Off"), expect=[], good=False, says="switched off")
    test.do("a button gets the keyboard of its window", click("Idle"), expect=["idle"], good=None)
    test.do("a button that shows nothing", click("Idle"), expect=["idle"], good=False, says="Nothing in the window changed")
    test.do("a check box", click("Newsletter"), expect=["newsletter True"])
    test.do("a radio button", click("Green"), expect=["green"])
    test.do("a link", click("Help page"), expect=["pressed Help page"])
    test.do("a text into a field", say("Ana", on=("Name",)), expect=["name Ana"])
    test.do("more text at its end", say(" Maria"), expect=["name Ana Maria"])
    test.do("a text in place of another", say("Bob", on=("Name",), replace=True), expect=["name Bob"])
    test.do("lines into a large field", say("one\ntwo", on=("Notes",)), expect=["notes one|two"])
    test.do("no password", say("hunter2", on=("Password",)), expect=[], good=False, says="password")
    test.do("a line of a list", click("City 3"), expect=["city City 3"])
    # This toolkit asks Windows whether the pointer is really over the list before it tells its program of a double click.
    test.do("a line pressed twice is only chosen", click("City 4", action="double_click"), expect=["city City 4"])
    test.do("the wheel over a list", {"action": "scroll", "on": ("City 4",), "scroll_direction": "down", "scroll_amount": 5}, expect=[])
    test.do("an entry of a tree", click("Home"), expect=["folder Home"])
    test.do("a tab", click("Second", "tab"), expect=["page Second"])
    test.do("a drop-down opens", click("Size"), expect=[])
    test.do("its entry", click("Large"), expect=["size Large"])
    test.do("a menu opens", click("File"), expect=[])
    test.do("“Publish” in the menu asks", click("Publish"), asked=1, expect=[], good=False)
    test.do("its harmless entry", click("New"), expect=["menu New"])
    sheet = {"action": "left_click", "coordinate": test.of((300, 560))}
    test.do("a drawn place", sheet, expect=None)
    test.do("the right button", {**sheet, "action": "right_click"}, expect=None)
    test.do("the entry of that menu", click("Bigger"), expect=["menu Bigger"])
    test.do("a question opens", click("Ask me"), expect=[])
    test.do("its “OK” asks, with the sentence of the program", click("OK"), asked=1, expect=[], good=False)
    test.do("its “Cancel”", click("Cancel"), expect=["answered Cancel"])
    test.do("a key", click("Name"), key("backspace"), expect=["name Bo"])
    test.do("no combinations", key("ctrl+s"), expect=[], good=False, says="combination")
    test.check("until here no window has raised itself", not any(test.raised), test.raised)
    test.do("one that wants to come to the front and may not", click("Come up"), expect=["came up"])
    # Here the highest window counts as the one in front, so another one lies on top of all while a window raises itself over that of the owner.
    test.more("top")
    time.sleep(3.2)                     # the helper has heard that this window asked for the front, and leaves it alone for three seconds
    test.do("a window that raises itself", click("Rise"), expect=["rose"])
    order = [pane.window.title for pane in test.link.shot(longest=0).panes]
    test.check("it was put back below the owner's", test.raised[-1] and order.index("On top") < order.index("My letter")
               < next(i for i, title in enumerate(order) if title.startswith("Workshop")), order)
    test.less()
    answer = test.call("behind", {"window": test.id, "actions": [{"action": "left_click", "coordinate": test.at(test.id, "Rise")}]})
    test.check("and when it is in front after all, that is told and nothing more is done", not answer.ok and "to the front by itself" in answer.text
               and "belongs to the owner" in test.call("behind", {"window": test.id, "actions": [
                   {"action": "left_click", "coordinate": test.at(test.id, "Next")}]}).text, answer.text)


def wpf(test):
    """A newer toolkit: one window for everything, so it is asked and gets no messages."""
    say = lambda text, **more: {"action": "type", "text": text, **more}
    test.do("a button", click("Save"), expect=["pressed Save"], good=None)
    test.do("“Send letter” asks", click("Send letter"), asked=1, expect=[], good=False)
    test.owner.answers = ["yes"]
    test.do("“Send letter” with a yes", click("Send letter"), asked=1, expect=["pressed Send letter"], good=None)
    test.do("a text into a field", say("Ana", on=("Name",)), expect=["Name: Ana"])
    test.do("a text in place of another", say("Bob", on=("Name",), replace=True), expect=["Name: Bob"])
    test.do("no password", say("hunter2", on=("Password",)), expect=[], good=False, says="password")
    test.do("a check box", click("Dark mode"), expect=["Dark mode: True"])
    test.do("a radio button", click("Blue"), expect=["Colour: Blue"])
    test.do("a part that unfolds", click("More options"), expect=["More options: True"])
    test.do("an entry of a tree", click("Home"), expect=None)
    test.do("a drop-down", click("Size"), expect=None)
    test.do("its entry", click("Large"), expect=None)
    test.do("a menu does not open, and that is told", click("File"), expect=[], good=False, says="nothing in the window changed")
    test.do("the wheel over a list", {"action": "scroll", "on": ("Song*",), "scroll_direction": "down", "scroll_amount": 3}, expect=[], good=None)
    test.do("a key does not arrive, and that is told", click("Name"), {"action": "key", "text": "backspace"}, expect=[], good=False, says="only from the real keyboard")
    test.do("the right button", click("Name", action="right_click"), expect=[], good=False, says="only from the real mouse")


def page(test):
    """A page in a browser with an empty profile."""
    say = lambda text, **more: {"action": "type", "text": text, **more}
    test.do("a button", click("Save"))
    test.do("a link", click("News"))
    test.do("a check box", click("Newsletter"))
    test.do("a text into a field", say("Ana", on=("Name",)), expect=["field Name: Ana web"])
    test.do("a text in place of another", say("Bob", on=("Name",), replace=True), expect=["field Name: Bob web"])
    test.do("no password", say("hunter2", on=("Password",)), good=False, says="password")
    test.do("a radio button", click("Red"))
    test.do("a key", click("Name"), {"action": "key", "text": "backspace"}, expect=[], good=False, says="only from the real keyboard")
    test.do("a drop-down", click("Size"))
    test.do("its entry", click("Large"))
    test.do("the wheel", {"action": "scroll", "on": ("Notes",), "scroll_direction": "down", "scroll_amount": 5})
    test.do("a text that can be pressed", click("A text that can be pressed"))
    test.do("the wheel far down", {"action": "scroll", "on": ("A text that can be pressed",), "scroll_direction": "down", "scroll_amount": 30})
    test.do("a button that was out of sight", click("At the bottom"))
    test.do("the right button", click("At the bottom", action="right_click"), good=False, says="only from the real mouse")
    record = test.call("read", {"id": test.id}).text
    test.check("the page itself has got the presses", all(f"pressed {name}" in record for name in ("Save", "News", "the plain text", "At the bottom")),
               record[-700:])


def tests(which):
    import practice
    from practice import unseen
    from air.desktop.link import Link
    folder = Path(os.environ["LAL_AIR_HOME"])
    os.environ["AIR_INPUT"] = str(folder / INPUT)
    link = Link([unseen.build(folder), folder], show=False, log=folder / "desk.log")
    running, test, program, bench = [], None, room(folder), None
    try:
        if which == "forms":
            running.append(subprocess.Popen([program, folder / "work.txt", "work"]))
            ready(folder / "work.txt")
        elif which == "page":
            work = folder / "browser" / "profile"
            # Nothing of the owner's: a new profile, a page of this folder, and no way back to the shell, which would open it on their desktop.
            running.append(subprocess.Popen([practice.browser(), f"--user-data-dir={work}", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                                             "--disable-extensions", "--disable-component-update", "--disable-background-networking", "--do-not-de-elevate",
                                             "--mute-audio", "--window-position=200,120", "--window-size=800,860",
                                             f"--app={(HERE / 'practice' / 'page.html').as_uri()}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            bench = running.pop()
            bench.folder = work.parent
            end = time.monotonic() + 25
            while not practice.window(bench) and time.monotonic() < end:
                time.sleep(0.1)
            time.sleep(1)
        else:
            bench = practice.start(which, at=(200, 120))
        def more(kind):
            running.append(subprocess.Popen([program, folder / f"{kind}.txt", kind]))
            ready(folder / f"{kind}.txt")
            time.sleep(0.2)

        def less():
            running[-1].kill()
            running.pop().wait(10)
            time.sleep(0.2)

        more("cover")
        link.start()
        test = Test(link, folder)
        test.more, test.less = more, less
        time.sleep(0.4)
        lines = lambda: (folder / "work.txt").read_text(encoding="utf-8").split("\n")[:-1]
        state = lambda: practice.state(bench)
        test.source = {"forms": lambda: (lines(), {}), "page": test.page}.get(which, lambda: (state()["log"], state()["values"]))
        test.id = test.window({"forms": "Workshop", "page": "Practice"}.get(which, "Practice window")).id
        test.happened()
        above = test.window("My letter").id
        print("front:", link.shot(longest=0).front == above, "keyboard:", keyboard(above))
        test.check("the owner's window is the highest one and has the keyboard", link.shot(longest=0).front == above and keyboard(above))
        answer = test.call("behind", {"window": test.id})
        picture = next(part for part in answer.parts if isinstance(part, bytes))
        if keep := os.environ.get("AIR_KEEP"):
            Path(keep, "behind.jpg").write_bytes(picture)
        test.check("the covered window has a picture", len(picture) > 10_000, len(picture))
        {"forms": classic, "wpf": wpf, "page": page}[which](test)
        print("cover:", (folder / "cover.txt").read_text().split())
        test.check("no input was made at all", not (folder / INPUT).exists())
    finally:
        for process in running:
            process.kill()
            process.wait(10)
        if bench:
            practice.stop(bench)
        link.close()
        errors = folder / "desk.log"
        if errors.exists() and errors.stat().st_size:
            print("desk.log:", errors.read_text(encoding="utf-8", errors="replace")[-1500:])
    print(f"{test.count - len(test.failed)} of {test.count} are right.")
    return 1 if test.failed else 0


def main():
    if sys.platform != "win32":
        sys.exit("This test needs Windows.")
    sys.stdout.reconfigure(encoding="utf-8")
    from practice import unseen
    which = sys.argv[1] if len(sys.argv) > 1 else "forms"
    if unseen.here():
        return tests(which)
    with tempfile.TemporaryDirectory(prefix="lal-air-behind-", ignore_cleanup_errors=True) as folder:
        os.environ["LAL_AIR_HOME"] = folder
        text, status = unseen.run([__file__, which], 100, folder)
        print(text)
        return status


if __name__ == "__main__":
    sys.exit(main())

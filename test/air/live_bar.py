"""The request bar with the real screen helper of Windows and a pretend Claude. Only messages to its own windows are sent, never a key or a click.

    python test/air/live_bar.py             on a desktop of its own that nobody sees
    python test/air/live_bar.py keyboard    over the real screen, for about four seconds: does it get the keyboard, and does it give it back?
"""
import ctypes
from ctypes import wintypes
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from air import desktop  # noqa: E402
from air.agent import Agent  # noqa: E402
from air.bar import Bar  # noqa: E402
from air.basics import Stopped, Trouble  # noqa: E402
from air.core.claude import Claude  # noqa: E402
from air.store import Store  # noqa: E402
from air.switches import Switches  # noqa: E402

HWND, UINT, ANY = wintypes.HWND, wintypes.UINT, ctypes.c_void_p
user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
EACH = ctypes.WINFUNCTYPE(ctypes.c_bool, HWND, wintypes.LPARAM)
HANDLE, YES, NUMBER, WORDS = wintypes.HANDLE, wintypes.BOOL, wintypes.DWORD, wintypes.LPCWSTR
for name, back, takes in (("GetForegroundWindow", HWND, []), ("SendMessageW", ctypes.c_ssize_t, [HWND, UINT, ANY, ANY]),
                          ("PostMessageW", YES, [HWND, UINT, ANY, ANY]), ("FindWindowExW", HWND, [HWND, HWND, WORDS, WORDS]),
                          ("CreateDesktopW", HANDLE, [WORDS, ANY, ANY, NUMBER, NUMBER, ANY]), ("GetGUIThreadInfo", YES, [NUMBER, ANY]),
                          ("GetWindowThreadProcessId", NUMBER, [HWND, ANY]), ("GetProcessWindowStation", HANDLE, []),
                          ("SetProcessWindowStation", YES, [HANDLE]), ("GetClipboardData", ANY, [UINT]),
                          ("CreateWindowStationW", HANDLE, [WORDS, NUMBER, NUMBER, ANY]),
                          ("GetUserObjectInformationW", YES, [HANDLE, ctypes.c_int, ANY, NUMBER, ANY])):
    getattr(user, name).restype, getattr(user, name).argtypes = back, takes
kernel.GlobalLock.restype, kernel.GlobalLock.argtypes = ANY, [ANY]
KEYS = f"ctrl+alt+shift+f{13 + os.getpid() % 12}"       # no keyboard has these, and two tests at the same time have two of them
results = []


class Startup(ctypes.Structure):
    _fields_ = [("cb", NUMBER), ("a", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR), ("numbers", NUMBER * 7),
                ("flags", NUMBER), ("show", wintypes.WORD), ("b", wintypes.WORD), ("c", ANY),
                ("stdin", HANDLE), ("stdout", HANDLE), ("stderr", HANDLE)]


class Started(ctypes.Structure):
    _fields_ = [("process", HANDLE), ("thread", HANDLE), ("pid", NUMBER), ("tid", NUMBER)]


class Focus(ctypes.Structure):
    _fields_ = [("cb", NUMBER), ("flags", NUMBER), ("active", HWND), ("focus", HWND), ("windows", HWND * 4), ("caret", wintypes.RECT)]


def expect(what, true, detail=""):
    results.append(bool(true))
    print(f"{'ok  ' if true else 'FAIL'} {what}" + (f"\n     {detail}" if detail and not true else ""), flush=True)


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if value := true():
            return value
        time.sleep(0.01)
    return None


def text_of(window):
    size = user.SendMessageW(window, 0x0E, None, None)
    text = ctypes.create_unicode_buffer(size + 1)
    user.SendMessageW(window, 0x0D, size + 1, text)
    return text.value.replace("\r\n", "\n").replace("\r", "\n")


def kind_of(window):
    name = ctypes.create_unicode_buffer(200)
    user.GetClassNameW(window, name, 200)
    return name.value.upper()


def clipboard():
    if not user.OpenClipboard(None):
        return ""
    try:
        data = user.GetClipboardData(13)
        return ctypes.wstring_at(kernel.GlobalLock(data)) if data else ""
    finally:
        user.CloseClipboard()


class Windows:
    """What can be seen of the windows of a helper, and messages to them. `helper()` is its process id."""

    def __init__(self, helper, hidden=False):
        self.helper, self.shows = helper, (lambda window: True) if hidden else user.IsWindowVisible

    def _ours(self, window):
        owner = NUMBER()
        user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        return owner.value == self.helper()

    def ear(self):
        """The window that hears the shortcut."""
        window = user.FindWindowExW(-3, None, None, "LAL Air listens")
        while window and not self._ours(window):
            window = user.FindWindowExW(-3, window, None, "LAL Air listens")
        return window

    def press_shortcut(self):
        user.PostMessageW(self.ear(), 0x312, 1, None)

    def part(self, kind, text=None, writable=False):
        """(its window, the part) for a part of the bar that can be seen now."""
        found = []

        def look(window, _):
            if self._ours(window) and self.shows(window):
                user.EnumChildWindows(window, EACH(lambda part, _: found.append((window, part)) or True), 0)
            return True
        user.EnumWindows(EACH(look), 0)
        return next((pair for pair in found if kind in kind_of(pair[1]) and (text is None or text_of(pair[1]) == text) and self.shows(pair[1])
                     and not (writable and user.GetWindowLongW(pair[1], -16) & 0x800)), None)

    def line(self):
        """The line to write in. Texts that can only be read are fields, too."""
        return self.part(".EDIT", writable=True)

    def write(self, text):
        """As pasting does."""
        user.SendMessageW(self.line()[1], 0xB1, 0, -1)
        user.SendMessageW(self.line()[1], 0xC2, 1, ctypes.create_unicode_buffer(text))

    def key(self, code):
        user.PostMessageW(self.line()[1], 0x100, code, None)

    def click(self, label):
        user.PostMessageW(self.part("BUTTON", label)[1], 0xF5, None, None)


def pretend(folder, text):
    """The pretend Claude answers every request with this text, and needs a moment before it is over."""
    turn = [["say", text], ["wait", 0.6]]
    plan = Path(folder) / "plan.json"
    plan.write_text(json.dumps({"record": str(Path(folder) / "record.jsonl"), "turns": [turn] * 9}), encoding="utf-8")
    os.environ["PRETEND_CLAUDE"] = str(plan)
    Claude.path = lambda self: [sys.executable, str(Path(__file__).with_name("pretend_claude.py"))]


class Session(Windows):
    """The bar as bar.run makes it, with pretend_claude.py in place of Claude Code."""

    def __init__(self, folder, text="", start=True):
        super().__init__(lambda: self.desk.process and self.desk.process.pid, hidden=not start)
        self.store, self.stop, self.error = Store(Path(folder) / "home"), threading.Event(), None
        self.store.values.update(shortcut=KEYS, folder=str(Path(folder) / "out"))
        self.bar = Bar(self.store, self.stop)
        self.desk = desktop.choose(self.store, self.stop)
        pretend(folder, text)
        self.agent = Agent(self.bar, self.store, self.stop, self.desk, None, folder, Switches([]))
        self.agent.at_terminal = False
        self.thread = threading.Thread(target=self._run, daemon=True)
        if start:
            self.thread.start()
            until(lambda: self.desk.bar or self.error, 40)

    def _run(self):
        try:
            self.bar.run(self.agent)
        except Trouble as problem:
            self.error = problem

    def end(self):
        self.bar.leaving.set()
        self.thread.join(10)

    def ask(self, *question, **more):
        """Puts a question from a thread. Returns the list that gets the answer."""
        answer = []

        def put():
            try:
                answer.append(self.bar.ask(*question, **more))
            except Stopped:
                answer.append("stopped")
        self.stop.clear()
        threading.Thread(target=put, daemon=True).start()
        return answer


def unseen(folder):
    began = time.monotonic()
    s = Session(folder, "The sky is **blue** because air scatters blue light the most.")
    try:
        expect(f"it listens after {time.monotonic() - began:.1f} s", s.ear() and not s.error, s.error)
        s.press_shortcut()
        expect("the shortcut opens the line", until(s.line))
        s.write("why is the\r\nsky blue?")
        s.press_shortcut()
        expect("the shortcut closes it", until(lambda: not s.line()))
        s.press_shortcut()
        until(s.line)
        expect("what was written is still there", s.line() and text_of(s.line()[1]) == "why is the\nsky blue?")
        began = time.monotonic()
        s.key(0x0D)
        shown = until(lambda: s.part("RICHEDIT"))
        expect(f"the answer appears {time.monotonic() - began:.2f} s after Enter, while it is written", shown and not s.part("BUTTON", "Copy"))
        expect("the line is gone", not s.line())
        until(lambda: s.part("BUTTON", "Copy"))
        said = text_of(s.part("RICHEDIT")[1])
        expect("the whole answer", said == "The sky is blue because air scatters blue light the most.", repr(said))
        s.press_shortcut()
        until(s.line)
        expect("the line is empty again", s.line() and text_of(s.line()[1]) == "")
        s.key(0x26)
        expect("arrow up brings the earlier request", until(lambda: text_of(s.line()[1]) == "why is the\nsky blue?", 2))
        s.press_shortcut()
        s.click("×")
        expect("the cross closes the answer", until(lambda: not s.part("RICHEDIT")))

        answer = s.ask("Send this message to Ana?", detail="Hi Ana, see you soon!")
        until(lambda: s.part("BUTTON", "Yes"))
        expect("a question with its buttons", s.part("BUTTON", "Yes") and s.part("BUTTON", "No") and s.part(".EDIT", "Hi Ana, see you soon!"))
        time.sleep(0.8)                 # nobody can read it faster, so a click before counts as one that was meant for something else
        s.click("Yes")
        expect("a button answers it", until(lambda: answer) == ["yes"], answer)
        answer = s.ask("What name shall the file get?", ())
        until(s.line)
        time.sleep(0.8)
        s.write("Trip to Lima")
        s.key(0x0D)
        expect("an answer in free words", until(lambda: answer) == ["Trip to Lima"], answer)
        answer = s.ask("Send this message to Ana?")
        until(lambda: s.part("BUTTON", "Yes"))
        s.agent.halt()
        expect("a stop takes the question back", until(lambda: answer) == ["stopped"] and until(lambda: not s.part("BUTTON", "Yes")), answer)

        second = Session(folder)
        expect("a second bar says that there is one", "running already" in str(second.error), second.error)
        second.end()

        before = s.desk.process
        before.kill()                   # our own helper, as if it had crashed
        before.wait(5)
        began = time.monotonic()
        back = until(lambda: s.desk.process is not before and s.desk.process and s.ear(), 10)
        expect(f"a new helper has the shortcut {time.monotonic() - began:.1f} s after the old one died", back)
        s.press_shortcut()
        expect("and opens the line", until(s.line))
        s.write("why is the sky blue?")
        s.key(0x0D)
        until(lambda: s.part("RICHEDIT"))
        s.desk.process.kill()           # in the middle of an answer
        until(lambda: s.part("BUTTON", "Copy"))
        said = text_of(s.part("RICHEDIT")[1]) if s.part("RICHEDIT") else ""
        expect("an answer is there although the helper ended", said.endswith("scatters blue light the most."), repr(said))
        s.press_shortcut()
        until(s.line)
        helper = s.desk.process
        s.write("quit")
        s.key(0x0D)
        s.thread.join(10)
        expect("quit ends the bar and its helper", not s.thread.is_alive() and helper.poll() is not None)
    finally:
        s.end()
    the_command(Path(folder) / "command")


def the_command(home):
    """“air bar” as its owner starts it, with the pretend Claude."""
    Store(home).set("shortcut", KEYS)
    Store(home).set("map", "no")
    pretend(home, "That is 40.8.")
    env = {**os.environ, "LAL_AIR_HOME": str(home)}
    program = subprocess.Popen([sys.executable, str(Path(__file__).with_name("pretend_air.py")), "bar"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, env=env, cwd=home)
    try:
        ear, helper = until(lambda: user.FindWindowExW(-3, None, None, "LAL Air listens"), 30), NUMBER()
        user.GetWindowThreadProcessId(ear, ctypes.byref(helper))
        w = Windows(lambda: helper.value)
        for request in ("what is 12 % of 340?", "quit"):
            w.press_shortcut()
            until(w.line)
            w.write(request)
            w.key(0x0D)
            until(lambda: w.part("BUTTON", "Copy") or program.poll() is not None)
            if request != "quit":
                expect("“air bar” answers", "40.8" in text_of(w.part("RICHEDIT")[1]))
        said = program.communicate(timeout=10)[0].decode()
        expect("ends with 0, and has kept a record", program.returncode == 0 and "40.8" in said, said)
    finally:
        program.kill()


def copying(folder):
    """Runs where the clipboard is not the one of the owner. There are no shortcuts there, so this is the window alone."""
    s = Session(folder, start=False)
    try:
        s.desk.start()
        lines = [[("Lima is ", ""), ("big", "bold")], [], [("•\t", "item"), ("one", "")]]
        s.desk.answer(1, "Which city?", lines[:1], more=True)
        s.desk.answer(1, "Which city?", lines, labels=["Copiar", "Copiado", "Cerrar"])
        until(lambda: s.part("BUTTON", "Copiar"))
        s.click("Copiar")
        expect("Copy puts the answer into the clipboard", until(lambda: clipboard() == "Lima is big\r\n\r\n•\tone"), repr(clipboard()))
        expect("and says so for a moment", until(lambda: s.part("BUTTON", "Copiado")) and until(lambda: s.part("BUTTON", "Copiar")))
    finally:
        s.desk.close()


def keyboard(folder):
    s = Session(folder, "Lima.")
    try:
        before = user.GetForegroundWindow()
        ours = lambda pair: pair and user.GetForegroundWindow() == pair[0]
        if s.desk.idle() < 5:
            return print("The owner is using the computer; nothing was tried.")
        s.desk._ask("bar", needs_go=False)              # not by its shortcut, so Windows gives it no right to the keyboard
        expect("the line gets the keyboard", until(lambda: ours(s.line()), 2))
        focus = Focus(cb=ctypes.sizeof(Focus))
        user.GetGUIThreadInfo(user.GetWindowThreadProcessId(s.line()[0], None), ctypes.byref(focus))
        expect("letters go into it", focus.focus == s.line()[1])
        time.sleep(0.6)
        expect("it stays open", ours(s.line()))
        s.write("capital of Peru, please?")
        s.key(0x0D)
        expect("the program before has the keyboard again", until(lambda: not s.line() and user.GetForegroundWindow() == before, 2))
        until(lambda: s.part("BUTTON", "Copy"))
        time.sleep(0.3)
        expect("an answer does not take it", s.part("RICHEDIT") and user.GetForegroundWindow() == before)
        s.click("×")
        answer = s.ask("Send this message to Ana?")
        expect("a question gets it when nobody types", until(lambda: ours(s.part("BUTTON", "No")), 2))
        time.sleep(0.8)
        s.click("No")
        expect("and gives it back", until(lambda: answer) == ["no"] and until(lambda: user.GetForegroundWindow() == before, 2))
    finally:
        s.end()


def out_of_sight(part, folder):
    """Runs a part in a process whose windows nobody sees: on another desktop, or for the clipboard in another station. Returns what it says."""
    before, name, report = user.GetProcessWindowStation(), ctypes.create_unicode_buffer(200), folder / f"{part}.txt"
    station = before if part != "copying" else user.CreateWindowStationW(None, 0, 0x10000000, None)
    if not station or not user.SetProcessWindowStation(station) or not user.CreateDesktopW("lal-air-bar", None, None, 0, 0x10000000, None):
        raise ctypes.WinError(ctypes.get_last_error())
    user.GetUserObjectInformationW(station, 2, name, 400, None)
    user.SetProcessWindowStation(before)
    nothing = msvcrt.get_osfhandle(os.open(os.devnull, os.O_RDWR))
    start = Startup(cb=ctypes.sizeof(Startup), desktop=f"{name.value}\\lal-air-bar", flags=0x100, stdin=nothing, stdout=nothing, stderr=nothing)
    started = Started()
    command = ctypes.create_unicode_buffer(f'"{sys.executable}" "{Path(__file__).resolve()}" {part} "{report}"')
    if not kernel.CreateProcessW(None, command, None, None, False, 0x08000000, None, None, ctypes.byref(start), ctypes.byref(started)):
        raise ctypes.WinError(ctypes.get_last_error())
    if kernel.WaitForSingleObject(wintypes.HANDLE(started.process), 95000):
        kernel.TerminateProcess(wintypes.HANDLE(started.process), 1)
    return report.read_text(encoding="utf-8") if report.exists() else f"FAIL {part} said nothing\n"


def main():
    parts = {"unseen": unseen, "copying": copying, "keyboard": keyboard}
    with tempfile.TemporaryDirectory(prefix="lal-air-", ignore_cleanup_errors=True) as folder:
        if sys.argv[2:]:
            sys.stdout = sys.stderr = open(sys.argv[2], "w", encoding="utf-8", buffering=1)
        if sys.argv[2:] or sys.argv[1:] == ["keyboard"]:
            parts[sys.argv[1]](folder)
            print("over")
            return not all(results)
        wanted = sys.argv[1:] or ["unseen", "copying"]
        said = "".join(out_of_sight(part, Path(folder)) for part in wanted)
        print(said, end="")
        lines = [line.split(" ")[0] for line in said.splitlines()]
        good = lines.count("over") == len(wanted) and "FAIL" not in lines
        print(f"{lines.count('ok')} right" + ("" if good else ", but not all"))
        return not good


if __name__ == "__main__":
    sys.exit(main())

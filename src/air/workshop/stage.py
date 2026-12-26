"""Runs inside of the box: starts a program as its owner would, answers its questions, and notes what goes wrong.

    python stage.py WORK IDLE WORLD PROGRAM [ARGUMENTS ...]

A program that works for more than WORK seconds is taken to run for ever, and one that does nothing for IDLE seconds waits for something from outside.
A window is used as WORLD says: “all” uses everything, “still” only starts it and watches, “keys” starts it as well and then uses the keys. The clock
and all chance are the same every time, so a difference between two worlds comes from the keys.

What it prints comes out as always. The last line lists the mistakes and a few facts; checks.noted reads it. The script try_it.py, which shows what a
change does, gets a mark behind everything that it prints.
"""
import builtins
import datetime
import importlib.util
import json
import os
import random
import re
import runpy
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
QUESTIONS, NAPS = 40, 2000          # after that, somebody presses Ctrl+C
found = {"errors": [], "asked": 0, "looped": False}
nap, tell = time.sleep, print


class Clock:
    """Waiting takes no time here: the clock is moved on instead, and looking at it takes a millionth of a second. It begins in the middle of a minute."""

    def __init__(self):
        self.ahead, self.naps = 0.0, 0
        begin = time.mktime((2026, 5, 14, 10, 20, 30, 0, 0, -1))
        for name, first in (("time", begin), ("monotonic", 1000.0), ("perf_counter", 1000.0)):
            setattr(time, name, lambda first=first: first + self.passed())
            setattr(time, f"{name}_ns", lambda first=first: int((first + self.passed()) * 1e9))
        for name in ("localtime", "gmtime", "ctime"):
            setattr(time, name, lambda seconds=None, real=getattr(time, name): real(time.time() if seconds is None else seconds))
        written = time.strftime
        time.strftime, time.sleep = lambda form, at=None: written(form, at or time.localtime()), self.sleep

        class Moment(datetime.datetime):
            now = classmethod(lambda cls, tz=None: cls.fromtimestamp(time.time(), tz))
            today = classmethod(lambda cls: cls.fromtimestamp(time.time()))
        datetime.datetime = Moment

    def passed(self):
        self.ahead += 1e-6
        return self.ahead

    def sleep(self, seconds):
        self.ahead += max(0.0, float(seconds))
        self.naps += 1
        if self.naps > NAPS:
            raise KeyboardInterrupt


def inside(path):
    """Whether this is a file of the program, and none of Python or of the stage."""
    return path[0] != "<" and os.path.abspath(path).startswith(HERE) and not re.match(r"stage|tkinter", os.path.relpath(path, HERE))


def watch(main, work, idle):
    """A loop without an end is found by the work it does and not by the clock on the wall, because the computer may be busy with other things."""
    done, still = 0.0, 0
    while (now := time.process_time()) < work and still * 0.2 < idle:
        done, still = now, still + 1 if now - done < 0.005 else 0
        nap(0.2)
    lines = [line for line in traceback.extract_stack(sys._current_frames()[main]) if inside(line.filename)][-1:]
    if now < work:
        found["waits"] = lines[0].lineno if lines else 0
        finish(0)
    found["errors"].append("".join(traceback.format_list(lines)).replace(HERE + os.sep, "") + "It runs for ever here and never comes to an end.")
    finish(1)


def finish(status):
    tell("\n@@" + json.dumps({"status": status, **found}))
    sys.stdout.flush()
    os._exit(status if 0 <= status < 256 else 1)       # also when one of its threads still runs


def note(error, trace):
    """An error with the lines of the program that led to it, without those of Python itself. That the box keeps something closed is no mistake."""
    away = getattr(error, "filename", None) if isinstance(error, OSError) else None
    if isinstance(away, str) and os.path.isabs(away) and not os.path.abspath(away).startswith(HERE):
        found["closed"] = away
        return
    if re.search(r"URLError|gaierror|ConnectionError|ConnectionRefused|ConnectionReset|NewConnection|TimeoutError", type(error).__name__):
        found["closed"] = "the internet"
        return
    said = "".join(traceback.format_exception_only(error)).strip()
    if len(found["errors"]) < 5 and not any(known.endswith(said) for known in found["errors"]):
        lines = [line for line in traceback.extract_tb(trace) if inside(line.filename)]
        found["errors"].append(("Traceback (most recent call last):\n" if lines else "") + "".join(traceback.format_list(lines)).replace(HERE + os.sep, "") + said)


def answer(prompt=""):
    """What somebody would type who only wants to see it work."""
    found["asked"] += 1
    print(prompt, end="")
    if found["asked"] > QUESTIONS:
        raise KeyboardInterrupt
    for words, reply in ((r"folder|director|path|carpeta|ruta", "sample"), (r"[\[(]s[ií]?\s*/|segur|confirm[aá]", "s"), (r"y(?:es)?\s*/|sure|confirm", "y"),
                         (r"name|nombre", "Ana"), (r"file|archivo", "sample/notes.txt")):
        if re.search(words, str(prompt), re.I):
            break
    else:
        reply = ("3", "50", "7", "1", "100")[found["asked"] % 5]
    print(reply)
    return reply


def marked(*things, **more):
    tell(*things, **more)
    tell("@@next")


def start(program, arguments):
    """The status with which the program ends."""
    sys.argv, sys.path[0] = [program, *arguments], os.path.dirname(os.path.abspath(program))
    try:
        runpy.run_path(program, run_name="__main__")
    except SystemExit as end:
        if isinstance(end.code, str):
            print(end.code, file=sys.stderr)
        return end.code if isinstance(end.code, int) else int(end.code is not None)
    except KeyboardInterrupt:
        return 0
    except BaseException as error:
        note(error, error.__traceback__)
        return 1
    return 0


if __name__ == "__main__":
    clock, builtins.input = Clock(), answer
    random.seed(7)
    work, idle, found["world"], program, *arguments = sys.argv[1:]
    if program == "try_it.py":
        builtins.print = marked
    sys.path.insert(1, os.path.join(HERE, "src"))
    if os.path.isdir(os.path.join(HERE, "tkinter")):
        # By its place: some Pythons have the real one built in, and that would be found first.
        spec = importlib.util.spec_from_file_location("_tkinter", os.path.join(HERE, "stage_tk.py"))
        half = sys.modules["_tkinter"] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(half)
        half.stage, half.clock = found, clock
        import tkinter
        tkinter.Tk.report_callback_exception = lambda self, kind, error, trace: note(error, trace)
    threading.excepthook = lambda about: note(about.exc_value, about.exc_traceback)
    threading.Thread(target=watch, args=(threading.get_ident(), float(work), float(idle)), daemon=True).start()
    finish(start(program, arguments))

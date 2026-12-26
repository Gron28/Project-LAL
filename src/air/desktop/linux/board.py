"""Our side of the drawing process, draw.py. It is a process of its own because GTK wants one thread for itself, and because a program that
describes its windows to others would find our drawings among them.

Requests for drawings, their answers and events pass through as they are. Only an answer whose number is a text is for this helper.
"""
from contextlib import contextmanager
import itertools
import json
import os
import subprocess
import sys
import threading
import time

from base import Refused, log, say

process, waiting, asked, numbers = None, {}, set(), itertools.count(1)      # asked: requests of the main program without an answer yet
calling = apart = False         # whether the window of a call is open, and whether it lets a press of ours through at this moment
resting = None                  # where the pointer of `play` stays, during a call
end = None                      # how the helper lets go of everything and ends
lock = threading.Lock()
ENDED = "The program that draws over the screen ended."


def start():
    """"" when drawings can be shown, or why not."""
    global process
    program = os.path.join(os.path.dirname(os.path.abspath(__file__)), "draw.py")
    process = subprocess.Popen([sys.executable, "-Es", program], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    ready = json.loads(process.stdout.readline() or "{}")
    threading.Thread(target=pass_on, args=(process.stdout,), daemon=True, name="board").start()
    return ready.get("problem", ENDED)


def pass_on(lines):
    global calling
    for line in lines:
        data = json.loads(line)
        if data.get("event") == "call" and data.get("what") == "closed":
            calling = False
        if isinstance(data.get("n"), str):
            waiting.pop(data["n"], threading.Event()).set()
        else:
            asked.discard(data.get("n"))
            say(data)
    while asked:            # it ended with something still to do
        say({"n": asked.pop(), "ok": False, "kind": "failed", "error": ENDED, "fix": ""})
    if calling:             # Nobody is listened to without a window that shows it: when we end, the main program starts us again, with that window.
        log("The drawing process ended during a call.")
        end()


def tell(q):
    process.stdin.write(json.dumps(q).encode() + b"\n")
    process.stdin.flush()


def send(q):
    """A request that the drawing process answers itself."""
    global calling
    with lock:
        if not process or process.poll() is not None:
            start()
        asked.add(q.get("n"))
        calling = calling or q.get("do") == "call"
        try:
            tell(q)
        except OSError:
            asked.discard(q.get("n"))
            raise Refused("failed", ENDED) from None


def quietly(q):
    """Something that is nice to have, but that no work waits for."""
    with lock:
        try:
            if process:
                tell(q)
                return True
        except OSError:
            pass
    return False


def mark(left, top):
    """Shows where something is pressed."""
    quietly({"do": "mark", "x": left, "y": top})


def wait(do, seconds, **more):
    """Returns when the drawing process has done it."""
    name = f"{do} {next(numbers)}"
    done = waiting[name] = threading.Event()
    if quietly({"n": name, "do": do, **more}):
        done.wait(seconds)
    waiting.pop(name, None)


def aside(left, top):
    """The window of a call lets a press through that is meant for what lies behind it."""
    global apart, resting
    apart, resting = True, None
    wait("aside", 1, x=left, y=top)


def follow(left, top):
    """The pointer of `play` is here now, and stays. While it rests over the window of the call, what lies behind has it: a menu there would close
    otherwise."""
    global apart, resting
    if not calling or resting == (left, top):
        return
    if not any(thread.name == "aside" for thread in threading.enumerate()):
        threading.Thread(target=stay, daemon=True, name="aside").start()
    apart, resting = True, (left, top)
    keep(resting)


def keep(place):
    wait("aside", 1, x=place[0], y=place[1])
    if not resting:                         # the owner came just now
        quietly({"do": "return"})


def stay():
    """The window comes back by itself after a moment, so it is asked again and again."""
    while True:
        time.sleep(0.6)
        if (place := resting) and calling:
            keep(place)


def leave():
    """The owner's own hand has come."""
    global resting
    if resting:
        resting = None
        return_()


def return_():
    """Our presses are done, so the next one there is the owner's, perhaps on “Stop”, and meant for the window."""
    global apart
    if apart and not resting:
        apart = False
        quietly({"do": "return"})


@contextmanager
def hidden():
    """While a picture of the screen is taken, our drawings are not on it."""
    wait("hide", 2)
    try:
        yield
    finally:
        quietly({"do": "show"})

"""The screen helper of LAL Air for desktops with X11: one JSON request per line on standard input, one answer per line on standard output.
docs/air/design.md describes them. It runs under the system's own Python, because only that one has GTK."""
import json
import os
import queue
import re
import select
import signal
import threading
import time

import base
from base import Refused, log, say

WAYLAND = ("This desktop runs under Wayland, which lets no program read, operate or draw over the windows of others. So LAL Air cannot use the "
           "screen here; everything else works. If you can choose a session “on Xorg” or “X11” when you log in, the screen works in that one.")
MISSING = ("The screen cannot be used, because a part of the system is missing. This installs it: "
           "sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 at-spi2-core")
CALL = "call state", "call level", "call line", "call ask", "call left", "call models", "call unask", "call cards"
jobs, begun, working = {}, threading.Event(), []        # working: the parts that work


def lane():
    """Work of one kind: one after the other, without waiting for the other kinds."""
    waiting = queue.SimpleQueue()

    def run():
        while True:
            waiting.get()()
    threading.Thread(target=run, daemon=True).start()
    return waiting.put


def on(where, name, what, answers=True):
    """`what` does the request called `name`; with `answers` False the drawing process says how it went."""
    def job(q):
        try:
            answer = {**(what(q) or {}), "ok": True}
        except Exception as error:
            answer = failure(error)
        if q.get("n") is not None and (answers or not answer["ok"]):
            say({**answer, "n": q["n"]})
    jobs[name] = lambda q: where(lambda: job(q))


def failure(error):
    """What went wrong, in words that help. Anything unexpected is also logged; typed text never is."""
    if not isinstance(error, Refused):
        log("".join(traceback_of(error)))
        error = Refused("failed", f"The screen helper could not do it: {type(error).__name__}: {str(error)[:200]}")
    return {"ok": False, "kind": error.kind, "error": error.text, "fix": error.fix}


def traceback_of(error):
    import traceback
    return traceback.format_exception(type(error), error, error.__traceback__)


def begin(q):
    import act
    import bus
    import desk
    import see
    import shop
    import watch
    act.show, pid = bool(q.get("show")), int(q.get("pid") or 0)
    desk.avoid(q.get("avoid") or ())
    if desk.words and "look" in working:
        see.follow()
    if working:
        if str(q.get("terminal") or "").isdigit():
            desk.own = int(q["terminal"])
        desk.terminal(pid)
    watch.on = True
    if begun.is_set():
        return
    begun.set()
    threading.Thread(target=outlive, args=(pid,), daemon=True).start()
    threading.Thread(target=shop.apps, daemon=True).start()        # so that the first question for programs is answered at once
    if "look" in working and not bus.switched_on():
        bus.switched_on(True)       # it stays on, because browsers only look at this when they start, and the next one may start before us


def outlive(pid):
    """Ends together with the program that started us, also when something else still holds our end of the line."""
    try:
        gone = os.pidfd_open(pid)
    except (OSError, AttributeError):
        return
    select.select([gone], [], [])
    end()


def end(*_):
    """Lets go of everything. Drawings disappear with their process, which ends when nobody talks to it."""
    try:
        import act
        act.stop()
    except Exception as error:
        log(f"at the end: {error!r}")
    os._exit(0)


def take(line, why=""):
    """Does one request. `why` is the reason why there are none."""
    try:
        q = json.loads(line)
        if not isinstance(q, dict):
            raise ValueError
    except ValueError:
        found = re.search(rb'"n"\s*:\s*(\d+)', line)
        say({**failure(Refused("unsupported", "This request is no valid JSON.")), "n": int(found[1]) if found else None})
        return
    what = str(q.get("do") or "")
    if what in jobs:
        jobs[what](q)
    elif what not in ("stop", "go", "cut"):
        say({**failure(Refused("unsupported", why or f"There is no request “{what}”.")), "n": q.get("n")})


def parts():
    """Starts everything that this desktop allows. For each part why it does not work, or ""."""
    import act
    import board
    import look
    import watch
    ways, told = {"look": look.start, "act": act.start, "draw": board.start, "watch": watch.start}, {}
    kind = os.environ.get("XDG_SESSION_TYPE", "")
    if kind == "wayland" or kind != "x11" and os.environ.get("WAYLAND_DISPLAY"):
        return dict.fromkeys(ways, WAYLAND)     # the drawing process still paints pictures and shows a call: it starts with the first of them

    def run(name):
        try:
            told[name] = ways[name]()
        except Exception as error:
            told[name] = failure(error)["error"]
    threads = [threading.Thread(target=run, args=(name,), daemon=True) for name in ways]
    for thread in threads:
        thread.start()
    until = time.monotonic() + 8
    for thread in threads:
        thread.join(max(0, until - time.monotonic()))
    return {name: told.get(name, f"The system did not answer while “{name}” was started.") for name in ways}


def refused(why):
    def tell(_):
        raise Refused("unsupported", why)
    return tell


def main():
    # What the programs that are started here write must not get between our answers, and they must not read our requests.
    base.output.append(os.fdopen(os.dup(1), "wb"))
    requests, nothing = os.fdopen(os.dup(0), "rb"), os.open(os.devnull, os.O_RDWR)
    os.dup2(nothing, 0)
    os.dup2(nothing, 1)
    try:
        os.setsid()         # closing the terminal must not end us before we have let go of every key
    except OSError:
        pass
    signal.signal(signal.SIGTERM, end)
    base.add_folders()
    serve(requests)
    end()


def serve(requests):
    """Says what can be done on this desktop, and then does what it is asked for."""
    hello = {"event": "hello", "protocol": 1, "system": "linux"}
    try:
        import act
        import board
        import camera
        import desk
        import look
        import play
        import see
        import shop
        import watch
    except (ImportError, ValueError) as error:
        log(f"missing: {error}")
        say({**hello, "able": [], "notes": [MISSING]})
        for line in requests:
            take(line, MISSING)
        return
    board.end = end
    why = parts()
    working.extend(name for name in why if not why[name])
    at_once, eyes, hand, shopping, drawing = lambda job: job(), lane(), lane(), lane(), lane()
    allowed = lambda what: lambda q: (act.check(), what(q))[1]

    def pressing(what):
        """A window that has stepped aside for our press takes those of the owner again as soon as we are done."""
        def job(q):
            try:
                return what(q)
            finally:
                board.return_()
        return job
    # The owner may be typing in another program right now, and those keys are not meant for a question.
    question = lambda q: board.send({**q, "idle": watch.idle()["seconds"]})
    listen = lambda q: (desk.no_terminal(), board.send(q))[1]
    for part, where, table in (
            ("", at_once, {"stop": lambda q: (act.stop(), see.halt())[0], "go": lambda q: act.go(), "cut": lambda q: (play.cut(), see.halt())[0],
                           "begin": begin,
                           "idle": lambda q: {**watch.idle(), "acted": watch.acted(), "pointer": watch.pointer() if "look" in working else None},
                           "mine": desk.mine if "look" in working else lambda q: {"window": ""}}),
            ("", shopping, {"apps": shop.apps}),
            ("look", at_once, {"screens": desk.screens}),
            ("look", eyes, {"look": look.look, "settle": look.settle, "reread": look.reread, "under": look.under, "text": look.text,
                            "snap": camera.snap, "differ": camera.compare, "shot": see.shot, "spot": see.spot, "stir": see.stir}),
            ("act", hand, {"press": pressing(act.press), "put": pressing(act.put), "scroll": pressing(act.scroll), "drag": pressing(act.drag),
                           "stroke": pressing(act.stroke), "hover": act.hover, "play": pressing(play.events), "release": play.release,
                           "type": act.type_, "keys": act.keys, "bring": act.bring, "shut": act.shut, "arrange": act.arrange}),
            # Only on Windows until now: “able” does not name it, so nobody asks.
            ("", eyes, dict.fromkeys(("behind look", "behind spot", "behind act"), refused("Windows cannot be used from behind here."))),
            ("", hand, {"open": allowed(shop.open_program), "openfile": allowed(shop.open_file)}),
            ("draw", drawing, {**dict.fromkeys(("draw", "wipe", "bar", "unask", "answer"), board.send), "listen": listen, "question": question}),
            # The window of a call lies over nothing that others need, so it also opens where nothing may be drawn over the screen.
            ("", drawing, {**dict.fromkeys(("measure", "paint", *CALL), board.send), "call": listen})):
        for name, what in table.items():
            on(where, name, refused(why[part]) if why.get(part) else what, where is not drawing)
    watching = jobs["stir"]
    jobs["stir"] = lambda q: watching({**q, "halts": see.halts})        # as it is when the request comes in, not when its turn comes
    say({**hello, "able": working, "notes": list(dict.fromkeys(filter(None, why.values())))})
    for line in requests:
        if line.strip():
            take(line)


if __name__ == "__main__":
    main()

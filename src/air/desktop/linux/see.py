"""The bare eyes: a whole monitor with every window on it, what lies at a place, and whether anything stirs. See core/kinds.py and desktop/port.py.
What is told is what the system says; nothing here judges."""
import base64
import queue
import threading
import time

import cairo

import board
from base import EMPTY, Refused, join, left_over, log, meet
import bus
import camera
import desk
import look
from squares import Squares
from x11 import here

CALM, FADING, PATIENCE = 0.4, 0.5, 1.5      # seconds: nothing private may have moved for so long; windows fade so long; so long is that waited for
PACE, LIMIT, LONG = 0.045, 0.6, 2.6         # seconds: from one copy to the next; for one question about a control; when its window was slow before
REST = 5.0                                  # seconds until a window that never answers is waited for again
NOTHING = 128                               # the grey of what is painted over
MOVING = "A window that is left alone was moving, so there is no picture. Take another one in a moment."
LEFT_ALONE = "What is left alone is painted over in grey."
UNDER = "What lies under our own window cannot be seen on this computer, so it is grey there."
# The names that themes give the shapes of the pointer.
SHAPES = {name: shape for shape, names in {
    "arrow": "left_ptr default arrow top_left_arrow", "text": "xterm text ibeam vertical-text", "hand": "hand1 hand2 hand pointer pointing_hand",
    "cross": "crosshair cross tcross cell", "move": "fleur move all-scroll grab grabbing size_all openhand closedhand",
    "wait": "watch wait progress left_ptr_watch half-busy", "no": "not-allowed crossed_circle no-drop forbidden circle",
    "help": "help question_arrow whats_this",
    "resize ↔": "sb_h_double_arrow ew-resize col-resize e-resize w-resize left_side right_side size_hor split_h",
    "resize ↕": "sb_v_double_arrow ns-resize row-resize n-resize s-resize top_side bottom_side size_ver split_v",
    "resize ⤡": "nwse-resize nw-resize se-resize top_left_corner bottom_right_corner size_fdiag bd_double_arrow",
    "resize ⤢": "nesw-resize ne-resize sw-resize top_right_corner bottom_left_corner size_bdiag fd_double_arrow"}.items() for name in names.split()}

halts = 0       # how often a watching of the screen was ended


def halt():
    """Ends a watching that runs. Called on the thread that reads the requests."""
    global halts
    halts += 1


# What moves -------------------------------------------------------------------------------------------------------------------

class Moves:
    """When windows last came, went or moved. Needed only while something must be left alone: a window that closes fades for a moment in which no list
    has it any more, and one that opens lets through what is behind it."""
    thread, when, secret, last = None, {}, set(), -60.0


def follow():
    if not Moves.thread or not Moves.thread.is_alive():
        Moves.thread = threading.Thread(target=_follow, daemon=True, name="moves")
        Moves.thread.start()


def _follow():
    try:
        for kind, window in here().moves():
            note(kind, window)
    except Exception as error:
        log(f"the moves of windows: {error!r}")


def note(kind, window):
    """17: destroyed, 18: hidden, 19: shown, 22: moved."""
    now = time.monotonic()
    if window in Moves.secret or kind == 19 and any(desk.is_private(one) for one in (window, *here()._tree(window)[1])):
        Moves.secret.add(window)
        Moves.last = now
    if kind == 17:
        Moves.when.pop(window, None)
        Moves.secret.discard(window)
    else:
        Moves.when[window] = now


def listed():
    """desk.panes(), and what in it is private is known from now on."""
    panes = desk.panes()
    private = {pane.top for pane in panes if pane.private}
    # A page that is not private any more may be seen for a moment after its new title.
    changed = private - Moves.secret | {pane.top for pane in panes if not pane.private} & Moves.secret
    for top in changed:
        (Moves.secret.add if top in private else Moves.secret.discard)(top)
    if changed:
        Moves.last = time.monotonic()
    return panes


# A picture --------------------------------------------------------------------------------------------------------------------

def monitor_of(monitors, box):
    """The number of the monitor that shows most of a box, or of the main one."""
    share = [(part[2] * part[3], main) for part, main in ((meet(one, box), main) for one, main in monitors)]
    return share.index(max(share))


def shot(q):
    monitors, longest = here().monitors(), int(1280 if q.get("longest") is None else q["longest"])
    panes, part = listed(), tuple(int(v) for v in q["box"]) if q.get("box") else None
    front = desk.keyboard(panes)
    if part or q.get("screen") is None:
        screen = monitor_of(monitors, part or next((pane.box for pane in panes if pane.window == front), EMPTY))
    else:
        screen = int(q["screen"])
    if not 0 <= screen < len(monitors):
        raise Refused("gone", "There is no such screen any more.")
    area = meet(part, monitors[screen][0]) if part else monitors[screen][0]
    if area == EMPTY:
        raise Refused("gone", "This place is not on the screen.")
    answer, began = {"area": list(area), "screen": screen}, time.monotonic()
    while longest > 0:
        moved, calm = Moves.last, time.monotonic() - Moves.last if desk.words else CALM
        if calm >= CALM:
            made = taken(area, panes, longest, bool(part), q.get("pointer") is not False)
            # Only now, after all that takes time: a page changes a little before the title that tells what it is.
            after = listed()
            same = Moves.last == moved and hides(panes, area) == hides(after, area)
            # One of ours that moved meanwhile may be in the picture. This is no secret: when it keeps moving, the picture is taken as it is.
            quiet = [pane.box for pane in panes if pane.kind == "ours"] == [pane.box for pane in after if pane.kind == "ours"] \
                or time.monotonic() - began > PATIENCE / 2
            panes = after
            if same and quiet:
                answer.update(made)
                break
        else:
            time.sleep(max(0.005, min(0.1, CALM - calm)))
            panes = listed()
        if time.monotonic() - began > PATIENCE:
            answer["why"] = MOVING
            break
    front = desk.keyboard(panes)
    answer.update(panes=[pane.told(front) for pane in panes], front=str(front or ""))
    if "pointer" not in answer:
        place, shape, _ = pointer()
        answer.update(pointer=list(place), cursor=shape)
    return answer


def hides(panes, area):
    """Where something is painted over, and what lies above that. When this is the same before and after a picture, it was so in between."""
    return [(pane.box, [part for above in panes[:i] for part in above.solid if meet(part, pane.box) != EMPTY])
            for i, pane in enumerate(panes) if pane.private and not pane.away and meet(pane.box, area) != EMPTY]


def taken(area, panes, longest, closer, with_pointer):
    """A picture and all that belongs to it. A whole monitor is what the next watching compares with."""
    d, why = here(), []
    ours = [part for part in (meet(pane.box, area) for pane in panes if pane.kind == "ours") if part != EMPTY]
    found = d.picture(d.root, area)
    if found and not closer:
        remember(area, bytes(found[0]), ours)
    hidden = behind(found[0], area, ours, panes) if found and ours else []
    if hidden and d.composited():
        with board.hidden():
            found, hidden = d.picture(d.root, area), []
    if not found:
        return {"why": "The screen gives no picture."}
    pixels, _, width, height = found
    secret = False
    for i, pane in enumerate(panes):
        if pane.private and not pane.away:
            above = [part for one in panes[:i] if settled(one.top) for part in one.solid]
            for part in left_over(meet(pane.box, area), above):
                secret = True
                paint(pixels, area, part)
    # Without a compositor our window cannot be made invisible for a moment.
    for part in hidden:
        paint(pixels, area, part)
    why += [LEFT_ALONE] * secret + [UNDER] * bool(hidden)
    factor = min(longest / max(width, height), 4 if closer else 1)
    size = max(1, round(width * factor)), max(1, round(height * factor))
    small = camera.smaller(camera.surface((pixels, False, width, height)), *size)
    place, shape, own = pointer()
    if with_pointer and own and meet((*place, 1, 1), area) != EMPTY:
        point(small, own, ((place[0] - area[0] + 0.5) * factor, (place[1] - area[1] + 0.5) * factor), factor)
    return {"picture": base64.b64encode(camera.jpeg(small, 90)).decode(), "size": list(size), "pointer": list(place), "cursor": shape,
            "why": " ".join(why)}


def settled(window):
    return time.monotonic() - Moves.when.get(window, -60.0) > FADING


def paint(pixels, area, box):
    """One flat grey over a part of a picture of `area`."""
    x, y, w, h = box
    line = bytes((NOTHING, NOTHING, NOTHING, 255)) * w
    for row in range(y - area[1], y - area[1] + h):
        start = 4 * (row * area[2] + x - area[0])
        pixels[start:start + len(line)] = line


def behind(pixels, area, ours, panes):
    """Puts into a picture what lies behind our own windows. Returns the parts of which nobody can say it."""
    d = here()
    others = [pane for pane in panes if pane.kind != "ours" and not pane.away and pane.solid]
    if d.composited() and any(left_over(box, [part for pane in others for part in pane.solid]) for box in ours):
        return ours                 # they are hidden for a moment anyway
    contents, unknown = {}, []
    for box in ours:
        rest = [box]                # from the highest window to the lowest, each where nothing above it covers it
        for pane in others:
            shown = [part for one in pane.solid for piece in rest if (part := meet(one, piece)) != EMPTY]
            if not shown:
                continue
            if pane.top not in contents:
                contents[pane.top] = d.contents(pane.top), d.box(pane.top)
            found, (left, top, _, _) = contents[pane.top]
            own, _, width, height = found or (b"", False, 0, 0)
            for x, y, w, h in shown:
                if x < left or y < top or x + w > left + width or y + h > top + height:
                    unknown.append((x, y, w, h))        # it is closed, or has just changed its size
                    continue
                for row in range(y, y + h):
                    start, from_ = 4 * ((row - area[1]) * area[2] + x - area[0]), 4 * ((row - top) * width + x - left)
                    pixels[start:start + 4 * w] = own[from_:from_ + 4 * w]
            rest = [piece for one in rest for piece in left_over(one, pane.solid)]
        unknown += rest
    return unknown


# The pointer -------------------------------------------------------------------------------------------------------------------

def pointer():
    """(where it is, the name of its shape, what it looks like or None)"""
    d = here()
    own = d.cursor()
    if not own:
        return d.pointer()[:2], "", None
    x, y, _, (width, height), pixels, name = own
    if width * height < 2 or not any(pixels[3::4]):
        return (x, y), "hidden", None
    return (x, y), SHAPES.get(name, ""), own


def point(small, own, tip, factor):
    """Draws the pointer at its place in the small picture, large enough to be found there."""
    _, _, (across, down), (width, height), pixels, _ = own
    grown = max(factor, 24 / height)
    pen = cairo.Context(small)
    pen.translate(tip[0] - (across + 0.5) * grown, tip[1] - (down + 0.5) * grown)
    pen.scale(grown, grown)
    pen.set_source_surface(cairo.ImageSurface.create_for_data(bytearray(pixels), cairo.FORMAT_ARGB32, width, height, 4 * width))
    pen.paint()
    small.flush()


# What lies at a place ------------------------------------------------------------------------------------------------------------

questions, slow = queue.Queue(), {}         # for the one thread that asks programs; the question that each window did not answer in time
asking = threading.Event()                  # it is still busy with the last question


class Question:
    """`late`: nobody knows what is there."""

    def __init__(self, pane, place):
        self.pane, self.place, self.found, self.late, self.done = pane, place, None, True, threading.Event()
        self.began, self.turns = time.monotonic(), 0


def spot(q):
    """Which window and which control lie there. Without a place: which have the keyboard."""
    place = (int(q["x"]), int(q["y"])) if q.get("x") is not None else None
    pane = front = None
    late = False
    for _ in range(3):
        panes = listed()
        front = desk.keyboard(panes)
        window = desk.at(*place) if place else front
        pane, late = next((one for one in panes if window and one.window == window), None), False
        if not pane or pane.private or pane.kind in ("ours", "terminal"):
            break
        found, late = control(pane, place)
        # The window may have become private, or another one, while its program was asked.
        if desk.is_private(window) or (desk.at(*place) if place else desk.keyboard()) != window:
            late = True
            continue
        return {"pane": pane.told(front), "element": found and found.told(), "late": late}
    return {"pane": pane and pane.told(front), "element": None, "late": late}


def control(pane, place):
    """(what the program itself says is there, or None; whether it did not say so in time, so that nobody knows). Whoever asks again waits until the
    question before has ended, and then the window has more time: it may have changed since, so its old answer is not used."""
    old = slow.get(pane.window)
    if old and not old.done.is_set():
        old.turns += 1
        if old.turns > 2 and time.monotonic() - old.began < REST or not old.done.wait(LONG):
            return None, True
    for one in list(slow.values()):         # one is asked after the other
        if not one.done.is_set() and not one.done.wait(LIMIT):
            return None, True
    if not any(thread.name == "asking" for thread in threading.enumerate()):
        threading.Thread(target=_answer, daemon=True, name="asking").start()
    question = Question(pane, place)
    questions.put(question)
    if question.done.wait(LONG if old else LIMIT):
        return question.found, question.late
    slow[pane.window] = question
    return None, True


def _answer():
    while True:
        question = questions.get()
        asking.set()
        try:
            question.found, question.late = asked(question.pane, question.place)
        except Exception as error:
            log(f"a question about a control: {error!r}")
        asking.clear()
        question.done.set()


def asked(pane, place):
    """(the control, whether the program was too slow to say so)"""
    windows = desk.every()
    # A menu is described by the program whose window has the keyboard.
    number = pane.owner if pane.kind == "menu" and pane.owner else pane.window
    window = next((w for w in windows if w.id == number), None)
    if not window:
        window = desk.any_window(number)
        windows = [window, *windows]
    if window.private:
        return None, False
    if not bus.replies(window.pid, LIMIT / 2):
        return None, True
    things, _, cut = look.controls(window, desk.popups(window.id), windows)
    found = look.smallest(things, *place) if place else next((thing for thing in things if "focused" in thing.states), None)
    # When the time was not enough for all of it, a button may lie on the text that was found.
    return found, cut and (not found or found.role in ("text", "group"))


# Whether something stirs -----------------------------------------------------------------------------------------------------------

class Known:
    """The monitor as it was at the newest of the last picture and the last watching: its place, its pixels, where our windows were, and the windows
    on the other monitors."""
    area, pixels, ours, elsewhere, when, squares = None, None, [], {}, 0.0, None


def remember(area, pixels, ours, others=None):
    Known.area, Known.pixels, Known.ours, Known.when = area, pixels, ours, time.monotonic()
    Known.elsewhere = elsewhere(area) if others is None else others


def elsewhere(area):
    """The windows that lie somewhere else than on this monitor."""
    d = here()
    if len(d.monitors()) < 2:
        return {}
    return {top: d.box(top) for top in d.every() if d.shown(top) and not desk.is_ours(top) and meet(d.box(top), area) == EMPTY}


def is_busy(window):
    """Whether the program with the keyboard is still at work with something."""
    own = here().cursor()
    return bool(own and SHAPES.get(own[5]) == "wait") or bool(window) and not bus.replies(here().number(window, "_NET_WM_PID"), 0.1)


def stir(q):
    """Watches the screen until it has changed and come to rest. See desktop/port.py."""
    d, change = here(), float(q.get("change") or 0)
    least, most = float(0.25 if q.get("still") is None else q["still"]), float(3 if q.get("most") is None else q["most"])
    monitors, front = [box for box, _ in d.monitors()], desk.active()
    if Known.area not in monitors:
        Known.area = monitors[monitor_of(d.monitors(), desk.frame_box(front) if front else EMPTY)]
        Known.pixels = None
    area = Known.area
    part = meet(tuple(int(v) for v in q["box"]), area) if q.get("box") else area
    if not Known.squares or Known.squares.area != area:
        Known.squares = Squares(area, d.scale())
    squares, nobody, start, moved, there = Known.squares, Known.pixels is None, True, EMPTY, []      # there: on the other monitors
    began = copied = time.monotonic()
    squares.begin(began - Known.when)
    busy = 0.0 if nobody else -1000.0
    while True:
        now = time.monotonic()
        ours = mine()
        found = d.picture(d.root, area)
        if not found:
            raise Refused("failed", "The screen gives no picture.")
        ours += mine()              # one of them may have moved while the picture was taken
        others, passed, fresh = elsewhere(area), now - began, bytes(found[0])
        if Known.pixels is not None:
            squares.add(Known.pixels, fresh, passed, 0 if start else now - copied, part, Known.ours + ours)
        if not nobody or not start:
            for top, box in set(others.items()) ^ set(Known.elsewhere.items()):
                moved, busy = join([moved, box]), passed
                there.append(box)
        remember(area, fresh, ours, others)
        copied, start, front = now, False, desk.active()
        if is_busy(front):
            busy = passed
        here_, last = squares.box(False), squares.when()
        changed = nobody or moved != EMPTY or here_ != EMPTY
        small = moved == EMPTY and last > -1 and squares.is_small()
        rests = passed - max(busy, last) >= (2 * least if small else least)
        if passed >= most or rests and (changed or passed >= change):
            break
        if q.get("halts", halts) != halts or passed >= least and front and squares.fills(desk.frame_box(front)):
            rests = False
            break
        took = time.monotonic() - now           # at most half of the time goes into copying
        time.sleep(max(0.001, PACE - took, min(took, 0.2)))
    moving = squares.box(True)
    film = moving != EMPTY and bool(front) and squares.fills(desk.frame_box(front))
    around = join([squares.box(False), moved, moving if film else EMPTY])
    parts = [*squares.parts(), *list(dict.fromkeys(there))[:30], *[moving] * film]
    return {"changed": nobody or around != EMPTY, "still": rests and not film, "took": time.monotonic() - began,
            "box": list(around) if around != EMPTY else None, "parts": [list(part) for part in parts],
            "restless": list(moving) if moving != EMPTY else None}


def mine():
    """The boxes of our own windows, with the frames that the window manager may have put around them."""
    d = here()
    return [d.box(top) for top in d.every() if d.shown(top) and (desk.is_ours(top) or any(desk.is_ours(kid) for kid in d._tree(top)[1]))]

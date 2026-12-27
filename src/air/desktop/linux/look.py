"""One look at the screen: the windows, the controls of the front one, and its picture. And questions about one control."""
import time

import bus
import camera
import desk
import read
from base import EMPTY, Refused, clean, inside, meet, short
from x11 import here

LIMIT = 2.5             # seconds, the longest that the controls of one look may take
known = {}              # key: (Thing, Places, where its window was)
frames = {}             # window: Places, for controls that are asked for by their place
last, page = [], None   # the things of the last look; the page or document that the front window is about


def start():
    """"" when the screen can be read, or why not."""
    here()
    try:
        bus.programs()
    except bus.GLib.Error as error:
        return f"The controls of programs cannot be read: the accessibility service does not answer ({error.message})."
    return ""


def look(q):
    global last, page
    windows = desk.every()
    first = front = desk.front_of(windows)
    if q.get("window"):         # this one is looked at, whether or not it is in front
        front = next((w for w in windows if str(w.id) == str(q["window"])), None)
        if not front:
            raise Refused("gone", "This window is not open any more.")
    popups = desk.popups(front.id) if front else []
    found, cut, stuck = [], False, ""
    limit = int(q.get("limit") or 300)
    readable = bool(front and not front.private)
    if readable and limit > 1:
        if bus.replies(front.pid, 0.7):
            found, page, cut = controls(front, popups, windows)
        else:
            stuck, page = front.title, None
        last = found
    elif readable:
        cut = True          # only the windows were asked for
    else:
        last, page = [], None
    answer = {"windows": [w.told(w is first) for w in sorted(windows, key=lambda w: w is not first)],
              "elements": [thing.told() for thing in found[:limit]], "cut": cut or len(found) > limit, "stuck": stuck}
    camera.add(answer, front, popups, windows, int(q.get("picture") or 0), bool(q.get("whole")), q.get("part"))
    return answer


def controls(front, popups, windows):
    """(the things of the front window with all that belongs to it, the page it is about, whether the time was not enough)"""
    until, late = time.monotonic() + LIMIT, False
    reader = read.Reader(here().scale())
    if len(known) > 5000:
        known.clear()

    def tree(window):
        """A window as its program describes it, and how it counts places."""
        nonlocal late
        title = desk.title_of(window.id)
        frame = describe(window, title)
        if not frame or time.monotonic() > until:
            late = late or bool(frame)
            return None
        frames[window.id] = frame.places
        visit = bus.Visit(frame.places, max(0.2, until - time.monotonic()), boxes if frame.places.kind == bus.WINDOW else ())
        root = visit.read(frame.node)
        late = late or visit.late
        if root and frame.places.kind == bus.WINDOW:
            read.uncover(root, title, camera.drawn(window))
        return root
    # Menus that are windows of their own come first. Those that belong to an open entry are found inside the front window.
    boxes = [here().box(popup) for popup in popups]
    for node, places in bus.menus_of(front.pid, boxes) if popups else ():
        visit = bus.Visit(places, max(0.2, until - time.monotonic()))
        root = visit.read(node)
        late = late or visit.late
        reader.read(root, front.id, root.box, root.name, clean(root.name), True)
    root = tree(front)
    if root:
        reader.read(root, front.id, front.box, front.title, plain=camera.bare(front))
    for window in desk.behind(front, windows):
        beside = tree(window)
        if beside:
            reader.read(beside, window.id, window.box, window.title, window.title, False, front.box)
    things = reader.things()
    where = {window.id: window.box for window in windows}
    for thing in things:
        known[thing.key] = thing, frames.get(thing.window) or bus.Places(), where[thing.window]
    return things, page_of(root, things), late


def describe(window, title):
    d = here()
    return bus.frame_of(window.id, title, window.pid, d.box(window.id), window.box, d.box(window.frame), desk.now() == window.id)


def page_of(root, things):
    """What the whole window is about: the largest page in it, or a text box that fills it."""
    pages = [node for node in root.every() if node.kind in read.PAGES] if root else []
    if pages:
        return max(pages, key=lambda node: node.box[2] * node.box[3])
    return next((thing.node for thing in things if thing.role == "document"), None)


# One control -------------------------------------------------------------------------------------------------------------------

def reread(q):
    now = again(str(q.get("key") or ""))
    return {"element": now and now.told()}


def get(key):
    """The control of a key as it is right now."""
    now = again(key)
    if not now:
        raise Refused("gone", "This control is not there any more.")
    return now


def again(key):
    """None when it is gone or out of sight."""
    if key not in known:
        return None
    old, places, before = known[key]
    frame = desk.frame_box(old.window)
    if places.kind == bus.WINDOW:           # its places count from the corner of the window, which may have moved
        places = bus.Places(places.kind, places.factor, places.left + frame[0] - before[0], places.top + frame[1] - before[1])
    node = bus.again(old.node, places)
    clip = old.clip if old.clip == read.ANYWHERE or frame == before else frame
    box = meet(node.box, clip) if node and read.shows(node) else EMPTY
    if box[2] < 3 or box[3] < 3:
        return None
    now = read.Thing(key, old.role, box, node, place=old.place, window=old.window, clip=clip, given=old.given)
    read.fill(now)
    if old.role == "cell" and read.is_filled_in(node):
        now.name, now.value = old.name, short(read.content(node), 400)
    elif old.role == "cell":
        now.name = short(read.content(node), 1000) or old.name
    elif node.kind == "table cell" and old.role in ("list item", "tree item"):
        now.name, now.value = short(read.content(node), 200), old.value         # the cells beside it are not asked again
    elif old.given and (old.role != "text" or node.name == old.node.name):
        now.name = old.name
    known[key] = now, places, frame
    return now


def text(q):
    """The whole text of a control, also what is out of view. Without a control: of the page or document that the window of the last look is about.
    `missing` says what of it lies beyond the limit: the end, or in a terminal the start."""
    most, key = int(q.get("limit") or 40000), str(q.get("key") or "")
    thing = get(key) if key else None
    node = (thing.edit or thing.node) if thing else page
    if not node or thing and thing.role == "password":
        return {"text": "", "missing": ""}
    whole, end = bus.whole(node, most + 1), node.kind == "terminal"
    if end:
        whole = whole.rstrip()          # the newest is above all the lines that nothing was written into yet
    cut = len(whole) > most
    whole = whole[-most:] if cut and end else whole[:most]
    return {"text": whole.replace("\r\n", "\n").replace("\r", "\n").replace("\ufffc", "").replace("\u200b", "").rstrip("\0"),
            "missing": "" if not cut else "start" if end else "end"}


def under(q):
    thing = at(int(q.get("x") or 0), int(q.get("y") or 0))
    return {"element": thing and thing.told()}


def at(x, y):
    """The control at a place. Where our own terminal or a drawing lies above it, the last look knows what is behind."""
    windows = desk.every()
    window, front = desk.at_place(x, y, windows), desk.front_of(windows)
    if window is None or window == -1 or getattr(window, "own", False):
        return smallest(last, x, y)
    if isinstance(window, int):         # a menu
        window = front
    if not window or window.private:
        raise desk.left_alone() if window else Refused("gone", "This place is not on the screen.")
    return smallest(controls(window, desk.popups(window.id) if window is front else [], windows)[0], x, y)


def smallest(things, x, y):
    """Of all that lies there, what is most special: no text when there is something else."""
    there = [thing for thing in things if inside((x, y), thing.box)]
    return min(there, key=lambda t: (t.role in ("text", "group"), t.box[2] * t.box[3]), default=None)


# Waiting -------------------------------------------------------------------------------------------------------------------------

def settle(q):
    """Until the front window has stopped changing."""
    least, most = float(q.get("least") or 0.1), float(q.get("most") or 2)
    start = time.monotonic()
    quiet = start               # when it last changed
    before = camera.glance()
    while True:
        time.sleep(0.04)
        now = camera.glance()
        if now[0] != before[0] or camera.differ(before[1], now[1]) or now[0] and not bus.replies(here().number(now[0], "_NET_WM_PID"), 0.1):
            quiet = time.monotonic()
        before, moment = now, time.monotonic()
        if moment - quiet >= least and moment - start >= least:
            return {"still": True}
        if moment - start >= most:
            return {"still": False}

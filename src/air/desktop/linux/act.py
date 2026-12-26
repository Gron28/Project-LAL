"""Acting: pressing, filling, typing, scrolling, dragging, drawing, and moving windows."""
from collections import deque
import math
import re
import threading
import time

import board
import bus
import camera
import desk
from base import Refused, figure, flat, inside, meet, middle, short
from keys import MEDIA, Layout, parts, pieces, portions
import look
import read
import watch
from x11 import Display, I, Locks, W, here, x

BUTTONS = {"left": 1, "middle": 2, "right": 3}
WHEEL = {"up": 4, "down": 5, "left": 6, "right": 7}
# What the actions are called that do the same as a press, best first.
PRESSES = ("click", "clicked", "press", "activate", "jump", "toggle", "check", "uncheck", "select", "switch", "dodefault", "do default", "open",
           "expand or contract")
OPENS = ("press", "click", "open", "close", "showmenu", "show menu", "popup", "expand", "collapse", *PRESSES)
stopped, holding, held = threading.Event(), threading.RLock(), []       # held: what lets go of every key and button that is down
grip = None             # where a drag of `play` began, while its button is down
show = False            # whether to mark the places that are pressed
TWICE, NEAR = 0.45, 6   # two presses within this time and distance are a double press for the programs
STRIDE, PACE = 8, 0.00075       # pixels that the pointer goes at once when it draws, and seconds for one pixel
pressed = 0, 0, 0       # where the left button went down last, and when


def start():
    """"" when the pointer and the keyboard can be used, or why not."""
    return "" if x.XTestQueryExtension(here().at, I(), I(), I(), I()) else "The pointer and the keyboard cannot be used: this X server has no XTEST."


# Stopping --------------------------------------------------------------------------------------------------------------------

def stop():
    stopped.set()
    let_go()


def go():
    stopped.clear()


def check():
    if stopped.is_set():
        raise Refused("stopped", "The work was stopped.")


def rest(seconds):
    if stopped.wait(seconds):
        check()


def let_go():
    global grip
    with holding:
        if held:
            d = here()
            if grip:            # a drag that ends before its time goes back, or it would drop a file on whatever lies under it now
                d.move(*grip)
                d.flush()
                time.sleep(0.02)
            grip = None
            for kind, code in reversed(held):
                (d.key if kind == "key" else d.button)(code, False)
            held.clear()
            d.failed()


def down(kind, code):
    with holding:
        check()
        held.append((kind, code))
        (here().key if kind == "key" else here().button)(code, True)
        here().flush()


def strike(codes):
    """Presses keys together: each stays down until the last one is."""
    try:
        for code in codes:
            down("key", code)
    finally:
        let_go()


# The window an action is meant for ---------------------------------------------------------------------------------------------

def number(q, name="window"):
    text = str(q.get(name) or "")
    return int(text) if text.isdigit() else 0


def allowed(window):
    if not here().about(window):
        raise Refused("gone", "This window is closed.")
    if desk.is_private(window):
        raise desk.left_alone()


def ready(q):
    """Makes sure that what follows reaches the right window. Behind our own terminal or a panel it is brought to the front."""
    check()
    window = number(q)
    if not window:
        front = desk.front_of(desk.every())
        if not front:
            raise Refused("gone", "No window is open.")
        window = front.id
    allowed(window)
    now = desk.active()
    if desk.belongs(now, window):
        return window
    if now != desk.own and not desk.is_nobodys(now) and not desk.belongs(window, now):
        raise moved(now)
    if not to_front(window):
        raise Refused("moved", "The window did not come to the front.")
    return window


def moved(now):
    title = "" if desk.is_private(now) else short(desk.name_of(now), 60)
    return Refused("moved", f"“{title}” came to the front." if title else "Another window came to the front.")


def to_front(window):
    d = here()
    for _ in range(4):
        d.send(window, "_NET_ACTIVE_WINDOW", 2, d.now(), 0)
        for _ in range(12):
            if desk.belongs(desk.active(), window):
                return True
            time.sleep(0.02)
    return False


def bring(q):
    window = number(q)
    if window != desk.own:
        check()
        allowed(window)
    return {"front": bool(window) and to_front(window)}


def shut(q):
    window = number(q)
    check()
    allowed(window)
    if any(desk.modal(dialog.id) for dialog in desk.dialogs(window, desk.every())):
        raise Refused("blocked", "A question of this program is open in front of it.", "Answer it first.")
    here().send(window, "_NET_CLOSE_WINDOW", here().now(), 2)


def arrange(q):
    window, how, d = number(q), str(q.get("how") or ""), here()
    check()
    allowed(window)
    if how not in ("maximize", "minimize", "restore"):
        raise Refused("unsupported", f"A window cannot be arranged as “{how}”.")
    if how == "minimize":
        x.XIconifyWindow(d.at, window, 0)
        d.failed()
        return
    away = d.says(window, "_NET_WM_STATE", "_NET_WM_STATE_HIDDEN")
    if away:
        d.send(window, "_NET_ACTIVE_WINDOW", 2, d.now(), 0)
    if how == "maximize" or not away:
        d.send(window, "_NET_WM_STATE", int(how == "maximize"), d.atom("_NET_WM_STATE_MAXIMIZED_VERT"), d.atom("_NET_WM_STATE_MAXIMIZED_HORZ"), 2)


# Pressing ----------------------------------------------------------------------------------------------------------------------

def press(q):
    window, way, button = ready(q), str(q.get("way") or ""), str(q.get("button") or "left")
    times = max(1, int(q.get("times") or 1))
    if q.get("key") is None:
        click((int(q.get("x") or 0), int(q.get("y") or 0)), window, button, times)
        return {"how": "pointer"}
    thing = usable(q)
    if way == "message":
        raise Refused("unsupported", "This control does not take messages.")
    if show:
        board.mark(*middle(thing.box))
    if way == "" and button == "left" and times == 1 and not by_hand(thing, window) and ask_for(thing):
        return {"how": "control"}
    click(middle(thing.box), window, button, times)
    return {"how": "pointer"}


def by_hand(thing, window):
    """Whether the pointer is better than asking, because a press may open a dialog and the program would be deaf until that is closed."""
    if thing.role not in ("button", "check box", "radio button", "link", "menu item") or thing.node.kind == "menu" or not bus.holds_on(thing.node):
        return False
    try:
        clear(middle(thing.box), window)
        return True
    except Refused:
        return False        # nothing but a question reaches it


def usable(q):
    thing = look.get(str(q["key"]))
    if "disabled" in thing.states:
        raise Refused("failed", f"“{thing.name}” is switched off at the moment.")
    if any(desk.modal(dialog.id) for dialog in desk.dialogs(thing.window, desk.every())):
        raise Refused("moved", "A question of the program is open in front of it.")
    return thing


def ask_for(t):
    """Asks the program to do what a press does. False when the control cannot be asked, or when nothing came of it."""
    node = t.node
    if t.role in read.WRITING:
        focused = bus.do(t.edit or node, "Component", "GrabFocus") and has(t.edit or node, "focused")
        if focused and t.edit and node.kind == "combo box":
            does(node, OPENS)           # one that can be typed into also shows its list
        return bool(focused)
    if t.role == "choice" or t.role == "menu":
        shown = desk.popups(t.window)
        return does(node, OPENS) and changes(t, lambda now: ("expanded" in now.states) != ("expanded" in t.states) or desk.popups(t.window) != shown)
    if t.role == "tab":
        return chosen(node) or does(node, PRESSES) and has(node, "selected")
    if t.role in ("list item", "tree item", "cell", "text", "group", "image", "canvas", "slider") or node.kind == "table cell":
        # Lists only do what they do for a click when they get one, and what they can be asked for is to open a row. The entries of a list that
        # opens are different.
        return node.kind in read.MENU_ITEMS and does(node, PRESSES)
    if t.role in ("check box", "radio button"):
        return does(node, PRESSES) and (changes(t, lambda now: ("checked" in now.states) != ("checked" in t.states))
                                        or t.role == "radio button" and "checked" in t.states)
    return does(node, PRESSES)


def chosen(node):
    """Asks a list or a row of tabs to choose this part of it."""
    return bool(node.parent and bus.do(node.parent, "Selection", "SelectChild", "(i)", node.index) and has(node, "selected"))


def offers(node):
    """The names of the actions of a control. Each is asked for its own, because the list of all of them is translated into the language of the
    desktop, or has no names at all."""
    count, = bus.ask(bus.tells(node, "Action", "NActions"))
    return [str(name).lower() for name in bus.ask(*[bus.asks(node, "Action", "GetName", "(i)", i) for i in range(min(count or 0, 20))])]


def does(node, names):
    """Whether the control has an action with one of these names, and takes the wish for it."""
    offered = offers(node)
    name = next((name for name in names if name in offered), None)
    return name is not None and bus.do(node, "Action", "DoAction", "(i)", offered.index(name)) is not False


def has(node, state, seconds=0.25):
    """Whether a control gets a state within a moment. One that disappears was a part of something that closed when it was used."""
    until = time.monotonic() + seconds
    while True:
        states, = bus.ask(bus.asks(node, "Accessible", "GetState"))
        if states is None or state in read.states(*states):
            return True
        if time.monotonic() > until:
            return False
        rest(0.02)


def changes(thing, what, seconds=0.4):
    """Whether something becomes true of a control within a moment, or it goes away."""
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        rest(0.03)
        now = look.again(thing.key)
        if not now or what(now):
            return True
    return False


# The real pointer --------------------------------------------------------------------------------------------------------------

def click(at, window, button, times):
    clear(at, window)
    home = where()
    if button == "left":
        apart(at)
    if show:
        board.mark(*at)
    try:
        here().move(*at)
        here().flush()
        rest(0.02)
        for i in range(times):
            if i:
                rest(0.05)
            down("button", BUTTONS.get(button, 1))
            rest(0.02)
            let_go()
        rest(0.06)          # some programs only look where the pointer is when they get to the click
    finally:
        let_go()
        go_back(at, home)


def apart(at):
    """Waits when a press here would make a double press together with the last one, and remembers this one."""
    global pressed
    x_, y, when = pressed
    if abs(x_ - at[0]) < NEAR and abs(y - at[1]) < NEAR:
        rest(max(0, when + TWICE - time.monotonic()))
    pressed = *at, time.monotonic()


def clear(at, window):
    """Whether the pointer reaches the window at this place."""
    d = here()
    top = d.at_place(*at)
    if not top or not inside(at, desk.whole()):
        raise Refused("gone", "This place is not on the screen.")
    if top != d.top(window) and not desk.kin(top, window):
        board.aside(*at)            # it may be the window of the call, or the frame that the window manager has put around it
        top = d.at_place(*at)
    if desk.is_ours_at(*at):
        raise Refused("failed", "A drawing of LAL Air covers this place.")
    if top == d.top(window) or desk.kin(top, window):
        return
    there = next((w.id for w in desk.every() if w.frame == top), 0)
    if not desk.belongs(there, window):
        raise moved(there or top)


def where():
    """Where the owner has the pointer. A button that they are holding is waited for."""
    for _ in range(60):
        left, top, buttons = here().pointer()
        if not buttons & {1, 2, 3}:
            return left, top
        rest(0.05)
    raise Refused("failed", "A mouse button is being held down.")


def go_back(left, home):
    """Only when they have not moved it meanwhile."""
    now = here().pointer()
    if abs(now[0] - left[0]) < 3 and abs(now[1] - left[1]) < 3:
        here().move(*home)
        here().flush()


class Hand:
    """Leads the pointer along a way, with the button down or not. It ends at once when the owner has done something since it was asked for: what is
    added to our own movements within a moment is their hand on the mouse."""

    def __init__(self, window, asked):
        self.window, self.asked, self.front, self.home, self.pushed = window, asked, desk.active(), where(), deque()
        self.at = self.home

    def __enter__(self):
        watch.busy.set()
        return self

    def __exit__(self, *_):
        let_go()
        if self.at:
            time.sleep(0.03)
            go_back(self.at, self.home)
        watch.busy.clear()

    def wait(self, seconds):
        rest(seconds)
        now, (left, top, _) = time.monotonic(), here().pointer()
        self.pushed.append((now, left - self.at[0], top - self.at[1]))
        self.at = left, top
        while now - self.pushed[0][0] > watch.MOMENT:
            self.pushed.popleft()
        if math.hypot(sum(push[1] for push in self.pushed), sum(push[2] for push in self.pushed)) >= watch.REACH:
            watch.theirs("mouse", now)
            self.at = None              # the pointer stays where they have it
        if watch.used and watch.used > self.asked:
            raise Refused("stopped", "The work was stopped.")
        front = desk.active()
        if front != self.front and not desk.belongs(front, self.window):
            raise moved(front)

    def go(self, at, seconds):
        here().move(*at)
        here().flush()
        self.at = at
        self.wait(seconds)

    def press(self, at):
        """Takes hold of what lies there."""
        clear(at, self.window)
        apart(at)
        self.go(at, 0.03)
        down("button", 1)
        self.wait(0.05)


def on_the_way(start, end, steps):
    return [(round(start[0] + (end[0] - start[0]) * i / steps), round(start[1] + (end[1] - start[1]) * i / steps)) for i in range(1, steps + 1)]


def drag(q):
    asked, window = time.monotonic(), ready(q)
    start, end = (tuple(int(v) for v in q[name]) for name in ("start", "end"))
    with Hand(window, asked) as hand:
        hand.press(start)
        for at in on_the_way(start, end, max(12, min(60, int(math.dist(start, end) / 12)))):
            hand.go(at, 0.01)
        hand.wait(0.12)         # what is under the pointer has to notice that something hangs over it


def stroke(q):
    """Draws lines, each with the button held from its first point to its last one."""
    asked = time.monotonic()
    lines = [[(round(left), round(top)) for left, top in line] for line in q.get("lines") or () if line]
    if not all(inside(point, desk.whole()) for line in lines for point in line):
        raise Refused("gone", "This place is not on the screen.")
    window, done = ready(q), 0
    codes = layout().combination(q["hold"]) if q.get("hold") else []
    free()
    with Hand(window, asked) as hand:
        for line in lines:
            for code in codes:
                down("key", code)
            hand.press(line[0])
            for i, (start, end) in enumerate(zip(line, line[1:]), 2):
                steps = max(1, math.ceil(math.dist(start, end) / STRIDE))
                for at in on_the_way(start, end, steps):
                    hand.go(at, max(0.002, math.dist(start, end) / steps * PACE))
                if i < len(line) and turns(start, end, line[i]):
                    hand.wait(0.03)     # a program that is busy for a moment sees only the last of several places, and would cut the corner
            hand.wait(0.03)
            let_go()
            done += 1
    return {"done": done}


def turns(a, b, c):
    """Whether the way a, b, c turns by more than about 35 degrees."""
    return (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0.8 * math.dist(a, b) * math.dist(b, c)


# Filling and setting -------------------------------------------------------------------------------------------------------------

def put(q):
    window = ready(q)
    thing, text = usable(q), str(q.get("text") or "").replace("\r\n", "\n")
    node = thing.edit or thing.node
    if "readonly" in thing.states:
        raise Refused("failed", f"“{thing.name}” can only be read.")
    if show:
        board.mark(*middle(thing.box))
    if thing.node.number and thing.role in ("slider", "number"):
        value, least, most = as_number(text), *thing.node.number[1:]
        if value is None:
            raise Refused("failed", f"“{short(text, 40)}” is not a number.")
        if most > least and not least <= value <= most:
            raise Refused("failed", f"“{thing.name}” goes from {figure(least)} to {figure(most)}.")
        bus.do(node, "Component", "GrabFocus")
        done = bus.put(thing.node, "Value", "CurrentValue", "d", value)
    elif thing.role == "cell":
        done = put_in_cell(thing, text, window)
    elif thing.role in read.WRITING:
        bus.do(node, "Component", "GrabFocus")          # keys that follow, such as Enter, belong to this control
        done = bus.do(node, "EditableText", "SetTextContents", "(s)", text) is not False
    else:
        done = False
    if not done:
        raise Refused("unsupported", "This control cannot be filled directly.")
    took = lambda now: now.value != thing.value or now.name != thing.name
    if text and thing.role != "password" and flat(text) != thing.value and not changes(thing, took):
        raise Refused("unsupported", "This control did not take the text.")
    return {"how": "control"}


def as_number(text):
    """“1,5” and “1.5” are the same number, and “50 %” is 50."""
    try:
        return float(re.sub(r"[\s%]", "", text).replace(",", "."))
    except ValueError:
        return None


def put_in_cell(thing, text, window):
    """In a sheet, what is typed into a cell replaces what is in it. Tables of GTK 3 open a small box for that when a cell of the chosen row is
    clicked, and the box takes the keyboard from the table. Their action “edit” does nothing, and a key would open the row of a cell that is fixed."""
    node, table = thing.node, thing.node.parent
    if not table or node.web:
        return False
    if "editable" in node.states:
        click(middle(thing.box), window, "left", 1)
        write(text + "\n", window)
        return True
    if not bus.do(node, "Component", "GrabFocus") or not has(table, "focused"):
        return False
    if "edit" not in offers(node):
        return False
    click(middle(thing.box), window, "left", 1)
    for _ in range(10):
        rest(0.03)
        states, = bus.ask(bus.asks(table, "Accessible", "GetState"))
        if states and "focused" not in read.states(*states):
            write(text + "\n", window)
            return True
    return False


# Typing ----------------------------------------------------------------------------------------------------------------------------

def layout():
    """The keys as they are now. A connection of its own, because one that is older may not have heard of a change."""
    d = Display()
    try:
        least, most, locks = I(), I(), Locks()
        x.XDisplayKeycodes(d.at, least, most)
        x.XkbGetState(d.at, 0x100, locks)
        codes = range(least.value, most.value + 1)
        symbols = {(code, level): x.XkbKeycodeToKeysym(d.at, code, locks.group, level) for code in codes for level in range(4)}
        return Layout(symbols, letter, bool(locks.mods & 2), bool(locks.mods & 16))
    finally:
        d.close()


def letter(symbol):
    code = x.xkb_keysym_to_utf32(symbol)
    return chr(code) if code >= 32 and code != 127 else ""


def free():
    """A Ctrl key that the owner still holds would turn letters into commands."""
    for _ in range(40):
        locks = Locks()
        x.XkbGetState(here().at, 0x100, locks)
        if not locks.base_mods & ~2:
            return
        rest(0.05)
    raise Refused("failed", "A key such as Ctrl or Shift is being held down.")


def lend(letters):
    """Gives letters that no key makes a key that does nothing else, or takes it back when the letter is ""."""
    d = here()
    for c, code in letters:
        symbol = x.xkb_utf32_to_keysym(ord(c)) if c else 0
        x.XChangeKeyboardMapping(d.at, code, 4, (W * 4)(*[symbol] * 4), 1)
    d.failed()


def type_(q):
    window = ready(q)
    write(str(q.get("text") or "").replace("\r\n", "\n").replace("\r", "\n"), window)


def write(text, window):
    keys, front, pid = layout(), desk.active(), here().number(window, "_NET_WM_PID")
    free()
    for borrowed, portion in portions(text, keys):
        if borrowed:
            lend(borrowed.items())
            rest(0.2)           # until every program has heard of the new keys
        try:
            for piece in pieces(portion):
                check()
                if desk.active() != front:
                    raise moved(desk.active())
                for c in piece:
                    codes, code = ([], borrowed[c]) if c in borrowed else keys.stroke(c)
                    strike([*codes, code])
                    rest(0.003)
                here().failed()
                rest(0.012)
                if piece.endswith("\n"):
                    bus.replies(pid, 0.3)
        finally:
            if borrowed:
                bus.replies(pid, 1.0)
                time.sleep(0.2)     # a program that is still busy with the last letters looks up their keys only then
                lend(("", code) for code in borrowed.values())


def keys(q):
    check()
    wanted = str(q.get("keys") or "")
    names = parts(wanted)
    if {"ctrl", "alt", "delete"} <= set(names):
        raise Refused("blocked", "Only you can press Ctrl+Alt+Delete.")
    codes, media = layout().combination(wanted), set(names) <= MEDIA
    if not media:
        ready(q)
    free()
    front = desk.active()
    for i in range(max(1, int(q.get("times") or 1))):
        if i:
            rest(0.025)
        if not media and desk.active() != front:
            raise moved(desk.active())
        try:
            for code in codes:
                down("key", code)
            rest(0.015)
        finally:
            let_go()


# Scrolling -------------------------------------------------------------------------------------------------------------------------

def scroll(q):
    window, way = ready(q), str(q.get("way") or "")
    if way not in WHEEL:
        raise Refused("unsupported", "Scrolling goes up, down, left or right.")
    frame = desk.frame_box(window)
    area = meet(frame, desk.monitor(frame))
    if q.get("key") is not None:
        area = look.get(str(q["key"])).box
    at = calm_place(area)
    clear(at, window)
    home, before = where(), camera.glance()
    try:
        here().move(*at)
        here().flush()
        rest(0.03)
        for _ in range(max(1, round(float(q.get("amount") or 3)))):
            down("button", WHEEL[way])
            let_go()
            rest(0.015)
        rest(0.15)
    finally:
        let_go()
        go_back(at, home)
    now = camera.glance()
    return {"moved": camera.differ(before[1], now[1]) if before[1] and now[1] and before[0] == now[0] else None}


hovering = None                     # (where the pointer was put, where the owner had it), while it rests on something


def hover(q):
    """Lets the pointer rest on a place, so that a program shows what it says about it. Without a place it goes back to where the owner had it."""
    global hovering
    if q.get("x") is None:
        if hovering:
            go_back(*hovering)
        hovering = None
        return {}
    window, at = ready(q), (int(q["x"]), int(q["y"]))
    home = hovering[1] if hovering else where()
    clear(at, window)
    here().move(at[0] - 3, at[1])       # some programs only notice a pointer that moves
    here().flush()
    rest(0.02)
    here().move(*at)
    here().flush()
    hovering = at, home
    return {}


def calm_place(area):
    """A place where the wheel only scrolls: many programs also turn numbers, sliders and choices with it."""
    left, top, width, height = area
    for across, along in ((2, 2), (1, 2), (3, 2), (2, 1), (2, 3), (1, 1), (3, 3), (1, 3), (3, 1)):
        at = left + width * across // 4, top + height * along // 4
        thing = look.smallest(look.last, *at)
        if not thing or thing.role not in ("slider", "number", "choice", "field"):
            return at
    return middle(area)

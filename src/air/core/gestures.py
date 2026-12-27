"""What a hand does with mouse and keyboard, as lists of events for `play` (desktop/port.py): a click, a drag, a combination of keys, a held key.

Only pure functions, and the only place where the times of a hand are written down. A place is (x, y) in pixels of the desktop. Every list lets go of
all that it presses, last one first. What cannot be understood is a ValueError with a sentence for whoever asked.
"""
from __future__ import annotations

import math
import re

# A program that looks at the mouse and the keys only 30 times a second must see that something is down, and that it is up again: 0.033, and a little
# more for a late clock.
SETTLE = 0.03           # after a move, before the button: some programs only see where the pointer is when they get to it
DOWN = 0.04             # how long a button or a key is down
BETWEEN = 0.05          # between two clicks of a double click
HELD = 0.02             # between a key such as ctrl and what is done with it
NEXT = 0.035            # between two strokes of keys
GRIP = 0.05             # a button that is down before the drag begins: it is seen as a press at the place where it began
DROP = 0.12             # what lies under the pointer has to notice that something hangs over it
CORNER = 0.035          # a program that is busy for a moment sees only the last of several places, and would cut the corner
SPEED, LEAST = 2400, 0.12       # pixels a second of a drag, so that no two places are farther apart than 12 pixels; and the shortest one
FIRST, SLOWLY = 6, 0.03         # pixels and seconds: with the first few a program sees that this is a drag

BUTTONS = "left", "right", "middle", "back", "forward"
MODIFIERS = "ctrl", "alt", "altgr", "shift", "super", "rightctrl", "rightshift"
KEYS = frozenset([
    *MODIFIERS, "enter", "escape", "tab", "space", "backspace", "delete", "insert", "home", "end", "pageup", "pagedown", "up", "down", "left",
    "right", "print", "menu", "pause", "capslock", "numlock", "scrolllock", "browserback", "browserforward", "mute", "volumedown", "volumeup",
    "nexttrack", "previoustrack", "stoptrack", "playpause", *(f"f{n}" for n in range(1, 25)), *(f"numpad{n}" for n in range(10)),
    "numpadenter", "numpadplus", "numpadminus", "numpadtimes", "numpaddivide", "numpaddot"])
# Other names for them, as X11, browsers and people write them: without spaces, “_” and “-”, in small letters.
OTHERS = {
    "control": "ctrl", "controll": "ctrl", "ctrll": "ctrl", "controlleft": "ctrl", "leftctrl": "ctrl", "controlr": "rightctrl", "ctrlr": "rightctrl",
    "controlright": "rightctrl",
    "altl": "alt", "altleft": "alt", "leftalt": "alt", "option": "alt", "opt": "alt", "altr": "altgr", "altright": "altgr",
    "rightalt": "altgr", "altgraph": "altgr", "isolevel3shift": "altgr", "shiftl": "shift", "shiftleft": "shift", "leftshift": "shift",
    "shiftr": "rightshift", "shiftright": "rightshift", "superl": "super", "superr": "super", "win": "super", "windows": "super", "winleft": "super",
    "lwin": "super", "cmd": "super", "command": "super", "meta": "super", "metal": "super", "metaleft": "super", "return": "enter", "ret": "enter",
    "linefeed": "enter", "esc": "escape", "spacebar": "space", "isolefttab": "tab", "back": "backspace", "del": "delete", "ins": "insert",
    "prior": "pageup", "pgup": "pageup", "next": "pagedown", "pgdn": "pagedown", "pgdown": "pagedown", "arrowup": "up", "arrowdown": "down",
    "arrowleft": "left", "arrowright": "right", "uparrow": "up", "downarrow": "down", "leftarrow": "left", "rightarrow": "right",
    "printscreen": "print", "prtsc": "print", "prtscn": "print", "prtscr": "print", "snapshot": "print", "contextmenu": "menu", "apps": "menu",
    "break": "pause", "caps": "capslock", "scroll": "scrolllock", "volumemute": "mute", "audiomute": "mute", "xf86audiomute": "mute",
    "audiolowervolume": "volumedown", "audiovolumedown": "volumedown", "xf86audiolowervolume": "volumedown", "audioraisevolume": "volumeup",
    "audiovolumeup": "volumeup", "xf86audioraisevolume": "volumeup", "xf86audionext": "nexttrack", "mediatracknext": "nexttrack",
    "xf86audioprev": "previoustrack", "mediatrackprevious": "previoustrack", "xf86audiostop": "stoptrack", "mediastop": "stoptrack",
    "xf86audioplay": "playpause", "mediaplaypause": "playpause", "xf86back": "browserback", "xf86forward": "browserforward",
    **{f"kp{n}": f"numpad{n}" for n in range(10)}, "kpenter": "numpadenter", "kpadd": "numpadplus", "numpadadd": "numpadplus",
    "kpsubtract": "numpadminus", "numpadsubtract": "numpadminus", "kpmultiply": "numpadtimes", "numpadmultiply": "numpadtimes",
    "kpdivide": "numpaddivide", "kpdecimal": "numpaddot", "numpaddecimal": "numpaddot",
    "plus": "+", "minus": "-", "hyphen": "-", "equal": "=", "equals": "=", "comma": ",", "period": ".", "dot": ".", "slash": "/", "backslash": "\\",
    "semicolon": ";", "colon": ":", "apostrophe": "'", "quoteright": "'", "quote": "'", "quotedbl": '"', "grave": "`", "quoteleft": "`",
    "backquote": "`", "backtick": "`", "bracketleft": "[", "bracketright": "]", "braceleft": "{", "braceright": "}", "bar": "|", "pipe": "|",
    "asciitilde": "~", "tilde": "~", "underscore": "_", "question": "?", "exclam": "!", "at": "@", "numbersign": "#", "hash": "#", "dollar": "$",
    "percent": "%", "asciicircum": "^", "caret": "^", "ampersand": "&", "asterisk": "*", "parenleft": "(", "parenright": ")", "less": "<",
    "greater": ">",
}


# Keys ----------------------------------------------------------------------------------------------------------------------

def key(name):
    """One key as `play` calls it. A single sign is a key of its own, and a capital letter holds Shift."""
    text = str(name).strip() or " " * bool(str(name))
    if len(text) == 1:
        return {" ": "space"}.get(text, text)
    short = re.sub(r"[\s_-]", "", text).lower()
    found = OTHERS.get(short, short)
    if found not in KEYS and len(found) != 1:
        raise ValueError(f"There is no key “{text}”. A key is a single sign, such as a or ?, or a name, such as enter, escape, pageup, f5 or left.")
    return found


def keys(text):
    """The keys of one combination, such as “ctrl+shift+s”, “Page_Up” or “ctrl++”: those to hold first, in the order that was written."""
    if isinstance(text, (list, tuple)):
        parts = [str(part) for part in text]
    else:
        text = str(text)
        parts = [text] if len(text.strip()) < 2 else re.split(r"\+(?!$)", re.sub(r"\s*\+\s*", "+", text.strip()))
        if len(parts) > 1 and parts[-1] == "":          # “ctrl++”
            parts[-1] = "+"
        elif len(parts) > 1 and parts[-1].endswith("+") and len(parts[-1]) > 1:
            raise ValueError(f"“{text}” is no combination of keys.")
        elif len(parts) == 1 and len(parts[0]) > 1 and "-" in parts[0] and parts[0].split("-")[0].lower() in {*MODIFIERS, *OTHERS}:
            parts = re.split(r"-(?!$)", parts[0])       # “ctrl-c”
    found = list(dict.fromkeys(key(part) for part in parts))
    if not any(found) or "" in found:
        raise ValueError("No key was named.")
    first = [one for one in found if one in MODIFIERS]
    if first:           # with a key that is held, a capital only says which key is meant
        found = [one.lower() if len(one) == 1 and len(one.lower()) == 1 else one for one in found]
    return first + [one for one in found if one not in first]


def strokes(text):
    """Several combinations after each other, such as “ctrl+k ctrl+s” or “Down Down Enter”, each as keys() gives it."""
    if isinstance(text, (list, tuple)) or not str(text).strip():
        return [keys(text)]
    text = re.sub(r"\s*\+\s+(?=\S)|\s+\+\s*(?=\S)", "+", str(text).strip())        # “ctrl + s” is one of them
    try:
        return [keys(text)] if " " in text and re.sub(r"\s", "", text).lower() in {*KEYS, *OTHERS} else [keys(part) for part in text.split()]
    except ValueError:
        return [keys(text)]         # “Page Up”, or something that says what is wrong with it


def press(text, times=1):
    """Presses a combination, or several after each other, and all of that so many times."""
    events = []
    for _ in range(max(1, int(times))):
        for names in strokes(text):
            events += [["wait", NEXT]] * bool(events) + around(names[:-1], [["press", names[-1]], ["wait", DOWN], ["release", names[-1]]], 0)
    return events


def hold(text, seconds):
    """Holds keys down for a while, as in a game. Two keys that are no modifiers are down at the same time: “w+d”."""
    names = keys(text)
    return [*(["press", name] for name in names), ["wait", float(seconds)], *(["release", name] for name in reversed(names))]


def around(held, events, pause=HELD):
    """The same events while these keys are held."""
    rest = [["wait", pause]] if held and pause else []
    return [*(["press", name] for name in held), *rest, *events, *rest, *(["release", name] for name in reversed(held))]


def modifiers(held):
    """What is held during a click or a drag: “ctrl”, “ctrl+shift”, a list, or nothing."""
    return keys(held) if held else []


def words(text):
    """Types a text. A line break is Enter, a tab is Tab."""
    return [["text", str(text)]]


# The pointer ---------------------------------------------------------------------------------------------------------------

def move(at, seconds=0.0):
    """Moves the pointer there. A button that is down needs time on its way, or no program sees a drag: glide() says how much."""
    return [["move", *at, float(seconds)]]


def glide(start, end):
    """Seconds that a hand takes from one place to another with a button down."""
    return max(LEAST, math.dist(start, end) / SPEED)


def push(across, down, seconds=0.0):
    """Moves the mouse itself by so much, for programs that hide the pointer and turn a view with it."""
    return [["push", across, down, float(seconds)]]


def hover(at):
    """Lets the pointer rest on something. It comes from beside it, because some programs only notice a pointer that moves."""
    beside = at[0] - 3 if at[0] > 3 else at[0] + 3
    return [["move", beside, at[1], 0.0], ["wait", HELD], ["move", *at, 0.0]]


def click(at=None, button="left", times=1, held=None):
    """Clicks a place, or where the pointer is. Two times are a double click, three a triple one. `held` are keys such as “ctrl+shift”."""
    events = []
    for i in range(max(1, int(times))):
        events += [["wait", BETWEEN]] * bool(i) + [["down", which(button)], ["wait", DOWN], ["up", which(button)]]
    events = around(modifiers(held), events)
    return events if at is None else [["move", *at, 0.0], ["wait", SETTLE], *events]


def wheel(at=None, across=0, down=0, held=None):
    """Turns the wheel over a place by so many notches; down and right are positive. The helper leaves time between two notches."""
    events = around(modifiers(held), [["wheel", across, down]])
    return events if at is None else [["move", *at, 0.0], ["wait", SETTLE], *events]


def drag(places, seconds=None, button="left", held=None):
    """Drags from the first place to the last one, through all between them. With many places this draws a line. `seconds` is for the whole way."""
    places = [tuple(place) for place in places]
    if len(places) < 2:
        raise ValueError("A drag needs a place where it begins and one where it ends.")
    start, button = places[0], which(button)
    way = [place for before, place in zip(places, places[1:]) if place != before]
    length = sum(math.dist(a, b) for a, b in zip([start, *way], way))
    whole = max(LEAST, length / SPEED) if seconds is None else max(0.0, float(seconds))
    events, at = [["down", button], ["wait", GRIP]], start
    for i, place in enumerate(way):
        far = math.dist(at, place)
        if i == 0 and far > 2 * FIRST:
            events.append(["move", *(round(a + (b - a) * FIRST / far) for a, b in zip(at, place)), SLOWLY])
        events.append(["move", *place, whole * far / length])
        if i + 1 < len(way) and turns(at, place, way[i + 1]):
            events.append(["wait", CORNER])
        at = place
    return [["move", *start, 0.0], ["wait", SETTLE], *around(modifiers(held), [*events, ["wait", DROP], ["up", button]])]


def turns(a, b, c):
    """Whether the way a, b, c turns by more than about 35 degrees."""
    return (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0.8 * math.dist(a, b) * math.dist(b, c)


def which(button):
    if button not in BUTTONS:
        raise ValueError(f"There is no mouse button “{button}”. There are {', '.join(BUTTONS)}.")
    return button


__all__ = ["BUTTONS", "KEYS", "MODIFIERS", "click", "drag", "glide", "hold", "hover", "key", "keys", "move", "press", "push", "strokes", "wheel",
           "words"]

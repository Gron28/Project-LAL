"""The keyboard: which key, with which others held, makes a letter in the layout that is in use. Letters that no key makes get one for a while."""
import re

from base import Refused

# Names of keys as the program says them, and the numbers of X11 for them.
NAMES = {"ctrl": 0xffe3, "alt": 0xffe9, "altgr": 0xfe03, "shift": 0xffe1, "super": 0xffeb, "enter": 0xff0d, "escape": 0xff1b, "tab": 0xff09,
         "space": 0x20, "backspace": 0xff08, "delete": 0xffff, "insert": 0xff63, "home": 0xff50, "end": 0xff57, "pageup": 0xff55, "pagedown": 0xff56,
         "up": 0xff52, "down": 0xff54, "left": 0xff51, "right": 0xff53, "print": 0xff61, "menu": 0xff67, "mute": 0x1008ff12, "volumedown": 0x1008ff11,
         "volumeup": 0x1008ff13, "nexttrack": 0x1008ff17, "previoustrack": 0x1008ff16, "stoptrack": 0x1008ff15, "playpause": 0x1008ff14,
         "rightctrl": 0xffe4, "rightshift": 0xffe2, "pause": 0xff13, "capslock": 0xffe5, "numlock": 0xff7f, "scrolllock": 0xff14,
         "browserback": 0x1008ff26, "browserforward": 0x1008ff27, "numpadenter": 0xff8d, "numpadplus": 0xffab, "numpadminus": 0xffad,
         "numpadtimes": 0xffaa, "numpaddivide": 0xffaf, "numpaddot": 0xffae, **{f"numpad{i}": 0xffb0 + i for i in range(10)},
         **{f"f{i}": 0xffbd + i for i in range(1, 25)}}
MEDIA = {"mute", "volumedown", "volumeup", "nexttrack", "previoustrack", "stoptrack", "playpause"}
HELD = ("ctrl", "alt", "altgr", "shift", "super")
SHIFT, ALTGR, RETURN, TAB = NAMES["shift"], NAMES["altgr"], NAMES["enter"], NAMES["tab"]
KEYPAD = range(0xff80, 0xffbe)
NUMBERS = {0xffac, 0xffae, *range(0xffb0, 0xffba)}      # the number pad with Num Lock
PIECE = 16                      # letters between two looks at which window is in front


def parts(text):
    """“ctrl+shift++” as ["ctrl", "shift", "+"]"""
    text = re.sub(r"(^|\+)\+$", r"\1plus", text.strip().lower())
    return [{"plus": "+", "minus": "-"}.get(part.strip(), part.strip()) for part in text.split("+")]


def in_group(symbol, codes, group):
    """The `symbols` of a Layout. `symbol(key, group, level)` asks the system. With several layouts at once each is a group, and a key that is the
    same in all of them, such as Enter, has only the first one: X then counts from the beginning again, but does not say so when it is asked."""
    found = {}
    for code in codes:
        rows = [[symbol(code, one, level) for level in range(4)] for one in range(4)]
        many = max((one + 1 for one, row in enumerate(rows) if any(row)), default=1)
        found.update({(code, level): number for level, number in enumerate(rows[group % many])})
    return found


class Layout:
    """`symbols` is {(key, level): number}. Level 1 is with Shift, 2 with AltGr, 3 with both. `letter` gives the letter of a number, or "". `caps`,
    `numbers`: whether Caps Lock and Num Lock are on."""

    def __init__(self, symbols, letter, caps=False, numbers=False):
        self.keys, self.letters, self.caps, self.pad = {}, {}, caps, {}
        used = {code for (code, _), symbol in symbols.items() if symbol}
        self.spare = sorted({code for code, _ in symbols} - used, reverse=True)
        for (code, level), symbol in sorted(symbols.items(), key=lambda item: (item[0][1], item[0][0])):
            if symbol and symbols.get((code, 0)) not in KEYPAD:
                self.keys.setdefault(symbol, (code, level))
                if c := letter(symbol):
                    self.letters.setdefault(c, (code, level))
            elif symbol and level < 2:
                # On the number pad Num Lock does what Shift does elsewhere, and Shift turns it around.
                self.pad.setdefault(symbol, (code, level ^ (numbers and symbols.get((code, 1)) in NUMBERS)))

    def find(self, wanted):
        """(key, level) of a letter or a number, or None."""
        return self.letters.get(wanted) if isinstance(wanted, str) else self.keys.get(wanted)

    def named(self, name, led=False):
        """The keys for one name of a key or one sign, those to hold first, or None. `led`: Ctrl, Alt or Super is down, so that a capital only says
        which key is meant."""
        if name in NAMES:
            place = self.keys.get(NAMES[name]) or self.pad.get(NAMES[name]) or name == "numpaddot" and self.pad.get(0xffac)    # a comma there
        else:
            c = name.lower() if led and len(name.lower()) == 1 else name
            place = self.letters.get(c) if len(name) == 1 else None
        held = self.held(place[1]) if place else None
        return None if held is None else [*held, place[0]]

    def bare(self, c):
        """What the key of a sign makes without Shift."""
        code, level = self.letters.get(c, (0, 0))
        return next((one for one, place in self.letters.items() if level == 1 and place == (code, 0)), "")

    def held(self, level):
        """The keys to hold for a level, or None when this keyboard has none for it."""
        wanted = [self.keys.get(symbol) for symbol, bit in ((SHIFT, 1), (ALTGR, 2)) if level & bit]
        return None if None in wanted else [code for code, _ in wanted]

    def stroke(self, c):
        """([keys to hold], key) for one letter of a text, or None when no key makes it."""
        place = self.keys.get(RETURN if c == "\n" else TAB) if c in "\n\t" else self.letters.get(c)
        if not place:
            return None
        code, level = place
        other = self.letters.get(c.swapcase()) if c != c.swapcase() else None
        if self.caps and other and other[0] == code:        # Caps Lock turns the two around
            level ^= 1
        held = self.held(level)
        return None if held is None else (held, code)

    def combination(self, text):
        """The keys of “ctrl+s”, those to hold first."""
        held, keys = [], []
        for part in parts(text):
            place = self.find(NAMES[part]) if part in NAMES else self.find(part) if len(part) == 1 else None
            more = self.held(place[1]) if place else None
            if more is None:
                raise Refused("unsupported", f"There is no key “{part}” on this keyboard.")
            held += more
            (held if part in HELD else keys).append(place[0])
        return list(dict.fromkeys(held)) + [key for key in dict.fromkeys(keys) if key not in held]


def portions(text, layout):
    """The text in portions, each with the letters that need a key of their own for it: [({letter: key}, text)]. There are only a few such keys."""
    found, borrowed, start = [], {}, 0
    for i, c in enumerate(text):
        if c in borrowed or layout.stroke(c):
            continue
        if not layout.spare:
            raise Refused("unsupported", f"This keyboard cannot make the letter “{c}”.")
        if len(borrowed) == len(layout.spare):
            found.append((borrowed, text[start:i]))
            borrowed, start = {}, i
        borrowed[c] = layout.spare[len(borrowed)]
    return [*found, (borrowed, text[start:])]


def pieces(text):
    """A text in small pieces. One ends after a line break, because what that sets off has to be over before the next letter."""
    return re.findall(rf"[^\n]{{1,{PIECE}}}\n?|\n", text)

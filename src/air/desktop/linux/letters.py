"""What a program shows of a text that was typed into it. The same rules as in windows/letters.cs, and the same tests.

Programs change what is typed for good reasons: they number lists, group digits, correct words, turn signs into pictures. So it is only called
another text when it is sure to be one: when it differs in one of the ways in which typing goes wrong and no program writes. Whatever else is there
is not known.
"""
from dataclasses import dataclass
import re
import unicodedata

SAME, OTHER, LATE, UNKNOWN = "same", "other", "late", "unknown"
MARKUP = re.compile(r"\]\([^()\s]*\)|</?\w[^<>]*>")      # links and tags that a program shows without their signs and their address
NEVER = 1 << 20
QUOTES = {**dict.fromkeys("“”„‟«»″", '"'), **dict.fromkeys("‘’‚‛′´`", "'"), **dict.fromkeys("‐‑‒–—―−", "-"), "…": "..."}


@dataclass
class Written:
    """What stands before the caret. `key`: in which control. `text`: None when it tells none. `whole`: it begins where that of the control begins."""
    key: object = ""
    text: object = None
    whole: bool = False
    secret: bool = False        # it is a field for a password, and nothing was read


def is_letter(c):
    return unicodedata.category(c)[0] in "LN" or unicodedata.category(c) == "Mn"


class Flat:
    """A text without spaces, with one kind of quotes and dashes; and only its letters and digits."""

    def __init__(self, text):
        self.raw, self.at, full = text or "", [], []
        for i, c in enumerate(self.raw):
            if c.isspace() or unicodedata.category(c) in ("Cc", "Cf") or c == "\ufffc" or "\ufe00" <= c <= "\ufe0f":
                continue
            for one in QUOTES.get(c, c):
                full.append(one)
                self.at.append(i)
        self.full = "".join(full)
        self.loose = "".join(filter(is_letter, self.full)).lower()


def compare(before, after, typed, bare=lambda c: ""):
    """(what it is, what has come as the program shows it). `before` and `after` are what stood before the caret then and stands there now. `bare`
    tells what the key of a sign makes without Shift."""
    wanted = Flat(typed)
    if not after or after.text is None or not wanted.full:
        return UNKNOWN, ""
    now = Flat(after.text)
    then = Flat(before.text) if before and before.text is not None and before.key == after.key else None
    if then and now.full == then.full:
        return LATE, ""
    if now.full.endswith(wanted.full):
        return SAME, ""
    start = begin(then, before.whole and after.whole, now, len(wanted.full)) if then else 0 if after.whole else -1
    if start < 0:
        return UNKNOWN, ""
    come, want = now.full[start:], wanted.full
    if not come:
        return LATE, ""
    shown = now.raw[now.at[start]:].strip()
    if want in come:
        return SAME, shown
    if want.startswith(come):
        return LATE, shown
    if len(come) == len(want):
        plain = [not b.isalpha() and bare(b) == a for a, b in zip(come, want)]
        if any(plain) and all(one or a.lower() == b.lower() for one, a, b in zip(plain, come, want)):
            return OTHER, shown             # “1” for “!”: Shift came too late
    # A sign that nobody typed is the program's own: it makes something of what is typed.
    if set(come.lower()) - set(want.lower()) or "..." in come and "..." not in want:
        return UNKNOWN, shown
    few, many = Flat(come).loose, wanted.loose
    if not few or few != many and many.startswith(few):
        return LATE, shown
    wrong = is_overwritten(few, many) if len(few) == len(many) else len(few) < len(many) and is_eaten(few, many, typed, shown)
    return OTHER if wrong else UNKNOWN, shown


def begin(then, whole, now, length):
    """Where in the text of now what has come begins, or -1."""
    if whole:
        return len(then.full) if now.full.startswith(then.full) else -1
    if len(then.full) < 12:
        return -1
    # The same words may stand there more than once. The right place leaves about as much behind it as was typed.
    ends = [found.start() + min(40, len(then.full)) for found in re.finditer(f"(?={re.escape(then.full[-40:])})", now.full)]
    return min(ends, key=lambda end: abs(len(now.full) - end - length), default=-1)


def is_overwritten(shown, typed):
    """“LAL dddddd”: a later letter stands in the place of an earlier one. A corrected word (“teh”) keeps its letters."""
    if sum(a != b for a, b in zip(shown, typed)) < 2 or sorted(shown) == sorted(typed):
        return False
    at = 0
    for i, c in enumerate(shown):
        at = typed.find(c, max(i, at))
        if at < 0:
            return False
    return True


def split(text):
    return "".join(c.lower() if is_letter(c) else " " for c in text).split()


def changed(shown, typed):
    """How many words are not quite as they were typed, when these are words of the text in their order; or -1. A program hides whole words, such as
    the address behind a link, and corrects some; typing that goes wrong cuts them."""
    fewest = [0] * (len(typed) + 1)         # when the words so far lie among so many of the first ones
    for word in shown:
        following = [NEVER]
        for i, one in enumerate(typed):
            so = fewest[i]
            if so < NEVER and word != one:
                so = so + 1 if so + 1 < following[i] and is_near(word, one) else NEVER
            following.append(min(following[i], so))
        fewest = following
    return fewest[-1] if fewest[-1] < NEVER else -1


def is_near(a, b):
    """A letter or two are missing, or were put in, or two have changed places."""
    short, long = sorted((a, b), key=len)
    if len(short) == len(long):
        return sorted(short) == sorted(long)
    rest = iter(long)
    return len(long) - len(short) <= 2 and all(c in rest for c in short)


def is_eaten(shown, typed, text, seen):
    """Letters are missing in the middle. A program corrects a word by a letter or two (“colour”), and makes something else of whole words. It never
    takes three in a row out of the middle of a word, and not one from every fourth word."""
    if shown[-1] != typed[-1] or 2 * len(shown) < len(typed) or not any(map(str.isalpha, typed)):
        return False
    if not MARKUP.search(seen) and Flat(MARKUP.sub("", text)).loose == shown:
        return False
    whole = split(text)
    count = changed(split(seen), whole)
    if count >= 0:
        return count >= 3 and 4 * count >= len(whole)
    word, words, inside = [], 0, False          # which word each letter belongs to
    for c in text:
        if letter := is_letter(c):
            words += not inside
            word += [words] * len(c.lower())
        inside = letter
    if len(word) != len(typed):
        return False
    missing, at = [False] * len(typed), len(typed) - 1
    for c in reversed(shown):
        while at >= 0 and typed[at] != c:
            missing[at] = True
            at -= 1
        if at < 0:
            return False
        at -= 1
    missing[:at + 1] = [True] * (at + 1)
    lost = [one for one, gone in zip(word, missing) if gone]
    partly = sum(lost.count(one) < word.count(one) for one in set(lost))
    if partly >= 3 and 4 * partly >= words:
        return True
    for run in re.finditer("1{3,}", "".join("01"[gone] for gone in missing)):
        start, end = run.span()
        if start and (word[start - 1] == word[start] or end < len(word) and word[end - 1] == word[end]):
            return True
    return False


def part(shown, typed):
    """Both texts around the first place where they differ."""
    same = next((i for i, (a, b) in enumerate(zip(shown, typed)) if a != b), min(len(shown), len(typed)))
    return around(shown, same), around(typed, same)


def around(text, at):
    start = max(0, min(at, len(text)) - 20)
    return re.sub(r"\s+", " ", "…" * (start > 0) + text[start:start + 60] + "…" * (len(text) > start + 60))

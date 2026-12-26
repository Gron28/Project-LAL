"""Its own voice: what LAL Air says aloud comes back through the microphone, and must never be taken for the words of the owner.

What was understood is laid beside what was being said at that time. Several words in a row that fit there are its own voice, also when the recogniser
heard some of them badly. What is left was said by somebody else.
"""
from __future__ import annotations

from collections import deque
from difflib import SequenceMatcher
import re
import threading
import time

from ..basics import plain
from ..sums import IN_WORDS, worth
from .near import ENGLISH, SPANISH, apart, sound

AFTER = 0.3                     # seconds after its last word when it is told that it is silent; see mouth.py
TAIL = 0.7                      # seconds after its last word in which it can still be heard: loudspeaker, room, and the way through the computer
LAST = 0.2                      # seconds after it has fallen silent in which one of its words can still begin; what begins later is an answer
ROOM = 0.35                     # seconds after it was told to be silent until the room is silent too
ALIKE, SAME = 0.6, 0.75         # so far two sounds have to agree, and two words that are all that was heard
# One of these is enough to interrupt it, even in the middle of its own words.
HALT = set("""stop wait cancel quiet silence hush enough halt pause no
    para basta alto espera cancela silencio callate pausa detenete detente dejalo""".split())


class Own:
    def __init__(self, lang):
        self.lock = threading.Lock()
        self.speak(lang)
        self.said = deque(maxlen=20)            # [when it began, when it was over or None, the sounds of its words]

    def speak(self, lang):
        self.rules = SPANISH if lang == "es" else ENGLISH

    def hears(self, text):
        """This is being said from now on; "" when it is silent."""
        now, words = time.monotonic(), self._sounds(word for word, _, _ in words_of(text))
        with self.lock:
            if self.said and self.said[-1][1] is None:
                self.said[-1][1] = max(self.said[-1][0], now - AFTER)
            if words:
                self.said.append([now, None, words])

    @property
    def speaking(self):
        """Whether its voice can be heard now."""
        now = time.monotonic()
        return bool(self._during(now, now))

    def _during(self, begun, over, late=TAIL):
        with self.lock:
            return [one for one in self.said if one[0] <= over and (one[1] is None or one[1] + late >= begun)]

    def within(self, when):
        """Whether something that became loud at this moment can be its voice."""
        return bool(self._during(when, when + 0.3, LAST))

    @property
    def ended(self):
        """Whether it has just fallen silent, so that its last words can still be heard."""
        return self.speaking and self.said[-1][1] is not None

    def counts(self, begun, over):
        """Whether it was saying a number then. How a figure sounds is not known here, so what was heard for one can look like anything."""
        return any(key.isdigit() for one in self._during(begun, over, LAST) for key in one[2])

    def gone(self, when):
        """Whether it had been silent for so long at this moment that nothing of its voice was in the room any more."""
        with self.lock:
            return bool(self.said) and self.said[-1][1] is not None and when > self.said[-1][1] + AFTER + ROOM

    def _sounds(self, words):
        return [sound(word, self.rules) or plain(word) for word in words]

    def others(self, text, begun, over, louder=False, doubt=False):
        """What somebody else said, of a text that was heard between these two loud moments: all of it, a part, or "". `louder`: the sound says that
        somebody is speaking over its voice, so that a single word counts too. `doubt`: it says the contrary, so that only a “stop” counts."""
        own = [key for one in self._during(begun, over, LAST) for key in (one[2][-2:] if one[1] is not None and begun > one[1] else one[2])]
        heard = words_of(text)
        if not own or not heard:
            return text
        words = [word for word, _, _ in heard]
        keys, same = self._sounds(words), alike if len(heard) > 2 else str.__eq__       # “para” alone is no “por” that was heard badly
        mine = [None] * len(keys)               # for each heard word its place in what LAL Air said, when it is its own
        for chain in chains(fits(keys, own)):
            (first, place), last = chain[0], chain[-1][0]
            dense, whole = len(chain) * 2 > last - first + 1, last - first + 1 >= len(keys) - 1
            if len(chain) < len(keys) == 2:             # “undo that” is not “a tree” because of one small word
                whole = closest("".join(keys), "".join(own)) >= SAME
            # Two of its words, and then somebody else.
            begins = not first and len(chain) == 2 and (max(len(keys[i]) for i, _ in chain) > 3 or words[last + 1:] and words[last + 1] in HALT)
            stops = all(words[i] in HALT and keys[i] == own[place] for i, place in chain)       # “say stop”, it says itself
            if dense and (len(chain) >= 3 or whole and not louder or stops or begins and (last < len(keys) - 1 or not louder)):
                there = dict(chain)
                for i in range(first, last + 1):
                    place = there.get(i, place)
                    # A “stop” between its own words is no word that was heard badly, unless something there sounds like it.
                    if words[i] not in HALT or any(same(keys[i], one) for one in own[place:place + 3]):
                        mine[i] = place
        found, at = [], 0
        while at < len(keys):
            end = at + 1
            while end < len(keys) and (mine[end] is None) == (mine[at] is None):
                end += 1
            if mine[at] is None:
                # What it was saying at that moment, as far as the words beside it tell.
                here = own[mine[at - 1] + 1:][:end - at + 3] if at else own[max(0, mine[end] - (end - at) - 3):mine[end]] if end < len(keys) else own
                halt = any(word in HALT and not any(same(key, one) for one in here) for word, key in zip(words[at:end], keys[at:end]))
                part = "".join(keys[at:end])
                if louder:
                    other = here is own or closest(part, "".join(here)) < ALIKE
                else:
                    other = not doubt and end - at >= 3 and closest(part, "".join(own)) < ALIKE
                if halt or other:
                    found.append((at, end))
            at = end
        if not found or found == [(0, len(keys))]:
            return text if found else ""
        first, last = heard[found[0][0]][1], heard[found[-1][1] - 1][2]
        return text[first:last] + (text[last:last + 1] if text[last:last + 1] in ("?", "!", ".") else "")


def words_of(text):
    """[(word, where it begins, where it ends)], each number in figures, because “42” is read aloud as “forty-two”."""
    found = [(plain(word.group()), word.start(), word.end()) for word in re.finditer(r"\w+(?:['’]\w+)?", text)]
    row, at, joined = " ".join(word for word, _, _ in found), 0, []
    for number in re.finditer(IN_WORDS, row):
        first, last = row.count(" ", 0, number.start()), row.count(" ", 0, number.end())
        joined += [*found[at:first], (str(worth(number[0])), found[first][1], found[last][2])]
        at = last + 1
    return joined + found[at:]


def alike(a, b):
    """Whether two words sound so much the same that one can be the other, heard badly."""
    if a == b:
        return True
    return abs(len(a) - len(b)) < 2 and apart(a, b) <= 1 - ALIKE or min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= ALIKE


def fits(heard, own):
    """[(number of a heard word, number of its own word)], in the same order in both, as many and as close together as possible."""
    best = {}                                   # pair: (points, the pair before it)
    for i, a in enumerate(heard):
        for j, b in enumerate(own):
            if alike(a, b):
                points, before = max(((points - 0.05 * (i - x + j - y - 2), (x, y)) for (x, y), (points, _) in best.items() if x < i and y < j),
                                     default=(0, None))
                best[i, j] = (1 + points, before) if points > 0 else (1, None)
    found, pair = [], max(best, key=lambda pair: best[pair][0], default=None)
    while pair:
        found.insert(0, pair)
        pair = best[pair][1]
    return found


def chains(pairs):
    """The pairs in groups that are close together in both texts. “the” and “and” fit everywhere, but not several words in a row."""
    found = []
    for i, j in pairs:
        if found and i - found[-1][-1][0] <= 3 and j - found[-1][-1][1] <= 4:
            found[-1].append((i, j))
        else:
            found.append([(i, j)])
    return found


def closest(a, b):
    """How much of a sounds like some part of b, from 0 to 1."""
    if len(b) <= len(a):
        return SequenceMatcher(None, a, b).ratio()
    return max(SequenceMatcher(None, a, b[at:at + len(a)]).ratio() for at in range(0, len(b) - len(a) + 1, 2))

"""Where speech begins and where it ends, found by loudness alone.

Small recognisers invent words for silence, for a humming fan and for a click, so only what was said may reach them. The noise of the room is measured
all the time. Speech is what stands out from it for long enough and goes up and down as a voice does. A little is kept from before the start, because
the first sound of a word is often the quietest.
"""
from __future__ import annotations

from array import array
from collections import deque
import math

RATE = 16000                    # samples a second; every sound here is mono with 16 bits
FRAME = 320                     # so many samples are judged together: 20 ms
SIZE = FRAME * 2                # and so many bytes they are
SECOND = RATE // FRAME          # frames in a second

BEFORE = 15                     # frames given along from before the start: 300 ms
AFTER = 25                      # and from after the end: 500 ms. The recogniser looks 320 ms ahead before it settles on a word.
QUIETEST = -70.0                # decibels; anything below is silence in any room
ABOVE, STILL = 9.0, 6.0         # so far speech stands out from the noise when it begins, and while it goes on
SHORTEST = 7                    # loud frames in the shortest word: 140 ms
SWING = 4.0                     # decibels; a voice goes up and down more than this, a fan or a hum does not


def loudness(frame, before=(0, 0.0)):
    """Decibels below the loudest possible, and what the next frame needs to know. Tones below 180 Hz count less: they are hum and rumble, and hardly
    any speech."""
    last, high = before
    total = 0.0
    for now in array("h", frame):
        high = now - last + 0.93 * high
        last = now
        total += high * high
    return 10 * math.log10(total / FRAME / 2 ** 30 + 1e-10), (last, high)


class Turn:
    """One turn of the owner. take() is given the sound as it arrives and returns the part of it that belongs to speech."""

    def __init__(self):
        self.rest, self.last = b"", (0, 0.0)
        self.recent = deque(maxlen=3 * SECOND)          # how loud the last three seconds were
        self.kept = deque(maxlen=SECOND)                # frames that were not given along yet
        self.loud = deque(maxlen=BEFORE)                # how loud each of the last frames was, or None when it was quiet
        self.levels = []                                # of the frames of this stretch that stand out from the noise, or since the last cut
        self.speaking = False
        self.spoke = False                              # something was said so far
        self.dead = True                                # nothing but zeros so far, which no open microphone gives
        self.frames = 0                                 # frames heard
        self.begun = 0                                  # the number of the frame in which this stretch became loud
        self.silent, self.unspoken = 0, 0               # how many of the last ones were quiet, and how many were no speech
        self.level = 0.0                                # of the last frame, from 0 to 1, for a meter
        self.under = -99.0                              # decibels; what is quieter than this is somebody far away, and counts as quiet

    @property
    def seconds(self):
        return self.frames / SECOND

    @property
    def silence(self):
        """Seconds since the last loud moment."""
        return self.silent / SECOND

    @property
    def pause(self):
        """Seconds since somebody spoke. Somebody who types meanwhile does not count."""
        return self.unspoken / SECOND

    @property
    def voice(self):
        """Whether this stretch is speech as far as loudness can tell: long enough, and not all the same."""
        if len(self.levels) < SHORTEST:
            return False
        order = sorted(self.levels)
        return order[len(order) * 9 // 10] - order[len(order) // 10] >= SWING

    def loudest(self, without=0):
        """How loud this stretch is, in decibels, without its few loudest moments and without the last frames."""
        levels = sorted(self.levels[:len(self.levels) - without])
        return levels[len(levels) * 9 // 10] if levels else -99.0

    def cut(self):
        """What comes now is judged by itself."""
        self.levels = []

    def end(self):
        """What was said is over. What comes now is something new."""
        self.speaking = self.spoke = False
        self.levels, self.unspoken = [], 0
        self.loud.clear()
        self.kept.clear()

    def take(self, block):
        data, out = self.rest + block, []
        whole = len(data) // SIZE * SIZE
        self.rest = data[whole:]
        for at in range(0, whole, SIZE):
            out += self._frame(data[at:at + SIZE])
        return b"".join(out)

    def _frame(self, frame):
        level, self.last = loudness(frame, self.last)
        self.frames += 1
        self.dead = self.dead and level < -99
        self.recent.append(level)
        # Speech has gaps and a fan has none, so the quietest moments of the last seconds are the noise of the room.
        floor = sorted(self.recent)[len(self.recent) // 20] if len(self.recent) >= 10 else QUIETEST
        floor = max(QUIETEST, floor)
        # The noise of the room itself is no level, or the window would move all day for a fan.
        self.level = min(1.0, max(0.0, (level + 60) / 45)) if level > floor + STILL else 0.0
        loud = level > max(self.under, floor + (STILL if self.speaking else ABOVE))
        self.loud.append(level if loud else None)
        self.silent = 0 if loud else self.silent + 1
        self.unspoken += 1
        if not self.speaking:
            # Until the noise is known, everything is kept: somebody who speaks at once loses nothing.
            while self.frames > SECOND and len(self.kept) >= BEFORE:
                self.kept.popleft()
            self.kept.append(frame)
            last = list(self.loud)[-5:]
            begins = [one for one in last if one is not None]
            if len(begins) < 4:
                return []
            self.speaking, self.levels, self.begun = True, begins, self.frames - len(last) + last.index(begins[0])
            begun = list(self.kept)
            self.kept.clear()
            return begun
        if level > floor + STILL:               # also when it is too quiet for the owner: a voice shows by going up and down
            self.levels.append(level)
            syllable = loud and len(self.loud) - self.loud.count(None) >= 6         # the keys of somebody who types are shorter
            if self.voice and (syllable or not self.spoke):
                self.spoke, self.unspoken = True, 0
        if self.silent > AFTER:
            self.speaking = False
        return [frame]

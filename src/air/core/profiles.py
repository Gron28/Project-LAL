"""Everything in which one model differs from another, in one table. No other file of the core asks which model it is.

The entries for Claude follow its documentation. Those for models on the owner's computers follow what their makers and users write; none of them was
tried with these tools yet.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re


@dataclass(frozen=True)
class Profile:
    places: str = "pixels"      # how the model writes a place: "pixels" of the picture, or "thousand": 0 to 1000 in both directions
    y_first: bool = False       # whether it writes the height before the width
    edge: int = 0               # the longest side of a picture and its tokens, when less than what Device gives by itself; 0: as Device does it
    tokens: int = 0
    pictures: int = 0           # how many pictures stay in the conversation; 0: all of them
    text: int = 12_000          # letters of one part of a text that it reads
    calls: str = "written"      # "native": in the form of its server for tools; "written": as text between <call> and </call>
    think: bool = False         # whether a local model may think before it answers
    temperature: float = 0.0
    room: int = 0               # tokens of context that this way of working needs at least
    effort: str = ""            # Claude: how much it thinks
    compact: int = 0            # Claude: tokens after which the conversation is made shorter, even in the middle of a request
    anew: int = 0               # Claude: tokens after which the next request goes to a new program that knows the words, and not the old pictures

    def place(self, pair, size):
        """What the model wrote as a place, in pixels of the picture. Raises ValueError with the reason when it is none."""
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or any(isinstance(n, bool) or not isinstance(n, (int, float)) for n in pair):
            raise ValueError("a place is written as two numbers: [x, y]")
        across, down = (pair[1], pair[0]) if self.y_first else pair
        wide, high = size
        if self.places == "thousand":
            if not (0 <= across <= 1000 and 0 <= down <= 1000):
                raise ValueError(f"{list(pair)} lies outside of the picture, which goes from 0 to 1000 in both directions")
            return across * (wide - 1) / 1000, down * (high - 1) / 1000
        if not (0 <= across < wide + 0.5 and 0 <= down < high + 0.5):
            raise ValueError(f"{list(pair)} lies outside of the picture, which is {wide} x {high} pixels")
        return min(across, wide - 1), min(down, high - 1)

    def written(self, across, down, size):
        """A place of the picture as this model writes places."""
        if self.places == "thousand":
            across, down = across * 1000 / max(1, size[0] - 1), down * 1000 / max(1, size[1] - 1)
        pair = round(across), round(down)
        return pair[::-1] if self.y_first else pair

    @property
    def unit(self):
        """How places are written, for the description of the tool."""
        order = "[y, x]" if self.y_first else "[x, y]"
        return order + (" in pixels of the last full picture" if self.places == "pixels" else ", each from 0 to 1000 across the last full picture")


# Medium is what these models use when nobody says otherwise. A picture and an act are some 1,500 tokens. Haiku costs five times as much above 100,000
# tokens in one question, and that is also the smallest number that Claude Code takes.
# Every step reads the whole conversation once more, and half of that are pictures of screens that are long gone: some 20 million tokens in a call of
# 250 steps. With a new start at 50,000 it is less than half of that, by a calculation and not by a measurement.
CLAUDE = {"haiku": Profile(effort="medium", compact=100_000, anew=50_000), "sonnet": Profile(effort="medium", compact=200_000, anew=50_000),
          "opus": Profile(effort="medium", compact=200_000, anew=50_000)}

LOCAL = Profile(pictures=3, text=4000, room=16384)
KNOWN = (
    (re.compile(r"gemma", re.I), replace(LOCAL, places="thousand", y_first=True)),
    (re.compile(r"qwen-?3|holo", re.I), replace(LOCAL, places="thousand", calls="native")),
    (re.compile(r"ui-?tars|fara|qwen-?2", re.I), LOCAL),
)


def profile_of(name, claude=False):
    if claude:
        return CLAUDE.get(name, CLAUDE["sonnet"])
    return next((profile for form, profile in KNOWN if form.search(name)), LOCAL)

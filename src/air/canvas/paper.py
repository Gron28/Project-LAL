"""Colours, sizes, and the measuring and breaking of text, shared by everything that is laid out.

All sizes here and in the layouts are those of a screen at 100 %. Ruler asks for texts at their real size, and grown() enlarges the finished
shapes, so no layout has to know about scaling.
"""
from __future__ import annotations

import re

from . import shapes

INK, SOFT, FAINT, HAIR, WASH, PAPER = "#191919", "#5f6368", "#c2c2c2", "#e7e7e7", "#f3f4f6", "#ffffff"
ACCENT, TINT, GOLD = "#55640a", "#fbf6cf", "#e2cf00"     # LAL Air is yellow with a touch of green; words and thin lines need the darker one
LINK, HAZE = "#1b64be", "#e8f1fc"       # in the files that it makes: they belong to their owner, and a link is blue there
# Series take these in this order. Neighbours can be told apart with every common kind of colour blindness (checked with a validator).
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
BODY, SMALL, HEAD = 15, 12.5, 17
BASE = 0.8                              # the share of a line above its baseline, nearly the same in all common fonts

# Spaces, one sign of a script without spaces, where a line may end after every sign, or everything up to the next of these.
SIGN = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7a3"
WORD = re.compile(rf"[ \n\t]+|[{SIGN}]|[^ \n\t{SIGN}]+")


class Ruler:
    """The size of texts. It remembers them, because each question to a screen helper has to cross a pipe."""

    def __init__(self, measure, scale=1.0):
        self.measure, self.scale, self.known = measure, scale, {}

    def learn(self, wanted):
        """Ask for many at once: [(text, size, bold, mono)]."""
        new = [item for item in dict.fromkeys(wanted) if item not in self.known]
        if new:
            sizes = self.measure([{"text": text, "size": size * self.scale, "bold": bold, "mono": mono} for text, size, bold, mono in new])
            self.known.update((item, (wide / self.scale, tall / self.scale)) for item, (wide, tall) in zip(new, sizes))

    def size(self, text, size=BODY, bold=False, mono=False):
        item = (text, size, bold, mono)
        if item not in self.known:
            self.learn([item])
        return self.known[item]

    def width(self, text, size=BODY, bold=False, mono=False):
        return self.size(text, size, bold, mono)[0]

    def widest(self, texts, size=BODY, bold=False):
        self.learn((text, size, bold, False) for text in texts)
        return max((self.width(text, size, bold) for text in texts), default=0)

    def tall(self, size=BODY):
        """The height of one line of text, without the space between lines."""
        return self.size("Hg", size)[1]

    def wrap(self, runs, width, size=BODY, bold=False):
        """Lines no wider than `width`, from a text or from runs of (words, bold, mono). Each line is [(x, words, bold, mono)]."""
        words, spaced = [], True        # [(a space before it, [(text, bold, mono)])]: a bold word and the comma after it belong together
        for text, bold, mono in [(runs, bold, False)] if isinstance(runs, str) else runs:
            for token in WORD.findall(text):
                if token[0] in " \n\t":
                    spaced = True
                    continue
                if spaced or re.match(f"[{SIGN}]", token):
                    words.append((spaced, []))
                words[-1][1].append((token, bold, mono))
                spaced = False
        self.learn([(text, small(size, mono), bold, mono) for _, parts in words for text, bold, mono in parts]
                   + [("n n", size, False, False), ("nn", size, False, False)])
        space = self.width("n n", size) - self.width("nn", size)       # a space alone measures nothing on some systems
        lines, line, x = [], [], 0
        for spaced, parts in words:
            gap, whole = space if spaced and line else 0, sum(self.width(text, small(size, mono), bold, mono) for text, bold, mono in parts)
            if line and x + gap + whole > width:
                lines.append(line)
                line, x, gap = [], 0, 0
            for text, bold, mono in parts:
                for piece in [text] if whole <= width else self.split(text, width, size, bold, mono):
                    wide = self.width(piece, small(size, mono), bold, mono)
                    if line and x + gap + wide > width:
                        lines.append(line)
                        line, x, gap = [], 0, 0
                    if line and line[-1][2:] == (bold, mono):
                        line[-1] = (line[-1][0], line[-1][1] + (" " if gap else "") + piece, bold, mono)
                    else:
                        line.append((x + gap, piece, bold, mono))
                    x, gap = x + gap + wide, 0
        return lines + [line] if line else lines

    def split(self, word, width, size, bold, mono):
        """A word that is wider than the line, such as a path, in parts that fit."""
        size, parts, x = small(size, mono), [""], 0
        self.learn((char, size, bold, mono) for char in word)
        for char in word:
            wide = self.width(char, size, bold, mono)
            if parts[-1] and x + wide > width:
                parts.append("")
                x = 0
            parts[-1] += char
            x += wide
        return parts

    def reach(self, lines, size=BODY):
        """The width of the widest of these lines."""
        return max((line[-1][0] + self.width(line[-1][1], small(size, line[-1][3]), *line[-1][2:]) for line in lines if line), default=0)

    def write(self, line, x, y, size=BODY, color=INK):
        """The shapes of one line; y is its top. Code stands on a grey ground."""
        tall, result = self.tall(size), []
        for left, words, bold, mono in line:
            wide, own = self.size(words, small(size, mono), bold, mono)
            if mono:
                result.append(shapes.box(x + left - 3, y + 1, wide + 6, tall - 1, r=4, fill=WASH))
            result.append(shapes.text(x + left, y + BASE * (tall - own), words, size=small(size, mono), bold=bold, mono=mono, color=color))
        return result


def small(size, mono):
    """Letters of the same width look larger than others, so they are set a little smaller."""
    return size - 1.5 if mono else size


def grown(drawing, scale):
    """The shapes at the scaling of a monitor. Edges of boxes come to lie on whole pixels, or thin lines would be blurred."""
    result = []
    for shape in drawing:
        shape = dict(shape)
        if "points" in shape:
            shape["points"] = [[round(x * scale, 2), round(y * scale, 2)] for x, y in shape["points"]]
        else:
            shape["x"], shape["y"] = round(shape["x"] * scale, 2), round(shape["y"] * scale, 2)
            if "w" in shape:
                right, bottom = round(shape["x"] + shape["w"] * scale), round(shape["y"] + shape["h"] * scale)
                shape["x"], shape["y"] = round(shape["x"]), round(shape["y"])
                shape["w"], shape["h"] = max(1, right - shape["x"]), max(1, bottom - shape["y"])
        for key in ("r", "width", "dash", "size"):
            if key in shape:
                shape[key] = round(shape[key] * scale, 2)
        result.append(shape)
    return result

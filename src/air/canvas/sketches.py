"""Simple pictures from named things. The model says what stands beside what; how a tree looks, how large it is and where it goes is known here.

A picture is 100 wide. A ready thing is itself a small sketch on a square of 100 by 100. In PARTS each piece is written as: shape, numbers, colour,
width of its line. "*" is the colour that was asked for, "*-" a darker and "*+" a lighter one.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math

from . import shapes
from .blocks import Part
from .paper import INK

COLORS = {"red": "#e5484d", "orange": "#f5833a", "yellow": "#ffc93c", "green": "#4fae63", "blue": "#3b82e6", "purple": "#8e5bd0", "pink": "#f07aa8",
          "brown": "#9a6a48", "grey": "#8d95a0", "black": "#23272e", "white": "#ffffff", "gold": "#e8b03a", "silver": "#c3cad3", "beige": "#ead9be",
          "cream": "#fbf1dc", "turquoise": "#35bfb4", "teal": "#138a8a", "navy": "#1f3a6d", "sky": "#9fd0f5", "lime": "#9bd13c", "violet": "#7a5be0",
          "maroon": "#a13d43", "tan": "#d2b48c", "skin": "#f2c7a2", "cyan": "#45c4de", "magenta": "#d6409f", "olive": "#8a8f3c", "sand": "#efd9a7",
          "amber": "#ffad33"}
SKY = "#e2eefa"                         # the usual background: white clouds and snow can be seen on it

LINES = {"line", "curve", "polygon", "blob"}           # these are given by their points instead of a middle and a size

# name: (usual colour, its width compared to its height, pieces). Without pieces it is a plain form.
PARTS = {
    "circle": ("blue", 1, ""), "oval": ("blue", 1.5, ""), "box": ("blue", 1.3, ""), "triangle": ("orange", 1.1, ""),
    "star": ("yellow", 1, ""), "heart": ("red", 1.05, ""), "ring": ("grey", 1, ""), "moon": ("yellow", 0.8, ""),
    "sun": ("yellow", 1, "burst 50 50 100 100 amber | circle 50 50 62 62 *"),
    "cloud": ("white", 1.75, "circle 22 68 42 64 * | circle 46 44 46 80 * | circle 74 62 46 76 * | box 48 80 50 40 *"),
    "rain": ("blue", 1.4, "line 16 6 8 40 * 8 | line 46 6 38 40 * 8 | line 76 6 68 40 * 8 | line 32 54 24 88 * 8 | line 62 54 54 88 * 8 | "
             "line 92 54 84 88 * 8"),
    "drop": ("blue", 0.7, "drop 50 50 100 100 * | curve 26 62 32 80 48 86 *+ 6"),
    "flame": ("orange", 0.72, "drop 50 50 100 100 * | drop 50 70 52 58 yellow"),
    "tree": ("green", 0.8, "polygon 43 100 46 55 54 55 57 100 brown | circle 28 44 50 40 * | circle 72 44 50 40 * | circle 50 25 60 48 * | "
             "circle 50 50 52 34 *"),
    "pine": ("green", 0.62, "box 50 92 14 16 brown | triangle 50 66 96 44 *- | triangle 50 44 78 42 * | triangle 50 21 56 42 *"),
    "flower": ("pink", 0.6, "line 50 40 50 100 green 8 | oval 64 78 24 10 green | oval 36 86 24 10 green | circle 50 12 30 18 * | "
               "circle 24 22 30 18 * | circle 76 22 30 18 * | circle 34 40 30 18 * | circle 66 40 30 18 * | circle 50 27 28 17 yellow"),
    "mountain": ("grey", 1.5, "polygon 0 100 46 0 63 30 72 20 100 100 * | polygon 46 0 33 28 41 37 48 28 55 38 63 30 white"),
    "house": ("cream", 1, "box 76 20 9 26 tan | box 50 69 76 62 * | polygon 1 44 50 3 99 44 maroon | box 50 84 17 32 brown | "
              "circle 55.5 85 2.6 2.6 yellow | box 27 65 17 17 sky | box 73 65 17 17 sky | line 27 57 27 73 white 3 | line 19 65 35 65 white 3 | "
              "line 73 57 73 73 white 3 | line 65 65 81 65 white 3"),
    "person": ("blue", 0.44, "line 40 62 36 96 navy 12 | line 60 62 64 96 navy 12 | line 28 34 12 58 skin 9 | line 72 34 88 58 skin 9 | "
               "polygon 22 32 36 25 64 25 78 32 70 66 30 66 * | circle 50 12 44 20 skin"),
    "snowman": ("white", 0.62, "circle 50 76 76 48 * | circle 50 40 54 34 * | circle 50 17 38 24 * | line 26 38 6 26 brown 3 | "
                "line 74 38 94 26 brown 3 | circle 43 15 5 3 black | circle 57 15 5 3 black | polygon 50 17 50 21 68 21 orange | "
                "circle 50 36 5 3 black | circle 50 45 5 3 black"),
    "cat": ("orange", 0.78, "curve 78 88 104 78 90 52 * 12 | oval 50 74 62 52 * | triangle 26 15 26 26 * | triangle 74 15 26 26 * | "
            "triangle 27 17 13 14 pink | triangle 73 17 13 14 pink | oval 50 32 68 44 * | circle 36 30 9 8 black | circle 64 30 9 8 black | "
            "oval 50 39 8 5 pink | curve 50 43 44 48 38 45 *- 2.8 | curve 50 43 56 48 62 45 *- 2.8 | line 14 36 30 39 *- 2.4 | "
            "line 14 45 30 43 *- 2.4 | line 86 36 70 39 *- 2.4 | line 86 45 70 43 *- 2.4 | oval 38 96 20 8 *+ | oval 62 96 20 8 *+"),
    "dog": ("brown", 0.78, "curve 76 86 100 76 98 56 * 12 | oval 50 74 60 52 * | oval 50 30 58 44 * | oval 20 32 20 42 *- | oval 80 32 20 42 *- | "
            "oval 50 42 34 24 *+ | circle 38 26 8 7 black | circle 62 26 8 7 black | oval 50 36 12 8 black | curve 40 45 50 51 60 45 black 2.8 | "
            "oval 38 96 20 8 *+ | oval 62 96 20 8 *+"),
    "bird": ("blue", 1.35, "line 44 78 42 100 orange 3.5 | line 56 78 58 100 orange 3.5 | polygon 24 46 0 30 4 58 *- | oval 48 54 62 56 * | "
             "circle 74 30 34 46 * | polygon 89 24 100 32 89 38 orange | circle 78 25 5 7 black | oval 42 52 36 28 *-"),
    "fish": ("orange", 1.7, "polygon 26 50 0 16 0 84 *- | polygon 44 26 62 4 70 28 *- | oval 58 50 76 70 * | circle 80 40 7 12 white | "
             "circle 81 40 3.6 6 black | curve 64 34 56 50 64 66 *- 3"),
    "car": ("red", 2, "polygon 22 46 34 12 68 12 82 46 * | polygon 30 44 38 20 50 20 50 44 sky | polygon 54 44 54 20 65 20 74 44 sky | "
            "box 50 60 98 36 * | circle 24 80 20 40 black | circle 76 80 20 40 black | circle 24 80 9 18 silver | circle 76 80 9 18 silver | "
            "box 95 56 6 10 yellow"),
    "boat": ("red", 1.05, "line 50 6 50 74 brown 6 | polygon 54 8 54 64 92 64 white | polygon 46 18 46 64 16 64 cream | "
             "polygon 4 70 96 70 80 98 20 98 *"),
    "rocket": ("silver", 0.55, "drop 50 88 26 24 orange | polygon 30 52 4 82 34 78 red | polygon 70 52 96 82 66 78 red | oval 50 43 52 86 * | "
               "circle 50 36 25 14 navy | circle 50 36 16 9 sky"),
    "balloon": ("red", 0.5, "curve 50 56 44 72 54 86 50 100 grey 3 | oval 50 28 100 56 * | triangle 50 57 14 6 * | oval 32 20 14 14 *+"),
    "planet": ("gold", 1.5, "curve 3 50 12 42 30 37 50 35 70 37 88 42 97 50 tan 7 | circle 50 50 62 93 * | "
               "curve 3 50 12 58 30 63 50 65 70 63 88 58 97 50 tan 7"),
    "computer": ("grey", 1.3, "box 50 38 92 72 black | box 50 37 84 62 * | box 50 82 12 16 silver | box 50 92 46 7 silver"),
    "phone": ("sky", 0.5, "box 50 50 100 100 black | box 50 47 86 80 * | circle 50 94 12 6 silver"),
    "earth": ("blue", 1, "circle 50 50 100 100 * | blob 20 22 36 12 50 18 48 32 38 40 36 52 26 46 14 38 green | "
              "blob 34 56 48 60 50 70 42 86 36 92 32 76 green | blob 64 24 80 24 92 40 94 56 84 68 74 80 68 62 60 48 58 34 green"),
    "face": ("yellow", 1, "circle 50 50 100 100 * | oval 34 39 10 16 black | oval 66 39 10 16 black | curve 25 61 36 74 50 79 64 74 75 61 black 5"),
    "sadface": ("yellow", 1, "circle 50 50 100 100 * | oval 34 39 10 16 black | oval 66 39 10 16 black | "
                "curve 27 77 37 66 50 62 63 66 73 77 black 5"),
    "robot": ("silver", 0.7, "line 50 14 50 4 grey 3 | circle 50 4 9 6.3 red | box 50 24 58 24 * | circle 37 22 13 9 white | "
              "circle 63 22 13 9 white | circle 37 22 6 4 black | circle 63 22 6 4 black | line 38 31 62 31 grey 3 | line 16 46 7 66 grey 9 | "
              "line 84 46 93 66 grey 9 | box 50 57 68 38 * | box 50 51 38 13 sky | circle 38 67 8 5.6 red | circle 50 67 8 5.6 yellow | "
              "circle 62 67 8 5.6 green | box 35 86 16 20 grey | box 65 86 16 20 grey | box 33 96 24 7 black | box 67 96 24 7 black"),
    "butterfly": ("purple", 1.15, "oval 26 32 48 52 * | oval 74 32 48 52 * | oval 31 74 38 40 *- | oval 69 74 38 40 *- | oval 25 31 22 24 *+ | "
                  "oval 75 31 22 24 *+ | circle 31 76 14 16 *+ | circle 69 76 14 16 *+ | curve 50 20 45 8 36 3 black 2 | "
                  "curve 50 20 55 8 64 3 black 2 | oval 50 52 8 66 black"),
    "rabbit": ("silver", 0.62, "oval 36 19 17 38 * | oval 64 19 17 38 * | oval 36 20 8 27 pink | oval 64 20 8 27 pink | oval 50 76 66 46 * | "
               "oval 50 46 60 33 * | circle 37 43 8 5 black | circle 63 43 8 5 black | oval 50 50 9 4 pink | curve 50 52 44 56 38 54 black 2.4 | "
               "curve 50 52 56 56 62 54 black 2.4 | oval 50 80 36 26 *+ | oval 34 97 26 6 *+ | oval 66 97 26 6 *+"),
    "elephant": ("grey", 1.35, "curve 90 40 97 52 95 66 *- 2.6 | box 50 80 13 38 *- | box 85 80 12 38 *- | oval 62 48 70 62 * | "
                 "box 39 81 14 38 * | box 74 81 14 38 * | circle 25 36 38 50 * | curve 12 40 5 58 6 76 13 88 20 84 * 9 | oval 38 38 26 46 *- | "
                 "circle 18 31 4 5.4 black | curve 17 55 12 64 5 65 white 3"),
    "pig": ("pink", 1.05, "triangle 20 16 28 30 *- | triangle 80 16 28 30 *- | circle 50 53 92 90 * | oval 50 63 38 27 *- | "
            "oval 42 63 7 11 maroon | oval 58 63 7 11 maroon | circle 31 41 8 9 black | circle 69 41 8 9 black"),
    "lion": ("gold", 1, "burst 50 50 100 100 brown | circle 27 24 20 20 * | circle 73 24 20 20 * | circle 50 52 66 66 * | circle 37 45 7 8 black | "
             "circle 63 45 7 8 black | oval 50 65 32 23 *+ | oval 50 57 13 8 black | curve 50 61 44 68 38 66 black 2.4 | "
             "curve 50 61 56 68 62 66 black 2.4"),
    "bear": ("brown", 1.05, "circle 19 20 30 31 * | circle 81 20 30 31 * | circle 19 21 16 17 *+ | circle 81 21 16 17 *+ | circle 50 54 90 90 * | "
             "circle 34 44 8 9 black | circle 66 44 8 9 black | oval 50 68 42 32 *+ | oval 50 59 15 10 black | curve 50 64 43 73 36 70 black 2.6 | "
             "curve 50 64 57 73 64 70 black 2.6"),
    "duck": ("yellow", 1.15, "polygon 14 62 0 44 30 50 * | oval 46 70 76 52 * | circle 74 29 36 41 * | polygon 89 24 100 32 89 39 orange | "
             "circle 79 23 5 6 black | oval 42 68 40 27 *-"),
    "turtle": ("green", 1.7, "oval 91 52 18 30 lime | circle 95 46 3 5 black | oval 24 84 14 30 lime | oval 70 84 14 30 lime | "
               "triangle 8 74 14 14 lime | dome 48 44 76 72 * | circle 36 48 15 26 *- | circle 60 48 15 26 *- | circle 48 24 13 20 *- | "
               "box 48 80 80 8 *-"),
    "whale": ("blue", 1.75, "curve 36 20 34 10 26 4 sky 3 | curve 36 20 38 10 46 4 sky 3 | polygon 78 50 86 12 93 28 104 20 94 60 *- | "
              "blob 2 58 16 28 46 22 74 38 94 52 80 80 48 96 14 88 * | blob 5 68 30 74 60 78 78 74 60 92 30 94 12 86 *+ | circle 20 53 4 7 black | "
              "oval 44 82 18 14 *-"),
    "apple": ("red", 0.92, "circle 35 62 62 74 * | circle 65 62 62 74 * | curve 50 32 50 18 56 6 brown 6 | oval 71 15 30 13 green | "
              "oval 26 50 10 19 *+"),
    "banana": ("yellow", 1.3, "blob 6 16 14 12 24 44 48 66 78 66 94 54 99 62 82 88 50 94 20 72 * | circle 9 12 9 12 brown | "
               "curve 16 30 28 60 56 78 88 68 *- 2.4"),
    "cake": ("pink", 1.15, "oval 50 91 100 17 silver | box 50 72 80 38 cream | box 50 56 84 16 * | circle 18 64 12 14 * | circle 34 66 12 14 * | "
             "circle 50 64 12 14 * | circle 66 66 12 14 * | circle 82 64 12 14 * | line 30 48 30 26 blue 5 | line 50 48 50 26 green 5 | "
             "line 70 48 70 26 purple 5 | drop 30 15 8 17 orange | drop 50 15 8 17 orange | drop 70 15 8 17 orange"),
    "cup": ("red", 1.1, "curve 72 42 98 40 97 72 68 74 * 8 | curve 32 20 27 13 33 7 28 0 grey 3 | curve 52 20 47 13 53 7 48 0 grey 3 | "
            "polygon 8 30 78 30 70 92 16 92 * | oval 43 30 70 13 *- | oval 43 31 58 8 brown | oval 43 95 84 9 *+"),
    "book": ("blue", 1.45, "polygon 50 20 2 10 2 88 50 98 98 88 98 10 * | polygon 50 22 7 10 7 80 50 91 cream | "
             "polygon 50 22 93 10 93 80 50 91 white | line 50 22 50 91 grey 1.6 | line 15 28 42 35 grey 1.8 | line 15 42 42 49 grey 1.8 | "
             "line 15 56 42 63 grey 1.8 | line 58 35 85 28 grey 1.8 | line 58 49 85 42 grey 1.8 | line 58 63 85 56 grey 1.8"),
    "bulb": ("yellow", 0.66, "circle 50 35 96 63 * | polygon 26 56 74 56 66 74 34 74 * | curve 38 44 44 34 50 44 56 34 62 44 orange 4 | "
             "line 38 44 42 72 orange 3 | line 62 44 58 72 orange 3 | box 50 78 40 8 grey | box 50 86 40 7 silver | box 50 94 26 8 grey"),
    "clock": ("blue", 1, "circle 50 50 100 100 * | circle 50 50 84 84 white | line 50 11 50 18 black 3 | line 50 89 50 82 black 3 | "
              "line 11 50 18 50 black 3 | line 89 50 82 50 black 3 | line 50 50 50 24 black 5 | line 50 50 69 60 black 5 | circle 50 50 9 9 *"),
    "castle": ("grey", 1.15, "box 14 60 26 80 *- | box 86 60 26 80 *- | triangle 14 12 32 24 maroon | triangle 86 12 32 24 maroon | "
               "box 50 70 56 60 * | box 27 38 9 9 * | box 42 38 9 9 * | box 58 38 9 9 * | box 73 38 9 9 * | dome 50 68 22 16 brown | "
               "box 50 88 22 25 brown | box 14 46 7 13 navy | box 86 46 7 13 navy | box 32 58 6 11 navy | box 68 58 6 11 navy"),
    "umbrella": ("red", 1, "line 50 40 50 88 brown 4 | curve 50 86 49 96 40 97 35 89 brown 4 | dome 50 27 100 50 * | dome 50 27 34 50 *+ | "
                 "line 50 8 50 1 brown 4"),
    "mushroom": ("red", 0.95, "box 50 74 30 50 cream | dome 50 31 100 58 * | circle 26 42 13 13 white | circle 52 19 15 15 white | "
                 "circle 76 42 12 12 white"),
    "gift": ("red", 1, "box 50 66 84 64 * | box 50 39 96 19 *- | box 50 64 14 68 yellow | oval 36 20 27 17 yellow | oval 64 20 27 17 yellow | "
             "circle 50 25 12 12 gold"),
    "guitar": ("brown", 0.4, "box 50 30 13 54 black | box 50 6 24 12 *- | circle 50 60 66 27 * | circle 50 82 92 36 * | circle 50 68 28 11 black | "
               "box 50 88 38 3.4 black | line 46 6 46 88 cream 1.6 | line 54 6 54 88 cream 1.6"),
    "bicycle": ("red", 1.6, "ring 21 69 38 60.8 black | ring 79 69 38 60.8 black | line 21 69 38 32 * 3.4 | line 38 32 67 32 * 3.4 | "
                "line 67 32 47 69 * 3.4 | line 47 69 21 69 * 3.4 | line 47 69 34 18 * 3.4 | line 79 69 63 14 * 3.4 | line 27 17 41 17 black 5 | "
                "curve 56 12 63 13 71 8 black 3.4 | circle 47 69 7 11 black"),
    "table": ("brown", 1.7, "box 14 60 8 80 *- | box 86 60 8 80 *- | box 50 12 100 18 *"),
    "chair": ("brown", 0.62, "box 14 50 14 100 *- | box 14 28 18 52 * | box 50 58 86 11 * | box 87 80 13 40 *-"),
    "bus": ("yellow", 1.75, "box 50 45 98 76 * | box 14 32 16 28 sky | box 34 32 16 28 sky | box 54 32 16 28 sky | box 80 32 26 28 sky | "
            "box 50 60 98 5 *- | circle 24 82 20 35 black | circle 76 82 20 35 black | circle 24 82 9 16 silver | circle 76 82 9 16 silver | "
            "box 97 68 4 9 white"),
    "train": ("green", 2.1, "box 24 42 38 60 *- | box 24 12 44 9 black | box 15 34 12 22 sky | box 33 34 12 22 sky | box 66 52 54 40 * | "
              "box 82 24 9 24 black | box 82 11 14 9 black | polygon 90 72 100 88 88 88 grey | circle 16 84 14 29 black | "
              "circle 38 84 14 29 black | circle 60 84 14 29 black | circle 80 84 14 29 black | circle 95 46 5 10 yellow"),
    "airplane": ("silver", 2.2, "polygon 12 44 2 6 14 6 28 40 red | polygon 48 44 58 14 66 14 62 44 *- | "
                 "blob 3 42 14 32 60 28 88 34 99 48 88 60 60 64 16 56 * | polygon 40 52 60 52 40 94 28 94 *- | circle 32 43 4 8.8 blue | "
                 "circle 42 43 4 8.8 blue | circle 52 43 4 8.8 blue | circle 62 43 4 8.8 blue | polygon 78 36 88 37 93 44 78 44 blue"),
    "ball": ("red", 1, "circle 50 50 100 100 * | curve 50 1 27 26 27 74 50 99 white 5 | curve 50 1 73 26 73 74 50 99 white 5"),
    "horse": ("brown", 1.2, "curve 86 42 97 52 93 78 *- 7 | box 40 80 8 38 *- | box 72 80 8 38 *- | oval 60 53 58 34 * | "
              "polygon 27 12 43 10 58 42 36 60 * | blob 40 5 42 18 30 28 10 34 4 27 14 14 28 6 * | triangle 37 5 7 10 * | "
              "curve 42 6 50 18 56 36 *- 6 | box 47 80 9 38 * | box 80 80 9 38 * | circle 26 15 3.4 4.4 black | box 47 97 10 6 black | "
              "box 80 97 10 6 black | box 40 97 9 6 black | box 72 97 9 6 black"),
    "cow": ("white", 1.4, "curve 94 34 99 50 96 68 black 2 | box 36 82 7 34 *- | box 76 82 7 34 *- | "
            "blob 28 30 60 25 92 28 97 46 92 68 60 72 34 70 24 50 * | blob 46 27 62 25 66 42 54 52 42 42 black | "
            "blob 76 40 92 34 95 54 84 64 74 56 black | box 44 84 8 32 * | box 86 84 8 32 * | oval 68 74 13 10 pink | oval 5 28 11 9 black | "
            "oval 33 28 11 9 black | curve 12 18 8 13 9 6 cream 3 | curve 26 18 30 13 29 6 cream 3 | oval 19 34 24 38 * | oval 19 47 22 17 pink | "
            "circle 14 30 3.4 4.8 black | circle 24 30 3.4 4.8 black | circle 15 46 2.4 3.4 maroon | circle 23 46 2.4 3.4 maroon"),
    "sheep": ("white", 1.25, "box 38 88 6 24 black | box 50 88 6 24 black | box 68 88 6 24 black | box 80 88 6 24 black | circle 42 46 36 45 * | "
              "circle 60 38 38 46 * | circle 78 46 36 45 * | circle 48 62 36 42 * | circle 74 62 36 42 * | circle 61 60 40 46 * | "
              "oval 8 38 14 9 black | oval 32 38 14 9 black | oval 20 46 21 36 black | circle 20 27 22 20 * | circle 16 43 4.4 5.5 white | "
              "circle 24 43 4.4 5.5 white"),
    "chicken": ("cream", 1, "line 46 78 46 97 orange 3.4 | line 60 78 60 97 orange 3.4 | polygon 70 46 98 20 97 66 *- | oval 55 61 68 46 * | "
                "oval 28 38 26 50 * | circle 19 11 11 12 red | circle 28 8 11 13 red | circle 36 13 10 11 red | circle 27 23 25 25 * | "
                "polygon 16 19 2 26 16 31 orange | oval 17 37 8 13 red | circle 23 21 4.6 4.6 black | oval 62 60 36 25 *-"),
    "penguin": ("navy", 0.64, "oval 36 96 26 8 orange | oval 64 96 26 8 orange | oval 11 56 19 44 *- | oval 89 56 19 44 *- | oval 50 51 80 92 * | "
                "oval 50 64 54 62 white | circle 37 26 30 21 white | circle 63 26 30 21 white | circle 40 26 8 5 black | circle 60 26 8 5 black | "
                "polygon 39 32 61 32 50 42 orange"),
    "owl": ("brown", 0.76, "triangle 21 13 24 24 * | triangle 79 13 24 24 * | oval 50 54 84 88 * | oval 10 62 17 46 *- | oval 90 62 17 46 *- | "
            "oval 50 73 50 44 *+ | circle 32 35 36 27 white | circle 68 35 36 27 white | circle 34 35 16 12 black | circle 66 35 16 12 black | "
            "polygon 42 44 58 44 50 56 orange | oval 38 97 16 6 orange | oval 62 97 16 6 orange"),
    "frog": ("green", 1.2, "oval 18 86 34 26 *- | oval 82 86 34 26 *- | oval 50 65 82 60 * | circle 26 25 29 35 * | circle 74 25 29 35 * | "
             "circle 26 24 18 22 white | circle 74 24 18 22 white | circle 27 25 9 11 black | circle 73 25 9 11 black | "
             "curve 22 60 36 72 50 75 64 72 78 60 *- 4 | oval 34 95 20 10 * | oval 66 95 20 10 *"),
    "snake": ("green", 1.7, "curve 98 90 84 66 68 82 54 92 44 70 32 62 22 80 12 66 18 28 * 9 | oval 18 20 18 28 * | circle 14 15 3 5 black | "
              "circle 22 15 3 5 black | line 18 33 18 44 red 1.4 | circle 46 78 4 6 *- | circle 66 84 4 6 *- | circle 28 70 4 6 *-"),
    "bee": ("yellow", 1.3, "oval 44 22 26 42 sky | oval 64 22 26 42 sky | polygon 84 54 100 62 84 70 black | oval 54 62 68 56 * | "
            "box 47 62 8 55 black | box 64 62 8 52 black | circle 20 58 25 33 black | circle 14 53 6 8 white | curve 16 42 12 30 4 28 black 2 | "
            "curve 24 42 24 30 18 24 black 2"),
    "spider": ("black", 1.35, "curve 40 42 20 22 5 42 * 3 | curve 38 52 16 42 2 66 * 3 | curve 38 62 18 62 6 90 * 3 | "
               "curve 42 72 28 78 20 98 * 3 | curve 60 42 80 22 95 42 * 3 | curve 62 52 84 42 98 66 * 3 | curve 62 62 82 62 94 90 * 3 | "
               "curve 58 72 72 78 80 98 * 3 | circle 50 62 38 51 * | circle 50 30 24 32 * | circle 45 28 7 9 white | circle 55 28 7 9 white | "
               "circle 46 29 3 4 black | circle 54 29 3 4 black"),
    "crab": ("red", 1.6, "curve 26 66 12 66 6 90 * 4 | curve 30 74 20 78 16 98 * 4 | curve 74 66 88 66 94 90 * 4 | curve 70 74 80 78 84 98 * 4 | "
             "curve 24 58 8 50 13 28 * 6 | curve 76 58 92 50 87 28 * 6 | circle 13 20 17 30 * | circle 87 20 17 30 * | "
             "triangle 13 9 7 20 white | triangle 87 9 7 20 white | line 40 40 40 22 * 4 | line 60 40 60 22 * 4 | oval 50 64 58 54 * | "
             "circle 40 18 12 19 white | circle 60 18 12 19 white | circle 41 19 6 10 black | circle 59 19 6 10 black | "
             "curve 40 70 50 80 60 70 black 2.4"),
    "octopus": ("purple", 1.15, "curve 28 52 14 62 18 80 4 86 * 9 | curve 38 58 28 74 32 88 20 95 * 9 | curve 46 60 42 80 44 95 * 9 | "
                "curve 54 60 58 80 56 95 * 9 | curve 62 58 72 74 68 88 80 95 * 9 | curve 72 52 86 62 82 80 96 86 * 9 | oval 50 34 60 68 * | "
                "circle 39 36 14 17 white | circle 61 36 14 17 white | circle 41 38 7 8 black | circle 59 38 7 8 black | "
                "curve 42 53 50 58 58 53 black 2.4"),
    "shark": ("grey", 2, "polygon 76 50 100 18 92 52 100 90 * | polygon 38 40 54 6 62 40 * | polygon 38 66 30 94 54 68 *- | "
              "blob 1 56 20 38 52 33 84 48 60 68 24 72 * | blob 5 61 26 62 58 62 40 70 18 70 *+ | circle 17 49 3 6 black | "
              "line 31 44 29 57 *- 1.2 | line 35 44 33 57 *- 1.2 | curve 5 62 12 65 20 62 black 1.2"),
    "dinosaur": ("green", 1.3, "polygon 74 46 100 78 97 84 66 72 * | box 48 84 10 32 *- | box 72 84 10 32 *- | oval 60 60 54 42 * | "
                 "curve 42 60 32 42 27 16 * 11 | blob 34 6 34 18 20 22 4 20 6 12 20 5 * | box 41 85 10 30 * | box 79 85 10 30 * | "
                 "circle 20 11 3 4 black | curve 6 18 13 19 20 17 black 1.2 | circle 52 48 7 9 *- | circle 64 45 7 9 *- | circle 75 52 6 8 *-"),
    "dragon": ("green", 1.3, "curve 76 66 92 78 95 56 * 6 | triangle 95 47 10 15 *- | polygon 54 48 44 12 60 22 70 4 78 22 94 16 78 54 orange | "
               "box 50 88 9 24 *- | box 72 88 9 24 *- | oval 62 66 46 38 * | curve 46 64 38 48 34 32 * 11 | polygon 38 20 50 8 44 26 *- | "
               "blob 44 20 42 34 30 38 16 36 18 26 30 18 * | oval 63 74 32 20 *+ | box 43 89 9 22 * | box 80 89 9 22 * | "
               "circle 31 25 3.6 5 yellow | circle 31 25 1.6 3.4 black | blob 16 33 9 26 0 33 9 40 orange | blob 16 33 11 30 5 33 11 37 yellow"),
    "monkey": ("brown", 1.15, "circle 12 48 24 28 * | circle 88 48 24 28 * | circle 12 48 13 16 tan | circle 88 48 13 16 tan | "
               "circle 50 50 78 98 * | circle 38 42 32 38 tan | circle 62 42 32 38 tan | oval 50 70 56 44 tan | circle 39 43 8 10 black | "
               "circle 61 43 8 10 black | circle 46 60 3 4 brown | circle 54 60 3 4 brown | curve 34 73 42 81 50 83 58 81 66 73 black 2.4"),
    "mouse": ("grey", 1.6, "curve 84 74 96 78 99 54 pink 2.6 | oval 56 66 66 56 * | circle 36 26 24 38 * | circle 36 26 15 24 pink | "
              "polygon 4 68 38 40 44 88 * | circle 4 67 6 10 pink | circle 22 57 4 7 black | oval 34 95 14 9 pink | oval 70 95 14 9 pink"),
    "fox": ("orange", 1.05, "triangle 17 18 28 36 * | triangle 83 18 28 36 * | triangle 17 22 14 22 black | triangle 83 22 14 22 black | "
            "blob 3 38 26 26 74 26 97 38 80 66 50 98 20 66 * | blob 5 42 32 56 48 90 24 68 white | blob 95 42 68 56 52 90 76 68 white | "
            "circle 34 50 7 9 black | circle 66 50 7 9 black | oval 50 93 13 10 black"),
    "giraffe": ("yellow", 0.72, "curve 90 58 98 64 95 76 brown 4 | box 40 84 7 32 *- | box 76 84 7 32 *- | oval 64 62 58 22 * | "
                "polygon 27 12 43 10 60 56 38 66 * | blob 44 5 44 14 28 18 6 18 6 11 26 4 * | line 34 5 34 0 brown 3 | line 41 5 41 0 brown 3 | "
                "box 48 85 8 30 * | box 86 85 8 30 * | circle 27 9 5 3.4 black | circle 38 22 9 6 brown | circle 43 34 10 6 brown | "
                "circle 48 46 10 7 brown | circle 60 58 11 7 brown | circle 74 58 11 7 brown | circle 68 67 10 6 brown | circle 84 65 8 6 brown"),
    "truck": ("orange", 1.8, "box 35 40 68 72 * | polygon 72 22 88 22 98 48 98 76 72 76 *- | polygon 76 29 86 29 93 48 76 48 sky | "
              "box 50 78 98 7 grey | circle 20 83 18 33 black | circle 46 83 18 33 black | circle 82 83 18 33 black | circle 20 83 8 14 silver | "
              "circle 46 83 8 14 silver | circle 82 83 8 14 silver"),
    "helicopter": ("red", 1.6, "polygon 50 44 95 36 95 46 56 66 * | box 95 34 4 34 grey | box 36 22 4 16 grey | box 36 13 72 6 black | "
                   "oval 36 58 58 56 * | blob 9 58 16 40 32 34 34 58 sky | line 24 82 24 95 black 2.4 | line 48 82 48 95 black 2.4 | "
                   "line 12 96 62 96 black 3"),
    "ufo": ("silver", 1.7, "dome 50 28 46 54 sky | circle 50 34 15 26 lime | circle 47 32 4 8 black | circle 53 32 4 8 black | "
            "oval 50 66 100 44 * | oval 50 58 76 22 *+ | circle 16 68 7 12 yellow | circle 38 78 7 12 yellow | circle 62 78 7 12 yellow | "
            "circle 84 68 7 12 yellow"),
    "building": ("grey", 0.5, " | ".join(["box 50 50 100 100 *", "box 50 93 26 14 navy",
                                          *(f"box {x} {y} 17 8 cream" for y in range(10, 80, 13) for x in (22, 50, 78))])),
    "tent": ("orange", 1.5, "polygon 50 4 100 98 0 98 * | polygon 50 24 68 98 32 98 maroon | line 50 4 44 0 brown 1.6 | line 50 4 56 0 brown 1.6"),
    "lighthouse": ("red", 0.42, "polygon 28 26 72 26 88 100 12 100 white | polygon 26 36 74 36 77 51 23 51 * | polygon 20 66 80 66 83 82 17 82 * | "
                   "box 50 24 64 5 black | box 50 16 36 13 yellow | triangle 50 6 54 10 * | box 50 94 22 12 brown"),
    "volcano": ("brown", 1.5, "circle 42 12 18 24 silver | circle 56 9 20 18 silver | circle 50 20 16 18 silver | "
                "polygon 0 100 37 28 63 28 100 100 * | polygon 37 28 63 28 72 46 65 44 60 66 54 46 47 74 42 48 31 44 red | "
                "polygon 42 28 58 28 60 38 53 36 49 52 45 38 41 38 orange"),
    "palm": ("green", 0.85, "curve 56 99 58 70 48 34 brown 9 | curve 48 32 30 12 5 28 * 10 | curve 48 32 24 28 9 54 * 9 | "
             "curve 48 32 66 10 95 26 * 10 | curve 48 32 74 28 90 54 * 9 | curve 48 32 42 10 24 4 * 9 | curve 48 32 56 10 74 4 * 9 | "
             "circle 43 39 11 9 maroon | circle 54 39 11 9 maroon"),
    "cactus": ("green", 0.72, "curve 13 28 13 58 26 64 46 64 * 15 | curve 87 18 87 46 74 53 54 53 * 15 | oval 50 14 30 20 * | box 50 56 30 88 * | "
               "circle 50 4 15 9 pink | line 44 24 44 92 *- 2 | line 56 24 56 92 *- 2"),
    "sofa": ("teal", 1.9, "box 14 94 4 12 brown | box 86 94 4 12 brown | box 50 34 82 60 *- | box 50 60 76 26 * | line 50 48 50 68 *- 1 | "
             "box 50 78 90 22 * | box 7 62 14 54 * | box 93 62 14 54 *"),
    "bed": ("blue", 1.7, "box 4 54 6 92 brown | box 97 74 5 52 brown | box 50 80 94 16 brown | box 50 62 90 24 white | oval 20 46 24 20 cream | "
            "box 65 58 60 30 *"),
    "tv": ("sky", 1.4, "box 50 42 100 84 black | box 50 41 92 72 * | box 50 88 8 12 grey | box 50 96 44 8 grey"),
    "camera": ("navy", 1.35, "box 32 13 30 18 *- | box 50 57 100 82 * | circle 50 58 50 68 silver | circle 50 58 38 51 black | "
               "circle 50 58 20 27 sky | box 84 30 16 13 yellow"),
    "crown": ("gold", 1.35, "polygon 6 96 2 24 27 56 50 12 73 56 98 24 94 96 * | circle 4 20 8 11 red | circle 50 9 10 14 red | "
              "circle 96 20 8 11 red | box 50 88 89 16 *- | circle 28 88 6 8 sky | circle 50 88 6 8 red | circle 72 88 6 8 sky"),
    "letter": ("cream", 1.45, "box 50 50 100 100 *- | polygon 2 98 98 98 98 8 50 60 2 8 * | polygon 4 3 96 3 50 54 * | circle 50 50 14 20 red"),
    "pizza": ("gold", 1, "circle 50 50 100 100 *- | circle 50 50 86 86 yellow | circle 34 32 16 16 red | circle 62 28 16 16 red | "
              "circle 74 54 16 16 red | circle 50 50 16 16 red | circle 28 60 16 16 red | circle 52 76 16 16 red | oval 48 36 7 5 green | "
              "oval 66 42 5 7 green | oval 38 72 7 5 green | oval 66 68 5 7 green"),
    "icecream": ("pink", 0.52, "polygon 14 48 86 48 50 100 tan | line 32 50 60 86 brown 2 | line 68 50 40 86 brown 2 | circle 31 36 54 28 cream | "
                 "circle 69 36 54 28 brown | circle 50 20 62 32 * | circle 50 3.6 14 7 red"),
    "burger": ("gold", 1.3, "dome 50 25 96 50 * | box 50 53 100 9 green | box 50 61 96 8 yellow | box 50 71 94 14 brown | box 50 88 94 22 * | "
               "oval 34 18 6 5 cream | oval 50 12 6 5 cream | oval 66 18 6 5 cream | oval 42 30 6 5 cream | oval 58 30 6 5 cream"),
    "pumpkin": ("orange", 1.2, "curve 50 20 50 8 60 2 green 7 | oval 22 58 42 74 *- | oval 78 58 42 74 *- | oval 36 58 42 82 * | "
                "oval 64 58 42 82 * | oval 50 58 32 84 *+ | triangle 34 46 15 17 black | triangle 66 46 15 17 black | "
                "polygon 22 66 36 72 44 68 50 73 56 68 64 72 78 66 66 84 50 88 34 84 black"),
    "ghost": ("white", 0.82, "dome 50 26 84 52 * | box 50 66 84 34 * | circle 21 84 28 26 * | circle 50 84 30 28 * | circle 79 84 28 26 * | "
              "oval 36 36 12 16 black | oval 64 36 12 16 black | oval 50 58 14 14 black"),
    "hat": ("black", 1.5, "box 50 44 56 80 * | box 50 72 57 15 red | oval 50 89 100 22 *"),
    "flag": ("red", 1.25, "box 54 32 88 56 * | line 8 3 8 100 brown 5"),
    "argentineflag": ("sky", 1.6, "box 50 50 100 100 white | box 50 17 100 34 * | box 50 83 100 34 * | burst 50 50 15 24 gold"),
    "rainbow": ("red", 2, " | ".join(
        "curve " + " ".join(f"{50 - far * math.cos(i * math.pi / 8):.1f} {100 - 2 * far * math.sin(i * math.pi / 8):.1f}"
                            for i in range(9)) + f" {color} 4.8"
        for far, color in zip((47.5, 43, 38.5, 34, 29.5, 25), ("red", "orange", "yellow", "green", "blue", "purple")))),
    "eye": ("blue", 1.8, "blob 0 50 22 20 50 8 78 20 100 50 78 80 50 92 22 80 white | circle 50 50 38 68 * | "
            "circle 50 50 18 32 black | circle 57 40 6 11 white"),
    "pencil": ("yellow", 5, "box 9 50 14 100 pink | box 17 50 4 100 silver | box 53 50 68 100 * | "
               "polygon 87 0 100 50 87 100 tan | polygon 96 34 100 50 96 66 black"),
    "sword": ("silver", 0.3, "polygon 50 0 63 12 63 71 37 71 37 12 * | line 50 12 50 68 grey 3 | box 50 74 100 7 gold | "
              "box 50 87 22 19 brown | circle 50 97 32 9 gold"),
    "bottle": ("green", 0.36, "box 50 5 34 10 brown | box 50 20 28 24 * | dome 50 36 90 16 * | box 50 71 90 58 * | box 50 70 90 28 cream"),
    "candle": ("cream", 0.4, "drop 50 14 42 28 orange | drop 50 19 20 16 yellow | line 50 26 50 38 black 5 | box 50 66 64 62 * | "
               "oval 50 95 100 10 silver"),
    "christmas": ("green", 0.72, "box 50 94 14 12 brown | triangle 50 70 98 40 *- | triangle 50 50 80 38 * | triangle 50 30 58 36 * | "
                  "star 50 9 24 17 yellow | circle 24 84 10 7 red | circle 50 80 10 7 gold | circle 76 84 10 7 blue | circle 36 62 10 7 blue | "
                  "circle 62 60 10 7 red | circle 50 40 10 7 gold | circle 42 28 8 6 red"),
}
# How tall each thing is in a scene, compared with a house of 34. What is not here is 12: a star, a heart, a cup.
TALL = {name: float(tall) for name, tall in (pair.split() for pair in """
    sun 17, moon 15, cloud 12, rain 12, star 7, drop 7, flame 14, tree 36, pine 36, flower 13, mountain 40, house 34, person 22, snowman 22, robot 22,
    cat 13, dog 15, rabbit 13, bird 9, fish 9, duck 10, turtle 9, butterfly 9, elephant 28, pig 14, lion 18, bear 18, whale 20, car 15, bus 21, train
    18, bicycle 16, boat 26, rocket 32, balloon 24, airplane 13, planet 16, earth 16, computer 20, phone 14, castle 42, umbrella 18, cake 16, guitar
    22, face 18, sadface 18, table 16, chair 18, ball 6, horse 27, cow 23, sheep 17, chicken 11, penguin 16, owl 13, frog 9, snake 9, bee 8,
    spider 8, crab 9,
    octopus 18, shark 14, dinosaur 40, dragon 38, monkey 15, mouse 7, fox 13, giraffe 46, truck 21, helicopter 19, ufo 15, building 52, tent 19,
    hat 8, flag 24, argentineflag 16, rainbow 22, eye 8, pencil 4, sword 20, bottle 12, lighthouse 48, volcano 40, palm 36, cactus 20, sofa 16,
    bed 18, tv 15, letter 9, pizza 13, burger 10, ghost 19, christmas 34""".split(","))}
# What is in the air by nature, and what is in the water.
HIGH = {"rainbow", "sun", "moon", "cloud", "rain", "star", "bird", "butterfly", "bee", "balloon", "airplane", "helicopter", "ufo", "rocket",
        "planet", "earth"}
WET = {"fish", "whale", "turtle", "duck", "octopus", "shark"}


def tone(color, share):
    """A colour mixed with white (share above 0) or with black (below 0)."""
    goal, share = (255, share) if share > 0 else (0, -share)
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * (1 - share) + goal * share):02x}" for i in (1, 3, 5))


def light(color):
    return sum(int(color[i:i + 2], 16) * part for i, part in ((1, 0.299), (3, 0.587), (5, 0.114)))


# Scenes -----------------------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Thing:
    """One thing of a scene, without a place: the row it is in says where it goes."""
    kind: str
    color: str = ""
    words: str = ""             # what is written below it
    size: float = 1.0           # compared with its usual size


# The rows of a scene from far to near, with the colour of what the things stand on. In the sky and in the middle they stand on nothing.
ROWS = {"sky": "", "back": "", "middle": "", "ground": "#8fcf85", "road": "#aab1bb", "sand": "#efd9a7", "snow": "#f3f7fc", "floor": "#dcc3a1",
        "water": "#7db8f0"}
SCENE, LETTERS = 72, 4.4        # the height of a picture that is 100 wide, and the size of the words in it
STARS = ((7, 0.1), (20, 0.45), (31, 0.08), (43, 0.5), (55, 0.16), (66, 0.62), (75, 0.06), (88, 0.4), (95, 0.1), (12, 0.75), (36, 0.85),
         (58, 0.9), (81, 0.8), (94, 0.7))


def arrange(rows, back=""):
    """A scene from rows of things, [(a name from ROWS, [Thing])], as parts of a sketch. Things do not cover each other, except for what is far away:
    every row has its own height, and every thing its own width."""
    dark, bands, parts, y = back and light(back) < 110, [], [], 3.0
    rows = [(name, named(things)) for name, things in rows]
    sky = [thing for name, things in rows if name == "sky" for thing in things]
    stars = [thing for thing in sky if dark and thing.kind == "star" and not thing.words]
    sky, land = [thing for thing in sky if thing not in stars], [(name, things) for name, things in rows if name != "sky"]
    floats = sky and not land
    if floats:
        land, sky = [("middle", sky)], []
    if sky:
        places, tall = beside(sky, 17, 1.0)
        # Things in the air look livelier when they are not all at the same height. A single one leaves the middle free.
        places = places if len(places) > 1 else [(thing, 82 - w / 2, w, h) for thing, _, w, h in places]
        drift = (0, 3, -1, 4, 1, 3, 0, 4)
        parts += [Part(thing.kind, (x, y + tall / 2 + 1.5 + drift[i % 8] * 0.7, w, h), thing.color) for i, (thing, x, w, h) in enumerate(places)]
        parts += under(places, y + tall + 5, dark)
        y += tall + 5 + (4 + LETTERS * crowded(sky)) * any(thing.words for thing in sky)
    words = [5.5 + LETTERS * crowded(things) if any(thing.words for thing in things) else 0 for _, things in land]
    usual = [max(map(height, things), default=5) for _, things in land]
    # What is near may cover the feet of what is far away, but stands in front of it.
    counts = [most - (min(0.4 * most, 0.6 * near) if name == "back" and not below else 0)
              for (name, _), most, below, near in zip(land, usual, words, [*usual[1:], 0])]
    room = (SCENE - y - 4 - sum(words) - 2 * len(land)) / (sum(counts) or 1)
    for i, ((name, things), below, most, count) in enumerate(zip(land, words, usual, counts)):
        places, tall = beside(things, room * most, math.inf) if things else ([], 0)
        # Without a ground, a row that is wide and low stands in the middle of the picture.
        foot = y + room * most + (0 if ROWS[name] or len(land) > 1 else (tall - room * most) / 2)
        ground = ROWS[name] or name == "back" and next((ROWS[other] for other, _ in land[i + 1:] if ROWS[other]), ROWS["ground"])
        if ground:
            deep = max([4.0] + [h + 1.5 if thing.kind in WET else 0.3 * h for thing, _, _, h in places if name == "water"])
            ground = tone(ground, -0.2 if name == "snow" else -0.45) if dark else ground
            bands.append(Part("box", (50, (foot - deep + SCENE) / 2, 100, SCENE - foot + deep), ground))
        parts += [Part(thing.kind, (x, foot - (tall if floats else h) / 2, w, h), thing.color) for thing, x, w, h in places]
        parts += under(places, foot + 3.6, dark)
        y = foot + below + 2 - room * (most - count)
    end = min((band.at[1] - band.at[3] / 2 for band in bands), default=SCENE) - 6
    near = lambda x, y, part: abs(x - part.at[0]) < 3 + (part.at[2] / 2 if part.kind != "text" else lettered(part.words) / 2) and \
        abs(y - part.at[1]) < 3 + (part.at[3] / 2 if part.kind != "text" else LETTERS / 2)
    free = [(x, 4 + high * (end - 4)) for x, high in STARS if not any(near(x, 4 + high * (end - 4), part) for part in parts)]
    parts = [Part("star", (x, y, 3.4, 3.4), stars[0].color) for x, y in free[:len(stars) if len(stars) != 1 else 9]] + parts
    return (*bands, *parts)


def height(thing):
    return TALL.get(thing.kind, 12) * thing.size


def lettered(words):
    """About how wide some bold words are; the picture is not measured before it is drawn."""
    return sum(1 if c > "\u2e80" else 0.95 if c in "mwMW@%" else 0.35 if c in "fijlrtI.,:;!'()- " else 0.62 for c in words) * LETTERS


def crowded(things):
    """Whether the words below a row need two lines, turn by turn."""
    return len(things) > 1 and sum(max(6, lettered(thing.words)) for thing in things) + 2 * len(things) > 96


def beside(things, room, most):
    """The things of a row from left to right with equal spaces: [(thing, x, width, height)], and the height of the tallest. They fill the room, but
    no more than `most` times their usual size."""
    shapes_of = [PARTS[thing.kind][1] for thing in things]
    share = 0.5 if crowded(things) else 1
    names = [lettered(thing.words) * share for thing in things]
    grow = min(most, room / max(map(height, things)))
    wide = lambda grow: sum(max(height(thing) * grow * shape, name) for thing, shape, name in zip(things, shapes_of, names))
    while wide(grow) + 2.5 * (len(things) + 1) > 100 and grow > 0.05:
        grow *= 0.96
    slots = [max(height(thing) * grow * shape, name) for thing, shape, name in zip(things, shapes_of, names)]
    gap, x, places = max(0, 100 - sum(slots)) / (len(things) + 1), 0, []
    for thing, shape, slot in zip(things, shapes_of, slots):
        places.append((thing, x + gap + slot / 2, height(thing) * grow * shape, height(thing) * grow))
        x += gap + slot
    return places, max(h for *_, h in places)


def named(things):
    """The same things, with names that are short enough to stand below them in two lines."""
    names, room = [thing.words for thing in things], 97.5 - 2.5 * len(things)
    while sum(map(lettered, names)) > room * min(2, len(things)):
        longest = max(range(len(names)), key=lambda i: lettered(names[i]))
        names[longest] = cut(names[longest])
    return [replace(thing, words=words) for thing, words in zip(things, names)]


def cut(words):
    return words.rstrip("…")[:-1].rstrip() + "…"


def under(places, y, dark):
    """The names below the things of a row, turn by turn in two lines when they are too long for one. Those that would touch are cut."""
    names, spots = [thing.words for thing, *_ in places if thing.words], [x for thing, x, *_ in places if thing.words]
    lines = 1 + crowded([thing for thing, *_ in places])

    def ends(i):
        half = lettered(names[i]) / 2
        middle = min(99 - half, max(1 + half, spots[i]))        # `lettering` moves it into the picture
        return middle - half, middle + half
    while tight := next(((i, i + lines) for i in range(len(names) - lines) if ends(i)[1] + 1 > ends(i + lines)[0]), None):
        longer = max(tight, key=lambda i: lettered(names[i]))
        if names[longer] == "…":
            break
        names[longer] = cut(names[longer])
    return [Part("text", (x, y + LETTERS * 1.1 * (i % lines), LETTERS), "#ffffff" if dark else INK, words)
            for i, (x, words) in enumerate(zip(spots, names))]


# Drawing ----------------------------------------------------------------------------------------------------------------------------------


def draw(sketch, ruler, width):
    """The shapes of a sketch, and its size."""
    side, back = min(width, 460), sketch.back or SKY
    unit, result = side / 100, [shapes.box(0, 0, side, SCENE * side / 100, r=10, fill=back)]
    grounds = [part for part in sketch.parts if part.kind == "box" and part.at[2] > 99]
    for part in sketch.parts:
        # What a thing stands on is behind it too.
        behind = [back] + [each.color for each in grounds if part.kind != "text" and part.at[1] < each.at[1] + each.at[3] / 2
                           and part.at[1] + part.at[3] / 2 > each.at[1] - each.at[3] / 2 + 4.5]
        if part in grounds:
            result.append(band((part.at[1] - part.at[3] / 2) * unit, (part.at[1] + part.at[3] / 2) * unit, side, SCENE * unit, part.color))
        else:
            result += lettering(part, unit, ruler, behind[-1]) if part.kind == "text" else thing(part, unit, behind)
    return result, (side, SCENE * unit)


def thing(part, unit, behind):
    """A plain form or a ready thing at its place."""
    x, y, w, h = part.at
    left, top, across, down = (x - w / 2) * unit, (y - h / 2) * unit, w * unit / 100, h * unit / 100
    if part.lines:
        return [shapes.path([(left + a * w * unit, top + b * h * unit) for a, b in line.points], closed=line.closed,
                            fill=line.closed and part.color or None,
                            line=COLORS.get(line.colour, INK), width=max(1.5, 0.8 * unit * (line.thick or 1))) for line in part.lines]
    tints, usual = dict(part.tints), PARTS[part.kind][0]
    color, edge, result = part.color or COLORS[tints.get(usual, usual)], [], []
    for kind, numbers, name in pieces(part.kind):
        own = color if name == "*" else tone(color, -0.22) if name == "*-" else tone(color, 0.35) if name == "*+" else COLORS[tints.get(name, name)]
        if kind in LINES:
            thick = numbers.pop() * across if len(numbers) % 2 else 1
            result += form(kind, [(left + a * across, top + b * down) for a, b in zip(numbers[::2], numbers[1::2])], own, thick)
            continue
        a, b, c, d = numbers
        corners = [(left + (a - c / 2) * across, top + (b - d / 2) * down), (left + (a + c / 2) * across, top + (b + d / 2) * down)]
        result += form(kind, corners, own, 3 * across)
        if name == "*" and kind != "ring":
            edge += [dict(shape, line=tone(color, -0.2), width=round(0.8 * unit, 2)) for shape in result[-1:]]
    # What is as light as the paper gets an edge around the whole of it.
    return (edge if any(abs(light(color) - light(back)) < 12 for back in behind) else []) + result


def pieces(kind):
    """What a thing is made of, from back to front: [(shape, numbers, name of its colour)]."""
    for piece in (PARTS[kind][-1] or f"{kind} 50 50 100 100 *").split("|"):
        shape, *rest = piece.split()
        yield shape, [float(value) for value in rest if value[-1].isdigit()], next(value for value in rest if not value[-1].isdigit())


def band(top, bottom, wide, tall, color, r=10):
    """Ground or water across the whole picture; its corners are as round as those of the picture."""
    bend = [(r - r * math.cos(a), r - r * math.sin(a)) for a in (math.pi * i / 12 for i in range(7))]
    points = [(x, top + y) for x, y in bend] + [(wide - x, top + y) for x, y in reversed(bend)] if top < 1 else [(0, top), (wide, top)]
    low = [(wide - x, bottom - y) for x, y in bend] + [(x, bottom - y) for x, y in reversed(bend)]
    points += low if bottom > tall - 1 else [(wide, bottom), (0, bottom)]
    return shapes.path(points, closed=True, fill=color)


def form(kind, points, color, thick):
    """One plain shape: from its points, or between its upper left and its lower right corner."""
    if kind in ("polygon", "blob"):
        return [shapes.path(points, closed=True, smooth=kind == "blob", fill=color)]
    if kind in ("line", "curve"):
        return [shapes.path(points, line=color, width=max(1, thick), smooth=kind == "curve")]
    (x, y), (right, bottom) = points
    w, h = right - x, bottom - y
    if kind == "ring":
        return [shapes.oval(x, y, w, h, line=color, width=thick)]
    if kind in ("circle", "oval"):
        return [shapes.oval(x, y, w, h, fill=color)]
    if kind == "box":
        return [shapes.box(x, y, w, h, r=min(4, w / 8, h / 8), fill=color)]
    return [shapes.path([(x + a * w, y + b * h) for a, b in outline(kind)], closed=True, fill=color)]


def outline(kind):
    """The corners of a form within a square of 1 by 1."""
    turn = lambda angle, far: (0.5 + math.sin(angle) * far, 0.5 - math.cos(angle) * far)
    if kind == "triangle":
        return [(0.5, 0), (1, 1), (0, 1)]
    if kind == "dome":                  # the upper half of a circle
        return [(0.5 - math.cos(i * math.pi / 24) / 2, 1 - math.sin(i * math.pi / 24)) for i in range(25)]
    if kind == "star":
        return [turn(i * math.pi / 5, 0.21 if i % 2 else 0.5) for i in range(10)]
    if kind == "burst":
        return [turn(i * math.pi / 12, 0.37 if i % 2 else 0.5) for i in range(24)]
    if kind == "heart":
        high = lambda t: 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        return [(0.5 + math.sin(t) ** 3 / 2, 0.42 - high(t) / 29.5) for t in (i * math.pi / 80 for i in range(160))]
    if kind == "drop":                  # a point above, round below
        return [(0.5 + math.sin(t) * math.sin(t / 2) ** 1.6 / 1.63, 0.5 - math.cos(t) / 2) for t in (i * math.pi / 30 for i in range(60))]
    # A crescent: a circle without another circle that lies beside it.
    outer = [math.radians(56.3 + i * 247.4 / 40) for i in range(41)]
    inner = [math.radians(277.8 - i * 195.6 / 40) for i in range(41)]
    arc = lambda x, r, angles: [((x + math.cos(t) * r) / 0.777, 0.5 + math.sin(t) * r) for t in angles]
    return arc(0.5, 0.5, outer) + arc(0.72, 0.42, inner)


def lettering(part, unit, ruler, back):
    """Words with their middle at a place, moved inwards when they would leave the picture."""
    size = part.at[2] * unit
    wide, high = ruler.size(part.words, size, True)
    if wide > 98 * unit:
        size *= 98 * unit / wide
        wide, high = ruler.size(part.words, size, True)
    x = min(100 * unit - wide / 2 - unit, max(wide / 2 + unit, part.at[0] * unit))
    y = min(SCENE * unit - high / 2, max(high / 2, part.at[1] * unit))
    color = part.color or ("#ffffff" if light(back) < 110 else INK)
    return [shapes.text(x, y - high / 2, part.words, size=size, bold=True, color=color, align="middle")]

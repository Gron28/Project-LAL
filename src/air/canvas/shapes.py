"""The few shapes everything is drawn with: over the screen, in a picture and in a file.

A shape is a plain dictionary, so that it can be sent to the drawing helper as it is. Places are pixels; y grows downwards.

  box    x y w h      r (corner radius), fill, line, width, dash
  oval   x y w h      fill, line, width, dash
  path   points       closed, smooth, fill, line, width, dash          points: [[x, y], ...]
  text   x y text     size, bold, mono, color, align                   one line; x is its left, middle or right end, y its top
  image  x y w h      data                                             a PNG as base64

fill, line and color are "#rrggbb" or "#rrggbbaa"; a missing one is not drawn. width is in pixels, dash the length of a dash or 0.
A shape with "close": true is a button: pressing it removes the layer. Drawing order is list order. It is also the order in which a hand draws
them, when desk.draw() is told to let them grow: a path, a box and an oval along their line, a text letter by letter, a fill and an image at once.
"""
from __future__ import annotations


def box(x, y, w, h, *, r=0, fill=None, line=None, width=1, dash=0, close=False):
    return _made("box", x=x, y=y, w=w, h=h, r=r, fill=fill, line=line, width=width, dash=dash, close=close)


def oval(x, y, w, h, *, fill=None, line=None, width=1, dash=0, close=False):
    return _made("oval", x=x, y=y, w=w, h=h, fill=fill, line=line, width=width, dash=dash, close=close)


def path(points, *, closed=False, smooth=False, fill=None, line=None, width=1, dash=0):
    return _made("path", points=[[round(x, 2), round(y, 2)] for x, y in points], closed=closed, smooth=smooth, fill=fill, line=line, width=width,
                 dash=dash)


def text(x, y, words, *, size=14, bold=False, mono=False, color="#1b1f24", align="left"):
    return _made("text", x=x, y=y, text=str(words), size=size, bold=bold, mono=mono, color=color, align=align)


def image(x, y, w, h, data):
    return _made("image", x=x, y=y, w=w, h=h, data=data)


def _made(kind, **parts):
    # Empty parts are left out: they are the renderer's normal values, and every drawing crosses a pipe.
    kept = {k: round(v, 2) if isinstance(v, float) else v for k, v in parts.items() if v not in (None, False, 0) or k in ("x", "y", "w", "h")}
    return {"kind": kind, **kept}


def moved(shapes, dx, dy):
    """The same shapes somewhere else."""
    result = []
    for shape in shapes:
        shape = dict(shape)
        if "points" in shape:
            shape["points"] = [[round(x + dx, 2), round(y + dy, 2)] for x, y in shape["points"]]
        else:
            shape["x"], shape["y"] = round(shape["x"] + dx, 2), round(shape["y"] + dy, 2)
        result.append(shape)
    return result


def bounds(shapes, measure=None):
    """The rectangle around all shapes: x, y, width, height. Text counts when a measure is given."""
    corners = []
    for shape in shapes:
        if "points" in shape:
            corners += shape["points"]
        elif shape["kind"] != "text":
            corners += [(shape["x"], shape["y"]), (shape["x"] + shape["w"], shape["y"] + shape["h"])]
        elif measure:
            (width, height), = measure([shape])
            left = shape["x"] - {"middle": width / 2, "center": width / 2, "right": width}.get(shape.get("align", "left"), 0)
            corners += [(left, shape["y"]), (left + width, shape["y"] + height)]
    if not corners:
        return 0, 0, 0, 0
    left, top = min(x for x, _ in corners), min(y for _, y in corners)
    return left, top, max(x for x, _ in corners) - left, max(y for _, y in corners) - top

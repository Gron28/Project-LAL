"""Finds what a program shows but does not name, such as the icons of an opened menu, and numbers it on an enlarged picture."""
import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf

CELL = 8


def _groups(cells, reach=1):
    """Connected groups of (x, y) cells."""
    left, groups = set(cells), []
    while left:
        todo, group = [left.pop()], []
        while todo:
            x, y = todo.pop()
            group.append((x, y))
            for i in range(-reach, reach + 1):
                for j in range(-reach, reach + 1):
                    if (x + i, y + j) in left:
                        left.remove((x + i, y + j))
                        todo.append((x + i, y + j))
        groups.append(group)
    return groups


def _box(group):
    xs, ys = [x for x, _ in group], [y for _, y in group]
    return min(xs), min(ys), max(xs) + 1, max(ys) + 1


def appeared(before, after, button):
    """The area (x, y, width, height) of what opened next to the button that was pressed, or None. Other things can change meanwhile."""
    width, height = after.get_width(), after.get_height()
    if (width, height) != (before.get_width(), before.get_height()):
        return None
    a, b, line, size = before.get_pixels(), after.get_pixels(), after.get_rowstride(), after.get_n_channels()
    if (before.get_rowstride(), before.get_n_channels()) != (line, size):
        return None
    changed = [(x // CELL, y // CELL) for y in range(CELL // 2, height, CELL) for x in range(CELL // 2, width, CELL)
               if any(abs(a[y * line + x * size + c] - b[y * line + x * size + c]) > 24 for c in range(3))]
    if not changed:
        return None
    left, top, wide, tall = button
    best = None
    for group in _groups(changed, 2):
        x1, y1, x2, y2 = (v * CELL for v in _box(group))
        x2, y2 = min(x2, width), min(y2, height)
        gap = max(x1 - left - wide, left - x2, 0) + max(y1 - top - tall, top - y2, 0)
        if 0.004 < (x2 - x1) * (y2 - y1) / (width * height) < 0.4 and (best is None or gap < best[0]):
            best = gap, (x1, y1, x2 - x1, y2 - y1)
    return best[1] if best and best[0] < height / 8 else None


def items(image, area):
    """Boxes of the separate small things in the area, in reading order."""
    left, top, wide, tall = area
    data, line, size = image.get_pixels(), image.get_rowstride(), image.get_n_channels()
    step = max(1, round((wide * tall / 40_000) ** 0.5))
    rows = [[data[at:at + 3] for at in range((top + y) * line + left * size, (top + y) * line + (left + wide) * size, step * size)]
            for y in range(0, tall, step)]
    counts = {}
    for row in rows[::2]:
        for r, g, b in row[::2]:
            key = r >> 3, g >> 3, b >> 3
            counts[key] = counts.get(key, 0) + 1
    red, green, blue = (v * 8 + 4 for v in max(counts, key=counts.get))
    ink = [(x, y) for y, row in enumerate(rows) for x, (r, g, b) in enumerate(row)
           if abs(r - red) > 40 or abs(g - green) > 40 or abs(b - blue) > 40]
    unit = image.get_width() / 1280
    found = []
    for group in _groups(ink, max(1, round(1.5 * unit / step))):
        x1, y1, x2, y2 = (v * step for v in _box(group))
        if 7 * unit <= max(x2 - x1, y2 - y1) <= 90 * unit and x2 - x1 >= 3 * unit and y2 - y1 >= 2 * unit:
            found.append((left + x1, top + y1, x2 - x1, y2 - y1))
    # A frame and the icon in it are one thing.
    found = [b for b in found if not any(o != b and o[0] <= b[0] and o[1] <= b[1] and o[0] + o[2] >= b[0] + b[2] and o[1] + o[3] >= b[1] + b[3]
                                         for o in found)]
    row = 10 * unit
    return sorted(found, key=lambda b: (round((b[1] + b[3] / 2) / row), b[0]))[:48]


def picture(image, area, boxes, first):
    """The area enlarged, with the number of each thing above it."""
    left, top, wide, tall = area
    zoom = max(1.0, min(4.0, 1100 / wide, 900 / tall)) if boxes else 224 / max(wide, tall)
    room = 13 if boxes else 0  # space for the numbers, in the enlarged picture
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, int(wide * zoom), int(tall * zoom) + room)
    context = cairo.Context(surface)
    context.save()
    context.translate(0, room)
    context.scale(zoom, zoom)
    Gdk.cairo_set_source_pixbuf(context, image, -left, -top)
    context.paint()
    context.restore()
    context.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    context.set_font_size(15)
    for number, (x, y, w, h) in enumerate(boxes, first):
        text = str(number)
        size = context.text_extents(text)
        across, up = (x - left + w / 2) * zoom - size.width / 2, (y - top) * zoom + room - 3
        context.set_source_rgb(1, 0.85, 0)
        context.rectangle(across - 2, up - 13, size.width + 5, 15)
        context.fill()
        context.set_source_rgb(0, 0, 0)
        context.move_to(across, up - 1)
        context.show_text(text)
    pixbuf = Gdk.pixbuf_get_from_surface(surface, 0, 0, surface.get_width(), surface.get_height())
    return bytes(pixbuf.save_to_bufferv("png", [], [])[1])

"""See and operate one X11 display: windows, accessible controls, pixels and input."""
from dataclasses import dataclass, field
import hashlib
import os
import re
import subprocess
import time
import warnings

import gi

for name, version in (("Gtk", "3.0"), ("Gdk", "3.0"), ("GdkPixbuf", "2.0"), ("Wnck", "3.0"), ("Atspi", "2.0")):
    gi.require_version(name, version)
from gi.repository import Atspi, Gdk, GdkPixbuf, GLib, Gtk, Wnck

warnings.filterwarnings("ignore", category=DeprecationWarning)

ACTIONABLE = {
    "push button", "button", "toggle button", "check box", "radio button", "menu", "menu item", "check menu item",
    "radio menu item", "combo box", "text", "entry", "password text", "spin button", "slider", "link",
    "page tab", "list item", "tree item", "table cell", "icon", "terminal", "document web", "document text",
    "document spreadsheet", "paragraph", "switch", "tool bar item", "split button", "editbar",
}
BUTTONS = {"push button", "button", "toggle button", "split button", "tool bar item"}
INFORMATIVE = {"label", "heading", "static", "alert", "dialog", "status bar", "notification", "title bar", "math"}
EDITABLE = {"text", "entry", "password text", "spin button", "terminal", "document text", "paragraph", "editbar"}


@dataclass
class Element:
    id: int
    role: str
    name: str
    box: tuple
    value: str = ""
    states: tuple = ()
    origin: object = None
    node: object = field(default=None, repr=False)
    bar: bool = False
    shift: tuple = (0, 0)
    label: str = ""
    single: bool = False  # holds one line only

    @property
    def centre(self):
        x, y, width, height = self.box
        return x + width // 2, y + height // 2


@dataclass
class Observation:
    revision: int
    size: tuple
    window: str
    window_id: int
    windows: list
    elements: list
    image: object
    fingerprint: bytes
    digest: str

    def blank(self):
        """The largest plain, even area without controls, such as an empty page: (x1, y1, x2, y2) from 0 to 1000, or None."""
        across, down, step = 64, 40, 4
        small = self.image.scale_simple(across * step, down * step, GdkPixbuf.InterpType.BILINEAR)
        data, line, size = small.get_pixels(), small.get_rowstride(), small.get_n_channels()
        width, height = self.size
        taken = {(x, y) for e in self.elements if e.box[2] * e.box[3] < width * height / 12
                 for x in range(max(0, e.box[0] * across // width), min(across - 1, (e.box[0] + e.box[2]) * across // width) + 1)
                 for y in range(max(0, e.box[1] * down // height), min(down - 1, (e.box[1] + e.box[3]) * down // height) + 1)}
        colours = {}
        for y in range(down):
            for x in range(across):
                if (x, y) in taken:
                    continue
                pixels = [data[(y * step + j) * line + (x * step + i) * size:][:3] for j in range(step) for i in range(step)]
                if all(max(p[c] for p in pixels) - min(p[c] for p in pixels) < 10 for c in range(3)):
                    colours.setdefault(tuple(v // 12 for v in pixels[0]), set()).add((x, y))
        best, found = 0, None
        for cells in sorted(colours.values(), key=len, reverse=True)[:4]:
            tall = [0] * across
            for y in range(down):
                tall = [tall[x] + 1 if (x, y) in cells else 0 for x in range(across)]
                for x in range(across):
                    lowest = down
                    for end in range(x, across):
                        lowest = min(lowest, tall[end])
                        if not lowest:
                            break
                        if (area := lowest * (end - x + 1)) > best:
                            best, found = area, (x, y - lowest + 1, end + 1, y + 1)
        if best < across * down * 0.06:
            return None
        return tuple(round(v * 1000 / of) for v, of in zip(found, (across, down, across, down)))

    def png(self, width=1280):
        image = self.image
        if image.get_width() > width:
            image = image.scale_simple(width, round(image.get_height() * width / image.get_width()),
                                       GdkPixbuf.InterpType.BILINEAR)
        ok, data = image.save_to_bufferv("png", [], [])
        return bytes(data)

    def describe(self, limit=70):
        width, height = self.size
        lines = [f"Active window: {self.window or 'none'}"]
        others = [title for title in self.windows if title != self.window]
        if others:
            lines.append("Other windows: " + "; ".join(others[:8]))
        if self.elements:
            lines.append("Controls in the active window ([id] role \"name\" value); press them by id:")
        # Toolbars can hold a hundred buttons; one short line keeps room for the content itself.
        crowded = len(self.elements) > 40
        bars = [e for e in self.elements if e.bar and e.role in BUTTONS and "focused" not in e.states] if crowded else []
        packed = {e.id for e in bars}
        listed = [e for e in self.elements if e.id not in packed]
        for item in listed[:limit]:
            line = f"[{item.id}] {item.role} \"{item.name[:70]}\""
            if item.label:
                line += f" labelled \"{item.label[:50]}\""
            if item.value:
                line += f" value={item.value[:240]!r}"
            if item.states:
                line += " " + ",".join(item.states)
            # Coordinates here would tempt a small model to press by place, which is slower and less certain.
            lines.append(line)
        if len(listed) > limit:
            lines.append(f"... {len(listed) - limit} more controls not listed")
        usable = [e for e in bars if e.name and "disabled" not in e.states][:limit]
        if usable:
            lines.append("Toolbar buttons: " + " ".join(
                f"[{e.id}] {e.name[:30]}{' (on)' if 'checked' in e.states else ''};" for e in usable))
        writing = next((e for e in self.elements if "focused" in e.states and e.role in EDITABLE), None)
        if writing:
            # Small models otherwise press keypads and buttons one character at a time.
            lines.append(f"The keyboard now writes in [{writing.id}] {writing.role}: type enters a whole text or calculation there at once.")
        if not self.elements and self.window:
            lines.append("This window exposes no controls. Use the screenshot and x,y positions.")
        return "\n".join(lines)


def pump(seconds=0.0):
    deadline = time.monotonic() + seconds
    while True:
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if time.monotonic() >= deadline:
            return
        time.sleep(0.01)


class Screen:
    def __init__(self, private=False):
        self.stop, self.given, self.spare = None, {}, None
        # A private session must never fall back to the owner's screen.
        owner = os.environ.get("LAL2_OWNER_DISPLAY")
        if private and (not owner or os.environ.get("DISPLAY", owner) == owner):
            raise RuntimeError("Refusing to use the owner's display as a private desktop")
        ok, _ = Gtk.init_check()
        # Programs on the private desktop can offer settings to every GTK client; this one would load their code.
        if ok:
            Gtk.Settings.get_default().set_property("gtk-modules", "")
        if not ok:
            raise RuntimeError("No X11 display is available")
        self.private = private
        self.wnck = Wnck.Screen.get_default()
        Atspi.set_timeout(400, 1500)
        self.revision = 0
        self.expected_pointer = None

    # Observation -----------------------------------------------------------

    def windows(self):
        pump()
        self.wnck.force_update()
        return [window for window in self.wnck.get_windows_stacked() if not window.is_skip_tasklist()
                or window.get_window_type() in (Wnck.WindowType.DIALOG, Wnck.WindowType.UTILITY)]

    def active(self):
        window = self.wnck.get_active_window()
        if window is not None and window.get_window_type() != Wnck.WindowType.DESKTOP:
            return window
        # A click beside a window leaves none active; the front window is still what can be worked on.
        front = [w for w in self.wnck.get_windows_stacked() if not w.is_minimized() and not w.is_skip_tasklist()]
        if self.private and front:
            front[-1].activate(int(time.monotonic() * 1000) & 0xFFFFFFFF)
            pump(0.1)
            return front[-1]
        return None

    def capture(self):
        root = Gdk.get_default_root_window()
        image = Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())
        if image is None:
            raise RuntimeError("Could not capture the screen")
        return image

    @staticmethod
    def thumbprint(image):
        return image.scale_simple(128, 80, GdkPixbuf.InterpType.BILINEAR).get_pixels()

    @staticmethod
    def difference(first, second):
        """Fraction of the coarse image that visibly changed."""
        return sum(abs(a - b) > 12 for a, b in zip(first, second)) / max(1, len(first))

    def observe(self):
        self.revision += 1
        windows = self.windows()
        active = self.active()
        elements = self.controls(active) if active else []
        image = self.capture()
        summary = repr([(e.role, e.name, e.value, e.box, e.states) for e in elements])
        return Observation(self.revision, (image.get_width(), image.get_height()),
                           active.get_name() if active else "", active.get_xid() if active else 0,
                           [window.get_name() for window in windows], elements, image, self.thumbprint(image),
                           hashlib.sha256(((active.get_name() if active else "") + summary).encode()).hexdigest())

    def settle(self, minimum=0.25, maximum=2.5):
        """Wait until the picture stops changing, so the next observation is not mid-transition."""
        pump(minimum)
        previous, deadline = self.thumbprint(self.capture()), time.monotonic() + maximum
        while time.monotonic() < deadline and not (self.stop and self.stop.is_set()):
            pump(0.15)
            current = self.thumbprint(self.capture())
            if self.difference(previous, current) < 0.002:
                return
            previous = current

    def _frames(self, window):
        """Accessible top-level windows matching the active X window; popups come first."""
        desktop, matches, popups = Atspi.get_desktop(0), [], []
        title = window.get_name()
        for index in range(desktop.get_child_count()):
            try:
                app = desktop.get_child_at_index(index)
                for child in range(app.get_child_count() if app else 0):
                    frame = app.get_child_at_index(child)
                    if frame is None:
                        continue
                    states = frame.get_state_set()
                    if frame.get_role_name() in ("window", "popup menu", "menu") and states.contains(
                            Atspi.StateType.SHOWING):
                        popups.append(frame)
                    elif frame.get_name() == title:
                        matches.append((2 if states.contains(Atspi.StateType.ACTIVE) else 1, frame))
                    elif states.contains(Atspi.StateType.ACTIVE):
                        matches.append((0, frame))
            except GLib.Error:
                continue
        if not matches:
            return popups
        best = max(score for score, _ in matches)
        return popups + [next(frame for score, frame in matches if score == best)]

    def controls(self, window, nodes=1200, seconds=4.0):
        found, seen = [], {}
        deadline = time.monotonic() + seconds
        budget = [nodes]
        area = window.get_client_window_geometry()
        for frame in self._frames(window):
            origin = None
            try:
                app = frame.get_application()
                # GTK 4 only reports usable positions relative to the window.
                if app.get_toolkit_name().upper().startswith("GTK") and int(
                        (app.get_toolkit_version() or "0").split(".")[0]) >= 4:
                    origin = (area[0], area[1])
            except (GLib.Error, ValueError, AttributeError):
                pass
            self._walk(frame, found, seen, budget, deadline, origin, 0, "", False, (0, 0), None)
        self._caption(found)
        # Keep reading order, but list what can be operated before plain text.
        found.sort(key=lambda e: (e.role in INFORMATIVE, e.box[1] // 12, e.box[0]))
        for index, element in enumerate(found, 1):
            element.id = index
        return found

    def _walk(self, node, found, seen, budget, deadline, origin, depth, parent, bar, shift, holder):
        if budget[0] <= 0 or time.monotonic() > deadline or depth > 40:
            return
        budget[0] -= 1
        try:
            states = node.get_state_set()
            if depth and not states.contains(Atspi.StateType.SHOWING):
                return
            role = node.get_role_name()
            if role == "root pane" and holder is not None:
                shift = self._shift(node, holder, shift)
            element = self._element(node, role, states, origin, shift)
            # A button's own caption is not a second thing to read.
            repeated = element and role in INFORMATIVE | {"text"} and parent and (
                element.name or element.value) == parent
            bar = bar or role == "tool bar"
            # Some programs expose a control twice, a few pixels apart.
            same = seen.setdefault((role, element.name), []) if element else []
            if element and not repeated and not any(abs(x - element.centre[0]) < 14 and abs(y - element.centre[1]) < 6
                                                    for x, y in same):
                same.append(element.centre)
                element.bar = bar
                found.append(element)
            # Qt lists the choices of a closed list as showing, at places where they are not.
            chooser = role == "combo box"
            if role == "menu bar" and node.get_extents(Atspi.CoordType.SCREEN).height < 3:
                return
            count = node.get_child_count()
            if count > 150 and self._grid(node, found, deadline, origin, shift):
                return
            for index in range(min(count, 150)):
                child = node.get_child_at_index(index)
                if child is not None and not (chooser and child.get_role_name() in ("list", "table", "tree")
                                              and child.get_extents(Atspi.CoordType.SCREEN).width < 3):
                    self._walk(child, found, seen, budget, deadline, origin, depth + 1,
                               element.name if element and role in ACTIONABLE and element.name else parent, bar, shift, node)
        except GLib.Error:
            return

    @staticmethod
    def _caption(found):
        """A field without a name of its own is known by the text at its left, or else just above it."""
        labels = [e for e in found if e.role in ("label", "static") and (e.name or e.value)]
        for field_ in found:
            if field_.role not in ("spin button", "text", "entry", "combo box", "slider", "password text", "switch") or (
                    field_.name and field_.role != "combo box"):
                continue
            x, y, width, height = field_.box
            if height > 80:
                continue
            near = []
            for label in labels:
                left, top, wide, high = label.box
                if abs(label.centre[1] - field_.centre[1]) < 10 and left + wide <= x + 6 and x - left - wide < 250:
                    near.append((x - left - wide, label))
                elif 0 <= y - top - high < 16 and abs(left - x) < 24:
                    near.append((300 + y - top - high, label))
            if near:
                text = min(near, key=lambda item: item[0])[1]
                caption = text.name or text.value
                field_.label = caption if caption.strip(": ") != field_.name.strip(": ") else ""

    @staticmethod
    def _shift(node, holder, known):
        """LibreOffice draws its own controls below a GTK menu bar and forgets to count the bar's height."""
        place = Atspi.CoordType.SCREEN
        inner, outer = node.get_extents(place), holder.get_extents(place)
        same = (inner.width, inner.height) == (outer.width, outer.height) and inner.width > 3
        return (outer.x - inner.x, outer.y - inner.y) if same else known

    def _grid(self, node, found, deadline, origin, shift):
        """A sheet has millions of cells: list the visible filled ones and the empty ones next to them."""
        table = node.get_table_iface()
        if table is None:
            return False
        x, y, width, height = self._box(node, origin)
        kind = Atspi.CoordType.SCREEN if origin is None else Atspi.CoordType.WINDOW
        corner = node.get_component_iface().get_accessible_at_point(max(x, 0) + 3 - (origin or (0, 0))[0],
                                                                    max(y, 0) + 3 - (origin or (0, 0))[1], kind)
        index = corner.get_index_in_parent() if corner is not None else 0
        top, left = (table.get_row_at_index(index), table.get_column_at_index(index)) if index > 0 else (0, 0)
        def shown(row, column):
            cell = table.get_accessible_at(top + row, left + column)
            return cell is not None and cell.get_state_set().contains(Atspi.StateType.SHOWING)

        # First how much of the sheet is visible, then only the text of each cell: a full look at every cell is slow.
        columns, rows = min(40, table.get_n_columns() - left), min(80, table.get_n_rows() - top)
        columns = next((column for column in range(columns) if not shown(0, column)), columns)
        rows = next((row for row in range(rows) if not shown(row, 0)), rows)
        filled = {}
        for row in range(rows):
            for column in range(columns):
                if time.monotonic() > deadline - 1:
                    break
                cell = table.get_accessible_at(top + row, left + column)
                text = cell.get_text_iface() if cell is not None else None
                if text is not None and Atspi.Text.get_character_count(text):
                    filled[row, column] = cell
        last = [max((place[axis] for place in filled), default=0) + 1 for axis in (0, 1)]
        wanted = {(row, column) for row in range(min(last[0] + 1, rows)) for column in range(min(last[1] + 1, columns))
                  if (row, column) in filled or row in (last[0] - 1, last[0]) or column == last[1] or len(filled) < 40}
        for row, column in sorted(wanted):
            cell = filled.get((row, column)) or table.get_accessible_at(top + row, left + column)
            element = self._element(cell, cell.get_role_name(), cell.get_state_set(), origin, shift)
            if element:
                # The sheet shows results; the formula behind one is told as an attribute.
                for told in (cell.get_attributes_as_array() or []) if element.value else []:
                    if told.startswith("Formula:") and told[8:]:
                        # The accessibility library cuts the text at the first colon and leaves a backslash there.
                        element.value += ", calculated by =" + told[8:].lstrip("=").replace("\\", "…")
                found.append(element)
        if any("focused" in e.states and e.role == "table cell" for e in found):
            return True
        for row in range(rows):
            for column in range(columns):
                cell = table.get_accessible_at(top + row, left + column) if (row, column) not in wanted else None
                states = cell.get_state_set() if cell is not None else None
                if states is not None and states.contains(Atspi.StateType.FOCUSED):
                    element = self._element(cell, cell.get_role_name(), states, origin, shift)
                    found += [element] if element else []
                    return True
                if time.monotonic() > deadline - 1:
                    return True
        return True

    def _element(self, node, role, states, origin, shift=(0, 0)):
        if role not in ACTIONABLE and role not in INFORMATIVE:
            return None
        x, y, width, height = self._box(node, origin, shift)
        root = Gdk.get_default_root_window()
        if width < 3 or height < 3 or not (-5 <= x < root.get_width() and -5 <= y < root.get_height()):
            return None
        name = " ".join((node.get_name() or node.get_description() or "").split())
        value = self._value(node, role)
        value = "" if value == name else value
        if role in INFORMATIVE and not (name or value):
            return None
        if role in ("table cell", "paragraph", "icon", "list item") and not (name or value):
            return None
        kinds = Atspi.StateType
        flags = [label for state, label in ((kinds.CHECKED, "checked"), (kinds.SELECTED, "selected"),
                                            (kinds.FOCUSED, "focused"), (kinds.EXPANDED, "expanded"))
                 if states.contains(state)]
        if role in ACTIONABLE and role not in EDITABLE and not (
                states.contains(kinds.SENSITIVE) or states.contains(kinds.ENABLED)):
            flags.append("disabled")
        return Element(0, role, name, (x, y, width, height), value, tuple(flags), origin, node, shift=shift,
                       single=role in EDITABLE and states.contains(kinds.SINGLE_LINE))

    @staticmethod
    def _box(node, origin, shift=(0, 0)):
        box = node.get_extents(Atspi.CoordType.SCREEN if origin is None else Atspi.CoordType.WINDOW)
        left, top, right, bottom = box.x, box.y, box.x + box.width, box.y + box.height
        if node.get_role_name() in ("list item", "tree item"):
            # A row can be wider than the list that shows it; its middle must be a place one can press.
            outer = node.get_parent().get_extents(Atspi.CoordType.SCREEN if origin is None else Atspi.CoordType.WINDOW)
            if outer.x < right and left < outer.x + outer.width and outer.y < bottom and top < outer.y + outer.height:
                left, right = max(left, outer.x), min(right, outer.x + outer.width)
                top, bottom = max(top, outer.y), min(bottom, outer.y + outer.height)
        x, y = origin or shift
        return left + x, top + y, right - left, bottom - top

    @staticmethod
    def _value(node, role):
        if role == "password text":
            return "(hidden)"
        try:
            text = node.get_text_iface()
            if text is not None:
                count = Atspi.Text.get_character_count(text)
                if count:
                    body = Atspi.Text.get_text(text, 0, min(count, 400)).replace("\ufffc", " ")
                    # Line breaks matter to anyone judging the text, so they stay visible.
                    return " ⏎ ".join(" ".join(line.split()) for line in body.rstrip("\n").split("\n"))
            if role in ("slider", "spin button"):
                value = node.get_value_iface()
                if value is not None:
                    return f"{Atspi.Value.get_current_value(value):g}"
        except GLib.Error:
            pass
        return ""

    def current(self, element):
        """Re-read a control just before use. Returns its present centre, or None when it is stale."""
        try:
            states = element.node.get_state_set()
            if not states.contains(Atspi.StateType.SHOWING):
                return None
            usable = states.contains(Atspi.StateType.SENSITIVE) or states.contains(Atspi.StateType.ENABLED)
            if element.role in ACTIONABLE and element.role not in EDITABLE and not usable:
                return None
            name = " ".join((element.node.get_name() or element.node.get_description() or "").split())
            if name != element.name or element.node.get_role_name() != element.role:
                return None
            x, y, width, height = self._box(element.node, element.origin, element.shift)
        except GLib.Error:
            return None
        return x + width // 2, y + height // 2

    def activate(self, element):
        """Press a control through the accessibility interface; False when it offers no press action."""
        try:
            actions = element.node.get_action_iface()
            for index in range(Atspi.Action.get_n_actions(actions) if actions else 0):
                if Atspi.Action.get_action_name(actions, index) in ("click", "press", "activate", "toggle"):
                    return bool(Atspi.Action.do_action(actions, index))
        except GLib.Error:
            pass
        return False

    # Input -----------------------------------------------------------------

    def _xdotool(self, *args, timeout=30):
        subprocess.run(["xdotool", *map(str, args)], check=True, capture_output=True, timeout=timeout)

    def point(self, x, y):
        self._xdotool("mousemove", "--sync", x, y, timeout=5) if self.pointer() != (x, y) else None
        self.expected_pointer = (x, y)
        pump(0.05)

    def pointer(self):
        pump()
        _, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
        return x, y

    def click(self, x, y, button=1, count=1):
        self.point(x, y)
        self._xdotool("click", "--repeat", count, "--delay", 90, button)

    def drag(self, start, end):
        self.point(*start)
        self._xdotool("mousedown", 1)
        try:
            steps = 12
            for step in range(1, steps + 1):
                self._xdotool("mousemove", *(round(a + (b - a) * step / steps) for a, b in zip(start, end)))
                pump(0.02)
        finally:
            self._xdotool("mouseup", 1)
        self.expected_pointer = tuple(end)

    def type(self, text):
        self._give_keys(text)
        # Short pieces keep a stop request responsive and avoid lost keys in slow applications.
        for index, line in enumerate(text.split("\n")):
            if index:
                self._xdotool("key", "Return")
            for start in range(0, len(line), 60):
                yield self._xdotool("type", "--clearmodifiers", "--delay", 9, "--", line[start:start + 60])

    def _give_keys(self, text):
        """Letters missing from the keyboard, such as ñ, get a key of their own on the private desktop.

        xdotool lends them a key only while typing; a busy program then looks too late and the letter is lost.
        """
        missing = [char for char in dict.fromkeys(text) if ord(char) > 126 and char not in self.given]
        if not self.private or not missing:
            return
        if self.spare is None:
            table = subprocess.run(["xmodmap", "-pke"], capture_output=True, text=True, timeout=10).stdout
            self.spare = re.findall(r"^keycode +(\d+) =\s*$", table, re.M)
        changes = []
        for char in missing[:len(self.spare)]:
            code = self.spare.pop(0)
            self.spare.append(code)
            self.given = {known: key for known, key in self.given.items() if key != code}
            self.given[char] = code
            changes += ["-e", f"keycode {code} = U{ord(char):04X} U{ord(char):04X}"]
        if changes:
            subprocess.run(["xmodmap", *changes], check=True, capture_output=True, timeout=10)
            pump(0.4)

    def keys(self, combination):
        self._xdotool("key", "--clearmodifiers", combination)

    def scroll(self, x, y, direction, amount=4):
        self.point(x, y)
        self._xdotool("click", "--repeat", amount, "--delay", 25,
                      {"up": 4, "down": 5, "left": 6, "right": 7}[direction])

    def focus(self, title, number=0):
        wanted = title.lower().strip()
        for window in reversed(self.windows()):
            if window.get_xid() == number or not number and wanted and wanted in window.get_name().lower():
                window.activate(int(time.monotonic() * 1000) & 0xFFFFFFFF)
                pump(0.4)
                return window.get_name()
        return None

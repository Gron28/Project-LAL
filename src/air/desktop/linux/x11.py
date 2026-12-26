"""The X server, asked through its own libraries. Every desktop with X11 and GTK 3 has them, so no other program is needed.

Each thread has a connection of its own: here(). The library would end the whole helper at the first error, so errors are noted instead, and
a question about a window that has just disappeared is answered with nothing.
"""
import ctypes as c
import select
import threading
import time

from base import EMPTY, Refused

P, W, I, U, L = c.c_void_p, c.c_ulong, c.c_int, c.c_uint, c.c_long
to = c.POINTER
libraries, errors, local = {}, {}, threading.local()


class Attributes(c.Structure):
    _fields_ = [("x", I), ("y", I), ("width", I), ("height", I), ("border", I), ("depth", I), ("visual", P), ("root", W), ("kind", I), ("bits", I),
                ("gravity", I), ("backing", I), ("planes", W), ("pixel", W), ("under", I), ("colormap", W), ("installed", I), ("map_state", I),
                ("all_events", L), ("events", L), ("held_back", L), ("override", I), ("screen", P)]


class Image(c.Structure):
    _fields_ = [("width", I), ("height", I), ("offset", I), ("format", I), ("data", P), ("order", I), ("unit", I), ("bit_order", I), ("pad", I),
                ("depth", I), ("stride", I), ("bits", I), ("red", W), ("green", W), ("blue", W)]


class Message(c.Structure):
    _fields_ = [("type", I), ("serial", W), ("sent", I), ("display", P), ("window", W), ("kind", W), ("format", I), ("data", L * 5)]


class Changed(c.Structure):
    _fields_ = [("type", I), ("serial", W), ("sent", I), ("display", P), ("window", W), ("atom", W), ("time", W), ("state", I)]


class Cookie(c.Structure):
    _fields_ = [("type", I), ("serial", W), ("sent", I), ("display", P), ("extension", I), ("kind", I), ("cookie", U), ("data", P)]


class Event(c.Union):
    _fields_ = [("type", I), ("message", Message), ("changed", Changed), ("cookie", Cookie), ("space", L * 24)]


class Raw(c.Structure):
    """An input event as it came from a device, before any window got it."""
    _fields_ = [("type", I), ("serial", W), ("sent", I), ("display", P), ("extension", I), ("kind", I), ("time", W), ("device", I), ("source", I),
                ("detail", I), ("flags", I)]


class Mask(c.Structure):
    _fields_ = [("device", I), ("length", I), ("bits", c.c_char_p)]


class Device(c.Structure):
    _fields_ = [("number", I), ("name", c.c_char_p), ("use", I), ("attached", I), ("enabled", I), ("count", I), ("classes", P)]


class Monitor(c.Structure):
    _fields_ = [("name", W), ("main", I), ("automatic", I), ("count", I), ("x", I), ("y", I), ("width", I), ("height", I), ("mm_width", I),
                ("mm_height", I), ("outputs", P)]


class Locks(c.Structure):
    _fields_ = [("group", c.c_ubyte), ("locked_group", c.c_ubyte), ("base_group", c.c_ushort), ("latched_group", c.c_ushort), ("mods", c.c_ubyte),
                ("base_mods", c.c_ubyte), ("latched_mods", c.c_ubyte), ("locked_mods", c.c_ubyte), ("more", c.c_ubyte * 8)]


class Pointer(c.Structure):
    """The picture of the pointer, with its place and the part of it that points."""
    _fields_ = [("x", c.c_short), ("y", c.c_short), ("width", c.c_ushort), ("height", c.c_ushort), ("across", c.c_ushort), ("down", c.c_ushort),
                ("serial", W), ("pixels", to(W)), ("atom", W), ("name", c.c_char_p)]


HANDLER = c.CFUNCTYPE(I, P, P)
# library: {function: (result, arguments...)}
FUNCTIONS = {
    "libX11.so.6": {
        "XInitThreads": (I,), "XOpenDisplay": (P, c.c_char_p), "XDefaultRootWindow": (W, P), "XSetErrorHandler": (P, HANDLER), "XSync": (I, P, I),
        "XFlush": (I, P), "XFree": (I, P), "XInternAtom": (W, P, c.c_char_p, I), "XCloseDisplay": (I, P),
        "XGetWindowProperty": (I, P, W, W, L, L, I, W, to(W), to(I), to(W), to(W), to(P)),
        "XChangeProperty": (I, P, W, W, W, I, I, P, I), "XQueryTree": (I, P, W, to(W), to(W), to(to(W)), to(U)),
        "XGetWindowAttributes": (I, P, W, to(Attributes)), "XTranslateCoordinates": (I, P, W, W, I, I, to(I), to(I), to(W)),
        "XQueryPointer": (I, P, W, to(W), to(W), to(I), to(I), to(I), to(I), to(U)), "XGetImage": (to(Image), P, W, I, I, U, U, W, I),
        "XSendEvent": (I, P, W, I, L, to(Event)), "XNextEvent": (I, P, to(Event)), "XPending": (I, P), "XConnectionNumber": (I, P),
        "XGetEventData": (I, P, to(Cookie)), "XFreeEventData": (None, P, to(Cookie)), "XCreateSimpleWindow": (W, P, W, I, I, U, U, U, W, W),
        "XSelectInput": (I, P, W, L), "XDisplayKeycodes": (I, P, to(I), to(I)), "XChangeKeyboardMapping": (I, P, I, I, to(W), I),
        "XkbGetState": (I, P, U, to(Locks)), "XkbKeycodeToKeysym": (W, P, c.c_ubyte, I, I), "XStringToKeysym": (W, c.c_char_p),
        "XQueryKeymap": (I, P, c.c_char_p), "XGetSelectionOwner": (W, P, W), "XIconifyWindow": (I, P, W, I), "XFreePixmap": (I, P, W),
        "XQueryExtension": (I, P, c.c_char_p, to(I), to(I), to(I)),
    },
    "libXtst.so.6": {"XTestQueryExtension": (I, P, to(I), to(I), to(I), to(I)), "XTestFakeKeyEvent": (I, P, U, I, W),
                     "XTestFakeButtonEvent": (I, P, U, I, W), "XTestFakeMotionEvent": (I, P, I, I, I, W),
                     "XTestFakeRelativeMotionEvent": (I, P, I, I, W)},
    "libXcomposite.so.1": {"XCompositeQueryExtension": (I, P, to(I), to(I)), "XCompositeRedirectWindow": (None, P, W, I),
                           "XCompositeNameWindowPixmap": (W, P, W)},
    "libXrandr.so.2": {"XRRGetMonitors": (to(Monitor), P, W, I, to(I)), "XRRFreeMonitors": (None, to(Monitor))},
    "libXi.so.6": {"XIQueryVersion": (I, P, to(I), to(I)), "XISelectEvents": (I, P, W, to(Mask), I), "XIQueryDevice": (to(Device), P, I, to(I)),
                   "XIFreeDeviceInfo": (None, to(Device))},
    "libXfixes.so.3": {"XFixesQueryExtension": (I, P, to(I), to(I)), "XFixesGetCursorImage": (to(Pointer), P)},
    "libXext.so.6": {"XShapeGetRectangles": (P, P, W, I, to(I), to(I))},
    "libxkbcommon.so.0": {"xkb_keysym_to_utf32": (c.c_uint32, c.c_uint32), "xkb_utf32_to_keysym": (c.c_uint32, c.c_uint32)},
}


class Calls:
    """The functions of the libraries, each loaded when it is first used."""

    def __getattr__(self, name):
        library = next(library for library, functions in FUNCTIONS.items() if name in functions)
        try:
            libraries.setdefault(library, None)
            libraries[library] = libraries[library] or c.CDLL(library)
        except OSError as error:
            raise Refused("unsupported", f"A part of the system is missing: {library}.") from error
        function = getattr(libraries[library], name)
        function.restype, *arguments = FUNCTIONS[library][name]
        function.argtypes = arguments
        setattr(self, name, function)
        return function


x = Calls()


@HANDLER
def _noted(display, _):
    errors[display] = True
    return 0


def here():
    """The connection of this thread."""
    if getattr(local, "display", None) is None:
        local.display = Display()
    return local.display


class Display:
    """One connection to the X server. Windows are numbers."""

    opening = threading.Lock()

    def __init__(self):
        with self.opening:
            x.XInitThreads()
            x.XSetErrorHandler(_noted)
            self.at = x.XOpenDisplay(None)
        if not self.at:
            raise Refused("unsupported", "There is no X11 screen here.")
        self.root, self.atoms, self.own = x.XDefaultRootWindow(self.at), {}, 0

    def failed(self):
        """Whether something went wrong since the last question like this. Waits until the server has done everything."""
        x.XSync(self.at, 0)
        return errors.pop(self.at, False)

    def close(self):
        x.XCloseDisplay(self.at)

    def has(self, extension):
        return bool(x.XQueryExtension(self.at, extension.encode(), I(), I(), I()))

    # Windows ---------------------------------------------------------------------------------------------------------------

    def atom(self, name):
        if name not in self.atoms:
            self.atoms[name] = x.XInternAtom(self.at, name.encode(), 0)
        return self.atoms[name]

    def get(self, window, name):
        """What a window says about itself: a list of numbers, or bytes. Empty when it says nothing."""
        kind, form, count, more, data = W(), I(), W(), W(), P()
        bad = x.XGetWindowProperty(self.at, window, self.atom(name), 0, 1 << 18, 0, 0, kind, form, count, more, data)
        errors.pop(self.at, None)
        if bad or not data:
            return []
        try:
            if form.value == 32:
                return [value & 0xFFFFFFFF for value in c.cast(data, to(W))[:count.value]]
            return c.string_at(data, count.value)
        finally:
            x.XFree(data)

    def number(self, window, name):
        return next(iter(self.get(window, name) or ()), 0)

    def text(self, window, *names):
        """The first of these properties that has a text."""
        return next((data.decode("utf-8", "replace") for data in (self.get(window, name) for name in names) if data and isinstance(data, bytes)), "")

    def says(self, window, name, *values):
        """Whether a list such as _NET_WM_STATE has one of these entries."""
        return not {self.atom(value) for value in values}.isdisjoint(self.get(window, name))

    def about(self, window):
        """Size, depth and state of a window, or None when it does not exist."""
        found = Attributes()
        good = x.XGetWindowAttributes(self.at, window, found)
        errors.pop(self.at, None)
        return found if good else None

    def shown(self, window):
        about = self.about(window)
        return bool(about and about.map_state == 2 and about.kind == 1)

    def box(self, window):
        """Where it is, without the frame that the window manager draws around it."""
        about, left, top = self.about(window), I(), I()
        if not about or not x.XTranslateCoordinates(self.at, window, self.root, 0, 0, left, top, W()):
            errors.pop(self.at, None)
            return EMPTY
        return left.value, top.value, about.width, about.height

    def _tree(self, window):
        parent, kids, count = W(), to(W)(), U()
        if not x.XQueryTree(self.at, window, W(), parent, kids, count):
            errors.pop(self.at, None)
            return 0, []
        found = kids[:count.value] if count.value else []
        if kids:
            x.XFree(kids)
        return parent.value, found

    def every(self):
        """All windows directly on the screen, the highest first: frames, menus, drawings."""
        return self._tree(self.root)[1][::-1]

    def top(self, window):
        """The one directly on the screen that holds this one."""
        while window and window != self.root:
            parent, _ = self._tree(window)
            if parent in (self.root, 0):
                return window if parent else 0
            window = parent
        return 0

    def at_place(self, left, top, within=0):
        """The highest one that a click at this place would reach, or the part of a window there. What lets clicks through is not in the way."""
        found = W()
        x.XTranslateCoordinates(self.at, self.root, within or self.root, left, top, I(), I(), found)
        return found.value

    def send(self, window, name, *numbers):
        """A request to the window manager."""
        event = Event()
        event.message.type, event.message.window, event.message.kind, event.message.format = 33, window, self.atom(name), 32
        event.message.data[:len(numbers)] = numbers
        x.XSendEvent(self.at, self.root, 0, 0x180000, event)
        return not self.failed()

    def now(self):
        """The time as the server counts it. Window managers bring a program to the front only for something that happened just now."""
        if not self.own:
            self.own = x.XCreateSimpleWindow(self.at, self.root, -9, -9, 1, 1, 0, 0, 0)
            x.XSelectInput(self.at, self.own, 0x400000)
        x.XChangeProperty(self.at, self.own, self.atom("_LAL_AIR_TIME"), 31, 8, 2, None, 0)
        event = Event()
        while event.type != 28:
            x.XNextEvent(self.at, event)
        return event.changed.time

    # The screen --------------------------------------------------------------------------------------------------------------

    def monitors(self):
        """[(box, whether it is the main one)]"""
        count = I()
        found = x.XRRGetMonitors(self.at, self.root, 1, count) if self.has("RANDR") else None
        monitors = [((m.x, m.y, m.width, m.height), bool(m.main)) for m in found[:count.value]] if found else []
        if found:
            x.XRRFreeMonitors(found)
        if not monitors:
            return [(self.box(self.root), True)]
        return monitors if any(main for _, main in monitors) else [(box, i == 0) for i, (box, _) in enumerate(monitors)]

    def scale(self):
        """How much larger than usual the owner wants everything: 1, 1.25, 2."""
        for line in self.text(self.root, "RESOURCE_MANAGER").splitlines():
            name, _, value = line.partition(":")
            if name.strip() == "Xft.dpi":
                try:
                    return max(1.0, round(float(value) / 96, 2))
                except ValueError:
                    break
        return 1.0

    def composited(self):
        """Whether a program puts the windows together, so that they can be see-through."""
        return bool(x.XGetSelectionOwner(self.at, self.atom("_NET_WM_CM_S0")))

    def picture(self, drawable, box):
        """The pixels of a part of a window or of the screen: (blue, green, red and a fourth byte for each; whether that one says how see-through it
        is; width; height), or None."""
        found = x.XGetImage(self.at, drawable, *box, 0xFFFFFFFF, 2)
        errors.pop(self.at, None)
        if not found:
            return None
        image = found.contents
        try:
            if image.bits != 32 or image.order != 0 or image.depth not in (24, 32) or image.red not in (0, 0xFF0000):
                return None
            pixels = bytearray(image.stride * image.height)
            c.memmove((c.c_char * len(pixels)).from_buffer(pixels), image.data, len(pixels))
            return pixels, image.depth == 32, image.width, image.height
        finally:
            x.XFree(image.data)
            x.XFree(found)

    def contents(self, window):
        """The picture of a whole window that lies directly on the screen, also of what others cover, or None."""
        about = self.about(window)
        if not about or about.map_state != 2 or not self.has("Composite"):
            return None
        for again in (False, True):
            pixmap = x.XCompositeNameWindowPixmap(self.at, window)
            if not self.failed() and pixmap:
                found = self.picture(pixmap, (0, 0, about.width + 2 * about.border, about.height + 2 * about.border))
                x.XFreePixmap(self.at, pixmap)
                return found
            if again:
                return None
            # Without a compositor the server does not keep windows apart. From now on it does for this one, and its program draws again what was
            # covered. That ends with this connection.
            x.XCompositeRedirectWindow(self.at, window, 0)
            if self.failed():
                return None
            time.sleep(0.15)

    def cursor(self):
        """(x, y, which of its pixels points there, its size, its pixels as those of a picture, its name), or None when the server does not tell."""
        if not self.has("XFIXES") or not x.XFixesQueryExtension(self.at, I(), I()):
            return None
        found = x.XFixesGetCursorImage(self.at)
        errors.pop(self.at, None)
        if not found:
            return None
        one = found.contents
        try:
            count = one.width * one.height
            pixels = b"".join((pixel & 0xFFFFFFFF).to_bytes(4, "little") for pixel in one.pixels[:count])
            return one.x, one.y, (one.across, one.down), (one.width, one.height), pixels, (one.name or b"").decode("utf-8", "replace")
        finally:
            x.XFree(found)

    def lets_through(self, window):
        """Whether every press goes through this window to what lies behind it."""
        count = I(-1)
        found = x.XShapeGetRectangles(self.at, window, 2, count, I()) if self.has("SHAPE") else None
        errors.pop(self.at, None)
        if found:
            x.XFree(found)
        return count.value == 0 and self.about(window) is not None

    def moves(self):
        """(what happened, the number of the window) for each one directly on the screen that is destroyed (17), hidden (18), shown (19) or moved
        (22). It waits for the next one for ever."""
        x.XSelectInput(self.at, self.root, 0x80000)
        event = Event()
        while True:
            x.XNextEvent(self.at, event)
            if event.type in (17, 18, 19, 22):
                yield event.type, event.message.kind        # these events have the number of the window where a message has its kind

    # Mouse and keyboard ------------------------------------------------------------------------------------------------------

    def pointer(self):
        """(x, y, the buttons and keys that are held as a set of numbers)"""
        left, top, mask = I(), I(), U()
        x.XQueryPointer(self.at, self.root, W(), W(), left, top, I(), I(), mask)
        return left.value, top.value, {n for n in range(1, 6) if mask.value & 128 << n}

    def held(self):
        """The codes of all keys that are down."""
        keys = c.create_string_buffer(32)
        x.XQueryKeymap(self.at, keys)
        return {8 * i + bit for i, byte in enumerate(keys.raw) for bit in range(8) if byte >> bit & 1}

    def key(self, code, down):
        x.XTestFakeKeyEvent(self.at, code, int(down), 0)

    def button(self, number, down):
        x.XTestFakeButtonEvent(self.at, number, int(down), 0)

    def move(self, left, top):
        x.XTestFakeMotionEvent(self.at, -1, left, top, 0)

    def push(self, across, down):
        """Moves the mouse itself, wherever the pointer is: a program that hides the pointer turns its view with that."""
        x.XTestFakeRelativeMotionEvent(self.at, across, down, 0)

    def flush(self):
        x.XFlush(self.at)

    def events(self, stop):
        """The kind and the source of every raw input event, until stop(). Each is given as (kind, device, detail)."""
        event = Event()
        while not stop():
            if not x.XPending(self.at) and not select.select([x.XConnectionNumber(self.at)], [], [], 0.5)[0]:
                yield None
                continue
            x.XNextEvent(self.at, event)
            if event.type == 35 and x.XGetEventData(self.at, event.cookie):
                raw = c.cast(event.cookie.data, to(Raw)).contents
                found = raw.kind, raw.source, raw.detail
                x.XFreeEventData(self.at, event.cookie)
                yield found

    def listen(self):
        """Asks for the raw events of all keyboards and mice. False when this server does not tell them apart."""
        major, minor = I(2), I(2)
        if not self.has("XInputExtension") or x.XIQueryVersion(self.at, major, minor) or (major.value, minor.value) < (2, 2):
            return False
        bits = sum(1 << kind for kind in (13, 14, 15, 17))
        x.XISelectEvents(self.at, self.root, Mask(1, 4, bits.to_bytes(4, "little")), 1)
        return not self.failed()

    def device(self, number):
        """Its name, such as “Logitech USB Mouse” or “Virtual core XTEST pointer”."""
        count = I()
        found = x.XIQueryDevice(self.at, number, count)
        errors.pop(self.at, None)
        if not found:
            return ""
        name = (found[0].name or b"").decode("utf-8", "replace")
        x.XIFreeDeviceInfo(found)
        return name

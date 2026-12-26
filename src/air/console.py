"""The console itself: keys in, text out, on Windows, Linux and macOS and over SSH. It knows nothing of what is typed or shown."""
from __future__ import annotations

import codecs
import os
import re
import select
import sys
import time

from .prose import clean

# What terminals send for the keys that are used here. Windows sends the same since its console understands these sequences.
KEYS = {
    "\r": "enter", "\n": "new line", "\t": "tab", "\x7f": "backspace", "\x08": "delete word", "\x17": "delete word", "\x15": "delete to start",
    "\x0b": "delete to end", "\x01": "home", "\x05": "end", "\x02": "left", "\x06": "right", "\x10": "up", "\x0e": "down", "\x03": "ctrl+c",
    "\x04": "ctrl+d", "\x0c": "ctrl+l", "\x1b": "escape", "\x12": "search", "\x19": "put back", "\x1bd": "delete next word",
    "\x1b\r": "new line", "\x1b\n": "new line", "\x1b\x7f": "delete word", "\x1b\x08": "delete word", "\x1bb": "word left", "\x1bf": "word right",
    "[A": "up", "[B": "down", "[C": "right", "[D": "left", "[H": "home", "[F": "end", "[1~": "home", "[7~": "home", "[4~": "end", "[8~": "end",
    "[3~": "delete", "[3;5~": "delete next word", "[1;5C": "word right", "[1;5D": "word left", "[1;3C": "word right", "[1;3D": "word left",
    "[Z": "shift+tab", "[13;2u": "new line",
}
SEQUENCE = re.compile(r"\x1b(?:\[[0-9;:<=>?]*[ -/]*[@-~]|O[ -~]|[^\x1b\[O])")
UNFINISHED = re.compile(r"\x1b(?:\[[0-9;:<=>?]*[ -/]*|O)?$")
PASTE, PASTED = "\x1b[200~", "\x1b[201~"
AT_ONCE = 0.03          # seconds; nobody types several letters in that time


class Keys:
    """Turns what a terminal sends into ("key", name), ("text", letters) and ("paste", text). A sequence may arrive in pieces."""

    def __init__(self):
        self.rest, self.pasting, self.burst = "", False, 0.0

    def feed(self, data):
        # Terminals without marks around a paste send it in one go, or in a few: a line break in the middle of it cannot have been typed.
        if not self.rest and not self.pasting and "\x1b" not in data and len(data) > 3 \
                and (re.search(r"[\r\n]+[^\r\n]", data) or time.monotonic() - self.burst < AT_ONCE):
            self.burst = time.monotonic()
            return [("paste", tidy(data))]
        return self._read(self.rest + data)

    def flush(self):
        """Nothing more came: an Esc that stood alone was the key."""
        data, self.rest = self.rest, ""
        return [("key", "escape")] if data == "\x1b" else []

    def _read(self, data):
        found, self.rest = [], ""
        while data:
            if self.pasting:
                text, end, data = data.partition(PASTED)
                if not end:
                    self.rest = text
                    return found
                self.pasting = False
                found.append(("paste", tidy(text).rstrip("\n")))
                continue
            if data.startswith(PASTE):
                self.pasting, data = True, data[len(PASTE):]
                continue
            if data[0] == "\x1b":
                if UNFINISHED.match(data):
                    self.rest = data
                    return found
                whole = SEQUENCE.match(data)
                piece = whole.group() if whole else "\x1b"
                name = KEYS.get(piece) or KEYS.get(piece[1:].replace("O", "[", 1) if piece[1:2] == "O" else piece[1:])
                if name:
                    found.append(("key", name))
                data = data[len(piece):]
                continue
            if data[0] < " " or data[0] == "\x7f":
                if data[0] in KEYS:
                    found.append(("key", KEYS[data[0]]))
                data = data[1:]
                continue
            text = re.match(r"[^\x00-\x1f\x7f]+", data).group()
            found.append(("text", text))
            data = data[len(text):]
        return found


def tidy(text):
    """A paste as text: one kind of line break, no control characters."""
    return clean(text.replace("\r\n", "\n").replace("\r", "\n"))


class Console:
    """`with console:` prepares the terminal for single keys, and puts it back in every case."""

    def write(self, text):
        sys.stdout.write(text)
        sys.stdout.flush()

    def size(self):
        try:
            columns, rows = os.get_terminal_size(sys.stdout.fileno())       # not from COLUMNS, which nobody changes when the window is resized
        except (OSError, ValueError):
            columns, rows = 0, 0
        return max(12, columns or 80), max(5, rows or 24)

    def read(self):
        """What was typed since the last time; waits for it. "" when there will be nothing more."""
        raise NotImplementedError

    def __enter__(self):
        self.write("\x1b[?2004h")       # mark pasted text
        return self

    def __exit__(self, *_):
        try:
            self.write("\x1b[?2004l\x1b[?25h\x1b[0m")
        except (OSError, ValueError):
            pass                        # the terminal is gone


class WindowsConsole(Console):
    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes, self.kernel = ctypes, ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.GetStdHandle.restype = wintypes.HANDLE
        self.kernel.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        self.kernel.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        self.kernel.ReadConsoleW.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        self.input, self.output = self.kernel.GetStdHandle(-10), self.kernel.GetStdHandle(-11)
        self.before, self.half = [], ""
        for handle in (self.input, self.output):
            mode = wintypes.DWORD()
            if not self.kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                raise OSError("This is not a console.")
            self.before.append(mode.value)
        if not self.kernel.SetConsoleMode(self.output, self.before[1] | 0x5):
            raise OSError("This console can only print.")
        self.kernel.SetConsoleMode(self.output, self.before[1])

    def __enter__(self):
        # Single keys without an echo, Ctrl+C as a key like any other, and the same sequences as on other systems in both directions.
        good = self.kernel.SetConsoleMode(self.output, self.before[1] | 0x1 | 0x4)
        good = good and self.kernel.SetConsoleMode(self.input, self.before[0] & ~0x7 | 0x200)
        if not good:
            self._back()
            raise OSError("This console cannot be used key by key; air --plain works line by line.")
        return super().__enter__()

    def __exit__(self, *error):
        super().__exit__(*error)
        self._back()

    def _back(self):
        self.kernel.SetConsoleMode(self.input, self.before[0])
        self.kernel.SetConsoleMode(self.output, self.before[1])

    def read(self):
        buffer, count = self.ctypes.create_unicode_buffer(4096), self.ctypes.c_ulong()
        while self.kernel.ReadConsoleW(self.input, buffer, 4095, self.ctypes.byref(count), None):
            text, self.half = self.half + buffer[:count.value], ""
            if text and "\ud800" <= text[-1] < "\udc00":
                text, self.half = text[:-1], text[-1]       # the first half of an emoji
            if text:
                return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
        return ""


class UnixConsole(Console):
    def __init__(self):
        import termios
        self.termios, self.input, self.early = termios, sys.stdin.fileno(), False
        self.before = termios.tcgetattr(self.input)
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def __enter__(self):
        mode = self.termios.tcgetattr(self.input)
        mode[0] &= ~(self.termios.ICRNL | self.termios.IXON)
        mode[3] &= ~(self.termios.ICANON | self.termios.ECHO | self.termios.ISIG | self.termios.IEXTEN)
        mode[6][self.termios.VMIN], mode[6][self.termios.VTIME] = 1, 0
        self.termios.tcsetattr(self.input, self.termios.TCSADRAIN, mode)
        self.early = bool(select.select([self.input], [], [], 0)[0])
        return super().__enter__()

    def __exit__(self, *error):
        super().__exit__(*error)
        self.termios.tcsetattr(self.input, self.termios.TCSADRAIN, self.before)

    def read(self):
        while data := os.read(self.input, 4096):
            if self.early:          # typed before LAL Air was there, when the terminal still turned Enter into a line break
                data, self.early = data.replace(b"\n", b"\r"), False
            if text := self.decoder.decode(data):
                return text
        return ""


def find():
    """The console of this process, or None in a pipe and in terminals that can only print."""
    if not a_person_is_there() or os.environ.get("TERM") == "dumb":
        return None
    try:
        return WindowsConsole() if sys.platform == "win32" else UnixConsole()
    except (OSError, ImportError):
        return None


def a_person_is_there():
    """Whether somebody can read what is printed, and answer."""
    return somebody_at(sys.stdin) and somebody_at(sys.stdout)


def somebody_at(stream):
    """Whether a terminal is at the other end. Windows also calls its empty device NUL one, and the one of Git Bash looks like a pipe."""
    if not stream or sys.platform != "win32":
        return bool(stream) and stream.isatty()
    import ctypes
    import msvcrt
    try:
        kernel, handle = ctypes.WinDLL("kernel32"), ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
    except (OSError, ValueError):
        return False
    if stream.isatty():
        return bool(kernel.GetConsoleMode(handle, ctypes.byref(ctypes.c_ulong())))
    name = ctypes.create_string_buffer(1024)
    found = kernel.GetFileInformationByHandleEx(handle, 2, name, len(name))         # the length of its name, and then the name
    return bool(found and re.search(r"(?:msys|cygwin)-\w+-pty", name.raw[4:].decode("utf-16-le", "replace")))


def forget_typed(stream):
    """Drops what was typed before a question stood on the screen: a “yes” that waited there was meant for something else. A pipe keeps all."""
    if not somebody_at(stream):
        return
    try:
        if sys.platform == "win32":
            import ctypes
            import msvcrt
            ctypes.WinDLL("kernel32").FlushConsoleInputBuffer(ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno())))
        else:
            import termios
            termios.tcflush(stream.fileno(), termios.TCIFLUSH)
    except (OSError, ValueError):
        pass


def read_aloud():
    """Whether a screen reader runs on this Windows computer. It would read a part of the screen that changes all the time again and again."""
    if sys.platform != "win32":
        return False
    import ctypes
    flag, kernel = ctypes.c_int(), ctypes.WinDLL("kernel32")
    ctypes.WinDLL("user32").SystemParametersInfoW(0x46, 0, ctypes.byref(flag), 0)
    kernel.OpenMutexW.restype, kernel.CloseHandle.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
    narrator = kernel.OpenMutexW(0x100000, False, "NarratorRunning")        # the one that comes with Windows does not set the flag
    if narrator:
        kernel.CloseHandle(narrator)
    return bool(flag.value or narrator)


def looks(stream=None):
    """(whether colours are wanted, which signs can be shown) for a stream, as prose.Style takes them."""
    stream = stream or sys.stdout
    screen = bool(stream) and stream.isatty()
    colour = screen and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb" and (sys.platform != "win32" or _in_colour(stream))
    try:
        "✓✗■·…›→•│─".encode(getattr(stream, "encoding", None) or "ascii")
    except (UnicodeEncodeError, LookupError):
        return colour, False
    # The console of Linux itself, without a graphical desktop, has only a few signs in its font.
    if not screen or os.environ.get("TERM") == "linux":
        return colour, False
    # Newer terminals borrow a sign from another font; the console that Windows always had shows an empty box.
    modern = sys.platform != "win32" or any(os.environ.get(name) for name in ("WT_SESSION", "TERM_PROGRAM", "TERM", "ConEmuANSI"))
    return colour, True if modern else "classic"


def _in_colour(stream):
    """A Windows console prints colours as strange letters until it is told to understand them."""
    import ctypes
    import msvcrt
    kernel, mode = ctypes.WinDLL("kernel32"), ctypes.c_ulong()
    kernel.GetConsoleMode.argtypes, kernel.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_void_p], [ctypes.c_void_p, ctypes.c_ulong]
    handle = msvcrt.get_osfhandle(stream.fileno())
    return bool(kernel.GetConsoleMode(handle, ctypes.byref(mode)) and kernel.SetConsoleMode(handle, mode.value | 0x5))

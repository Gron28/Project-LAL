"""The clipboard, for “copy that”."""
from __future__ import annotations

import ctypes
import subprocess
import sys
import time

from .basics import which

# Whichever is there: the first for Wayland, the others for X11. Each takes the text from its standard input.
PROGRAMS = (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"], ["pbcopy"])


def copy(text):
    """Puts text where the next “paste” finds it. False when this computer offers no way to do it."""
    if sys.platform == "win32":
        return _windows(text)
    program = next((command for command in PROGRAMS if which(command[0])), None)
    if not program:
        return False
    try:
        # They stay in the background to hand the text out, so their output must not be waited for.
        return not subprocess.run(program, input=text.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5).returncode
    except (OSError, subprocess.TimeoutExpired):
        return False


def _windows(text):
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.GlobalAlloc.restype = kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel.GlobalLock.argtypes = kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [ctypes.c_void_p]
    user.OpenClipboard.argtypes, user.SetClipboardData.argtypes = [ctypes.c_void_p], [ctypes.c_uint, ctypes.c_void_p]
    user.SetClipboardData.restype = ctypes.c_void_p
    data = text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le", "replace") + b"\0\0"
    for _ in range(10):         # another program may be using it at this moment
        if user.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        block = kernel.GlobalAlloc(2, len(data))
        if not block:
            return False
        ctypes.memmove(kernel.GlobalLock(block), data, len(data))
        kernel.GlobalUnlock(block)
        user.EmptyClipboard()
        if user.SetClipboardData(13, block):
            return True         # the block belongs to Windows now
        kernel.GlobalFree(block)
        return False
    finally:
        user.CloseClipboard()

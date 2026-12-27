"""The screen of this computer. choose() gives the Desktop that fits the system; the rest of the program sees only port.Desktop."""
from __future__ import annotations

import sys

from ..basics import Trouble


def choose(store, stop):
    """The Desktop for this computer, not started yet. Raises Trouble when there is none, with what can be done about it."""
    if sys.platform == "win32":
        from .windows import connect
    elif sys.platform.startswith("linux"):
        from .linux import connect
    else:
        raise Trouble("This system has no screen helper yet; Windows and Linux do.", "Chat, research, code and documents work here all the same.")
    return connect(store, stop)

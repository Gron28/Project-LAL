"""PDF files and pictures, made by a browser or by LibreOffice, when one of them is installed. Neither shows a window or may reach the web."""
from __future__ import annotations

import math
import os
from pathlib import Path
import sys
import tempfile

from ..basics import Trouble
from ..canvas.svg import clean, svg
from ..doctor import browser
from ..study.fetch import Failed
from ..study.page import run

SECONDS = 60
# A proxy that does not exist: whatever a page or the browser itself would fetch comes to nothing.
QUIET = ("--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--mute-audio",
         "--disable-background-networking", "--disable-component-update", "--hide-scrollbars", "--proxy-server=http://127.0.0.1:9")


def browse(html, name, switches, stop, folder):
    """Opens a page in a browser without a window, with a new profile, and returns the file `name` that it makes."""
    program = browser()
    if not program:
        raise Trouble("There is no browser on this computer that can make a PDF file or a picture.",
                      "Install Chromium, Google Chrome or Microsoft Edge.")
    # A Chromium from a snap sees neither the usual place for temporary files nor hidden folders.
    place = folder if "/snap/" in os.path.realpath(program) else None
    with tempfile.TemporaryDirectory(prefix="air-", dir=place, ignore_cleanup_errors=True) as work:
        page, made = Path(work, "page.html"), Path(work, name)
        page.write_text(html, encoding="utf-8", newline="\n")
        more = [f"--user-data-dir={Path(work, 'profile')}", *(each.format(made=made) for each in switches), page.as_uri()]
        if sys.platform != "win32" and not os.geteuid():
            more.insert(0, "--no-sandbox")
        try:
            _, _, errors = run([program, *QUIET, *more], stop, SECONDS)
        except (Failed, OSError) as problem:
            raise Trouble(f"The browser did not finish: {problem}.") from problem
        if not made.is_file() or not made.stat().st_size:
            raise Trouble("The browser made no file" + (f": {errors.splitlines()[-1][:200]}" if errors else "."))
        return made.read_bytes()


def pdf(html, stop, folder=None, base=None):
    """A page as a PDF file. `base` is the folder in which the page finds its pictures, for a page of the owner."""
    if base:
        html = f'<!DOCTYPE html><base href="{clean(Path(base).resolve().as_uri())}/">{html}'
    return browse(html, "page.pdf", ("--no-pdf-header-footer", "--print-to-pdf={made}"), stop, folder)


def photo(html, size, stop, folder=None):
    """What a page shows in a window of this size, as a picture with twice the usual number of pixels, so that it stays sharp on paper."""
    wide, tall = (math.ceil(side) for side in size)
    return browse(html, "page.png", ("--screenshot={made}", f"--window-size={wide},{tall}", "--force-device-scale-factor=2"), stop, folder)


def png(shapes, size, stop, folder=None, back="#ffffff"):
    """Shapes as a picture."""
    style = f"html, body {{ margin: 0; background: {clean(back)} }} svg {{ display: block }}"
    html = f'<!DOCTYPE html><meta charset="utf-8"><style>{style}</style>{svg(shapes, size, back)}'
    return photo(html, size, stop, folder)

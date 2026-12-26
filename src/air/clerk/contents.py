"""What only the inside of a file tells: its words, and when a picture was taken."""
from __future__ import annotations

from datetime import datetime, timedelta
import html
from pathlib import Path
import re
import zipfile

from ..brain import Stopped
from . import disk
from .kinds import ENDINGS, OFFICE

CAMERA = frozenset("jpg jpeg jpe tif tiff heic heif dng cr2 cr3 nef arw orf rw2 raf png webp avif".split())
NAMED_BY_DATE = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_.]?([01]\d)[-_.]?([0-3]\d)"
                           r"(?:[-_. T]*(?:at )?([0-2]\d)[-_.:h]?([0-5]\d)[-_.:m]?([0-5]\d))?(?!\d)")
NOTED_DATE = re.compile(rb"((?:19|20)\d\d):([01]\d):([0-3]\d) ([0-2]\d):([0-5]\d):([0-5]\d)")
WORDS_IN = re.compile(r"(?:document|sharedStrings|slide\d+|notesSlide\d+|content|header\d*|footer\d*|footnotes)\.xml$|\.x?html?$")


def noted_at(item):
    """When a photo or video was taken, from its name or from the camera's note in the file, in nanoseconds; 0 when nothing says it."""
    if (found := NAMED_BY_DATE.search(item.name)) and (moment := _moment(found.groups(default="0"))):
        return moment
    if item.ending in CAMERA and not item.cloud:
        try:
            with open(disk.exact(item.path), "rb") as file:
                head = file.read(1 << 16)
        except OSError:
            head = b""
        # The oldest of the dates is the one of the picture; the others are of later changes.
        noted = list(filter(None, (_moment(part.decode() for part in found) for found in NOTED_DATE.findall(head))))
        if noted:
            return min(noted)
    return 0


def taken_at(item):
    return noted_at(item) or item.time         # the last change is all that is known about the others


def _moment(parts):
    try:
        moment = datetime(*map(int, parts))
    except ValueError:
        return 0
    return int(moment.timestamp() * 10 ** 9) if moment.year > 1970 and moment <= datetime.now() + timedelta(1) else 0


def text_of(item, stop):
    """The words in a file, for looking something up in it. None when they cannot be read."""
    ending = item.ending
    if ending == "pdf" or ending in ENDINGS["photos"]:
        from ..study import page
        try:
            return (page.pdf if ending == "pdf" else page.open_file)(Path(item.path), stop).text
        except Stopped:
            raise
        except Exception:           # a damaged or protected PDF is one more file that cannot be read
            return None
    try:
        if ending in OFFICE:
            with zipfile.ZipFile(disk.exact(item.path)) as box:
                wanted = [info for info in box.infolist() if WORDS_IN.search(info.filename)]
                if sum(info.file_size for info in wanted) > 50 << 20:
                    return None         # a small file that becomes huge
                text = "\n".join(box.read(info).decode("utf-8", "replace") for info in wanted)
            # Office cuts words into pieces with marks between them; only the end of a paragraph or a cell is a real gap.
            text = re.sub(r"</(?:w:p|a:p|text:p|text:h|si|p|div|h\d|li|td)>|<w:tab/>|<w:br/>|<br\s*/?>", "\n", text)
            return html.unescape(re.sub(r"<[^>]*>", "", text))
        with open(disk.exact(item.path), "rb") as file:
            raw = file.read(8 << 20)
    except (OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError, KeyError, ValueError):
        return None
    if ending in ("doc", "xls", "ppt", "msg"):
        return raw.decode("cp1252", "replace") + raw.decode("utf-16-le", "replace")
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    if b"\0" in raw[:4096]:
        return None                 # a picture, a program or something else without words
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    if ending == "rtf":
        text = re.sub(r"\\'([0-9a-f]{2})", lambda found: bytes.fromhex(found[1]).decode("cp1252", "replace"), text)
        return re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", text)
    return html.unescape(re.sub(r"<[^>]*>", " ", text)) if ending in ("html", "htm", "xml") else text

"""The words in pictures: a photographed letter, a scanned bill, a PDF whose pages are pictures, a window that paints its own text.

Windows brings a reader for it along, and Linux often has tesseract. Neither is always right, and a wrong digit in an amount is worse than none. So
every page is read several times, in other sizes and languages, and the readings are compared here. What they agree on is certain. Where they do not,
the word is kept as most of them read it and is marked, and whoever tells an amount, a date or a number from it has to say so.

What it offers to others:
    read(path or bytes)     Scan, or Unread with a `kind`. Four readings: for telling an amount, a date or a number.
    read(…, times=1)        One reading, a good deal faster: for finding and sorting. NOTHING in it was compared: `sure` means nothing there, and
                            doubts() finds hardly anything. Read the few papers that matter once more, without `times`, before a number is told or added up.
    pictured(path)          The words alone, for study/page.py, which reads every kind of file.
    Word.sure, Word.others  Whether the readings agree, and what else the word could be. In small print an 8, a 5, a 3 and a 6 are mistaken for each
                            other, and all readings can make the same mistake: test/air/live_letters.py counts these cases (“certain but wrong”).
Text of a file as every ability gets it: study.page.open_file(path, stop, times=1), quick, three pages of a PDF. A PDF
with real text is never read as a picture: its numbers are exact. A sum over papers is as certain as its least certain number.
"""
from __future__ import annotations

from collections import Counter, OrderedDict
from contextlib import suppress
import csv
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import queue
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from . import store
from .basics import Stopped, Trouble, clean, plain, which

from .speech import language

PICTURES = frozenset(".png .jpg .jpeg .bmp .gif .tif .tiff .webp .heic .heif".split())
PAGES = 12              # so many pages of a long document are read
LARGEST = 80_000_000    # bytes of a picture or a PDF
SECONDS = 60            # for one page
TIMES = 4               # how often a page is read
SMALL = 13              # pixels; in lower letters an 8 looks like a 5 or a 3
KEPT = 8                # so many documents are remembered until LAL Air ends
MONTHS = (r"(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept?|oct|nov|dec|"
          r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)")
LIKE = str.maketrans({"O": "0", "o": "0", "Q": "0", "l": "1", "I": "1", "|": "1", "i": "1", "!": "1", "s": "S", "$": "S", "B": "8", "Z": "2", "z": "2"})
GLUED = re.compile(rf"^({MONTHS}(?=.))?(?:([\dlI|]{{1,2}})([.,])?)?((?:19|20)\d\d[.,;]?)?$", re.I)     # “Februaryl,2027”, “20,2027.”
END = ".,;:!?)]}”\"'"
AN_AMOUNT = re.compile(r"\W*(?:U|AR)?\$(?:\s?\d{1,3}(?:[.,]\d{3})*(?:[.,]\d\d?)?|\s?\d+(?:[.,]\d\d?)?)?\W*")


class Unread(Trouble):
    """Why nothing could be read. `kind`: "no reader", "no language", "password", "damaged", "unknown" (no picture), "blocked", "timeout", "large"."""

    def __init__(self, kind, text=""):
        super().__init__(text or kind)
        self.kind = kind


@dataclass
class Word:
    text: str
    box: tuple                  # x, y, width, height on the sheet, in pixels of the picture
    sure: bool = True
    others: tuple = ()          # what other readings say instead


@dataclass
class Sheet:
    lines: list                 # of lists of words; an empty one is a gap between two paragraphs
    size: tuple = (0, 0)
    turned: float = 0.0         # by how many degrees the picture was turned to read it

    @property
    def text(self):
        return "\n".join(" ".join(word.text for word in line) for line in self.lines).strip()


@dataclass
class Scan:
    sheets: list = field(default_factory=list)
    pages: int = 0              # how many there are; perhaps not all were read
    languages: tuple = ()

    @property
    def text(self):
        return "\f".join(sheet.text for sheet in self.sheets)

    @property
    def words(self):
        return [word for sheet in self.sheets for line in sheet.lines for word in line]

    def doubts(self):
        """The numbers that were not read the same way each time, in the order of the text: [Word]."""
        return [word for word in self.words if not word.sure and re.search(r"\d", word.text + "".join(word.others))]


# Asking the system --------------------------------------------------------------------------------------------------------------------------------

_known, _lock = OrderedDict(), threading.Lock()
_one = threading.Lock()         # one picture is read at a time: each needs up to 270 MB for a moment


def read(source, stop=None, lang="", pages=PAGES, times=TIMES):
    """The words of a picture or a PDF, given as a path or as bytes. Raises Unread. `lang`: "en" or "es", when one of them is likelier.
    `times`: how often it is read; once is enough to find something, not to tell an amount."""
    stop, key = stop or threading.Event(), (hash(source), 0, len(source), pages, times) if isinstance(source, bytes) else None
    if not isinstance(source, bytes):
        try:
            state = os.stat(source)
        except OSError as error:
            raise Unread("blocked", str(error.strerror or error)) from None
        if state.st_size > LARGEST:
            raise Unread("large")
        key = str(source), state.st_mtime_ns, state.st_size, pages, times
    with _lock:
        if key in _known:
            _known.move_to_end(key)
            return _known[key]
    ask = _windows if sys.platform == "win32" else _tesseract
    scan = Scan()
    while not _one.acquire(timeout=0.1):
        if stop.is_set():
            raise Stopped()
    try:
        for data in ask(source, stop, lang, pages, times):
            if "pages" in data:
                scan.pages, scan.languages = data["pages"], tuple(data.get("languages") or ())
            else:
                scan.sheets.append(sheet(data))
    finally:
        _one.release()
    with _lock:
        _known[key] = scan
        while len(_known) > KEPT:
            _known.popitem(last=False)
    return scan


def _windows(source, stop, lang, pages, times):
    from .desktop import windows
    try:
        program = windows.reader(store.home() / "desk")
    except (Trouble, OSError, subprocess.SubprocessError) as error:
        raise Unread("no reader", str(error)) from None
    data = source if isinstance(source, bytes) else None
    yield from _told([program, "-" if data else source, 1, pages, lang or "en", times], stop, data)


def _told(command, stop, data=None):
    """The JSON lines of the reader. It is not waited for at the end: the PDF part of Windows can take twenty seconds to close."""
    try:
        process = subprocess.Popen([str(part) for part in command], stdin=subprocess.PIPE if data else subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, creationflags=0x08000000 if sys.platform == "win32" else 0)
    except OSError as error:
        raise Unread("no reader", str(error)) from None
    lines = queue.Queue()

    def listen():
        with process:
            for line in process.stdout:
                lines.put(line)
            lines.put(None)

    def give():
        try:
            with process.stdin:
                process.stdin.write(data)
        except OSError:
            pass                # it has ended, and says why
    threading.Thread(target=listen, daemon=True).start()
    if data:
        threading.Thread(target=give, daemon=True).start()
    left, end = None, time.monotonic() + SECONDS
    try:
        while left is None or left > 0:
            try:
                line = lines.get(timeout=0.05)
            except queue.Empty:
                if stop.is_set():
                    raise Stopped() from None
                if time.monotonic() > end:
                    raise Unread("timeout") from None
                continue
            if line is None:
                raise Unread("damaged")
            told = json.loads(line)
            if "error" in told:
                raise Unread(told["error"], told.get("detail", ""))
            left = min(int(command[3]), told["pages"]) if left is None else left - 1
            end = time.monotonic() + SECONDS
            yield told
    finally:
        with suppress(OSError):             # Windows refuses to end what is just ending
            process.kill()


def _tesseract(source, stop, lang, pages, times):
    """Linux: tesseract for pictures and pdftoppm for the pages of a PDF, where they are installed."""
    from .study.fetch import Failed
    from .study.page import run
    program = which("tesseract")
    if not program:
        raise Unread("no reader", "tesseract")
    with tempfile.TemporaryDirectory(prefix="lal-air-") as folder:          # nobody else may look into it
        path = Path(folder) / "picture"
        if isinstance(source, bytes):
            path.write_bytes(source)
        else:
            path = Path(source).resolve()

        def told(*command):
            try:
                code, out, errors = run(command, stop, SECONDS)
            except Failed:
                raise Unread("timeout") from None
            except OSError as error:
                raise Unread("no reader", str(error)) from None
            if code:
                raise Unread("password" if "assword" in errors else "damaged", errors[-200:])
            return out.decode("utf-8", "replace")
        there = set(re.findall(r"^(\w+)$", told(program, "--list-langs"), re.M))
        chosen = [name for name in (("spa", "eng") if lang == "es" else ("eng", "spa")) if name in there]
        if not chosen:
            raise Unread("no language", "eng, spa")
        with open(path, "rb") as file:
            pdf = b"%PDF" in file.read(1024)
        if pdf:
            painter = which("pdftoppm")
            if not painter:
                raise Unread("no reader", "pdftoppm")
            told(painter, "-r", 200, "-gray", "-png", "-l", pages, path, Path(folder) / "page")
            sheets = sorted(Path(folder).glob("page*.png"))
            count = int((re.search(r"^Pages:\s+(\d+)", told(which("pdfinfo"), path), re.M) or [0, len(sheets)])[1]) if which("pdfinfo") else len(sheets)
        else:
            sheets, count = [path], 1
        yield {"pages": count, "languages": chosen}
        # Both languages together, each alone, and with another way to tell ink from paper. “--psm 1” also finds out which way is up.
        turn = ["--psm", 1] if "osd" in there else ["--psm", 3]
        ways = [["-l", "+".join(chosen), *turn], ["-l", chosen[-1], *turn, "-c", "thresholding_method=2"], ["-l", chosen[0], *turn],
                ["-l", chosen[0], *turn, "-c", "thresholding_method=1"]]
        for number, page in enumerate(sheets, 1):
            passes = [table(told(program, page, "-", *way, "tsv")) for way in ways[:times]]
            yield {"page": number, "size": passes[0][0], "turned": 0, "passes": [{"lines": lines} for _, lines in passes]}


def table(text):
    """What tesseract writes as a table: (the size of the page, [[(x, y, width, height, word), …] for each line])."""
    lines, size = OrderedDict(), (0, 0)
    for row in csv.DictReader(text.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE):
        try:
            box = tuple(int(row[name]) for name in ("left", "top", "width", "height"))
            if row["level"] == "1":
                size = box[2:]
            elif row["level"] == "5" and (row["text"] or "").strip() and float(row["conf"]) > 20:
                lines.setdefault((row["block_num"], row["par_num"], row["line_num"]), []).append((*box, row["text"].strip()))
        except (KeyError, TypeError, ValueError):
            continue
    return size, list(lines.values())


# Comparing what was read --------------------------------------------------------------------------------------------------------------------------


class Row:
    """What stands side by side on a sheet, from the left to the right."""

    def __init__(self, level, words):
        self.level, self.words, self.readings = level, sorted(words, key=lambda word: word.box[0]), []

    @property
    def left(self):
        return self.words[0].box[0]

    @property
    def right(self):
        return self.words[-1].box[0] + self.words[-1].box[2]


def sheet(data):
    """One page out of its several readings."""
    readings = [[[Word(str(text), tuple(box)) for *box, text in line] for line in one["lines"] if line] for one in data["passes"]]
    size = tuple(data.get("size") or (0, 0))
    if not any(readings):
        return Sheet([], size, data.get("turned", 0))
    best = max(range(len(readings)), key=lambda i: (round(_worth(readings[i]), 2), -i))
    # Who reads for another language loses the accents. The figures are the same for all of them.
    spoken = language(" ".join(word.text for line in readings[best] for word in line))
    fits = [1.5 if str(one.get("language", spoken)).startswith(spoken) else 1 for one in data["passes"]]
    first, fits = readings.pop(best), [fits.pop(best), *fits]
    slope = _slopes(first, size[0])
    tall = statistics.median(word.box[3] for line in first for word in line) or 1
    rows = _rows(first, slope, tall)
    for other in (_rows(reading, slope, tall) for reading in readings):
        for row in rows:
            row.readings.append([word for near in other if abs(near.level - row.level) < 0.6 * tall for word in near.words])
    for row in rows:
        _agree(row, tall, fits, spoken, tall < SMALL)
    return Sheet(_in_order(rows, tall), size, data.get("turned", 0))


def _worth(lines):
    """How much of it looks like words and numbers, counted in letters."""
    return sum(len(word.text) * bool(re.fullmatch(r"[¿¡(\"“]*(?:[^\W\d_]?[^\W\d_A-Z]+|[^\W\d_a-z]{2,}|[$€£]?\d+(?:[.,/:-]\d+)*%?)[.,;:!?)\"”]*", word.text))
               for line in lines for word in line)


def _middle(word):
    return word.box[1] + word.box[3] / 2


def _slopes(lines, width):
    """How much the lines go down to the right, for each height of the sheet: on a photo the upper ones lean another way than the lower ones."""
    found = []
    for line in lines:
        wide = line[-1].box[0] + line[-1].box[2] - line[0].box[0]
        if len(line) > 3 and wide > width * 0.2:
            xs, ys = [word.box[0] + word.box[2] / 2 for word in line], [_middle(word) for word in line]
            x, y = statistics.fmean(xs), statistics.fmean(ys)
            found.append((y, sum((a - x) * (b - y) for a, b in zip(xs, ys)) / (sum((a - x) ** 2 for a in xs) or 1)))
    if not found:
        return lambda y: 0
    usual = statistics.median(slope for _, slope in found)
    found = [(y, slope) for y, slope in found if abs(slope - usual) < 0.04]
    y0 = statistics.fmean(y for y, _ in found)
    spread = sum((y - y0) ** 2 for y, _ in found)
    mean = statistics.fmean(slope for _, slope in found)
    change = sum((y - y0) * (slope - mean) for y, slope in found) / spread if len(found) > 3 and spread else 0
    return lambda y: mean + change * (y - y0)


def _rows(lines, slope, tall):
    pieces = []
    for line in lines:
        # A line of the reader can hold two of the paper, one beside the other, when the paper is bent; so it is cut at wide gaps.
        part = [line[0]]
        for before, word in zip(line, line[1:]):
            if word.box[0] - before.box[0] - before.box[2] > 2.5 * tall:
                pieces.append(part)
                part = []
            part.append(word)
        pieces.append(part)
    leveled = sorted(((statistics.median(_middle(w) - slope(_middle(w)) * w.box[0] for w in piece), piece) for piece in pieces), key=lambda one: one[0])
    rows = []
    for level, piece in leveled:
        row = next((row for row in rows[-4:] if abs(row.level - level) < 0.55 * tall and not any(_over(a, b) for a in row.words for b in piece)), None)
        if row:
            row.__init__(row.level, row.words + piece)
        else:
            rows.append(Row(level, piece))
    return rows


def _over(a, b):
    """Whether two words stand at the same place of a line."""
    return min(a.box[0] + a.box[2], b.box[0] + b.box[2]) - max(a.box[0], b.box[0]) > 0.3 * min(a.box[2], b.box[2])


def _agree(row, tall, fits, spoken, small=False):
    """Settles each word of a row with the other readings of it, and marks what they do not agree on."""
    row.words, others = _joined(row.words, tall), []
    mine = "".join(word.text for word in row.words)
    for words, fit in zip(row.readings, fits[1:]):
        words = [word for word in words if word.box[0] < row.right + tall and word.box[0] + word.box[2] > row.left - tall]
        words = _joined(sorted(words, key=lambda word: word.box[0]), tall)
        other = "".join(word.text for word in words)
        blocks = SequenceMatcher(None, mine, other, autojunk=False).get_opcodes()
        if other and sum(b - a for kind, a, b, _, _ in blocks if kind == "equal") >= 0.4 * len(mine):     # or this reading has not found the row
            others.append((other, blocks, _ends(words), fit))
    row.words = _cut(row, _ends(row.words), others)
    at = 0
    for word in row.words:
        begin, at = at, at + len(word.text)
        found = [word.text] + [other[_there(blocks, begin, True):_there(blocks, at, False)] for other, blocks, *_ in others]
        word.text, word.sure, word.others = _settled(found, len(row.readings) + 1, small, [fits[0], *(fit for *_, fit in others)])
    # “$365 15” has lost a point: one amount, but nobody can be certain of it.
    for word, after in zip(row.words, row.words[1:]):
        if re.search(r"\d[.,/-]?$", word.text) and re.match(r"[.,/-]?\d[\d.,/-]*[.,;:]?$", after.text) and after.box[0] - word.box[0] - word.box[2] < 0.8 * tall \
                and not re.fullmatch(r"\d{1,2},? ?(?:19|20)\d\d[.,;:]?", f"{word.text} {after.text}"):
            word.sure = after.sure = False
    words, spanish = [], spoken == "es"
    for word in row.words:
        before = words[-1] if words else None
        if before and not before.sure and not word.sure and re.fullmatch(r"[$€£]\d{1,3}(?:[.,]\d{3})*", before.text) \
                and (rest := re.match(r"(\d{3}(?:[.,]\d\d)?|\d\d)[.,;:]?$", word.text)) and word.box[0] - before.box[0] - before.box[2] < 0.8 * tall:
            sign = (".," if spanish else ",.")[len(re.match(r"\d+", rest[1])[0]) == 2]
            before.text, before.box = f"{before.text}{sign}{word.text}", (*before.box[:2], word.box[0] + word.box[2] - before.box[0], before.box[3])
            before.others = ()
            continue
        words.append(word)
    row.words = words
    for word in words:                      # “$493M34,85” and “,437.16” are read the same way each time, and are no amounts
        if re.search(r"\d", word.text) and re.search(r"^[.,]\d|\d[A-Za-z]+\d", word.text) or "$" in word.text and not AN_AMOUNT.fullmatch(word.text):
            word.sure = False
    doubtful = [bool(re.search(r"\d", word.text)) and not word.sure for word in words]
    for word, before, after in zip(words, [False, *doubtful], [*doubtful[1:], False]):       # “20.” is uncertain, and “2026” after it is one of its pieces
        if (before or after) and re.fullmatch(r"\W*\d{1,4}\W*", word.text):
            word.sure = False


def _ends(words):
    """The places in the row without its blanks where one word ends and the next begins."""
    ends, at = set(), 0
    for word in words[:-1]:
        at += len(word.text)
        ends.add(at)
    return ends


def _cut(row, ends, others):
    """The words of a row, parted where most readings part them: “5 1838464” is one number, and “Ifwe” is two words."""
    votes = Counter(ends)
    for _, blocks, theirs, _ in others:
        same = {c + i: a + i for kind, a, b, c, d in blocks if kind == "equal" for i in range(b - a + 1)}
        votes.update({same[end] for end in theirs if end in same})
    half = (len(others) + 1) / 2
    mine = "".join(word.text for word in row.words)
    kept = sorted(end for end, count in votes.items() if count > half or count == half and end in ends and not mine[end - 1:end + 1].isdigit())
    spots = []                  # the box of each letter
    for word in row.words:
        x, y, width, height = word.box
        spots += [(x + width * i / len(word.text), y, width / len(word.text), height) for i in range(len(word.text))]
    words = []
    for begin, end in zip([0, *kept], [*kept, len(mine)]):
        part = spots[begin:end]
        if part:
            x, y = part[0][0], min(spot[1] for spot in part)
            words.append(Word(mine[begin:end], (round(x, 1), y, round(part[-1][0] + part[-1][2] - x, 1), max(spot[3] for spot in part))))
    return words


def _there(blocks, at, begins):
    """The place in the other reading that belongs to a place in this one."""
    for kind, a, b, c, d in blocks:
        if a <= at < b or not begins and a < at <= b:
            return c + (at - a if kind == "equal" else round((at - a) * (d - c) / (b - a)))
        if not begins and at == a == b:
            return c
    return blocks[-1][4] if blocks and at else 0


def _settled(found, asked, small=False, fits=()):
    """(the word that most readings have, whether that is certain, what the others say). In small print all of them have to say the same."""
    numbers = [figure(text) for text in found]
    if sum(number is not None for number in numbers) * 2 > len(found) or numbers[0] and len(found) < 3:
        clear = [number for number in numbers if number and "S" not in number]
        good = list(clear)
        for number in numbers:
            if number and "S" in number:            # an 8 or a 5, in thin print mostly an 8; what another reading says clearly counts
                same = next((one for one in clear if re.fullmatch(re.escape(number).replace("S", "[58]"), one)), "")
                good.append(same or number.replace("S", "8"))
        vague = [number.replace("S", "5") for number in numbers if number and "S" in number and number.replace("S", "8") in good and number.replace("S", "8") not in clear]
        counted = Counter(_value(number) for number in good)
        (value, count), *others = counted.most_common()
        best = max((number for number in good if _value(number) == value), key=_formed)
        # A reading in which something is missing is only a bad one. One with another digit at the same place may be the right one.
        rival = any(len(other[1]) == len(value[1]) and other[1] != value[1] for other, _ in others)
        sure = count >= (asked if small else min(3, asked)) and not rival and _formed(best) > 0
        said = [next(n for n in good if _value(n) == other) for other, _ in others] + [number for number in vague if _value(best) == _value(number.replace("5", "8"))
                                                                                       or best not in clear]
        return best, sure and best in clear, tuple(one for one in dict.fromkeys(said) if one != best)
    counted = Counter()
    for text, fit in zip(found, fits or [1] * len(found)):
        if text:
            counted[_spelled(text)] += fit
    if not counted:
        return found[0], False, ()
    best, count = max(counted.items(), key=lambda one: (one[1], one[0] == found[0]))
    return best, count * 2 > sum(counted.values()), tuple(text for text in counted if text != best)


def figure(text):
    """A number, a date or a code as it was certainly meant, or None: “S36l,15” is “$361,15”. Letters that look like digits are digits among digits."""
    head, body = re.fullmatch(r"([(\"“¿¡]*)(.*)", text.strip(), re.S).groups()
    core = body.rstrip(END)
    tail = body[len(core):]
    core = re.sub(r"^[Ss§](?=[\dlIOoSBi][\dlIOoSBi.,'’:]*\d)", "$", core)
    code = re.match(r"[A-ZÑ]{1,4}[-/](?=\d)", core)
    sign = code[0] if code else (re.match(r"(?:U[$S]S?|AR|US)?[$€£]?", core) or [""])[0]
    rest = core[len(sign):]
    if sign == "$" and re.fullmatch(r"[\dS$]{6,}", rest) and re.search(r"[S$]", rest):
        sign, rest = "", "S" + rest             # an account number that begins with an 8
    if re.match(r"[BZ]", rest):
        return None                             # “B52” is a name
    cents = re.search(r"[.,]\d\d$", rest) and (sign or not re.search(r"[^\W\dlIOoSB]", rest))       # “SIOS.79” is $105.79, or $108.79
    if sum(c.isdigit() for c in rest) < max(1, len(re.sub(r"\W", "", rest)) / 2) and not cents:
        return None
    rest = rest.replace("’", ".").replace("'", ".") if sign[-1:] in "$€£" and sign else rest
    rest = rest.translate(LIKE)
    rest = re.sub(r"(?<=\d)St$", "st", rest)
    ends = re.search(r"[a-zºª°%]{0,3}$", rest)[0]       # 21%, 3rd, 5º
    if not re.fullmatch(r"\+?\(?[\dS][\dS.,:/()+-]*", rest[:len(rest) - len(ends)] if ends else rest):
        return None
    return head + sign + rest + tail


def _value(number):
    """What a number means, however its signs were read: “10.887.64” and “10.887,64” are the same amount, “10.88764” is another one."""
    core = number.strip(END + "(\"“¿¡")
    digits = re.sub(r"\D", "", core)
    cents = re.search(r"[.,]\d\d%?$", core) and not re.search(r"[/:-]", core)
    return re.match(r"\D*", core)[0].strip("$"), digits, bool(cents)


def _formed(number):
    """How well a number is written: 0 for “32.53,12” or “917/122026”."""
    core = number.strip(END + "(\"“¿¡")
    if re.fullmatch(r"[$€£A-Z]*\d{1,3}(?:(\.)\d{3}(?:\.\d{3})*(?:,\d\d?)?|(,)\d{3}(?:,\d{3})*(?:\.\d\d?)?)%?", core):
        return 3
    if found := re.fullmatch(r"(\d{1,4})[/-](\d{1,2})[/-](\d{1,4})", core):
        a, b, c = map(int, found.groups())
        return 3 if (a <= 31 and b <= 12 or a <= 12 and b <= 31 or a > 1900 and b <= 12 and c <= 31) and 0 not in (a, b) else 0
    if re.fullmatch(r"[$€£A-Z/-]*\d+(?:[.,]\d\d?)?(?:%|st|nd|rd|th|[ºª°])?|[A-Z/-]*\d+(?:[-/:]\d+)+|\+?[\d() -]+", core):
        return 2 if re.search(r"\D", core) else 1
    return 1 if re.fullmatch(r"\d[\d.-]*\d", core) and "$" not in core else 0


def _spelled(word):
    """The letters that look the same, put right: “eI” is “el”, “Ia” is “la”."""
    word = re.sub(r"(?<=[a-zà-ÿ])I", "l", word)
    word = re.sub(r"^I(?=(?:as?|os?|e|es)\b)", "l", word)
    word = re.sub(r"^EI\b", "El", word)
    return re.sub(r"^l(?=[fnt]$)", "I", word)


def _joined(words, tall):
    """Puts the parts of a number together that were read as several words, “$ 32.531 ,26”, and takes apart what a month and a day have become."""
    done, line = [], []
    for word in words:
        glued = GLUED.match(word.text)
        if glued and glued[4] and (glued[1] or glued[3]) or glued and glued[1] and glued[2]:
            x, y, width, height = word.box
            size, at = len(word.text), 0
            for part in (glued[1], glued[2] and glued[2].translate(LIKE) + (glued[3] or ""), glued[4]):
                if part:
                    line.append(Word(part, (x + width * at / size, y, width * len(part) / size, height)))
                    at += len(part)
        else:
            line.append(Word(word.text, word.box))
    for i, word in enumerate(line):
        # A lonely stroke beside a month is the first of it.
        if re.fullmatch(r"[lI|if!],?", word.text) and (re.match(rf"de {MONTHS}\b", plain(" ".join(w.text for w in line[i + 1:i + 3])))
                                                       or i and re.fullmatch(MONTHS, line[i - 1].text, re.I)):
            word.text = "1" + word.text[1:]
        before = done[-1] if done else None
        gap = word.box[0] - before.box[0] - before.box[2] if before else 0
        if before and gap < 0.9 * tall and (
                re.fullmatch(r"(?:U[$S]S?|AR|US)?[$§€£]|[Ss]", before.text) and re.match(r"[\dlIOS][\dlIOS.,]*\d", word.text)
                or gap < 0.45 * tall and re.search(r"\d$", before.text) and re.match(r"[.,/:-]\d", word.text)
                # “32.531,” and “26”, but not “January 6,” and “2027”
                or gap < 0.45 * tall and re.search(r"\d[.,]$", before.text) and re.match(r"(?:\d\d|\d{3}(?:[.,]\d+)*)(?!\d)", word.text)
                or gap < 0.45 * tall and re.search(r"\d[/:-]$", before.text) and re.match(r"\d", word.text)):
            x, y = before.box[:2]
            before.text = ("$" if before.text in "Ss§" else before.text) + word.text
            before.box = x, min(y, word.box[1]), word.box[0] + word.box[2] - x, max(before.box[3], word.box[3])
            continue
        done.append(word)
    return done


def _in_order(rows, tall):
    """The lines as a person reads them: one column after the other, but a table row by row."""
    lines, at = [], 0
    while at < len(rows):
        end = _columns(rows, at, tall)
        if end:
            gap = _gutter(rows[at:end], tall)
            for side in (lambda word: word.box[0] < gap, lambda word: word.box[0] >= gap):
                lines += _spaced([Row(row.level, part) for row in rows[at:end] if (part := [word for word in row.words if side(word)])], tall) + [[]]
            at = end
        else:
            end = next((i for i in range(at + 1, len(rows)) if _columns(rows, i, tall)), len(rows))
            lines += _spaced(rows[at:end], tall) + [[]]
            at = end
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _spaced(rows, tall):
    """The words of each row, with an empty line where the paper has a larger gap."""
    steps = [b.level - a.level for a, b in zip(rows, rows[1:])]
    usual = min((step for step in steps if step > 0.9 * tall), default=0)
    lines = []
    for i, row in enumerate(rows):
        if i and steps[i - 1] > 1.45 * usual:
            lines.append([])
        lines.append(row.words)
    return lines


def _columns(rows, at, tall):
    """Where two columns that begin with this row end, or 0. What is on the left of a table is short, or what is on the right is a number."""
    if len([word for word in rows[at].words]) < 5 or not _gutter(rows[at:at + 1], tall):
        return 0
    end = at + 1
    while end < len(rows) and _gutter(rows[at:end + 1], tall):
        end += 1
    gap = _gutter(rows[at:end], tall)
    both = [(left, right) for row in rows[at:end] if (left := [w for w in row.words if w.box[0] < gap]) and (right := [w for w in row.words if w.box[0] >= gap])]
    if len(both) < 4 or statistics.median(len(left) for left, _ in both) < 3 or statistics.median(len(right) for _, right in both) < 3:
        return 0
    return end


def _gutter(rows, tall):
    """The middle of a strip that no word of these rows touches, with words on both sides of it, or 0."""
    spans = sorted((word.box[0], word.box[0] + word.box[2]) for row in rows for word in row.words)
    best, reach = (0, 0), spans[0][1]
    for left, right in spans[1:]:
        if left - reach > best[0]:
            best = left - reach, (left + reach) / 2
        reach = max(reach, right)
    return best[1] if best[0] > 1.3 * tall else 0


def pictured(path, stop, times=1):
    """(the text of a picture, or of a PDF whose pages are pictures, whether there is more than was read). Raises Failed. Read once it is good enough to
    find or to sort something; whoever tells an amount from it has it read several times."""
    from .study.fetch import Failed
    try:
        scan = read(path, stop, times=times, pages=PAGES if times > 1 else 3)
    except Unread as problem:
        kinds = {"no reader": "no recogniser", "no language": "no recogniser", "password": "parse_failed", "damaged": "parse_failed", "unknown": "parse_failed",
                 "blocked": "blocked", "timeout": "timeout", "large": "too_large_truncated"}
        raise Failed(kinds[problem.kind], {"no recogniser": "text in pictures cannot be read on this computer yet"}.get(kinds[problem.kind], str(problem))) from None
    if len(re.findall(r"[^\W_]{2,}", scan.text)) < 3:
        raise Failed("scanned_pdf" if Path(path).suffix.lower() == ".pdf" else "empty", "no words can be seen in it")
    return clean(scan.text), scan.pages > len(scan.sheets)

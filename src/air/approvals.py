"""Cards that wait for the owner's yes: a change, a page, a report, each shown as it is now and as it would be.

Whoever wants an answer leaves a folder in `approvals`, beside the files that LAL Air has finished. LAL Air shows it in a window of its own and
writes the answer down, and whoever left the card reads it there. Any program can do that; none of them has to know LAL Air.

    approvals/2026-12-26-front-page/
        status.md       its first line is `waiting`, and later `approved` or `sent back`; below `sent back` stands the reason
        before.png      how it is now, and after.png: how it would be. jpg works as well, and one is enough
        card.html       all of it, for a browser. It can be left out

Below the first line of status.md stands one fact in a line, in any order: `question:` or `title:`, `project:`, `stage:` (mockup or result),
`changes:`, `checked:`, `not checked:`, `recommendation:`. A name that comes twice, or a line below it that begins with “- ”, adds to it. What
nobody knows here is left as it is.

Only the owner answers, with a press or with their voice. The model is told that a card is there. It has no tool for the answer, and its tools for
files leave status.md alone (`protected`). An answer is written down a few seconds after it was given, so that a wrong press or a misheard word can
be taken back.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import threading
import time

from .basics import clean, plain

FOLDER, STATUS, PAGE = "approvals", "status.md", "card.html"
WAITING, APPROVED, BACK = "waiting", "approved", "sent back"
UNDO = 6.0                              # seconds in which an answer can be taken back
REASON = 60.0                           # seconds in which the next sentence is the reason that was asked for
MOST_BYTES, MOST_PICTURE = 64_000, 40_000_000
PARTS = ("before.png", "after.png", "before.jpg", "after.jpg", "before.jpeg", "after.jpeg", PAGE)
LONG, ROWS = 400, 6                     # letters of one fact, and so many of one name
FACTS = {"question": "title", "title": "title", "project": "project", "stage": "stage", "changes": "changes", "what changes": "changes",
         "checked": "checked", "not checked": "unchecked", "recommendation": "advice", "session": "session"}
FACT = re.compile(rf"\W{{0,4}}({'|'.join(sorted(FACTS, key=len, reverse=True))})\W{{0,3}}:\W{{0,2}}(?:\s+|$)(.*)", re.I)

_IT = r"(?: (?:it|this|that|(?:the|this|that) (?:card|change|one)))?"
_ESO = r"(?: (?:eso|esto|(?:la|esta) tarjeta|(?:el|este) cambio))?"
YES = re.compile(rf"(?:(?:yes|yeah|ok|okay|i) )*approved?{_IT}|"
                 rf"(?:(?:si|dale|ok|lo|la) )*(?:apruebo|aprobado|aprobada|aprob[ao]l[oa]|aprueb[ae]l[oa]|aprobar){_ESO}")
NO = re.compile(r"(?:(?:no|please|can you|you can) )*(?:send (?:it|this|that|the card) back|reject (?:it|this|that))|"
                r"(?:(?:no|podes|puedes) )*(?:devolve(?:lo|la)|devuelve(?:lo|la)|manda(?:lo|la) (?:de vuelta|para atras)|rechaza(?:lo|la))")
SINCE = re.compile(r"^[\s,.:;–-]*(?:(?:because|since|as|and (?:say|tell them)(?: that)?|porque|ya que|y (?:deci|decile)(?: que)?)\b)?[\s,.:;–-]*",
                   re.I)
WISHES = {
    "undo": re.compile(r"undo(?: (?:it|this|that))?|take (?:it|that) back|deshace(?:r|lo)?|deshacelo"),
    "next": re.compile(r"(?:show (?:me )?)?(?:the )?next (?:card|one)|(?:la )?(?:siguiente|proxima)(?: tarjeta)?"),
    "previous": re.compile(r"(?:show (?:me )?)?(?:the )?previous (?:card|one)|(?:la )?(?:tarjeta )?anterior"),
    "before": re.compile(r"show (?:me )?the before(?: (?:bigger|larger|picture))?|(?:mostra|muestra)me el antes(?: mas grande)?"),
    "after": re.compile(r"show (?:me )?(?:it|this|that|the after)(?: (?:bigger|larger))|show (?:me )?the after|"
                        r"(?:mostra|muestra)(?:lo mas grande|me el despues(?: mas grande)?)"),
    "both": re.compile(r"show (?:me )?both|(?:mostra|muestra)me (?:los|las) dos"),
    "page": re.compile(r"open the (?:card|full page|whole page)|abri(?:r)? la (?:tarjeta|pagina(?: completa)?)"),
}


@dataclass
class Card:
    folder: Path
    title: str = ""
    project: str = ""
    stage: str = ""
    session: str = ""
    changes: list = field(default_factory=list)
    checked: list = field(default_factory=list)
    unchecked: list = field(default_factory=list)
    advice: list = field(default_factory=list)
    before: str = ""
    after: str = ""
    page: str = ""
    number: int = 0                     # what a press in the window names

    @property
    def path(self):
        return self.folder / STATUS


def _text(path):
    with open(path, "rb") as file:
        return file.read(MOST_BYTES).decode("utf-8-sig", "replace")


def _stamp(path):
    with suppress(OSError):
        facts = os.stat(path)
        return facts.st_mtime_ns, facts.st_size
    return None


def _first(text):
    """The first line as it is meant: without what somebody puts around it, such as “**Waiting**”."""
    return " ".join(re.findall(r"[a-z]+", text.lstrip().split("\n", 1)[0].lower()))


def read(folder):
    """The card in this folder, or None when nobody waits for an answer there."""
    folder = Path(folder)
    try:
        text = _text(folder / STATUS)
    except OSError:
        return None
    if _first(text) != WAITING:
        return None
    card, last = Card(folder), None
    for line in text.strip().splitlines()[1:]:
        found = FACT.fullmatch(line.strip())
        if found:
            last, told = FACTS[found[1].lower()], found[2]
        elif last in ("changes", "checked", "unchecked", "advice") and re.match(r"\s*[-*•]\s+\S", line):
            told = re.sub(r"^\s*[-*•]\s+", "", line)
        else:
            last = last if not line.strip() else None
            continue
        told = " ".join(clean(told).replace("**", "").replace("`", "").split())
        told = told if len(told) <= LONG else told[:LONG - 1] + "…"
        if isinstance(getattr(card, last), list):
            getattr(card, last).extend([told] if told and len(getattr(card, last)) < ROWS else [])
        elif told and not (last == "title" and card.title and found[1].lower() == "question"):          # a title is shorter than its question
            setattr(card, last, told)
    card.title = card.title or re.sub(r"^\d{4}-\d\d-\d\d-?", "", folder.name).replace("-", " ").strip().capitalize() or folder.name
    for name in ("before", "after"):
        for ending in ("png", "jpg", "jpeg"):
            path = folder / f"{name}.{ending}"
            with suppress(OSError):
                if not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= MOST_PICTURE:
                    setattr(card, name, str(path))
                    break
    page = folder / PAGE
    card.page = str(page) if page.is_file() and not page.is_symlink() else ""
    return card


def write(card, answer, reason=""):
    """Writes the answer into the first line and leaves the rest as it is. False when nobody waits for it any more."""
    raw = card.path.read_bytes()
    text = raw.decode("utf-8-sig", "replace")
    if _first(text) != WAITING:
        return False
    ends = "\r\n" if "\r\n" in text else "\n"
    rest = text.lstrip().split("\n", 1)[1:]
    lines = [answer, *([" ".join(reason.split())] if reason else [])]
    fresh = card.path.with_name(f".{STATUS}.{os.getpid()}")
    try:
        fresh.write_bytes((ends.join(lines) + ends + "".join(rest)).encode("utf-8"))
        os.replace(fresh, card.path)            # whoever reads it meanwhile finds the old one or the new one, and never a half
    finally:
        fresh.unlink(missing_ok=True)
    return True


def protected(path, folder, text=None):
    """Whether this file holds an answer that only the owner gives. `text`: what would be written; a new card may begin with `waiting`."""
    here, root = (Path(os.path.normcase(os.path.realpath(str(one)))) for one in (path, folder))
    if root not in here.parents and here != root:
        return False
    if here.name == STATUS:
        return here.exists() or text is None or _first(text) != WAITING
    return here.is_dir() and any(read(one) for one in (here, *here.iterdir()))      # with the folder of a card its question would go as well


def wish(said):
    """What these plain words mean for a card: "approve", "back", or one of WISHES. "" for everything else."""
    if YES.fullmatch(said):
        return "approve"
    if NO.match(said) and not re.match(r"(?: (?:to|a|al|para)\b)", said[NO.match(said).end():]):
        return "back"                           # “send it back to the shop” is about a parcel
    return next((name for name, form in WISHES.items() if form.fullmatch(said)), "")


def reason(raw):
    """What follows “send it back, because …”, in the words that were spoken."""
    words, ends = re.finditer(r"[^\W_]+(?:['’][^\W_]+)?", raw), [0]
    said = ""
    for word in words:
        said = f"{said} {plain(word[0]).replace('’', chr(39))}".strip()
        found = NO.search(said)
        if found and found.end() == len(said):
            ends.append(word.end())
    return SINCE.sub("", raw[ends[-1]:], count=1).strip(" .,;:") if len(ends) > 1 else ""


class Approvals:
    """What waits, which card is in the window, and the answers. It reads no keyboard and draws nothing:

    `shows(state)`      the window is to look like this, or to go away with None
    `tells(name, **p)`  a sentence for the owner, one of speech.SENTENCES
    `knows(fact)`       something for the model to know
    `opens(path)`       a page for their browser

    Every public method may be called from any thread."""

    def __init__(self, folder, shows, tells, knows, opens, clock=time.monotonic):
        self.folder, self.shows, self.tells, self.knows, self.opens, self.clock = Path(folder), shows, tells, knows, opens, clock
        self.lock = threading.RLock()
        self.cards, self.at, self.numbers = [], 0, 0
        self.foot, self.big, self.small = "ask", "", False      # what stands below: "ask", "why" or "done"; the picture that is large; its small form
        self.answer, self.why, self.until, self.since = "", "", 0.0, 0.0
        self.untold, self.stamps, self.told = [], {}, []

    @contextmanager
    def _held(self):
        """What is to be said is handed over when the lock is free again: whoever says it has locks of its own."""
        with self.lock:
            yield
            told, self.told = self.told, []
        for sentence, parts in told:
            self.tells(sentence, **parts)

    def _tell(self, sentence, **parts):
        self.told.append((sentence, parts))

    @property
    def card(self):
        return self.cards[self.at] if self.at < len(self.cards) else None

    # What waits ----------------------------------------------------------------------------------------------------------

    def look(self):
        """Looks into the folder. Cheap when nothing has changed there: one look at each card, and nothing is read."""
        with self._held():
            here = {card.folder.name: card for card in self.cards}
        found = {}
        with suppress(OSError):
            for entry in os.scandir(self.folder):
                with suppress(OSError):
                    if entry.is_dir(follow_symlinks=False) and not entry.name.startswith("."):
                        parts = PARTS if entry.name in here else ()
                        found[entry.name] = tuple(_stamp(os.path.join(entry.path, name)) for name in (STATUS, *parts))
        found = {name: stamp for name, stamp in found.items() if stamp[0]}
        with self._held():
            if found == self.stamps:
                return
            fresh = {name: here.get(name) if stamp == self.stamps.get(name) else read(self.folder / name) for name, stamp in found.items()}
            self.stamps = found
            now, before = self.card, [card.folder.name for card in self.cards]
            order = [name for name in before if fresh.get(name)] + sorted(name for name, card in fresh.items() if card and name not in before)
            if now and self.foot == "done" and now.folder.name not in order:
                order.insert(self.at, now.folder.name)          # it is being answered here, and stays until that is over
                fresh[now.folder.name] = now
            cards = []
            for name in order:
                card, old = fresh[name], next((one for one in self.cards if one.folder.name == name), None)
                if not old:
                    self.untold.append(name)
                self.numbers += 0 if old else 1
                card.number = old.number if old else self.numbers
                cards.append(card)
            gone = now and now.folder.name not in order
            self.cards = cards
            self.at = order.index(now.folder.name) if now and not gone else min(self.at, max(0, len(cards) - 1))
            if gone:
                self._fresh()
            self.untold = [name for name in self.untold if name in order]
            self._show()

    def tell(self):
        """Says what has come. The caller knows when somebody listens."""
        with self._held():
            names, self.untold = self.untold, []
            fresh = [card for card in self.cards if card.folder.name in names]
            if not fresh:
                return
            more = len(self.cards) - 1
        if len(fresh) > 1:
            self.tells("card many", count=len(fresh), title=self.card.title)
        else:
            self.tells("card another" if more else "card one", title=fresh[0].title)
        for card in fresh:
            self.knows(f"A card waits for the owner's approval in a small window: “{card.title}”. Only they can answer it, with its buttons or by "
                       f"saying “approve” or “send it back, because …”; you cannot. Its files are in {card.folder}.")

    # What the owner does -------------------------------------------------------------------------------------------------

    def did(self, what, number):
        """A press in the window. One that was meant for the card before is not taken for this one."""
        with self._held():
            card = self.card
            if not card or card.number != number:
                return
            name, _, text = what.partition(" ")
            self._do(name, text)

    def heard(self, raw, said):
        """True when these words were for the card. `said`: the plain words."""
        with self._held():
            card = self.card
            if not card:
                return False
            name = wish(said)
            if self.foot == "done":
                return name == "undo" and self._do("undo")
            if not name and self.asks:
                return self._do("send", raw)
            possible = {"undo": False, "next": len(self.cards) > 1, "previous": len(self.cards) > 1, "before": card.before, "after": card.after}
            return bool(name and possible.get(name, True)) and self._do(name, reason(raw) if name == "back" else "")

    def cancel(self):
        """“Never mind” instead of a reason. True when one was being waited for."""
        with self._held():
            return self.foot == "why" and self._do("cancel")

    @property
    def asks(self):
        """Whether the next sentence is the reason that was asked for."""
        return bool(self.card) and self.foot == "why" and self.clock() - self.since < REASON

    def _do(self, name, text=""):
        card, free = self.card, self.foot != "done"
        if name == "approve" and free:
            self._answered(APPROVED)
            self._tell("card approved")
        elif name in ("back", "send") and free and text.strip():
            self._answered(BACK, " ".join(text.split())[:2000])
            self._tell("card sent back")
        elif name == "back" and free:
            self.foot, self.small, self.big, self.since = "why", False, "", self.clock()
            self._tell("card why")
        elif name == "send" and free:
            self._tell("card needs why")
        elif name == "cancel" and self.foot == "why":
            self.foot = "ask"
        elif name == "undo" and not free:
            self.foot, self.since = "why" if self.answer == BACK else "ask", 0.0        # nothing that is said now is a reason
            self._tell("card undone")
        elif name in ("next", "previous") and free and 0 <= self.at + (step := 1 if name == "next" else -1) < len(self.cards):
            self.at += step
            self._fresh()
        elif name in ("before", "after") and getattr(card, name):
            self.big, self.small = name, False
        elif name == "both":
            self.big, self.small = "", False
        elif name in ("less", "more"):
            self.small = name == "less"
        elif name == "page" and card.page:
            self.opens(card.page)
        self._show()
        return True

    def _answered(self, answer, why=""):
        self.answer, self.why, self.until = answer, why, self.clock() + UNDO
        self.foot, self.big, self.small = "done", "", False

    def _fresh(self):
        self.foot, self.big, self.answer, self.why = "ask", "", "", ""

    def tick(self, now=False):
        """Writes an answer down when nobody has taken it back. `now`: LAL Air ends, and it is not lost with it."""
        with self._held():
            card = self.card
            if not card or self.foot != "done" or self.clock() < self.until and not now:
                return
            answer, why, told = self.answer, self.why, ""
            try:
                if not write(card, answer, why):
                    told = "card gone"
            except OSError:
                told = "card failed"
            if told == "card failed":
                self.foot = "ask"               # it still waits
            else:
                self.cards.pop(self.at)
                self.stamps.pop(card.folder.name, None)
                self.at = min(self.at, max(0, len(self.cards) - 1))
                self._fresh()
            left = self.card
            self._show()
        if told:
            self.tells(told, title=card.title)
        else:
            self.knows(f"The owner has {answer} the card “{card.title}”" + (f": “{why}”" if why else "."))
            if left:
                self.tells("card next", title=left.title)

    # What the window shows -----------------------------------------------------------------------------------------------

    def show(self):
        with self._held():
            self._show()

    def _show(self):
        card = self.card
        if not card:
            return self.shows(None)
        self.shows({"number": card.number, "at": self.at + 1, "of": len(self.cards), "title": card.title, "project": card.project,
                    "stage": card.stage.lower(), "changes": card.changes, "checked": card.checked, "unchecked": card.unchecked, "advice": card.advice,
                    "before": card.before, "after": card.after, "page": card.page, "foot": self.foot, "big": self.big, "small": self.small,
                    "answer": self.answer, "why": self.why,
                    "seconds": round(max(0.0, self.until - self.clock()), 1) if self.foot == "done" else 0})


__all__ = ["APPROVED", "BACK", "Approvals", "Card", "FOLDER", "STATUS", "UNDO", "WAITING", "protected", "read", "reason", "wish", "write"]

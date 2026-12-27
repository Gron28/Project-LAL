"""What LAL Air shall tell the owner later: the list, kept in a file, and the bell that tells it in time.

The list outlives the program. A time such as “tomorrow at nine” is kept as the clock on the wall shows it, so it stays nine o'clock when the clocks
are changed or the owner travels; “in twenty minutes” is kept as a moment. The bell compares with the clock at least every 20 seconds instead of
waiting for the whole time, because a computer that sleeps does not count, and because the owner may set the clock. Several LAL Airs can run at once:
one of them takes what is due, tells it, and only then takes it off the list. When that one ends in between, another tells it again: twice is better
than never.
"""
from __future__ import annotations

from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, UTC
import json
import os
import re
from pathlib import Path
import sys
import threading
import time

from .basics import Trouble
from .dates import Again
from .speech import ONE_O_CLOCK, SINGLE
from .store import patiently, running, write_safely

LATE = 180              # seconds; what is told later than this was missed, and the owner hears for when it was
LOOKS = 20              # seconds between two looks at the clock
AFTER = 5.0             # seconds until it looks again after something went wrong
NOTE = "What LAL Air reminds you of. You can change or delete lines while LAL Air is closed."
DAYS = ("Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(), "lunes martes miércoles jueves viernes sábado domingo".split())
MONTHS = ("January February March April May June July August September October November December".split(),
          "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split())
TEXTS = {
    "today": ("today at {time}", "hoy a las {time}"), "tomorrow": ("tomorrow, {name}, at {time}", "mañana, {name}, a las {time}"),
    "yesterday": ("yesterday at {time}", "ayer a las {time}"),
    "on": ("on {name}, {day} {month}{year}, at {time}", "el {name} {day} de {month}{year} a las {time}"),
    "every minute": ("every {step} minutes", "cada {step} minutos"), "every hour": ("every {step} hours", "cada {step} horas"),
    "every day": ("every day at {time}", "todos los días a las {time}"), "every days": ("every {step} days at {time}", "cada {step} días a las "
        "{time}"),
    "every workday": ("Monday to Friday at {time}", "de lunes a viernes a las {time}"),
    "every week": ("every {names} at {time}", "todos los {names} a las {time}"),
    "every weeks": ("every {step} weeks on {names} at {time}", "cada {step} semanas, los {names} a las {time}"),
    "every month": ("on day {day} of every month at {time}", "el {day} de cada mes a las {time}"),
    "every months": ("every {step} months on day {day} at {time}", "cada {step} meses, el {day} a las {time}"),
    "every month end": ("on the last day of every month at {time}", "el último día de cada mes a las {time}"),
    "every year": ("every year on {day} {month} at {time}", "todos los años, el {day} de {month} a las {time}"),
    "until": (", until {day} {month}", ", hasta el {day} de {month}"), "and": (" and ", " y "),
    "rings": ("Reminder: {what}", "Recordatorio: {what}"), "is up": ("Time is up.", "Se acabó el tiempo."),
    "missed": ("Missed reminder, {when}: {what}", "Recordatorio atrasado, {when}: {what}"),
    "missed often": ("Missed reminder, {count} times, last {when}: {what}", "Recordatorio atrasado, {count} veces, la última {when}: {what}"),
    "missed timer": ("A timer ended {when}.", "Un temporizador terminó {when}."),
    "damaged": ("The list of your reminders could not be read. I kept it as {name} and began a new one, so please tell me again what I should "
                "remind you of.",
                "No pude leer la lista de tus recordatorios. La guardé como {name} y empecé una nueva: decime de nuevo qué tengo que recordarte."),
}


def told(say, sentence, **parts):
    """A sentence of this file in the language of `say`."""
    return finished(TEXTS[sentence][say.column].format(**parts), say)


def finished(text, say):
    text = SINGLE.sub(r"1 \1", text)
    return ONE_O_CLOCK.sub(lambda found: f"{ {'S': 'Es ', 's': 'es '}.get(found[1], '')}la {found[2]}", text) if say.column else text


def moment(when, now, say, hour=True):
    """“tomorrow, Friday, at 09:00”, or without the `hour` only the day."""
    text = _moment(when, now, say)
    return text if hour else re.sub(r",? (?:at|a las?) \d\d:\d\d$", "", text)


def _moment(when, now, say):
    days, clock = (when.date() - now.date()).days, when.strftime("%H:%M")
    if days in (-1, 0, 1):
        return told(say, {-1: "yesterday", 0: "today", 1: "tomorrow"}[days], name=DAYS[say.column][when.weekday()], time=clock)
    year = "" if when.year == now.year or 0 < days < 300 else f" de {when.year}" if say.column else f" {when.year}"
    return told(say, "on", name=DAYS[say.column][when.weekday()], day=when.day, month=MONTHS[say.column][when.month - 1], year=year, time=clock)


def often(again, clock, say):
    """“every Monday and Thursday at 08:00”"""
    names = [DAYS[say.column][day] + ("s" if say.column and day > 4 else "") for day in again.days]
    names = TEXTS["and"][say.column].join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)
    kind, step, many = f"every {again.unit}", again.step, "s" * (again.step > 1 and again.unit in ("day", "week", "month"))
    if again.unit == "minute" and step % 60 == 0:
        kind, step = "every hour", step // 60
    elif again.unit == "week" and again.days == (0, 1, 2, 3, 4) and step == 1:
        kind = "every workday"
    elif again.unit == "month" and again.number == 31 and step == 1:
        kind = "every month end"
    text = told(say, kind + many, step=step, names=names, day=again.number, month=MONTHS[say.column][again.month - 1] if again.month else "",
                time="%02d:%02d" % tuple(clock or (0, 0)))
    if again.unit == "minute" and step == 1:
        text = text.replace("every 1 hour", "every hour").replace("cada 1 hora", "cada hora")
    if again.until:
        last = datetime.fromisoformat(again.until)
        text += told(say, "until", day=last.day, month=MONTHS[say.column][last.month - 1])
    return text


@dataclass
class Reminder:
    number: int
    what: str                               # in the words of the owner; "" for a plain timer or an alarm
    at: str                                 # the next time: “2026-12-25T09:00:00” on the wall, or with “+00:00” one moment for the whole world
    again: Again | None = None
    clock: tuple = ()                       # the hour at which it comes again
    lang: str = "en"
    rang: str = ""                          # when it was told last
    taken: tuple = ()                       # (process, since) of the LAL Air that tells it right now

    @property
    def when(self):
        """The next time as the clock on the wall shows it."""
        at = datetime.fromisoformat(self.at)
        return at.astimezone().replace(tzinfo=None) if at.tzinfo else at

    @property
    def stamp(self):
        return datetime.fromisoformat(self.at).timestamp()

    def line(self, now, say):
        """“every Monday at 08:00: take out the rubbish”"""
        text = often(self.again, self.clock, say) if self.again else moment(self.when, now, say)
        return f"{text}: {self.what}" if self.what else text


def exactly(when):
    """A moment for the whole world, from what the clock on the wall will show."""
    return when.astimezone(UTC).isoformat()


class Reminders:
    """The list. Everything that changes it reads the file first, under a lock, because another LAL Air may have changed it."""

    def __init__(self, folder, clock=time.time):
        self.path, self.clock, self.turn = Path(folder) / "reminders.json", clock, threading.RLock()
        self.items, self.start, self.stamp = [], "", None           # start: whether the system may start LAL Air for them: "", yes or no
        self.lost, self.over = "", set()                            # the name of a damaged file; what was told here already

    def now(self):
        return datetime.fromtimestamp(self.clock())

    def all(self):
        """The list as it is now, the next one first."""
        with self.turn:
            try:
                stamp = self.path.stat()
                stamp = stamp.st_mtime_ns, stamp.st_size
            except OSError:
                stamp = None
            if stamp != self.stamp:
                self._read()
                self.stamp = stamp
            return sorted(self.items, key=lambda item: item.stamp)

    def _read(self):
        try:
            saved = json.loads(patiently(lambda: self.path.read_text(encoding="utf-8-sig")))
            self.items, self.start = [self._item(line) for line in saved["reminders"]], saved.get("start", "")
        except FileNotFoundError:
            self.items, self.start = [], ""
        except (ValueError, TypeError, KeyError, AttributeError):   # nobody can understand it. It is kept, and the owner is told
            self.lost = time.strftime("reminders-damaged-%Y-%m-%d-%H-%M-%S.json")
            self.items, self.start = [], ""
            with suppress(OSError):
                self.path.replace(self.path.with_name(self.lost))

    @staticmethod
    def _item(line):
        again = line.get("again")
        again = Again(**{**again, "days": tuple(again.get("days", ()))}) if again else None
        item = Reminder(**{**{key: value for key, value in line.items() if key in Reminder.__dataclass_fields__}, "again": again,
                           "clock": tuple(line.get("clock", ())), "taken": tuple(line.get("taken", ()))})
        item.stamp                                                  # raises ValueError when it is no time
        return item

    @contextmanager
    def _changing(self):
        """The list, for a change that is written at the end. What cannot be written is a Trouble, because nobody may rely on it then."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.turn, locked(self.path.with_suffix(".lock")):
                self.stamp = "another"                  # so the file is read, whatever its time says
                before = self.all(), self.start
                self.items = [replace(item) for item in before[0]]
                yield self.items
                if (self.items, self.start) != before:
                    lines = [{key: value for key, value in asdict(item).items() if value or key in ("number", "at", "what")} for item in self.items]
                    write_safely(self.path, json.dumps({"note": NOTE, "start": self.start, "reminders": lines}, indent=1, ensure_ascii=False) + "\n")
                self.stamp = "another"
        except OSError as problem:
            self.stamp = "another"
            raise Trouble(f"The list of reminders in {self.path} cannot be written ({problem.strerror or problem}).") from problem

    def allow(self, start):
        """Whether the system may start LAL Air for them."""
        with self._changing():
            self.start = start

    def add(self, what, when, again=None, clock=(), lang="en", exact=False):
        with self._changing() as items:
            item = Reminder(max([0, *(item.number for item in items)]) + 1, what, exactly(when) if exact else when.isoformat(), again, tuple(clock),
                            lang)
            items.append(item)
        return item

    def drop(self, numbers):
        with self._changing() as items:
            items[:] = [item for item in items if item.number not in numbers]

    def put(self, new):
        with self._changing() as items:
            items[:] = [new if item.number == new.number else item for item in items]

    # Telling -----------------------------------------------------------------------------------------------------------

    def due(self, only=None):
        """[(reminder, how often it was missed)] that have to be told now, by this program and no other. `only`: their numbers, or None for all."""
        now, stamp = self.now(), self.clock()
        mine = lambda item: (only is None or item.number in only) and (item.number, item.at) not in self.over
        if not any(mine(item) and (item.stamp <= stamp or self._too_far(item, now)) for item in self.all()):
            return []
        found = []
        with self._changing() as items:
            for item in items:
                if not mine(item):
                    continue
                if early := self._too_far(item, now):
                    item.at = early.isoformat()
                if item.stamp <= stamp and not self._told_elsewhere(item, stamp):
                    item.taken = os.getpid(), int(stamp)
                    found.append((replace(item), self._times(item, now)))
        return sorted(found, key=lambda pair: pair[0].stamp)

    @staticmethod
    def _too_far(item, now):
        """The next time of something that comes again, when the list has a later one: the clock was wrong and has been set back."""
        early = item.again and item.again.next(now, item.clock)
        return early if early and early < item.when and early.isoformat() != item.rang else None

    @staticmethod
    def _told_elsewhere(item, stamp):
        return bool(item.taken) and item.taken[0] != os.getpid() and abs(stamp - item.taken[1]) < 120 and running(item.taken[0])

    @staticmethod
    def _times(item, now):
        """How often it was due since it was told last."""
        count, when = 0, item.when
        while when and when <= now and count < 100:
            count, when = count + 1, item.again and item.again.next(when, item.clock)
        return count

    def told(self, item):
        """It was told: it leaves the list, or waits for its next time."""
        self.over.add((item.number, item.at))
        with self._changing() as items:
            for old in [old for old in items if old.number == item.number and old.at == item.at]:
                new = old.again and old.again.next(max(self.now(), old.when), old.clock)
                if new:
                    last, now = new - timedelta(minutes=old.again.step) if old.again.unit == "minute" else old.when, self.now()
                    while (later := old.again.next(last, old.clock)) and later <= now:
                        last = later
                    old.at, old.rang, old.taken = new.isoformat(), last.isoformat(), ()
                else:
                    items.remove(old)
        self.over.discard((item.number, item.at))           # the file knows it now, and after a wrong clock the same time can come again


@contextmanager
def locked(path, seconds=3.0):
    """One program at a time. The system lets go of the lock when that program ends."""
    with open(path, "a+b") as file:
        end = time.monotonic() + seconds
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    file.seek(0)
                    msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > end:
                    raise
                time.sleep(0.01)
        try:
            yield
        finally:
            if sys.platform == "win32":
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)


class Bell:
    """Tells what is due, and tests what is waited for. `ring([(reminder, times)])` tells. One thread, which ends when nothing is left to do."""

    def __init__(self, reminders, ring, watches=None, looks=LOOKS):
        self.reminders, self.ring, self.watches, self.looks = reminders, ring, watches, looks
        self.flaw = ""                          # the last mistake of the program in here: it is written down once
        self.own, self.all = set(), False       # the numbers that were set here; whether it looks after those of earlier days, too
        self.changed, self.closed, self.lock, self.thread = threading.Event(), False, threading.Lock(), None

    def begin(self, everything=False):
        """Starts it, or tells it that there is something new."""
        with self.lock:
            self.all = self.all or everything
            self.changed.set()
            if not self.closed and not (self.thread and self.thread.is_alive()):
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()

    def close(self):
        self.closed = True
        self.changed.set()
        if (thread := self.thread) and thread is not threading.current_thread():
            thread.join(2)                      # it may be writing the list

    def look(self):
        """One look at the clock. Returns the seconds until the next one is needed, or None when nothing is left."""
        only = None if self.all else self.own
        if due := self.reminders.due(only):
            try:
                self.ring(due)
            finally:
                for item, _ in due:
                    self.reminders.told(item)
        waits = [item.stamp - self.reminders.clock() for item in self.reminders.all() if only is None or item.number in only]
        wait = min([self.looks, *waits]) if waits or self.all else None
        test = self.watches.look() if self.watches else None
        return max(0.0, min(part for part in (wait, test) if part is not None)) if wait is not None or test is not None else None

    def _run(self):
        while not self.closed:
            self.changed.clear()
            try:
                wait = self.look()
            except (Trouble, OSError):
                wait = AFTER                    # a full disk, a file that a backup holds: what was told is remembered in `over`
            except Exception as problem:        # whatever went wrong with this one, the next one has to ring
                wait = AFTER
                if repr(problem) != self.flaw:
                    self.flaw = repr(problem)
                    threading.excepthook(threading.ExceptHookArgs((type(problem), problem, problem.__traceback__, threading.current_thread())))
            if wait is None:
                with self.lock:
                    if not self.changed.is_set():
                        self.thread = None
                        return
                continue
            self.changed.wait(wait)


__all__ = ["Bell", "Reminder", "Reminders", "moment", "often", "told"]

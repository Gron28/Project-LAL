"""“Tell me when the download is finished”: something that code can test by itself every few seconds, without the model, until it is so or its time
is up.

Each condition says honestly what it can see: that a file is there, that a program has closed or rests, what a public page says. Nothing here looks
at the screen, because a look from beside would change the window that another request is typing into. A watch lasts as long as LAL Air is open.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import fnmatch
import os
from pathlib import Path
import re
import threading
import time

from . import machine
from .basics import plain, quoted, words
from .page import browser
from .places import known_folder
from .reminders import finished

PARTIAL = (".crdownload", ".part", ".partial", ".download", ".opdownload", ".!ut", ".aria2")       # what browsers call a file until it is whole
ROOTS = ("downloads", "desktop", "documents")
MOST = 5                                    # watches at the same time
QUIET, BUSY = 0.02, 0.10                    # of one core: below the first a program rests, above the second it works
RESTS = 30                                  # seconds without work after which a program may be finished
CHANGED = 12                                # letters that have to be new before a page counts as changed

# What stands for a page or a program that has no name: “this page”, “the render”.
_page = r"(?:this|the|that|esta|la|esa) (?:web ?)?(?:page|site|website|pagina|web)"
JOB = (r"(?:render(?:ing|izado)?|export(?:ing|acion)?|build|compilation|compilacion|install(?:ation|er|ing)?|instalacion|instalador|setup|conversion"
       r"|encoding|backup|copy|"
       r"copia|scan|update|actualizacion|training|process|proceso|simulation|simulacion)")
_program = r"(?:program|app|application|programa|aplicacion)"
TEXTS = {
    "watching": ("I will tell you when {what}. I look for at most {hours}, until {until}, as long as LAL Air is open.",
                 "Te aviso cuando {what}. Miro como máximo {hours}, hasta las {until}, mientras LAL Air esté abierto."),
    "over": ("I have watched for {hours}, and it did not happen: {what}. I stopped looking.", "Esperé durante {hours} que {what}, y no pasó. Dejé "
             "de mirar."),
    "blind": ("I can no longer see whether {what}: {why} I stopped looking.", "Esperaba que {what}, pero ya no puedo verlo: {why} Dejé de mirar."),
    "too many": ("I watch {count} things already. Tell me which one to drop first.", "Ya estoy mirando {count} cosas. Decime primero cuál dejo."),
    "download": ("the download is finished", "termine la descarga"),
    "downloaded": ("The download is finished: {name}.", "Terminó la descarga: {name}."),
    "no download": ("The download is gone, and there is no finished file. It was cancelled, or it failed.",
                    "La descarga ya no está, y no quedó ningún archivo terminado. Se canceló o falló."),
    "none yet": ("I see no download in {folder} yet; I wait for the next one.", "Todavía no veo ninguna descarga en {folder}; espero la próxima."),
    "file": ("{name} is in {folder}", "{name} esté en {folder}"), "any file": ("there is a new file in {folder}", "haya un archivo nuevo en "
        "{folder}"),
    "is there": ("{name} is in {folder} now.", "{name} ya está en {folder}."), "there already": ("{name} is in {folder} already.", "{name} ya está "
        "en {folder}."),
    "no folder": ("I cannot find the folder {folder}.", "No encuentro la carpeta {folder}."),
    "battery up": ("the battery is at {percent} %", "la batería esté al {percent} %"),
    "battery low": ("the battery is down to {percent} %", "la batería baje al {percent} %"),
    "battery is": ("The battery is at {percent} %.", "La batería está al {percent} %."),
    "unplugged": ("It is at {percent} % now and not plugged in.", "Ahora está al {percent} % y no está enchufada."),
    "no battery": ("This computer has no battery that I can read.", "Esta computadora no tiene una batería que yo pueda leer."),
    "program": ("{name} closes, or has stopped working for {rests} seconds after being busy", "{name} se cierre, o deje de trabajar por {rests} "
                "segundos"),
    "closes": ("{name} closes", "se cierre {name}"),
    "closed": ("{name} has closed.", "{name} se cerró."),
    "rests": ("{name} was busy and has done almost nothing for {rests} seconds. It may be finished; have a look.",
              "{name} estuvo trabajando y hace {rests} segundos que casi no hace nada. Puede que haya terminado; fijate."),
    "not running": ("I see no program “{name}” that is running.", "No veo ningún programa “{name}” en marcha."),
    "page": ("{page} changes", "cambie {page}"), "page says": ("{page} says {says}", "{page} diga {says}"),
    "page changed": ("{page} has changed. New there: {new}", "{page} cambió. Lo nuevo: {new}"),
    "page less": ("{page} has changed: something was taken away.", "{page} cambió: sacaron algo."),
    "page says it": ("{page} says {says} now.", "{page} ahora dice {says}."), "says already": ("{page} says {says} already.", "{page} ya dice "
        "{says}."),
    "may read": ("May I read {page} from the internet once a minute, to see whether it changes?", "¿Puedo leer {page} de internet una vez por "
                 "minuto, para ver si cambia?"),
    "no page": ("I cannot watch this page: {why}", "No puedo mirar esta página: {why}"),
    "which page": ("I see no address of a page in front.", "no veo la dirección de ninguna página adelante."),
    "own page": ("from outside it looks different, most likely because you are signed in.", "desde afuera se ve distinta, seguramente porque "
                 "iniciaste sesión."),
    "offline": ("reading web pages is switched off.", "leer páginas web está desactivado."),
    "stopped": ("I stopped watching: {what}.", "Ya no espero que {what}."), "list": ("I watch whether {what}, until {until}.", "Estoy esperando que "
        "{what}, hasta las {until}."),
}


def told(say, sentence, **parts):
    return finished(TEXTS[sentence][say.column].format(**parts), say)


@dataclass
class Watch:
    what: str                               # “the download is finished”
    test: object                            # () -> the sentence when it happened, or ""
    say: object
    until: datetime
    hours: str = ""
    every: float = 3.0                      # seconds between two tests
    due: float = 0.0
    misses: int = field(default=0)


class Watches:
    """What is waited for. `tell(sentence, say)` is called once for each, when it happened or when its time is up."""

    def __init__(self, tell, clock=time.time):
        self.tell, self.clock, self.items, self.lock = tell, clock, [], threading.Lock()

    def add(self, watch):
        with self.lock:
            self.items.append(watch)

    def drop(self, watch):
        with self.lock:
            self.items = [item for item in self.items if item is not watch]

    def look(self):
        """Tests what is due. Returns the seconds until the next test, or None when nothing is waited for."""
        for watch in list(self.items):
            now = self.clock()
            # When the clock was set back, the next test must not wait for hours.
            if now < watch.due <= now + watch.every:
                continue
            try:
                sentence, watch.misses = watch.test(), 0
            except (OSError, ValueError) as problem:
                watch.misses += 1               # a drive that sleeps, a page that does not answer: five times in a row is no accident
                sentence = told(watch.say, "blind", what=watch.what,
                                why=f"{getattr(problem, 'strerror', '') or problem}.") if watch.misses > 4 else ""
            watch.due = self.clock() + watch.every
            if not sentence and datetime.fromtimestamp(now) >= watch.until:
                sentence = told(watch.say, "over", what=watch.what, hours=watch.hours)
            if sentence and watch in self.items:
                self.tell(sentence, watch.say)
                self.drop(watch)
        return min((max(0.0, watch.due - self.clock()) for watch in list(self.items)), default=None)


# The conditions
# ---------------------------------------------------------------------------------------------------------------------------------------


def listing(folder):
    """{name: (size, changed)} of the files in a folder, without what only the system needs."""
    found = {}
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.is_file(follow_symlinks=False) and entry.name.lower() not in ("desktop.ini", "thumbs.db", ".ds_store"):
                state = entry.stat()
                found[entry.name] = state.st_size, state.st_mtime_ns
    return found


def partial(name):
    return name.lower().endswith(PARTIAL)


class Download:
    """A browser gives a file its name when it is whole. Until then another one is there, with an ending of its own."""

    def __init__(self, folder, say):
        self.folder, self.say, self.before, self.last = Path(folder), say, listing(folder), None
        self.runs = {name for name in self.before if partial(name)}

    def __call__(self):
        now = listing(self.folder)
        running = {name for name in now if partial(name)}
        new = {name: state for name, state in now.items() if name not in running and state[0] and self.before.get(name, (0,))[0] != state[0]}
        last, self.last = self.last, new
        if running & self.runs or not self.runs and running:
            self.runs = self.runs or running
            return ""
        if new and new == last:                             # twice the same, so nobody writes it any more
            return told(self.say, "downloaded", name=", ".join(sorted(new)[:4]))
        return told(self.say, "no download") if self.runs and not new and last == new else ""


class File:
    """A file with this name, or any new one of a kind."""

    def __init__(self, folders, name, say, kinds=()):
        self.folders, self.name, self.say, self.kinds, self.last = folders, plain(name), say, kinds, {}
        self.before = {} if name else {folder: listing(folder) for folder in folders}

    def there(self):
        """{path: size}"""
        found = {}
        for folder in self.folders:
            for name, state in listing(folder).items():
                fits = self._fits(name) if self.name else name not in self.before[folder] and (not self.kinds or name.lower().endswith(self.kinds))
                if fits and not partial(name):
                    found[folder / name] = state
        return found

    def _fits(self, name):
        name = plain(name)
        return fnmatch.fnmatchcase(name, self.name.replace("[", "[[]")) or name.rpartition(".")[0] == self.name

    def __call__(self):
        last, self.last = self.last, self.there()
        same = [path for path, state in self.last.items() if last.get(path) == state]
        return told(self.say, "is there", name=quoted(same[0].name), folder=quoted(same[0].parent.name)) if same else ""


class Battery:
    def __init__(self, read, percent, say, low=False):
        self.read, self.percent, self.say, self.low = read, percent, say, low

    def __call__(self):
        level = self.read()
        if not level:
            raise OSError(told(self.say, "no battery"))
        reached = level[0] <= self.percent if self.low else level[0] >= self.percent
        return told(self.say, "battery is", percent=level[0]) if reached else ""


class Program:
    """A program has closed when none of its processes is left. One that worked hard and then does nothing for a while may be finished."""

    def __init__(self, name, shown, say, only_shut=False, read=None, clock=time.monotonic):
        self.read = read or (machine._windows_programs if machine.WINDOWS else machine._linux_programs)
        self.name, self.shown, self.say, self.only_shut, self.clock = name, shown, say, only_shut, clock
        self.numbers = {number for number, (called, _, _) in self.read().items() if plain(called) == name}
        self.last, self.worked, self.rests = None, False, 0.0

    def __call__(self):
        mine = {number: spent for number, (called, _, spent) in self.read().items() if plain(called) == self.name}
        if not mine.keys() & self.numbers:
            return told(self.say, "closed", name=self.shown)
        now, last = self.clock(), self.last
        self.last = now, mine
        if last and not self.only_shut and now > last[0]:
            share = sum(max(0.0, spent - last[1].get(number, spent)) for number, spent in mine.items()) / (now - last[0])
            if share > BUSY:
                self.worked, self.rests = True, 0.0
            elif share < QUIET:
                self.rests += now - last[0]
            else:
                self.rests = 0.0
            if self.worked and self.rests >= RESTS:
                return told(self.say, "rests", name=self.shown, rests=RESTS)
        return ""


class WebPage:
    """A public page, read once a minute. What differs already between the first two readings, such as a clock or an advertisement, does not count.
    The reading has a thread of its own, because a reminder must not wait for a slow page."""

    def __init__(self, read, page, say, says=""):
        self.read, self.page, self.say, self.says = read, page, say, says
        self.first, self.restless, self.reads, self.answer, self.busy = None, set(), 0, None, False

    @staticmethod
    def lines(text):
        return {line for line in (plain(line) for line in re.split(r"\n+", text)) if line}

    def begin(self, text):
        self.first, self.reads = self.lines(text), 1

    def __call__(self):
        answer, self.answer = self.answer, None
        if not self.busy:
            self.busy = True
            threading.Thread(target=self._fetch, daemon=True).start()
        if isinstance(answer, Exception):
            raise answer
        return self.judge(answer) if answer is not None else ""

    def _fetch(self):
        try:
            self.answer = self.read()
        except (OSError, ValueError) as problem:
            self.answer = problem
        finally:
            self.busy = False

    def judge(self, text):
        now = self.lines(text)
        if self.says:
            return told(self.say, "page says it", page=self.page, says=quoted(self.says)) if plain(self.says) in plain(text) else ""
        self.reads += 1
        if self.first is None:
            self.first = now
            return ""
        new, gone = now - self.first, self.first - now
        if self.reads == 2 and len(new) <= max(3, len(now) // 5):
            self.restless, self.first = {shape(line) for line in new | gone}, now
            return ""
        new, gone = ({line for line in part if shape(line) not in self.restless} for part in (new, gone))
        if sum(map(len, new)) >= CHANGED or any(re.search(r"\d", line) for line in new):
            line = next((line.strip() for line in text.split("\n") if plain(line) in new), "")
            return told(self.say, "page changed", page=self.page, new=quoted(line, 160))
        return told(self.say, "page less", page=self.page) if sum(map(len, gone)) >= CHANGED else ""


def shape(line):
    """A line without its numbers, so that “12:04 online” is still the restless line at 12:05."""
    return re.sub(r"\d+", "0", line)


class Watcher:
    """Makes a Watch out of a wish. `look()` gives a View of the screen once, while the request itself runs; `battery()` its state; `online` the
    setting."""

    def __init__(self, watches, look=lambda: None, battery=lambda: None, allows=lambda question: False, online=lambda: "ask", fetch=None,
                 folder=known_folder,
                 programs=None):
        self.watches, self.look, self.battery, self.allows, self.online = watches, look, battery, allows, online
        self.fetch, self.folder, self.programs = fetch or read_page, folder, programs

    def begin(self, kind, groups, say, aside=False):
        """(whether it is watched, the sentence for the owner), or None when this is about something else."""
        if len(self.watches.items) >= MOST:
            return False, told(say, "too many", count=MOST)
        made = getattr(self, f"_{kind}")(groups, say, aside)
        if not made or isinstance(made[1], str):
            return made
        what, test, every, hours, *more = made
        until = datetime.fromtimestamp(self.watches.clock()) + timedelta(hours=hours)
        lasts = machine.lasting(hours * 3600, say)
        self.watches.add(Watch(what, test, say, until, lasts, every))
        return True, " ".join([told(say, "watching", what=what, hours=lasts, until=until.strftime("%H:%M")), *more])

    def _download(self, _, say, aside):
        folder = self.folder("downloads")
        try:
            test = Download(folder, say)
        except (OSError, TypeError):
            return False, told(say, "no folder", folder="Downloads")
        return told(say, "download"), test, 3.0, 4, *([] if test.runs else [told(say, "none yet", folder=quoted(folder.name))])

    def _battery(self, groups, say, aside):
        level = self.battery()
        if not level:
            return False, told(say, "no battery")
        low = "under" in groups
        percent = int(groups["under"] if low else groups["over"])
        test = Battery(self.battery, percent, say, low)
        if already := test():
            return False, already
        more = [told(say, "unplugged", percent=level[0])] if not low and not level[1] else []
        return told(say, "battery low" if low else "battery up", percent=percent), test, 30.0, 8, *more

    def _file(self, groups, say, aside):
        named = groups.get("folder", "")
        folders = [self.folder(named) or Path(named).expanduser()] if named else [self.folder("downloads")] if "name" not in groups else [
            folder for name in ROOTS if (folder := self.folder(name)) and folder.is_dir()]
        if not folders or not all(folder and folder.is_dir() for folder in folders):
            return False, told(say, "no folder", folder=quoted(named))
        kinds = {"pdf": (".pdf",)}.get(groups.get("kind", ""), (".jpg", ".jpeg", ".png", ".heic", ".webp", ".gif") if re.match(
            "pic|pho|fot|ima", groups.get("kind", "")) else ())
        name = re.sub(r"^(?:called|named|llamad[oa]) ", "", groups.get("name", "")).strip("\"'“”")
        test, where = File(folders, name, say, kinds), ", ".join(quoted(folder.name) for folder in folders)
        if name and (there := test.there()):
            path = next(iter(there))
            return False, told(say, "there already", name=quoted(path.name), folder=quoted(path.parent.name))
        return told(say, "file" if name else "any file", name=quoted(name), folder=where), test, 3.0, 8

    def _program(self, groups, say, aside):
        """A name that belongs to something that runs now. “The program” and “the render” are the one in front."""
        name, shut = groups["name"], "shut" in groups
        running = {plain(called): called for called, _,
                   _ in (self.programs or (machine._windows_programs if machine.WINDOWS else machine._linux_programs))().values()}
        vague = name not in running and re.fullmatch(rf"{_program}|{JOB}", name)
        view = None if aside else self.look()
        if vague:
            window = view and view.front
        else:
            wanted = re.sub(rf" {_program}$|^{_program} ", "", name)
            if short := next((app for app in running if app == wanted or app == wanted.replace(" ", "")), ""):
                return self._watched(short, running[short], shut, say)
            # The title of a page is about anything: “War – Wikipedia” is no program called war.
            window = next((w for w in view.windows if set(words(wanted)) <= set(words(w.app if browser(w) else f"{w.app} {w.title}"))),
                          None) if view else None
        app = plain(window.app).removesuffix(".exe") if window else ""
        if app in running:
            return self._watched(app, running[app], shut, say)
        return (False, told(say, "not running", name=name)) if vague and not aside else None

    def _watched(self, app, shown, shut, say):
        test = Program(app, machine._called(shown), say, shut, self.programs)
        return told(say, "closes" if shut else "program", name=machine._called(shown), rests=RESTS), test, 5.0, 8

    def _page(self, groups, say, aside):
        """The owner's own window cannot be read from beside, so the page is read from the internet, as everybody sees it."""
        named, says = groups["page"], groups.get("says", "").strip("\"'“”")
        from .page import bar, on
        shown, view = "", None
        if re.fullmatch(_page, named):
            view = None if aside else self.look()
            field_ = view and bar(view)
            address = field_.value.strip() if field_ else ""
            if not re.match(r"(?:https?://)?[^\s/]+\.[^\s/]+", address):
                return False, told(say, "no page", why=told(say, "which page"))
            shown = plain(" ".join(f"{e.name} {e.value}" for e in on(view)))
        else:
            address = named
        address = address if re.match("https?://", address) else f"https://{address}"
        host = re.sub(r"^https?://(?:www\.)?|[/?#].*", "", address)
        if self.online() == "no":
            return False, told(say, "no page", why=told(say, "offline"))
        if self.online() != "yes" and (aside or not self.allows(told(say, "may read", page=host))):
            return None if aside else (False, told(say, "no page", why=told(say, "offline")))
        try:
            text = self.fetch(address)
        except (OSError, ValueError) as problem:
            return False, told(say, "no page", why=str(problem))
        seen = set(words(text))
        if shown and len(seen & set(words(shown))) < 0.3 * min(len(seen), len(set(words(shown)))):
            return False, told(say, "no page", why=told(say, "own page"))
        test = WebPage(lambda: self.fetch(address), host, say, says)
        test.begin(text)
        if says and plain(says) in plain(text):
            return False, told(say, "says already", page=host, says=quoted(says))
        return told(say, "page says" if says else "page", page=host, says=quoted(says)), test, 60.0, 8


def read_page(address):
    """The text of a public page as it is now. Raises ValueError with the reason when it cannot be read."""
    from .study.fetch import Fetcher
    from .study.page import read
    found = read(Fetcher().get(address, robots=False, age=0), threading.Event())
    if found.status != "ok" or not found.text.strip():
        raise ValueError(found.detail or found.status)
    return found.text


__all__ = ["Watcher", "Watches"]

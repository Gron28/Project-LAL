"""The reminders and the watches while Air runs: it tells what is due and what was missed, and lets the system start Air for them when the owner wants
that. The list itself is in reminders.py, what is waited for in watches.py. Claude sets, moves and drops them (core/abilities.py).
"""
from __future__ import annotations

from datetime import timedelta
import os

from .reminders import LATE, Bell, Reminders, finished, moment
from .reminders import told as file_told
from .speech import Speech
from .wakeup import Wakeup
from .watches import Watcher, Watches

TEXTS = {
    "if open": ("LAL Air has to be open then.", "LAL Air tiene que estar abierto en ese momento."),
    "if on": ("The computer has to be on then, with you signed in.", "La computadora tiene que estar prendida, con tu sesión iniciada."),
    "if failed": ("LAL Air has to be open then, because the system did not take the task to start it: {why}",
                  "LAL Air tiene que estar abierto en ese momento, porque el sistema no aceptó la tarea para abrirlo: {why}"),
    "alarm": ("the alarm", "la alarma"),
    "may start": (
        "May the computer open LAL Air by itself when a reminder is due?", "¿La computadora puede abrir LAL Air sola cuando toque un recordatorio?"),
    "may start, detail": (
        "Otherwise LAL Air has to be open at that time. With a yes there will be one task, “LAL Air reminders”, in the {where}. It opens the "
        "window; the microphone "
        "stays closed. The computer still has to be on.",
        "Si no, LAL Air tiene que estar abierto a esa hora. Con un sí habrá una tarea, “LAL Air reminders”, en el {where}. Abre la ventana; el "
        "micrófono queda "
        "cerrado. La computadora igual tiene que estar prendida."),
    "scheduler": ("Task Scheduler of Windows", "Programador de tareas de Windows"),
    "systemd": ("timers of systemd", "sistema de temporizadores systemd"),
}


def told(say, sentence, **parts):
    return finished(TEXTS[sentence][say.column].format(**parts), say)


class Remind:
    """Everything about reminders and watches. The call and the terminal begin() it, so that it tells what was missed."""

    def __init__(self, owner, store, ring, screen=lambda: None, battery=lambda: None, wakeup=None, clock=None, programs=None):
        self.owner, self.store, self._ring = owner, store, ring
        self.list = Reminders(store.home, *([clock] if clock else []))
        self.wakeup, self.problem = wakeup or Wakeup(), ""
        self.watches = Watches(lambda text, say: ring(text, say), self.list.clock)
        self.watcher = Watcher(self.watches, lambda: (desk := screen()) and desk.look(), battery, owner.allows, lambda: store["online"],
                               programs=programs)
        self.bell = Bell(self.list, self._rings, self.watches)
        # A task for a list that is not the owner's own would start the wrong LAL Air, so tests and other folders never make one.
        self.may_wake = bool(wakeup) or store.own and "LAL_AIR_HOME" not in os.environ

    # Telling -----------------------------------------------------------------------------------------------------------

    def begin(self):
        """From now on this LAL Air tells everything on the list, and at once what was missed."""
        self.list.all()
        if self.list.lost:
            self._ring(file_told(Speech(lang=self.store["language"] or "en"), "damaged", name=self.list.lost),
                       Speech(lang=self.store["language"] or "en"))
            self.list.lost = ""
        self.bell.begin(everything=True)
        if self.wakeup.system != "win32":
            self.wake()                         # systemd was given only the next few times of what comes again

    def _rings(self, due):
        """One note for everything that is due now."""
        now, lines, say = self.list.now(), [], Speech(lang="en")
        for item, times in due:
            say, late = Speech(lang=item.lang), (now - item.when).total_seconds() > LATE
            if times > 1 and item.again:
                last = item.when
                while (later := item.again.next(last, item.clock)) and later <= now:
                    last = later
                if (now - last).total_seconds() > LATE:
                    lines.append(file_told(say, "missed often", count=times, when=moment(last, now, say), what=item.what or told(say, "alarm")))
                    continue
                late = False
            lines.append(file_told(say, "missed" if item.what else "missed timer", when=moment(item.when, now, say), what=item.what) if late else
                         file_told(say, "rings", what=item.what) if item.what else file_told(say, "is up"))
        self._ring("\n".join(lines), say)

    @property
    def waiting(self):
        """[(when, what, the thing itself)] for which this LAL Air has to stay open, because it said that it would tell the owner."""
        if not self.bell.own and not self.watches.items:
            return []
        items = [] if self.starts else [(item.when, item.what, item) for item in self.list.all() if item.number in self.bell.own]
        return items + [(watch.until, watch.what, watch) for watch in list(self.watches.items)]

    def soon(self, hours=12):
        """The same for a program that looks after the whole list: also what was set on another day and comes in the next hours."""
        end = self.list.now() + timedelta(hours=hours)
        later = [] if self.starts or not self.bell.all else [item for item in self.list.all() if item.number not in self.bell.own and item.when < end]
        return self.waiting + [(item.when, item.what, item) for item in later]

    @property
    def starts(self):
        """Whether the system starts LAL Air when something is due."""
        return self.may_wake and self.list.start == "yes" and not self.problem

    def _kept(self, item, say):
        """After every change: the bell knows it, the system knows it, and the owner hears what has to be so that it is told. One question, once."""
        self.bell.begin()
        far = item and (item.again or item.stamp - self.list.clock() > 1800)
        if far and self.may_wake and not self.list.start and self.wakeup.able():
            where = told(say, "scheduler" if self.wakeup.system == "win32" else "systemd")
            self.list.allow("yes" if self.owner.allows(told(say, "may start"), told(say, "may start, detail", where=where)) else "no")
        self.wake()
        if self.problem and self.list.start == "yes":
            return told(say, "if failed", why=self.problem)
        return told(say, "if on" if self.starts else "if open")

    def wake(self):
        """Tells the system the times of the list, if it may start LAL Air for them."""
        if self.may_wake and self.list.start == "yes":
            self.problem = self.wakeup.set(self.list.all())

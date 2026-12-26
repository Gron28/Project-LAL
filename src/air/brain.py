"""Who thinks: Claude, or a model on a computer of the owner. Which one it is stands here, and whether it can be used now.

Claude is asked through the owner's own Claude Code (claude.py). The line to a model of the owner's own is in localmodel.py, and far.py knows the way
to their other computer. The talk itself is in core/, and it is the same for all of them.
"""
from __future__ import annotations

from .basics import Stopped
from .localmodel import ModelError as BrainError, NotReady, Server      # noqa: F401 – the rest of Air knows the error by this name
from .speech import Speech


class Brain(Server):
    """Claude when `online` is set, otherwise the model that the settings name."""
    stopped = Stopped

    def __init__(self, settings=None, stop=None, emit=None):
        super().__init__(settings, stop, emit)
        self.online = None              # Claude, unless the owner chose a model of their own
        self.say = Speech(lang="en")    # in the language of the request, as soon as there is one

    def known(self):
        return self.online.signed if self.online else super().known()

    def ready(self):
        """Raises BrainError with a sentence that says what is missing and what to do. It asks a program or a server, and that takes a moment."""
        if not self.online:
            return super().ready()
        if problem := self.online.problem():
            raise NotReady(self.say(problem))
        return self

    def can_see(self):
        return bool(self.online) or super().can_see()

    def warm(self):
        """The model of the owner's own is loaded while nobody waits for it yet. Claude Code is started by the talk (core/)."""
        if self.online:
            self.ready()
        else:
            super().warm()

    def chosen(self):
        """Which model of the owner's own it is, for back()."""
        return self.settings.mind

    def take(self, name="", mind=""):
        """From now on the model `mind` on this computer. Only far.py knows one on the other computer, which `name` is."""
        if mind and mind != self.settings.mind:
            self.back(mind)

    def back(self, chosen):
        """What chosen() gave is used again. The server is looked at afresh."""
        self.settings.mind, self.kind, self.sees, self.thinks = chosen, "", {}, {}

    def close(self):
        """The session has ended. There is nothing to end here; the line to the other computer has something (far.py)."""

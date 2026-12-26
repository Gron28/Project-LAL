"""The person LAL Air works for, as the program sees them: somebody to tell things, and somebody to ask.

The terminal, a script and the tests are three such listeners. No part of LAL Air prints or reads the keyboard by itself.
"""
from __future__ import annotations

import threading

from .basics import Stopped

# What can be told. A listener shows what it knows and leaves out the rest.
#   status   text                      what is going on now; replaces the status before it
#   say      text                      a piece of an answer, as it is written; a result follows at the end. With `line` it belongs to that block of
#                                      what a model says beside its work, and with `keep` the voice leaves out nothing of it
#   said     line                      this block is complete
#   file     text                      a file that was made: its path
#   step     text                      what is about to be done
#   act      text, ok, how             what an action really did; `how` is the kind of a basics.Act
#   note     text                      something worth knowing that is no answer
#   draw     text                      something was drawn over the screen, in words, for those who cannot see it
#   check    text, sure                a second look at whether the work is finished, and how sure it is (0 to 1)
#   model    purpose, seconds, read, wrote     one call of the model, for /stats
#   result   a basics.Result as `result`       the end of a request
KINDS = ("status", "say", "said", "file", "step", "act", "note", "draw", "check", "model", "result")


class Owner:
    """Base of every listener."""

    def tell(self, kind, text="", **data):
        """Show something. Never waits and never fails."""

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        """Put a question and wait for the answer: one of the options, or free text when there are none. `detail` is shown in full, such
        as the text that would be sent. `near` is the box (x, y, width, height) of what on the screen the question is about, when that is known: then
        it may be asked right there. Raises Stopped when the owner stops the work instead of answering."""
        return default

    def allows(self, question, detail=""):
        """A yes or no question about something that is hard to undo. Silence is a no."""
        return self.ask(question, ("yes", "no"), "no", detail) == "yes"


class Noted(Owner):
    """Passes everything on, and writes steps and questions into the journal, so that it is known later what was done and what was allowed."""

    def __init__(self, owner, store):
        self.owner, self.store = owner, store

    def tell(self, kind, text="", **data):
        if kind in ("step", "act", "note", "check"):
            self.store.write_down(kind, text=text, **data)
        self.owner.tell(kind, text, **data)

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        answer = self.owner.ask(question, options, default, detail, near)
        self.store.write_down("question", text=question, answer=answer)
        return answer

    def allows(self, question, detail=""):
        answer = self.owner.allows(question, detail)
        self.store.write_down("question", text=question, answer="yes" if answer else "no")
        return answer


class Silent(Owner):
    """For scripts and tests: remembers everything, and answers from a list or a function."""

    def __init__(self, answers=(), stop=None):
        self.told, self.asked, self.answers, self.stop = [], [], answers, stop or threading.Event()
        self.near = []                          # the place of each question, or None
        if not callable(answers):
            self.answers = list(answers)

    def tell(self, kind, text="", **data):
        self.told.append((kind, text, data))

    def ask(self, question, options=("yes", "no"), default="no", detail="", near=None):
        if self.stop.is_set():
            raise Stopped()
        self.asked.append((question, tuple(options or ()), detail))
        self.near.append(near)
        if callable(self.answers):
            return self.answers(question, options, detail)
        return self.answers.pop(0) if self.answers else default

    def texts(self, *kinds):
        return [text for kind, text, _ in self.told if not kinds or kind in kinds]

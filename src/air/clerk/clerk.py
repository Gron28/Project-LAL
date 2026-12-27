"""The clerk: everything about files that has to be exact, as one class."""
from __future__ import annotations

from collections import Counter
import os

from .. import trash
from .zips import Zips


class Clerk(Zips):
    """Finds files, and moves, copies, renames, packs and deletes them. Nothing is changed before the whole plan is known, and what can hurt is asked
    first."""

    def __init__(self, owner, store, stop, folder):
        self.owner, self.store, self.stop, self.folder = owner, store, stop, os.path.abspath(folder)
        self.trash = trash.system()
        self.told = 0.0                         # when the owner last heard what is going on
        self.begin(0)

    def begin(self, es, owner=None, stop=None):
        """Before each request. `es` is 1 when the owner speaks Spanish: the second of each pair of sentences."""
        self.es, self.owner, self.stop = es, owner or self.owner, stop or self.stop
        self.skipped = Counter()                # what was left out while looking, for the notes under an answer
        self.until, self.late = None, False     # when looking has to end, for a talk that waits for it; whether it ended for that reason
        self.record, self.changed = None, []    # the file in the journal for this request, and the steps in it that are done
        return self

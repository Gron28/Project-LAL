"""The file clerk: finds, moves, copies, renames, packs and deletes files, and takes it back.

Claude says which files are meant and what to do with them (core/abilities.py makes an Order of it). What would change files is first worked out in
full without touching anything. What can hurt is shown and done only after a yes. Then the files are looked at again, and only what is really there is
reported. A journal on the disk takes back what the last request changed, also after a restart.

    clerk.py        the class that holds it together, and its beginning for each request
    orders.py       an order: which files, and what to do with them
    folders.py      the usual folders, what lies in a folder, and what is left alone
    finding.py      which files are meant
    changes.py      plans for new folders, moving, copying, renaming and deleting; zips.py plans the rest
    doing.py        asks, does the plan, looks again, reports; the journal, and taking back
    wording.py      every sentence the owner reads

    kinds.py, disk.py and contents.py know about kinds of files, about paths and folders, and about what is in a file.

Clerk is one class in layers: Wording, Folders, Finding, Doing, Changes, Zips. Each layer uses only those below it.
"""
from .clerk import Clerk

__all__ = ["Clerk"]

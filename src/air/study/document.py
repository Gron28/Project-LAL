"""What was found on the web, whichever service found it."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(eq=False)
class Document:
    """Something that was found: a page, an article, a file, or a record of a database."""
    source: str                 # “Wikipedia”, “sheldonbrown.com”, “your documents”
    title: str
    url: str = ""               # a web address, or the path of a file
    text: str = ""              # empty as long as it was only found and not opened
    snippet: str = ""
    date: str = ""              # the day it was last changed or published, as far as it says
    language: str = ""          # when it is known
    page: int = 1               # where the text begins, in a file with pages
    whole: bool = True          # False: only the beginning is here, and there is more to read
    twin: str = ""              # the title of the same article in the English Wikipedia
    facts: dict = field(default_factory=dict)       # what a record says in fields, such as {"version": "2.34.2", "date": "2026-05-14"}
    trust: float = 1.0          # how much its word counts, see official.py

"""An order for the clerk: which files, and what to do with them. core/abilities.py writes it from what Claude asks for."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

MONTHS = "january february march april may june july august september october november december".split()
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


@dataclass
class Order:
    folders: list = field(default_factory=list)     # whole paths of the folders to look in; none: the usual ones
    kinds: list = field(default_factory=list)       # kinds, or endings such as "*.log"
    things: list = field(default_factory=list)      # whole paths of certain files and folders
    names: list = field(default_factory=list)       # what has to stand in the name
    inside: str = ""                                # what has to stand in the file
    begin: datetime | None = None
    end: datetime | None = None
    least: int = 0
    most: int = 0
    deep: bool = True                               # also what lies in the folders inside
    do: str = ""
    to: str = ""                                    # the whole path of a folder, or the name of a zip file

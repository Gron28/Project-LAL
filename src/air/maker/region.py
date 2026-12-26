"""How people write numbers, days and money where this computer is, and which paper lies in its printer."""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
import sys

LETTER = set("BZ CA CL CO CR GT MX NI PA PH PR SV US VE".split())                       # countries with paper of 8.5 by 11 inches
POINT = set("US GB IE CA AU NZ MX PE GT HN NI PA PR SV DO PH IN IL JP CN KR TH ZA".split())   # with a decimal point; most others use a comma
MONEY = {"US": "$", "GB": "£", "JP": "¥", "CN": "¥", "BR": "R$", "IN": "₹", **dict.fromkeys("AR CA MX CO CL AU NZ UY".split(), "$"), "PE": "S/",
         **dict.fromkeys("ES DE FR IT NL PT IE AT BE FI GR".split(), "€")}


@dataclass(frozen=True)
class Region:
    letter: bool = False            # paper: Letter or A4
    comma: bool = False             # the decimal sign is a comma
    day_first: bool = True          # 3/4 is the third of April
    money: str = ""                 # the sign of its money, when known

    def comma_in(self, lang):
        """Whether decimals follow a comma in a text of this language. In Mexico and Peru they do not, though people write Spanish there."""
        return lang == "es" and (self.comma or not self.day_first)


def region():
    if sys.platform == "win32":
        import ctypes

        def ask(what):
            room = ctypes.create_unicode_buffer(80)
            ctypes.windll.kernel32.GetLocaleInfoEx(None, what, room, 80)
            return room.value
        return Region(ask(0x100A) in ("1", "5"), ask(0x0E) == ",", not re.match(r"\W*M", ask(0x1F)), ask(0x14))
    said = lambda *names: next((found[1] for name in names if (found := re.match(r"[a-z]+_([A-Z]{2})", os.environ.get(name, "")))), "US")
    numbers, days = said("LC_ALL", "LC_NUMERIC", "LANG"), said("LC_ALL", "LC_TIME", "LANG")
    money = MONEY.get(said("LC_ALL", "LC_MONETARY", "LANG"), "")
    return Region(said("LC_ALL", "LC_PAPER", "LANG") in LETTER, numbers not in POINT, days not in ("US", "PH"), money)

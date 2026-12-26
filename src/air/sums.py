"""Numbers in words: “twenty-five” is 25, “ciento veinte” is 120."""
from __future__ import annotations

import re

UNITS = {word: value for names in (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen",
    "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte "
    "veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve")
    for value, word in enumerate(names.split())}
TENS = {word: 10 * value for names in ("twenty thirty forty fifty sixty seventy eighty ninety",
                                       "veinte treinta cuarenta cincuenta sesenta setenta ochenta noventa")
        for value, word in enumerate(names.split(), 2)}
HUNDREDS = {"cien": 100, "ciento": 100, **{word: 100 * value for value,
                                           word in enumerate("doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos "
                                               "novecientos".split(), 2)}}
LARGE = {"hundred": 100, "thousand": 1000, "mil": 1000, "million": 10 ** 6, "millon": 10 ** 6, "millones": 10 ** 6}
_unit, _ten, _hundred = ("(?:" + "|".join(sorted(words, key=len, reverse=True)) + ")" for words in (UNITS, TENS, HUNDREDS))
_two = rf"(?:{_ten}(?:(?:[ -]| y ){_unit})?|{_unit})"
_three = rf"(?:(?:(?:{_unit}|a) hundred|{_hundred})(?:(?: and)? {_two})?|{_two})"
IN_WORDS = rf"\b(?:(?:(?:{_three} |a )?(?:thousand|mil|million|millon(?:es)?)(?:(?: and)? {_three})?)|{_three})\b"


def worth(phrase):
    """“twenty-five” is 25, “ciento veinte” is 120, “two thousand and ten” is 2010."""
    total = part = 0
    for word in re.findall(r"[a-z]+", phrase):
        if word in LARGE:
            part = max(part, 1) * LARGE[word]
            if LARGE[word] > 100:
                total, part = total + part, 0
        else:
            part += UNITS.get(word) or TENS.get(word) or HUNDREDS.get(word) or 0
    return total + part

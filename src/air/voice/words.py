"""What the better voice gets to read: in which language a sentence is, and figures and signs as the words that a person says for them.

The voices of the system read “15:30” and “notes.pdf” by themselves. The better ones read what they see, or leave it out: figures, and signs like
“\\”, “_” and “/”. So every number becomes words. In the window and for the ears the sentence stays as it was written.
"""
from __future__ import annotations

import re

from ..speech import language

HELLO = {"en": "hello", "es": "hola"}
# What is not the sentence itself: something quoted, the name of a file, and words with a capital inside of the sentence.
QUOTED = re.compile(r"“[^”]*”|«[^»]*»|\"[^\"]*\"")
FILE = re.compile(r"(?<!\w)(\w[\w-]*(?:\.\w[\w-]*)*)\.([a-z][a-z0-9]{1,4}|[A-Z][A-Z0-9]{1,4})(?!\w)")
NAME = re.compile(r"(?:(?<=[\w,;:] )|^(?=\S+ [A-ZÁÉÍÓÚÑ]))[A-ZÁÉÍÓÚÑ][\w’']*")


def tongue(sentence, before="en"):
    """"es" or "en", by the sentence itself; `before` when it shows none. A name out of the other language decides nothing."""
    own = NAME.sub(" ", FILE.sub(" ", QUOTED.sub(" ", sentence)))
    return language(own if re.search(r"[^\W\d_]{2}", own) else sentence, HELLO[before])


def worded(sentence, lang):
    """The sentence as it is said. Only for the voice."""
    dot, at = (" punto ", " arroba ") if lang == "es" else (" dot ", " at ")
    text = re.sub(r"((?:\b[A-Za-z]:)?(?:[^\s\\]*\\)+[^\s\\]*?)(?=[.,;:!?)”»\"]*(?:\s|$))",
                  lambda path: ([one for one in re.split(r":?\\", path[1]) if one] or [""])[-1], sentence)
    text = re.sub(r"(?<=\w)@(?=\w)", at, text)
    text = FILE.sub(lambda file: file[0] if not re.search(r"[^\W\d_]", file[1]) else
                    re.sub(r"[_-]+", " ", file[1]).replace(".", dot) + dot + _spelled(file[2], lang), text)
    text = re.sub(r"\s*\b_+\b\s*|_", " ", text)
    for sign, words in SIGNS[lang].items():
        text = re.sub(rf"\s*{sign}\s*", f" {words} ", text)
    text = _spanish(text) if lang == "es" else _english(text)
    return re.sub(r" (?=[.,;:!?](?:\s|$))", "", " ".join(text.split()))


SIGNS = {"en": {"&": "and", r"[×✕]|(?<=\d)x(?=\d)": "by", "[≈~](?=\\s*[$€£]?\\d)": "about", "km/h": "kilometers per hour",
                "(?<=\\d)\\s*°(?:\\s?C\\b)?": "degrees",
                "(?<=\\d)\\s*%": "percent", "(?:\\bNo\\.|#)(?=\\s?\\d)": "number", "(?<=\\S)\\s*=\\s*(?=\\S)": "equals", "\\+\\+": "plus plus",
                "\\+(?=\\s?\\w)": "plus", "(?<=\\band)/(?=or\\b)": "",
                "(?<=[^\\W\\d])/(?=[^\\W\\d])": "slash"},
         "es": {"&": "y", r"[×✕]|(?<=\d)x(?=\d)": "por", "[≈~](?=\\s*[$€£]?\\d)": "unos", "km/h": "kilómetros por hora",
                "(?<=\\d)\\s*°(?:\\s?C\\b)?": "grados",
                "(?<=\\d)\\s*%": "por ciento", "(?:\\b[Nn][º°]|\\b[Nn]ro\\.|#)(?=\\s?\\d)": "número"}}
LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", ("a,be,ce,de,e,efe,ge,hache,i,jota,ka,ele,eme,ene,o,pe,cu,erre,ese,te,u,uve,doble ve,equis,i griega,"
                                                  "zeta").split(",")))


def _spelled(word, lang):
    """“pdf” letter by letter, “doc” as a word, and “docx” as “doc x”."""
    if re.search(r"[aeiou]", word, re.I):
        return re.sub(r"(?<=[a-z]{3})x$", " equis" if lang == "es" else " X", word)
    return " ".join(LETTERS.get(one.lower(), one) if lang == "es" else one.upper() for one in word)


# Spanish ---------------------------------------------------------------------------------------------------------------------------------------

SMALL = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte "
         "veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()
TENS = "treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
HUNDREDS = "ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()
ORDINALS = "primero segundo tercero cuarto quinto sexto séptimo octavo noveno décimo".split()
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
MONEY = {"$": "pesos", "AR$": "pesos", "ARS": "pesos", "US$": "dólares", "U$S": "dólares", "USD": "dólares", "€": "euros", "EUR": "euros",
         "£": "libras"}
UNITS = {"km": "kilómetros", "kg": "kilos", "cm": "centímetros", "mm": "milímetros", "m": "metros", "g": "gramos", "TB": "terabytes",
         "GB": "gigabytes", "MB": "megabytes", "KB": "kilobytes", "h": "horas", "hs": "horas", "min": "minutos", "s": "segundos", "px": "píxeles"}
FIGURE = r"\d+(?:[.,]\d+)*"
SIGN = "|".join(sorted(map(re.escape, MONEY), key=len, reverse=True))
# After these a number stands alone: “veintiuno de mayo”, “uno por ciento”. Before any other word it counts it: “veintiún archivos”.
ALONE = set("de del a al y e o u en por con para es son que como hasta desde sobre menos más coma punto pero se no ni la el las los".split())
WOMAN = re.compile(r"(?:as?|ci[oó]n(?:es)?|si[oó]n(?:es)?|dad(?:es)?)$")
MAN = re.compile(r"(?:^d[ií]as?|^mapas?|(?:gr|bl|st|t|di|li|qu)[ae]mas?|omas)$")            # “programas”, “problemas”, “sistemas”, “idiomas”


def cardinal(number, counts=""):
    """In words. `counts`: "m" or "f" when a noun follows, which changes how it ends."""
    if number >= 1_000_000:
        many, rest = divmod(number, 1_000_000)
        return ("un millón" if many == 1 else cardinal(many, "m") + " millones") + (" " + cardinal(rest, counts) if rest else "")
    if number >= 1000:
        many, rest = divmod(number, 1000)
        return ("mil" if many == 1 else cardinal(many, counts or "m") + " mil") + (" " + cardinal(rest, counts) if rest else "")
    if number >= 100:
        many, rest = divmod(number, 100)
        if not rest and many == 1:
            return "cien"
        return re.sub("os$", "as", HUNDREDS[many - 1]) * (counts == "f") + HUNDREDS[many - 1] * (counts != "f") + (
            " " + cardinal(rest, counts) if rest else "")
    if number >= 30:
        many, rest = divmod(number, 10)
        return TENS[many - 3] + (" y " + cardinal(rest, counts) if rest else "")
    word = SMALL[number]
    if counts and word.endswith("uno"):
        return word[:-1] + "a" if counts == "f" else "un" if number == 1 else "veintiún"
    return word


def _spanish(text):
    text = re.sub(r"\b[B-DF-HJ-NP-TV-Z]{2,5}\b(?<![XV]{2})",
                  lambda word: word[0] if word[0] in UNITS or word[0] in MONEY else _spelled(word[0], "es"), text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", lambda day: _day(*day.groups()) or day[0], text)
    text = re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", lambda day: _day(*day.groups()[::-1]) or day[0], text)
    text = re.sub(r"(?<=\d)\s?([ap])\.?\s?m\b\.?", lambda half: " a eme" if half[1] == "a" else " pe eme", text)
    text = re.sub(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?!:?\d)(\s?hs?\b)?", _clock, text)
    text = re.sub(rf"({SIGN})\s?({FIGURE})( mil(?:l[oó]n(?:es)?)?\b)?", lambda sum: _sum(sum[2], sum[3], sum[1]), text)
    text = re.sub(rf"(?<![\w.,])({FIGURE})( mil(?:l[oó]n(?:es)?)?)? ?({SIGN})(?!\w)", lambda sum: _sum(sum[1], sum[2], sum[3]), text)
    text = re.sub(rf"(?<![\w.,])({FIGURE})\s?({'|'.join(sorted(UNITS, key=len, reverse=True))})(?!\w)", _measure, text)
    text = re.sub(r"\b(\d{1,2})[dtmvnr]([oa])\b", lambda place: f"{place[1]}{'ª' if place[2] == 'a' else 'º'}", text)       # “2da”
    text = re.sub(r"\b([13])er\b", lambda place: "primer" if place[1] == "1" else "tercer", text)
    text = re.sub(r"\b(\d{1,2})\s?([ºª])", lambda place: _place(int(place[1]), place[2]), text)
    text = re.sub(r"\b(\d{1,3}|(?:19|20)\d\d)\s?[–-]\s?(\d{1,3}|(?:19|20)\d\d)\b(?![-–.,]\d)", r"\1 a \2", text)
    text = re.sub(r"(?<![\w.,-])(\d{2,4})-(\d{4})(?![\w-])", lambda phone: f"{_digits(phone[1])} {_digits(phone[2])}", text)
    text = re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", text)      # “mp3”
    return re.sub(rf"(?<![\w.,])(-?)({FIGURE})(?!\w)", _number, text)


def _day(day, month, year):
    if not (1 <= int(day) <= 31 and 1 <= int(month) <= 12):
        return ""
    return f"{'primero' if int(day) == 1 else cardinal(int(day))} de {MONTHS[int(month) - 1]} de {cardinal(int(year))}"


def _clock(found):
    hour, minute, second, hours = found.groups()
    said = cardinal(int(hour), "f") + ("" if minute == "00" else " cero " + cardinal(int(minute)) if minute < "10" else " " + cardinal(int(minute)))
    return said + (f" y {cardinal(int(second), 'm')} segundos" if second else " horas" if hours else " en punto" if minute == "00" else "")


def _sum(figure, large, sign):
    """“$ 1.250,50” is “mil doscientos cincuenta pesos con cincuenta”, “US$ 5 millones” is “cinco millones de dólares”."""
    called, (whole, part) = MONEY[sign], _parts(figure)
    if large or whole is None:
        return f"{figure}{large or ''}{' de' if large and large != ' mil' else ''} {called}"
    said = cardinal(whole, "f" if called == "libras" else "m") + (" de" if whole and not whole % 1_000_000 else "")
    return f"{said} {called if whole != 1 else re.sub('(?<=r)es$|s$', '', called)}" + (f" con {cardinal(int(part))}" if part and int(part) else "")


def _measure(found):
    figure, unit = found[1], UNITS[found[2]]
    return f"{figure} {re.sub('(?<=[xl])es$|s$', '', unit) if figure == '1' else unit}"


def _place(number, sign):
    word = ORDINALS[number - 1] if 1 <= number <= 10 else cardinal(number)
    return word[:-1] + "a" if sign == "ª" and word.endswith("o") else word


def _parts(figure):
    """(1250, "50") for “1.250,50”; (None, "") for what is no amount, like “2.0.4”. One comma is that of a part, as in Argentina."""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", figure):
        whole, _, part = figure.replace(".", "").partition(",")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d+|\d{1,3}(?:,\d{3}){2,}", figure):
        whole, _, part = figure.replace(",", "").partition(".")
    elif re.fullmatch(r"\d+(?:[.,]\d+)?", figure):
        whole, _, part = figure.replace(",", ".").partition(".")
    else:
        return None, ""
    return (None, "") if len(whole) > 9 or len(whole) > 1 and whole[0] == "0" else (int(whole), part)


def _digits(figure):
    return " ".join(SMALL[int(one)] for one in figure)


def _number(found):
    minus, figure = found.groups()
    after = re.match(r"\s+([^\W\d_]+)", found.string[found.end():])
    noun = after[1].lower() if after and after[1].lower() not in ALONE else ""
    counts = "" if not noun else "f" if WOMAN.search(noun) and not MAN.search(noun) else "m"
    whole, part = _parts(figure)
    if whole is None:                       # a version, or a long number like that of a telephone
        said = " punto ".join(_digits(one) if len(one) > 3 or one[0] == "0" else cardinal(int(one)) for one in re.split("[.,]", figure))
    elif part:
        said = cardinal(whole) + " coma " + (_digits(part) if part[0] == "0" or len(part) > 2 else cardinal(int(part)))
    else:
        said = cardinal(whole, counts) + (" de" if noun and whole and not whole % 1_000_000 else "")
    return ("menos " if minus else "") + said


# English ---------------------------------------------------------------------------------------------------------------------------------------

UNDER = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split()
TIES = "twenty thirty forty fifty sixty seventy eighty ninety".split()
MONTH = "January February March April May June July August September October November December".split()
COINS = {"$": ("dollar", "cent"), "US$": ("dollar", "cent"), "USD": ("dollar", "cent"), "€": ("euro", "cent"), "EUR": ("euro", "cent"),
         "£": ("pound", "penny"), "AR$": ("peso", "centavo"), "ARS": ("peso", "centavo")}
MANY = {"k": "thousand", "K": "thousand", "M": "million", "m": "million", "B": "billion", "bn": "billion", "T": "trillion"}
MEASURES = {"km": "kilometer", "kg": "kilo", "cm": "centimeter", "mm": "millimeter", "m": "meter", "g": "gram", "TB": "terabyte", "GB": "gigabyte",
            "MB": "megabyte", "KB": "kilobyte", "h": "hour", "hrs": "hour", "min": "minute", "s": "second", "ms": "millisecond", "px": "pixel",
            "ft": "foot", "mph": "mile per hour"}
PLACES = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
COIN = "|".join(sorted(map(re.escape, COINS), key=len, reverse=True))


def counted(number):
    """In English words."""
    for size, name in ((10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"), (100, "hundred")):
        if number >= size:
            many, rest = divmod(number, size)
            return f"{counted(many)} {name}" + (f" {counted(rest)}" if rest else "")
    if number >= 20:
        return TIES[number // 10 - 2] + (f"-{UNDER[number % 10]}" if number % 10 else "")
    return UNDER[number]


def _ordinal(number):
    before, last = re.fullmatch(r"(.*[ -])?(\w+)", counted(number)).groups("")
    return before + (PLACES.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th"))


def _year(year):
    if 2000 <= year < 2010 or not year % 1000:
        return counted(year)
    return f"{counted(year // 100)} {'hundred' if not year % 100 else 'oh ' + counted(year % 100) if year % 100 < 10 else counted(year % 100)}"


def _amount(figure):
    """“1,250.50” as (1250, "50"); (None, "") for what is no amount, like “2.0.4”."""
    if not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", figure):
        return None, ""
    whole, _, part = figure.replace(",", "").partition(".")
    return (None, "") if len(whole) > 15 or len(whole) > 1 and whole[0] == "0" else (int(whole), part)


def _single(figure):
    return " ".join(UNDER[int(one)] for one in figure)


def _figure(figure):
    whole, part = _amount(figure)
    if whole is None:                       # a version, or a long number like that of a telephone
        return " point ".join(_single(one) if len(one) > 3 or one[0] == "0" else counted(int(one)) for one in re.split("[.,]", figure))
    return counted(whole) + (" point " + _single(part) if part else "")


def _english(text):
    date = lambda year, month, day, all: (f"{MONTH[int(month) - 1]} {_ordinal(int(day))}, {_year(int(year))}"
                                          if 1 <= int(month) <= 12 and 1 <= int(day) <= 31 else all)
    text = re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", lambda day: date(*day.groups(), day[0]), text)
    text = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b",
                  lambda day: date(day[3], *((day[2], day[1]) if int(day[1]) > 12 else (day[1], day[2])), day[0]), text)
    text = re.sub(rf"\b({'|'.join(MONTH)})\s(\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)", lambda day: f"{day[1]} {_ordinal(int(day[2]))}", text)
    text = re.sub(rf"\b(\d{{1,2}})\s(?={'|'.join(MONTH)})", lambda day: _ordinal(int(day[1])) + " of ", text)
    text = re.sub(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?(?![:\d])(?:\s?([AaPp])\.?[Mm]\b\.?)?", _oclock, text)
    text = re.sub(r"\b(1?\d)\s?([ap])\.?m\b\.?", lambda hour: f"{hour[1]} {hour[2].upper()}M" + "." * (hour[0][-1] == "." and
                  not hour.string[hour.end():].strip()), text, flags=re.I)
    text = re.sub(r"\b(1[1-9]|20)(\d)0s\b", lambda ten: f"{counted(int(ten[1]))} " +
                  (_several(TIES[int(ten[2]) - 2], True) if ten[2] > "1" else "tens" if ten[2] == "1" else "hundreds"), text)
    text = re.sub(r"(?<![\w.,-])(?=[\d-]{8,})\d{2,4}(?:-\d{3,4})+(?![\w-])", lambda phone: ", ".join(map(_single, phone[0].split("-"))), text)
    text = re.sub(rf"({COIN})\s?({FIGURE})(?:\s?(k|K|M|m|bn|B|T)\b|\s(thousand|[mbtr]+illion)\b)?",
                  lambda sum: _coins(sum[2], MANY.get(sum[3]) or sum[4], sum[1]), text)
    text = re.sub(rf"(?<![\w.,])({FIGURE})(?:\s(thousand|[mbtr]+illion))?\s?({COIN})(?!\w)", lambda sum: _coins(sum[1], sum[2], sum[3]), text)
    text = re.sub(rf"(?<![\w.,])({FIGURE})\s?({'|'.join(sorted(MEASURES, key=len, reverse=True))})(?![\w'’])",
                  lambda size: f"{size[1]} {_several(MEASURES[size[2]], size[1] != '1')}", text)
    text = re.sub(rf"(?<![\w.,])({FIGURE})\s?(k|M|bn|B)\b", lambda size: f"{size[1]} {MANY[size[2]]}", text)
    text = re.sub(r"\b(\d{1,4})(?:st|nd|rd|th)\b", lambda place: _ordinal(int(place[1])), text)
    text = re.sub(r"\b(\d{1,4})\s?[–-]\s?(\d{1,4})\b(?![-–.,]\d)", r"\1 to \2", text)
    text = re.sub(r"(?<=\d)/(?=\d)", " slash ", text)
    # Four figures are a year, unless they count something: “in 2026”, but “1500 files”.
    text = re.sub(r"(?<![\d.,$€£])\b(1[1-9]\d\d|20\d\d)\b(?![.,]\d)(?!\s[a-z]{2,}s\b)", lambda year: _year(int(year[1])), text)
    text = re.sub(rf"(?<![\w.,)])-(?={FIGURE})", "minus ", text)
    text = re.sub(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])", " ", text)      # “mp3”
    return re.sub(FIGURE, lambda one: _figure(one[0]), text)


def _oclock(found):
    hour, minute, second, half = found.groups()
    said = counted(int(hour)) + ("" if minute == "00" else " oh " + counted(int(minute)) if minute < "10" else " " + counted(int(minute)))
    said += f" and {counted(int(second))} seconds" if second else " o'clock" if minute == "00" and not half and 0 < int(hour) < 13 else ""
    dot = "." if found[0].endswith(".") and not found.string[found.end():].strip() else ""
    return said + (f" {half.upper()}M" if half else " hundred" if minute == "00" and not 0 < int(hour) < 13 and not second else "") + dot


def _coins(figure, many, sign):
    """“$5.2M” is “five point two million dollars”, “$1,250.50” is “one thousand two hundred fifty dollars and fifty cents”."""
    (coin, small), (whole, part) = COINS[sign], _amount(figure)
    if many or whole is None or len(part) > 2:
        return f"{_figure(figure)} {many + ' ' if many else ''}{coin}s"
    cents = int(part.ljust(2, "0")) if part else 0
    small = "pence" if small == "penny" and cents != 1 else _several(small, cents != 1)
    said = f"{counted(whole)} {_several(coin, whole != 1)}" if whole or not cents else ""
    return said + (" and " if said and cents else "") + (f"{counted(cents)} {small}" if cents else "")


def _several(word, many):
    first, space, rest = word.partition(" ")
    if not many:
        return word
    return ("feet" if first == "foot" else first[:-1] + "ies" if first.endswith("ty") else first + "s") + space + rest

"""Names that the recogniser nearly understood: “open fire fox” is Firefox when Firefox is one of the names that are likely now.

A name is put right only after a word such as “open” or “press”, and only when both sound almost the same. What the owner dictates or asks stays as it
was heard, and so do everyday words, also when a name sounds like them.
"""
from __future__ import annotations

import re

from ..basics import plain
from ..finder import COMMON, MEANS

# After these comes the name of something on the computer …
NAMING = set("""open close start launch quit press click tap hit push select choose pick switch go show where turn enable disable check uncheck
    drag scroll maximize minimize maximise minimise
    abre abri abrir abrime cierra cerra cerrar inicia lanza pulsa presiona presionar toca aprieta apreta clic selecciona elige elegi cambia ve anda
    muestra mostra mostrame muestrame donde activa desactiva prende enciende apaga marca desmarca arrastra maximiza minimiza""".split())
# … and after these the owner's own words, up to a word that leads back to the computer.
OWN = set("""type write say search look find ask tell remind remember call translate
    escribe escribi escribir teclea tipea di deci busca buscar pregunta recorda recordame recuerdame llama traduce traduci""".split())
BACK = {"into", "then", "luego", "despues"}
# “Write” and “right” sound the same. At the beginning it is a request to write, unless one of these follows.
RIGHT = NAMING | OWN | BACK | set("""now away after before there here side arrow button hand half margin corner edge angle align aligned
    on up in at of and or so ok okay but thanks thank let draw make create play""".split())
LINKS = {"y", "e", "o", "u", "and", "or"}       # between two orders: never a part of the name before or after it
ARTICLES = {"the", "a", "an", "el", "la", "los", "las", "un", "una"}
USUAL = COMMON | {word for name in MEANS for word in name.split()} | set(
    """menu folder tab page box field link list text word app screen mode light dark left right top bottom second last button all everything
    carpeta pestana pagina campo enlace lista texto palabra modo claro izquierda derecha arriba abajo ultimo boton todo""".split())

# How letters are said, tried in this order. A capital letter stands for a sound of its own.
ENGLISH = [(re.compile(form), to) for form, to in (
    (r"ph", "f"), (r"^[kg]n", "n"), (r"^wr", "r"), (r"mb$", "m"), (r"igh", "ai"), (r"ck", "k"), (r"tch|ch", "C"), (r"sch|sh|ti(?=on)|ci(?=an)", "S"),
    (r"dge?|j|g(?=[eiy])", "J"), (r"th", "t"), (r"q|c(?![eiy])", "k"), (r"c|z", "s"), (r"x", "ks"), (r"wh", "w"), (r"gh|(?<=[^aeiou])e$", ""),
    (r"(?<=[^aeiou])y|y$", "i"), (r"oo|ou", "u"), (r"ee|ea", "i"))]
SPANISH = [(re.compile(form), to) for form, to in (
    (r"^e(?=s[^aeiou])", ""), (r"ch", "C"), (r"h", ""), (r"qu|k|c(?![ei])", "k"), (r"c|z", "s"), (r"ll", "y"), (r"gu(?=[ei])", "G"),
    (r"g(?=[ei])|j", "J"), (r"G", "g"), (r"v", "b"), (r"x", "ks"), (r"y$", "i"))]
LIKE = ("aeiou", "pb", "td", "kg", "fvb", "szS", "mn", "CJS", "yi", "wu")
CLOSE, JOINED = 0.15, 0.13      # so much of a name may differ; less when several words were heard for one
REACH = 8                       # words after “open” or “press” that can belong to the name


def sound(text, rules):
    """Roughly how it is said, one letter for a sound."""
    key = ""
    for word in re.findall(r"[a-z0-9]+", plain(text).replace("+", " plus ").replace("&", " and ")):
        for pattern, to in rules:
            word = pattern.sub(to, word)
        key += word
    return re.sub(r"(.)\1+", r"\1", key)


def apart(a, b):
    """How much of two sounds differs, from 0 to 1. Similar sounds differ less; a vowel, the last sound of all, or an r before a consonant is easily
    missed."""
    if not a or not b or abs(len(a) - len(b)) > 3:
        return 1.0
    cost = lambda key, i: 0.5 if key[i] in "aeiou" or i == len(key) - 1 or key[i] == "r" and key[i + 1] not in "aeiou" else 1.0
    change = lambda x, y: 0.0 if x == y else 0.4 if any(x in group and y in group for group in LIKE) else 1.0
    if change(a[0], b[0]) == 1.0:
        return 1.0
    row = [0.0]
    for j in range(len(b)):
        row.append(row[-1] + cost(b, j))
    for i, x in enumerate(a):
        before, row = row, [row[0] + cost(a, i)]
        for j, y in enumerate(b):
            row.append(min(before[j] + change(x, y), before[j + 1] + cost(a, i), row[-1] + cost(b, j)))
    return row[-1] / max(len(a), len(b))


# “Abrí” is heard as “abrió”. A sentence that begins so is an order, because nobody was named who did it.
ORDERS = {"abrio": "abrí", "cerro": "cerrá", "busco": "buscá", "dibujo": "dibujá", "creo": "creá", "escribio": "escribí", "borro": "borrá",
          "mando": "mandá", "guardo": "guardá", "roto": "rotá", "copio": "copiá"}


CYRILLIC = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                    "a b v g d e io zh z i i k l m n o p r s t u f j ts ch sh sch  i  e iu ia".split(" ")))


def latin(text):
    """“Юс Клауд” is “ius klaud”: the recogniser knows 25 languages, and takes a short sentence for one that is never spoken here."""
    if not re.search("[а-яё]", text, re.I):
        return text
    return "".join(CYRILLIC.get(letter, letter) for letter in text.lower())


# Names that everybody says and the recogniser does not know. No other words sound like them.
WELL_KNOWN = [(re.compile(form, re.I), name) for form, name in (
    (r"\b(?:chat|chad|chap|shat|chatty) ?(?:g[ .-]?p[ .-]?t|c[ .-]?p[ .-]?[dt]|g[ .-]?p[ .-]?d|g[ .-]?[bvt][ .-]?[tp]|j[ .-]?p[ .-]?t|g[iy]p[ie]t[iy]|jeep[ie]e?t[iye]+)\b"
     r"|\bcha ?chi ?p[iy] ?t[iy]\b", "ChatGPT"),
    (r"\b(?:claude|cloud|clod|claud|clode|klaud|klod|clawed) (?:code|coat|cod|coud)\b", "Claude Code"))]


def nearer(text, names):
    """The text with nearly understood names put right."""
    text = latin(text)
    for form, name in WELL_KNOWN:
        text = form.sub(name, text)
    text = re.sub(r"^(\W*)(?!abrí\b)(?:h?a[vb]r[ií]l?|habr[ií]a|h?avr[ií]o?|aubry|avery)(?= (?!\d|de\b|es\b|fue\b)\w)", r"\1Abrí", text, flags=re.I) if len(text.split()) <= 7 else text
    text = re.sub(r"^(\W*)dibujaba(?= (?:una?|un[oa]s|algo)\b)", r"\1Dibujá", text, flags=re.I)
    if (order := re.match(r"(\w+ó)(?= \w)", text)) and (right := ORDERS.get(plain(order[1]))):
        text = (right.capitalize() if order[1][0].isupper() else right) + text[order.end():]
    first = re.match(r"right (\w+)", text, re.I)
    if first and plain(first[1]) not in RIGHT:
        text = "Write" + text[5:]
    if not names:
        return text
    said = {plain(name) for name in names}
    known = [(name, len(name.split()), {sound(name, ENGLISH), sound(name, SPANISH)}) for name in names]     # people say it the one way or the other
    heard = list(re.finditer(r"\w+", text))
    forms, open_for, naming = [plain(word.group()) for word in heard], [], 0
    for form in forms:
        naming = REACH if form in NAMING | BACK else 0 if form in OWN else max(0, naming - 1)
        open_for.append(naming > 0 and form not in NAMING)
    found = []
    for size in range(1, 5):
        for at in range(len(heard) - size + 1):
            these = forms[at:at + size]
            if not all(open_for[at:at + size]) or " ".join(these) in said or these[0] in ARTICLES | LINKS or these[-1] in LINKS:
                continue
            whole = " ".join(these)
            keys = {sound(form, rules) for form in (whole, "".join(these)) for rules in (ENGLISH, SPANISH)}      # one sentence can hold both
            usual = set(these) <= USUAL
            for name, length, others in known:
                # “report” and “Reporter”: more likely another word than a mistake, and the finder tries it for the name anyway.
                other_form = length == size and len(whole) >= 5 and (plain(name).startswith(whole) or whole.startswith(plain(name)))
                if length <= size and not other_form:
                    far = min(apart(key, other) for key in keys for other in others)
                    if far <= (0 if usual and length < size else -1 if usual else CLOSE if size == length else JOINED):
                        found.append((far, -size, at, name))
    taken, right = set(), []
    for _, size, at, name in sorted(found):
        places = set(range(at, at - size))
        if not places & taken:
            taken |= places
            right.append((heard[at].start(), heard[at - size - 1].end(), name))
    for start, end, name in sorted(right, reverse=True):
        text = text[:start] + name + text[end:]
    return text

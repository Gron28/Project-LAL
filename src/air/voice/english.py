"""English as sounds, for the voice that only knows the words of its list: whatever is not in the list would be left out without a word.

A word is looked up as it is; then without its ending (“invoices”) or its beginning (“rename”); then as two known words (“github”); in capitals, or
without a vowel, it is said letter by letter (“pdf”); and what is left is read by rules (“spotify”), or as Spanish when it looks so (“facturas”).
The list came with the voice: lexicon-us-en.txt of Kokoro, made with Misaki (both Apache-2.0). Its signs are those of Misaki: A is the sound of “day”,
I of “my”, O of “no”, W of “now” and Y of “boy”; ˈ stands before the vowel that is stressed most, and ˌ before one that is stressed less.
The rules for letters are our own. speaker.py runs this file in its process, so it imports nothing of LAL Air.
"""
from bisect import bisect_left
from functools import lru_cache
import re
import unicodedata

VOWELS = "AIOWYQɑæɛɪiʌʊuɔəᵊᵻɜɐ"
SAID = {"—": " — ", "–": " — ", "…": "… ", "“": " “", "”": "” ", '"': " ", "(": " (", ")": ") ", "[": " (", "]": ") "}   # and , . ! ? ; : as they are
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*['’]?|\d|[^\w\s]|_")
# Said without a stress, and in another way before a vowel (the second).
WEAK = {"i": ("ˌI", "ˌI"), "a": ("ɐ", "ɐ"), "an": ("ɐn", "ɐn"), "the": ("ðə", "ði"), "to": ("tə", "tʊ"), "am": ("ɐm", "ɐm")}
# Written alike, and not said alike: as something that is done, and otherwise.
TWO = {"close": ("klˈOz", "klˈOs"), "live": ("lˈɪv", "lˈIv"), "use": ("jˈuz", "jˈus"), "record": ("ɹəkˈɔɹd", "ɹˈɛkəɹd"),
       "present": ("pɹəzˈɛnt", "pɹˈɛzᵊnt"), "object": ("əbʤˈɛkt", "ˈɑbʤəkt"), "separate": ("sˈɛpəɹˌAt", "sˈɛpəɹət"),
       "duplicate": ("dˈupləkˌAt", "dˈupləkət"), "content": ("kˈɑntˌɛnt", "kˈɑntˌɛnt"), "contents": ("kˈɑntˌɛnts", "kˈɑntˌɛnts")}
THING = set("a an the this that my your his her its our their no any some of in for with very too so more is are was were stay stays".split())
DONE = set("have has had having 've i've you've we've they've was were been be is are already just".split())
ASKS = set("can could will would shall should may might must do does did don't didn't to let let's please i'll you'll we'll not".split())
CAPITALS = set("i a ok if in is no on or so to up we my me he go do by be at as an oh hi".split())        # of one or two letters, and yet words
SHORT = set("up in on me it by".split())        # short words that end a longer one: “popup”, “readme”
# How a word can begin that is said and not spelled.
BEGINS = re.compile(r"(?:[^aeiouy]|[bcfgkps]l|[bcdfgkptvw]r|[cgkprstwz]h|s[ckmnpqtvwz]|[dst]w|[gk]n|ps|ts|ng|sch|sc[lr]|shr|sp[lr]|str|thr|chr|phr)?"
                    r"[aeiouy]")
LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", "A bi si di i ˈɛf ʤi ˈAʧ I ʤA kA ˈɛl ˈɛm ˈɛn O pi kju ˈɑɹ ˈɛs ti ju vi dˈʌbᵊlju ˈɛks wI zi".split()))
# Beginnings and endings that go with any word. An ending: what is written, what the word had instead, and its sound.
BEFORE = {"re": "ɹi", "un": "ʌn", "non": "nˌɑn", "pre": "pɹi", "over": "ˌOvəɹ", "under": "ˌʌndəɹ", "mis": "mɪs", "auto": "ˌɔɾO", "multi": "mˌʌlti",
          "sub": "sˌʌb", "super": "sˌupəɹ", "inter": "ˌɪntəɹ", "anti": "ˌænti", "mini": "mˌɪni", "micro": "mˌIkɹO"}
AFTER = [("'s", "", "s"), ("s'", "s", ""), ("'", "", ""), ("'ll", "", "ᵊl"), ("'ve", "", "v"), ("'re", "", "əɹ"), ("'d", "", "d"), ("ies", "y", "s"),
         ("es", "e", "s"), ("es", "", "s"), ("s", "", "s"), ("ied", "y", "d"), ("ed", "e", "d"), ("ed", "", "d"), ("ing", "e", "ɪŋ"),
         ("ing", "", "ɪŋ"), ("er", "e", "əɹ"), ("er", "", "əɹ"), ("ly", "", "li"), ("able", "", "əbᵊl"), ("able", "e", "əbᵊl"), ("ment", "", "mənt"),
         ("ness", "", "nəs"), ("less", "", "ləs"), ("ful", "", "fᵊl"), ("ish", "", "ɪʃ"), ("y", "", "i")]

# Letters and their sounds, one after the other; the first that fits counts, “_” is silent and “1” the same letter. For words that no list has: names,
# brands and new words.
LONG = r"(?=[^aeiouywx](?:e|es|ed|er|ers|ing)$)"


def _rules(text):
    parts = text.split()
    return [(re.compile(letters), sound) for letters, sound in zip(parts[::2], parts[1::2], strict=True)]


RULES = _rules(rf"""
    tion(?=s?$) ʃən  (?<=[aeiou])sion(?=s?$) ʒən  ssion ʃən  sion ʃən  cian ʃən  [ct]ious$ ʃəs  ture$ ʧəɹ  (?<=[aeiou])sure$ ʒəɹ  ous$ əs
    ique$ ˈik  ism$ ˌɪzəm  (?<=[aeiouy][^aeiouy])age$ ɪʤ  (?<=[^aeiouyrlw])le$ ᵊl  ify$ əfˌI  ology ˈɑləʤi  [ai]ble$ əbᵊl
    augh(?=t) ɔ  aigh A  air ɛɹ  a[iy] A  a[uw] ɔ  a(?=ll$|lk) ɔ  are$ ɛɹ  ar ɑɹ  a{LONG} A  a(?=[^aeiouyrx]i[aou]) A  (?<=w)a(?=[^aeiouykgx]) ɑ
    a$ ə  a(?=nge) A  a(?=w[aeiou]) ɑ  ao W  a(?=[^aeiouy][aeiou]) ɑ  a æ
    eigh A  e[ae]r ɪɹ  e[ae] i  (?<=c)ei i  ei A  (?<=[bfhkmpv])e[uw] ju  e[uw] u  er(?=[^aeiouy]|$) ɜɹ  ey$ i
    (?<=[td])ed$ ᵻd  (?<=[aeiouy][^aeiouy])e(?=d$) _  (?<=[szxc])es$ ᵻz  (?<=[sc]h)es$ ᵻz  (?<=[ptkf])es$ s  (?<=[^aeiouy])e(?=s$) _
    (?<=[^aeiouy])e$ _  e{LONG} i  e ɛ
    igh I  ie$ i  ie i  ir(?=[^aeiouy]|$) ɜɹ  i{LONG} I  i(?=(?:nd|ld)$) I  i$ i  i(?=[aou]) i  i ɪ
    oo(?=k) ʊ  oo u  ought ɔt  ough O  ou W  ow$ O  ow W  o[iy] Y  oa O  oe$ O  or ɔɹ  o{LONG} O  o$ O  o(?=ld|st$|ll$) O  o(?=[aeiu]) O  o ɑ
    qu(?=e$) k  qu kw  (?<=g)u(?=[ei]) _  ur(?=[^aeiouy]|$) ɜɹ  ui u  ue$ u  (?<=[bcfhkmpv])u(?=[^aeiouywx][aeiouy]) ju  ^u(?=[^aeiouy][aeiou]) ju
    u(?=[^aeiouywx][aeiouy]) u  u$ u  (?<=[^aeiouq])u(?=a) w  u ʌ
    y(?=[aeiou]) j  (?<=[aeiouy][^aeiouy])y$ i  (?<=[aeiouy][^aeiouy][^aeiouy])y$ i  y$ I  y(?=[^aeiouy]e$) I  y ɪ
    ^(?:[kg]n|ng) n  sz s  tech(?=$|n) tˌɛk  ^wr ɹ  ^ps s  ^x z  sch sk  tch ʧ  ch(?=[rl]) k  ch ʧ  ck k  sh ʃ  ph f  th θ  dge ʤ  ^gh ɡ  gh _
    gg ɡ  g(?=[eiy]) ʤ
    ng(?=[aeiouyrl]) ŋɡ  ng ŋ  n(?=[kqx]) ŋ  mb$ m  cc(?=[ei]) ks  cc k  c(?=[eiy]) s  c k  wh w  w(?=$|[^aeiouyh]) _  x ks  ss s
    (?<=[aeiouyblmnrdgvw])s$ z  (?<=[aeiou])s(?=[aeiou]) z  ([bdfklmnptvz])\1 1  rr ɹ  j ʤ  q k  g ɡ  r ɹ  h(?=$|[^aeiouy]) _
    ([bdfhklmnpstvwz]) 1""")
# Spanish, for names. Its letters nearly always sound alike.
SPANISH = _rules("""
    ch ʧ  (?<=e)ll l  ll j  rr ɹ  r ɹ  qu k  gu(?=[eiéí]) ɡ  gü ɡw  g(?=[eiéí]) h  g ɡ  j h  ñ nj  c(?=[eiéí]) s  c k  z s  h _  x ks
    y(?=[aeiouáéíóú]) j  y i
    [áa]i(?=[^aeiou]|$) I  ei(?=[^aeiou]|$) A  au W  i(?=[aeouáéóú]) j  u(?=[aeioáéíó]) w  [aá] ɑ  é$ A  [eé] ɛ  [ií] i  [oó] O  [uúü] u
    ([bdfklmnpstvw]) 1""")

class Sounds:
    def __init__(self, file):
        """`file`: the list, one word in a line with its sounds. Its second half, which begins with “a”, is the one that people looked through."""
        with open(file, "rb") as list_:
            lines = list_.read().split(b"\n")
        half = lines.index(next((line for line in lines if line.startswith(b"a ")), lines[0]))
        self.all, self.sure = sorted(lines), sorted(lines[half:])          # sorted lines need a third of the memory of a dictionary

    @staticmethod
    def _in(lines, word):
        start = word.encode() + b" "
        at = bisect_left(lines, start)
        return lines[at][len(start):].decode().replace(" ", "") if at < len(lines) and lines[at].startswith(start) else ""

    def said(self, text):
        """A whole text. What is no word and no sign that the voice knows makes a short pause."""
        words = WORD.findall(unicodedata.normalize("NFC", text).replace("’", "'"))
        loud, found = any(word.islower() for word in words), ""         # a text in capitals has words in capitals
        for at, word in enumerate(words):
            if not word[0].isalpha():
                found = found.rstrip() + (word + " " if word in ",.!?;:" else SAID.get(word, " "))
                continue
            before = [one.lower() for one in words[max(0, at - 4):at]]
            sound = self._in_place(word.lower(), before) or self.word(word if loud else word.lower())
            if word.lower() in WEAK and (loud and not word.isupper() or len(word) == 1):
                after = words[at + 1] if at + 1 < len(words) else "."
                follows = self.word(after).lstrip("ˈˌ") if after[0].isalpha() else ""
                if follows or word.lower() != "to":
                    sound = WEAK[word.lower()][follows[:1] in VOWELS and follows != ""]
            found += sound + " "
        return re.sub(r"\s+", " ", found).strip()

    @staticmethod
    def _in_place(word, before):
        last = before[-1] if before else ""
        if word in TWO:
            return TWO[word][last in THING]
        if word == "read" and (last in DONE or last == "i") and not ASKS & set(before):
            return "ɹˈɛd"
        return ""

    @lru_cache(maxsize=2000)
    def word(self, word):
        """One word, with its capitals."""
        low = word.lower()
        if word.isupper() and low not in CAPITALS and (len(word) <= 2 or len(word) <= 5 and not self._in(self.sure, low)):
            return spelled(low)
        if found := self._known(low):
            return found
        if low.endswith("'s"):
            return ended(self.word(word[:-2]), "s")
        parted = (self._in(self.all, f"{low[:cut]}-{low[cut:]}") for cut in range(1, len(low)))         # “wifi” is there as “wi-fi”
        if found := self._joined(word) or next(filter(None, parted), ""):
            return found
        # A word of three letters that is in no list is short for something, unless it is a name.
        return spelled(low) if not BEGINS.match(plain(low)) or len(low) <= 3 and not word.istitle() and low[-1] != "a" else guessed(word)

    def _known(self, word, deep=True):
        if found := self._in(self.all, word) or deep and plain(word) != word and self._in(self.sure, plain(word)):
            return found
        for ending, instead, sound in AFTER:
            stem = word[:-len(ending)] + instead
            if not word.endswith(ending) or len(stem) < 2:
                continue
            known = self._in(self.all, stem) if len(stem) > 2 or "'" in ending else ""
            if not known and ending in ("ed", "ing", "er") and not instead and len(stem) > 3 and stem[-1] == stem[-2]:
                known = self._in(self.all, stem[:-1])                       # “tagged”
            if not known and ending in ("s", "'s"):
                known = spelled(stem) if not re.search("[aeiouy]", stem) else deep and (self._joined(stem) or "")
            if known:
                return ended(known, sound)
        for start, sound in BEFORE.items():
            if deep and word.startswith(start) and len(word) > len(start) + 2 and (rest := self._known(word[len(start):], False)):
                return sound + rest
        return ""

    def _joined(self, word):
        """Two words that everybody knows: as the capitals tell (“OpenAI”), or where both are longest."""
        if parts := re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", word) if re.search("[a-z][A-Z]|[A-Z]{2}[a-z]", word) else []:
            sounds = [self.word(part) for part in parts]
            return sounds[0] + "".join(sound.replace("ˈ", "ˌ") for sound in sounds[1:])
        found, word = [], word.lower()
        for cut in range(1, len(word) - 1):
            first, second = word[:cut], word[cut:]
            if len(first) == 1:             # “gmail”, “iphone”
                one = LETTERS[first] if first in "egi" and len(second) > 3 else ""
                one = one and (one if "ˈ" in one else re.sub(f"(?=[{VOWELS}])", "ˈ", one))
            else:
                one = self._in(self.sure, first) if len(first) > 2 else ""
            fits = one and (len(second) > 2 or second in SHORT)
            two = fits and (self._in(self.sure, second) or len(second) > 3 and self._known(second, False))
            if two:
                found.append((min(len(first), len(second)), one + two.replace("ˈ", "ˌ")))
        return max(found)[1] if found else ""


def plain(word):
    """Without what stands on the letters."""
    word = word.translate({ord("ß"): "ss", ord("ø"): "o", ord("æ"): "e", ord("ł"): "l", ord("đ"): "d"})
    return "".join(one for one in unicodedata.normalize("NFD", word) if not unicodedata.combining(one))


def spelled(word):
    """Letter by letter, the last one stressed."""
    sounds = [LETTERS.get(one, "") for one in plain(word)]
    marked = [one if "ˈ" in one else re.sub(f"(?=[{VOWELS}])", "ˈ", one, count=1) for one in sounds if one]
    return "".join(one.replace("ˈ", "ˌ") for one in marked[:-1]) + (marked[-1] if marked else "")


def ended(known, sound):
    """A word with its ending: “s” is said in three ways, and “ed” too."""
    if sound == "s":
        return known + ("ᵻz" if known[-1] in "szʃʒʧʤ" else "s" if known[-1] in "ptkfθ" else "z")
    if sound == "d":
        return (soft(known + "ᵻ") + "d") if known[-1] in "td" else known + ("t" if known[-1] in "pkfsʃʧθ" else "d")
    return soft(known + sound)


def soft(sound):
    """A “t” between two vowels, the second one not stressed, is nearly a “d”: “visited”."""
    return re.sub(rf"(?<=[{VOWELS}ɹ])t(?=[əᵊᵻɪi])", "ɾ", sound)


def guessed(word):
    """What the letters tell. Never nothing."""
    name, word = word.istitle(), word.lower()
    if re.search("[áéíóúñü]", word) or re.search("[aeiou][^aeiou]+[ao]s?$", word) or name and re.fullmatch("(?:[^aeiouwy]?[aeiou]){3,}", word):
        return _spanish(word)
    word = re.sub("[^a-z]", "", plain(word))
    sounds, at = "", 0
    while at < len(word):
        for letters, sound in RULES:
            if found := letters.match(word, at):
                sounds += found[found.lastindex] if sound == "1" else sound.replace("_", "")
                at = found.end()
                break
        else:
            at += 1
    vowels = [found.start() for found in re.finditer(f"[{VOWELS}]", sounds)]
    if not vowels or "ˈ" in sounds:
        return sounds
    before = re.search(r"(?:tions?|sions?|cians?|cious|tious|ics?|ity|ial|ian|ology)$", word)
    wanted = [-2] if before and len(vowels) > 1 else [-3, -2, -1] if len(vowels) > 2 else [0]
    if word.endswith("ity") and len(vowels) > 2:
        wanted = [-3]
    stress = next((vowels[one] for one in (*wanted, *range(len(vowels))) if sounds[vowels[one]] not in "əᵊᵻ"), vowels[0])
    weak = {"æ": "ə", "ɛ": "ə", "ɑ": "ə", "ʌ": "ə", "ɜ": "ə"}
    found = "".join("ˈ" + one if at == stress else weak.get(one, one) if at in vowels and sounds[at - 1:at] != "ˌ" else one
                    for at, one in enumerate(sounds))
    return soft(found)


def _spanish(word):
    word = re.sub(r"[^a-záéíóúüñ]", "", word)
    sounds, vowels, at, marked = "", [], 0, None
    while at < len(word):
        for letters, sound in SPANISH:
            if found := letters.match(word, at):
                if sound[-1] in VOWELS and sound[-1] not in "jw":
                    vowels.append(len(sounds) + len(sound) - 1)
                    marked = len(vowels) - 1 if re.search("[áéíóú]", found[0]) else marked
                sounds += found[1] if sound == "1" else sound.replace("_", "")
                at = found.end()
                break
        else:
            at += 1
    if not vowels:
        return sounds
    stress = vowels[marked if marked is not None else -2 if re.search("[aeiouns]$", word) and len(vowels) > 1 else -1]
    return re.sub("(?<!ˈ)ɑ$", "ə", sounds[:stress] + "ˈ" + sounds[stress:])

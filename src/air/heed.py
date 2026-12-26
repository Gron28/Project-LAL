"""What a few short sentences mean to the call itself: “stop”, “wait”, “yes”, “bye”, a sentence that is not finished, and “don't save it”.

Everything else goes to Claude as it was said. These few are read here because they must work at once, and also when Claude does not answer.
"""
from __future__ import annotations

import re

from .basics import plain

# Only a clear order throws work away. “I have not saved it yet” and “está sin guardar” warn about it, and “don't save it as a png” wants it saved.
_IT = (r"(?: (?:it|that|this|them|anything|any of (?:it|that|this|them|these|those)|(?:the|any|my) (?:changes|work)|"
       r"nada|eso|esto|(?:los |ningun )?cambios?))?")
NOT_SAVED = re.compile(rf"(?:(?:(?:don't|dont|do not|let's not|lets not|no need to|not to|(?:don't|do not) (?:want|need) to) (?:\w+ly |even |bother to )?save|without saving|"
                       rf"no (?:l[oae]s? |me l[oa]s? )?(?:guardes|guardar|guardemos|guarden)|"
                       rf"no (?:quiero|hace falta|hay que|necesito) guardar(?:l[oa]s?)?|"
                       rf"sin guardar(?:l[oa]s?)?){_IT})"
                       rf"(?= *(?:[,.;:!?)]|$)| (?:and|then|but|please|just|thanks|now|y|pero|por favor|gracias|ahora|dale)\b)")
MIND_IT = re.compile(r"\b(?:\w+n't|dont|do not|never|not|no|nunca) (?:\w+ ){1,5}(?:without|sin) ")
WONDERS = re.compile(r"\b(?:why|did|if|when|unless|what|por que|si|cuando|que pasa|haven't|hasn't|didn't|yet|todavia|aun)\b|"
                     r"\b(?:estan?|estaba|siguen?|quedo|quedaron|tengo|tenia|tiene|hay|cosas|algo|is|are|was) (?:\w+ ){0,2}(?:sin|without) (?:guard|sav)")


def leaves_unsaved(text):
    """Whether somebody orders that nothing is to be saved: “let's not save any of that”, and not “don't close it without saving”. Whoever only says
    that something is not saved yet, asks about it, or wants it saved in another way is asked, because work that is thrown away does not come back."""
    said = plain(text).replace("’", "'")
    rest, orders = NOT_SAVED.subn(" ", said)
    return bool(orders) and not MIND_IT.search(said) and not WONDERS.search(said) and not re.search(r"\b(?:sav|guard)\w+", rest)


# The beginning of a sentence ---------------------------------------------------------------------------------------------------------

CUT = re.compile(r"(?!(?:(?:but|and|so|then|well|y|pero) )?(?:who|what|which|where)\b.* (?:of|from)$).* (?:a|an|the|and|or|but|of|from|my|your|"
                 r"his|its|our|their|some|"
                 r"el|la|los|las|un|una|unos|unas|y|e|o|u|pero|de|del|al|con|por|mi|tu|su|sus|mis|tus)$")
A_LETTER = re.compile(r"(?:press|hit|push|type|key|letter|control|ctrl|alt|shift|presion\w*|apret\w*|apriet\w*|toc\w*|puls\w*|"
                      r"tecla|letra|la) [aeyou]$|\ba la una$")


def cut(text):
    """Whether these words are only the beginning of a sentence: “abrí Paint y”, “could you do some”."""
    said = " ".join(re.findall(r"[\w']+", plain(text)))
    return len(said.split()) > 2 and bool(CUT.match(said)) and not A_LETTER.search(said)


# Short words -------------------------------------------------------------------------------------------------------------------------

COURTESY = re.compile(
    r"(?:please|now|then|just|well|so|oh|ah|uh|uhm|um|erm|hmm*|mm+|hey|hi|lal(?: air)?|thanks|thank you(?: very much)?|sorry|por favor|porfa|ahora|"
    r"entonces|a ver|ay|eh|ehm|che|oye|"
    r"(?:muchas )?gracias|perdon|listo|i said(?= (?:stop|wait|no|yes)\b)|(?:te )?dije(?: que)?(?= (?:pares?|para|no|si|basta)\b))(?!\S)")
SHORTLY = (r"(?:(?:for )?(?:just )?(?:a|one)(?: little| quick)? (?:seconds?|sec|moment|minute|bit|while)|(?:un|unos|dos) (?:segundos?|segunditos?|"
           r"momentos?|momentito|minutos?|minutito|poco|"
           r"poquito|rato|ratito))")
IT = r"(?:it|that|this)"
DONT = r"(?:don't|do not|dont)"
MEANT = [(meaning, re.compile(rf"(?:{form})(?!\S)")) for meaning, form in (
    ("", rf"{DONT} (?:hang up|end the call|go(?: yet)?)|no (?:cuelgues|cortes(?: la llamada)?|te vayas)"),
    ("bye", r"(?:good ?)?bye(?: ?bye)?|(?:you can )?(?:hang up|end (?:the |this )?call)|that(?:'s| is|'ll be| will be) all(?: for (?:now|today))?|"
            r"nothing else|see you(?: later| soon| tomorrow)?|"
            r"talk to you (?:later|soon|tomorrow)|good ?night|chau|chao|adios|hasta (?:luego|manana|pronto)|nos vemos|(?:cort|termin|finaliz)\w+ "
            r"(?:la )?llamada|corta|colga|colgar|cuelga|exit|salir|"
            r"eso es todo(?: por (?:hoy|ahora))?|nada mas"),
    ("go on", rf"go on|continue|go ahead|keep (?:going|on)|carry on|resume|proceed|(?:you )?(?:can|may) (?:go on|continue|proceed|resume)|{DONT} "
              rf"(?:stop|wait|pause|cancel)(?: {IT})?|"
              r"(?:segui|sigue|dale) no ?mas|sigue|segui|seguir|continua|continuar|adelante|(?:ya )?(?:podes|puedes) (?:seguir|continuar)|no "
              r"(?:pares|esperes|canceles|frenes)"),
    ("wait", rf"(?:(?:wait|hold on|hang on|pause|stop|give me|espera|para|aguanta|frena|dame) )?{SHORTLY}|wait(?: up)?|hold (?:on|it)|hang on|"
             rf"pause(?: {IT})?|not (?:yet|so fast)|"
             r"esper(?:a|ate|ame)|aguanta|(?:todavia|aun) no|pausa|no tan rapido"),
    ("stop", rf"(?:you can )?stop(?: (?:{IT}|everything|(?:it )?right (?:there|now)|"
             rf"(?:talking|working|typing|writing|drawing|clicking|deleting|sending|closing|opening|moving|searching|doing)(?: {IT})?))?|"
             r"(?:deja|para|basta) de (?!grab|son|reproduc|toc|compart)\w+r(?:l[oa]s?)?(?: (?:eso|esto))?|"
             rf"(?:that's |that is )?enough|cancel(?: (?:{IT}|"
             rf"everything))?|never ?mind|"
             rf"forget (?:about )?{IT}|leave {IT}|quit(?: {IT})?|{DONT} (?:do {IT}|continue|go on|proceed)|abort|halt|be quiet|shut up|estop|par(?:a|"
             rf"e|es)|(?:ya )?basta|alto|"
             r"deten(?:te|ete|elo)|frena|cancela(?:lo| eso| todo)?|deja(?:lo|la| eso)?(?: asi| ahi)?|olvida(?:lo|te)|no importa|no (?:lo |la "
             r")?(?:hagas|sigas)(?: (?:eso|nada))?|corta(?:la|lo)|"
             r"suficiente|callate"),
    ("no", rf"nope|nah|better not|(?:i'd |i would )?rather not|{DONT}|absolutely not|no way|not (?:now|really|today)|never|mejor no|para nada|ni "
           rf"loco|(?:ahora|hoy) no|no (?:lo |la )?quiero|"
           r"no hace falta|de ninguna manera|nunca|no"),
    ("yes", rf"yes|yeah|yep|yup|sure(?: thing)?|of course|do {IT}|please do|go for it|sounds (?:good|great|fine)|that's (?:right|correct)|correct|"
            rf"exactly|uh huh|mhm|mm ?hmm?|absolutely|"
            r"definitely|no problem|si|dale|claro(?: que si)?|por supuesto|obvio|de una|hacelo|hazlo|de acuerdo|correcto|exacto|asi es|como no"),
    # A weaker yes: “okay, no” is a no.
    ("fine", r"ok(?:ay|ey)?|al ?right|all right|fine|that's (?:fine|ok|okay|good)|perfect|bueno|esta bien|vale|perfecto"))]


def meant(text, lang="en"):
    """What a short sentence means while something runs or a question is open: “stop”, “wait”, “go on”, “yes”, “no” or “bye”; "" for all else."""
    said = " ".join(re.sub(r"[^\w' ]+", " ", plain(text)).split())
    if lang == "en":
        said = re.sub(r"\bya\b", "yeah", said)
    rest, found = said, []
    while rest:
        hits = [(hit.end(), meaning) for meaning, form in MEANT if (hit := form.match(rest))]
        size, meaning = max(hits, key=lambda pair: pair[0], default=(0, ""))
        if size:
            found.append(meaning)
        elif polite := COURTESY.match(rest):
            size = polite.end()
        else:
            break
        rest = rest[size:].strip()
    if "" in found:
        return ""
    if not rest:
        for meaning in ("bye", "stop"):
            if meaning in found:
                return meaning
        if now := [meaning for meaning in found if meaning in ("wait", "go on")]:
            return now[-1]                                      # “wait, no, go on”
        return "no" if "no" in found and "yes" not in found else "yes" if found and "no" not in found else ""
    return ""


__all__ = ["NOT_SAVED", "cut", "leaves_unsaved", "meant"]

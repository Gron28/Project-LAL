"""The settings panel under the bar: how LAL Air looks, its voice, and who thinks. Which voices and models there are, and what choosing one does, is
decided in models.py and call.py. Here their entries are only put into the three pages of the panel, with the words around them in both languages;
what draws them (desktop/windows/panel.cs) knows neither.

An entry may tell more than a menu needs: "used", the percent of five hours and of the week that are gone from the plan, and "memory", the gigabytes
that a model takes and those that there are. Without them the ring stays empty.
"""
from __future__ import annotations

import re

from .models import AUTO, NEAR, ONLINE, QUICK, SPEAKS, VOICE, VOICES

WORDS = {                       # what the panel itself says
    "title": ("Settings", "Ajustes"), "look": ("Look", "Aspecto"), "voice": ("Voice", "Voz"), "mind": ("Mind", "Mente"),
    "plain": ("Plain", "Liso"), "metal": ("Metal", "Metal"), "calm": ("Calm", "Tranquilo"), "lively": ("Lively", "Vivo"),
    "crisp": ("Crisp", "Nítido"), "soft": ("Soft", "Suave"), "small": ("Small", "Chico"), "large": ("Large", "Grande"),
    "to": ("{from} to {to}", "De {from} a {to}"),
    "colour": ("Colour", "Color"), "second": ("Second colour", "Segundo color"),
    "colour is": ("{hue} degrees, {strength} percent strong", "{hue} grados, {strength} por ciento de intensidad"),
    "pairs": ("Colour pairs", "Pares de colores"),
    "air": ("Air", "Air"), "mercury": ("Mercury", "Mercurio"), "sea": ("Sea", "Mar"), "violet": ("Violet", "Violeta"), "rose": ("Rose", "Rosa"),
    "leaf": ("Leaf", "Hoja"),
    "language": ("Language", "Idioma"), "where": ("Where it thinks", "Dónde piensa"), "press it": ("Press", "Presionar"),
    "press": ("Press a voice to hear it.", "Tocá una voz para escucharla."),
    "asked": ("One moment …", "Un momento …"),
}
ENDS = {                        # what stands at both ends of a slider for the voice, by its id
    "loud": (("Quiet", "Loud"), ("Bajo", "Fuerte")), "pace": (("Slow", "Fast"), ("Lento", "Rápido")),
    "airy": (("Close", "Airy"), ("Cerca", "Con aire")),
}
LANGUAGES = {"en": "English", "es": "Español"}
PLACES = {"claude": ("Claude", "Claude"), "here": ("Here", "Acá"), "there": ("Other computer", "Otra computadora")}
ABOUT = {"haiku": ("Uses the least of your plan.", "El que menos gasta de tu plan."), "sonnet": ("Quick and clever.", "Rápido e inteligente."),
         "opus": ("The strongest, and uses the most.", "El más fuerte, y el que más gasta.")}
SAYS = {
    "claude": ("Online. It sees pictures of your screen.", "En internet. Ve imágenes de tu pantalla."),
    "here": ("Nothing leaves this computer.", "Nada sale de esta computadora."),
    "there": ("Nothing leaves your two computers.", "Nada sale de tus dos computadoras."),
    "sees": ("Sees your screen.", "Ve tu pantalla."),
    "used": ("{hours} % of 5 hours used, {week} % of the week.", "Usado: {hours} % de 5 horas, {week} % de la semana."),
    "less": ("Less clever than Claude.", "Menos inteligente que Claude."),
    "memory": ("{takes} of {room} GB of memory.", "{takes} de {room} GB de memoria."),
    "blind": ("It cannot see the screen.", "No ve la pantalla."),
    "no voices": ("I could not find the voices. Open this again in a moment.", "No encontré las voces. Abrí esto de nuevo en un momento."),
    "auto": ("Work without asking me", "Trabajar sin preguntarme"),
    "auto more": ("I still ask before I pay, send, publish, delete or install something.",
                  "Igual pregunto antes de pagar, enviar, publicar, borrar o instalar algo."),
}


def words(lang):
    """What the panel can say before it has been told anything else."""
    return {name: pair[lang == "es"] for name, pair in WORDS.items()}


def pages(entries, lang, others=()):
    """The entries of the menu (models.py) as the pages "voice" and "mind". `others`: (language, entries) with the voices of the language that is not
    spoken now."""
    entries = list(entries)
    return {"voice": _voice(entries, lang, others), "mind": _mind(entries, lang)}


def _flip(entry, text=""):
    return {"id": entry["id"], "name": entry["name"], "text": text, "on": entry["on"]}


# The voice -------------------------------------------------------------------------------------------------------------

def _voice(entries, lang, others):
    languages = [{"lang": lang, "name": LANGUAGES[lang], "on": True, "voices": _voices(entries, lang)}]
    if others and others[1]:
        there, found = others
        languages.append({"lang": there, "name": LANGUAGES[there], "on": False, "voices": _voices(found, there, True)})
    languages = [one for one in languages if one["voices"] or one["on"]]
    more = next((entry for entry in entries if entry["id"].partition(" ")[0] == VOICES), None)
    sliders = []
    for entry in entries:
        if entry.get("kind") == "range":
            ends = ENDS.get(entry["id"], ((entry["name"], ""),) * 2)[lang == "es"]
            sliders.append({**{key: entry[key] for key in ("id", "name", "value", "least", "most", "step", "unit")}, "from": ends[0], "to": ends[1]})
    return {"languages": sorted(languages, key=lambda one: one["lang"]), "none": SAYS["no voices"][lang == "es"], "sliders": sliders,
            "flips": [_flip(entry) for entry in entries if entry["id"] == SPEAKS],
            "more": {"id": more["id"], "name": more["name"]} if more else None}


def _voices(entries, lang, other=False):
    """Those that can be chosen, each with a sign for its small round button. In the language that is not spoken now, `what` says that."""
    found, signs = [], set()
    for entry in entries:
        if entry["id"].partition(" ")[0] != VOICE:
            continue
        name, id = entry["name"], entry["id"].partition(" ")[2]
        if id.startswith("better ") and ", " in name:
            name = name.partition(", ")[2]              # “Natural, woman 1”: here all of these are natural
        name = name[:1].upper() + name[1:]
        number = re.search(r"\d+$", name)
        sign = name[:1] + number[0] if number else next((name[:some] for some in (1, 2, 3) if name[:some] not in signs), name[:2])
        signs.add(sign)
        found.append({"what": "voice" if other else "model", "id": f"{lang} {id}" if other else entry["id"], "name": name, "sign": sign,
                      "on": entry["on"]})
    return found


# The mind --------------------------------------------------------------------------------------------------------------

def _mind(entries, lang):
    column, groups = lang == "es", {}
    flips = {entry["id"]: entry for entry in entries if " " not in entry["id"] and entry["id"] and entry.get("kind") != "range"
             and entry["id"] not in (SPEAKS, VOICES)}
    for entry in entries:
        if entry["id"] not in flips and not entry.get("under") and entry.get("kind") != "range" and entry["id"] != SPEAKS:
            groups.setdefault(entry["group"], []).append(entry)
    places = {}
    for group, found in groups.items():
        kind = _place(group, found)
        models = [_model(entry, kind, column) for entry in found if entry["id"]]
        says = [SAYS[kind][column]] if models else [entry["name"] for entry in found]       # or a sentence that says why there is none
        places[kind] = {"kind": kind, "name": PLACES[kind][column], "title": group.partition(":")[0], "text": "\n".join(says), "models": models,
                        "on": any(model["on"] for model in models),
                        "flips": [_flip(entry) for id, entry in flips.items() if id != AUTO and (id == QUICK) == (kind == "claude")]}
    auto = flips.get(AUTO)
    return {"places": [places[kind] for kind in PLACES if kind in places],
            "flips": [{**_flip(auto, SAYS["auto more"][column]), "name": SAYS["auto"][column]}] if auto else []}


def _place(group, found):
    from .speech import SENTENCES
    if group in SENTENCES["models here"] or any(entry["id"].startswith(NEAR) for entry in found):
        return "here"
    return "claude" if group in SENTENCES["models online"] or any(entry["id"].startswith(ONLINE) for entry in found) else "there"


def _model(entry, kind, column):
    from .speech import SENTENCES
    name, says, ring = entry["name"], [], []
    if kind == "claude":
        short = entry["id"].removeprefix(ONLINE)
        says = [f"{ABOUT[short][column]} {SAYS['sees'][column]}" if short in ABOUT else SAYS[kind][column]]
        if used := entry.get("used"):
            ring = [min(100, max(0, part)) for part in used]
            says.append(SAYS["used"][column].format(hours=used[0], week=used[1]))
    else:
        says = [SAYS[kind][column], SAYS["less"][column]]
        raw = entry["id"].removeprefix(NEAR)
        if name in (sentence.format(name=raw) for sentence in SENTENCES["models blind"]):
            name, says[1] = raw, SAYS["blind"][column]
        if memory := entry.get("memory"):
            takes, room = memory
            ring = [min(100, round(100 * takes / room)), 0]
            says[1] += " " + SAYS["memory"][column].format(takes=f"{takes:g}", room=f"{room:g}")
    return {"id": entry["id"], "name": name.removeprefix("Claude ") if kind == "claude" else name, "full": name, "text": "\n".join(says),
            "ring": ring, "on": entry["on"]}

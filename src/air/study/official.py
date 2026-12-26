"""Where the authority itself speaks: laws, public services and guides, found without a search engine.

Most public sites ask programs not to use their search, but offer a list of their pages to them. official.txt holds the useful part of that list for
Argentina (the sitemap of argentina.gob.ar, 24 December 2026): the laws in plain words and the services for citizens. Beside it stand a few laws and
rates that people ask about most, for some countries. A page that has moved since then is simply not found.
"""
from __future__ import annotations

from functools import lru_cache
import math
from pathlib import Path
import re

from ..basics import plain, words
from .document import Document
from .question import LIGHT, SMALL, stem

# (country, what a question is about, title, address). The text of a law comes with every change that was made to it since.
FIRST = [(country, re.compile(rf"\b(?:{form})\b"), title, url) for country, form, title, url in (
    ("ar", r"vacaciones|despid\w+|despido|indemniza\w+|preaviso|aguinaldo|sueldo anual|horas extras?|jornada|licencias? por|renunci\w+|periodo de "
           r"prueba|"
           r"vacation|severance|notice period|fired|dismiss\w+|paid leave",
     "Ley de Contrato de Trabajo 20.744, texto actualizado", "https://servicios.infoleg.gob.ar/infolegInternet/anexos/25000-29999/25552/texact.htm"),
    ("ar", r"garantia|consumidor|devol\w+|arrepent\w+|reclam\w+|compra\w* por internet|refund|warranty|consumer",
     "Ley de Defensa del Consumidor 24.240, texto actualizado", "https://servicios.infoleg.gob.ar/infolegInternet/anexos/0-4999/638/texact.htm"),
    ("ar", r"responsables? inscript\w+|autonom[oa]s?", "Monotributista y autónomo (responsable inscripto)",
     "https://www.argentina.gob.ar/economia/inclusion-financiera/autonomo"),
    ("ar", r"monotribut\w+", "Monotributo", "https://www.argentina.gob.ar/economia/inclusion-financiera/monotributo"),
    ("ar", r"monotribut\w+", "Monotributo: categorías y montos vigentes (ARCA)", "https://www.arca.gob.ar/monotributo/categorias.asp"),
    ("ar", r"monotribut\w+", "Monotributo: qué es (ARCA)", "https://www.arca.gob.ar/monotributo/ayuda/que-es.asp"),
    ("es", r"vacaciones|despid\w+|despido|indemniza\w+|preaviso|jornada|horas extras?|horas extraordinarias|permiso\w*|excedencia|periodo de prueba|"
           r"vacation|holiday\w*|"
           r"notice period|dismiss\w+|paid leave",
     "Estatuto de los Trabajadores, texto consolidado", "https://www.boe.es/buscar/act.php?id=BOE-A-2015-11430"),
    ("us", r"minimum wage|salario minimo", "Minimum wage (U.S. Department of Labor)", "https://www.dol.gov/agencies/whd/minimum-wage"),
    ("us", r"washing machine|washer|front loader|top loader|laundry", "Clothes washers (ENERGY STAR)",
     "https://www.energystar.gov/products/clothes_washers"),
)]
HOME = "https://www.argentina.gob.ar"
# Words that stand in the names of hundreds of these pages.
COMMON = {stem(word) for word in "obtener solicitar tramitar registro nacional argentina servicio programa inscribir certificado ley como que "
                                 "necesito requisitos tramite tramites "
                                 "sacar hacer renovar pedir vigente ministerio publico publica persona personas corresponden cuanto cuantos".split()}


@lru_cache(1)
def _pages():
    """[(path, stems of its name)] and how often each stem occurs."""
    found, front, often = [], "", {}
    for line in Path(__file__).with_name("official.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith("="):
            front = line[1:]
        elif line:
            held = {stem(word) for word in re.split(r"[-/]", line) if word}
            found.append((front + line, held))
            for word in held:
                often[word] = often.get(word, 0) + 1
    return found, often


def argentine(question, most=2):
    """The pages of the Argentine state whose names speak of the same thing."""
    pages, often = _pages()
    small = SMALL["es"] | LIGHT
    wanted = {stem(word) for word in words(question.text) if word not in small and len(word) > 2} - {"argentin"}
    # “monotributista” asks for the pages about the “monotributo” as well.
    kin = {word: {each for each in often if len(word) > 7 and each.startswith(word[:max(7, len(word) - 4)])} | {word} for word in wanted}
    wanted, ranked = set().union(*kin.values()) if kin else set(), []
    for path, held in pages:
        both = wanted & held
        if both - COMMON and len(both) >= 0.3 * len(held):
            worth = sum(math.log(len(pages) / often[word]) * (0.3 if word in COMMON else 1) for word in both)
            # A short name is the page about the thing itself. Of a long one the question should name most.
            ranked.append((worth * (0.5 + 0.5 * len(both) / len(held)) * (1.3 if "/leysimple/" in path else 1.0), path))
    best = sorted(ranked, reverse=True)[:most]
    return [Document("argentina.gob.ar", _title(path), HOME + path, language="es", whole=False, trust=2.0) for worth, path in best
            if worth >= 0.6 * best[0][0]
            and worth > 3]


def _title(path):
    return path.rpartition("/")[2].replace("-", " ").capitalize()


def primary(question):
    """The law or the table itself, when the question is about one that is known here."""
    said = plain(question.text)
    return [Document(re.sub(r"^https?://(?:www\.)?|/.*", "", url), title, url, language="es" if country in ("ar", "es")
                     else "en", whole=False, trust=2.5)
            for country, form, title, url in FIRST if country == (question.country or ("us" if question.options and country == "us" else ""))
            and form.search(said)]


# How much the word of a site counts: public bodies, universities and works of reference more, copies of Wikipedia, shops and forums less.
SURE = re.compile(r"(?:^|\.)(?:gov|gob|gub|gouv|govt|mil|edu)(?:\.[a-z]{2})?$|\.(?:nhs|ac)\.uk$|(?:^|\.)(?:europa\.eu|who\.int|un\.org|unesco\.org|"
                  r"nih\.gov|medlineplus\.gov|boe\.es|"
                  r"nhs\.uk|paho\.org|britannica\.com|mayoclinic\.org|clevelandclinic\.org|cochrane\.org|nature\.com|science\.org|oecd\.org|"
                  r"worldbank\.org|imf\.org|"
                  r"consumerreports\.org|which\.co\.uk|ocu\.org|idae\.es|nasa\.gov|esa\.int|rae\.es|kidshealth\.org|scientificamerican\.com|"
                  r"nationalgeographic\.\w+|"
                  r"bbc\.(?:com|co\.uk)|reuters\.com|apnews\.com|fullfact\.org|snopes\.com|maldita\.es|newtral\.es|chequeado\.com)$")
WEAK = re.compile(r"(?:^|\.)(?:kiddle\.co|wikiwand\.com|alchetron\.com|everybodywiki\.com|wiki2\.org|dbpedia\.org|fandom\.com|answers\.com|"
                  r"blogspot\.\w+|wordpress\.com|"
                  r"medium\.com|tumblr\.com|weebly\.com|wixsite\.com|qwantz\.com|github\.io|substack\.com)$|\b(?:shop|store|tienda|coupons?|casino|"
                  r"slots?|bet)\b|"
                  r"\.(?:shop|store|xyz|top|click)$")


def trust(host):
    host = host.lower()
    return 1.5 if SURE.search(host) else 0.5 if WEAK.search(host) else 1.0

"""Requests plain code can understand completely, so no model is asked. Anything less than a full match is left alone."""
import re

STOP = {"stop", "cancel", "stop it", "halt", "abort", "para", "parar", "detente", "deten", "cancela", "cancelar", "basta", "alto"}
QUOTES = "\"'“”‘’«»"
POLITE = re.compile(r"^(?:please|por favor|sky)[, ]+|[, ]+(?:please|por favor)$", re.I)
OPEN = re.compile(r"(?:open|launch|start|abre|abrir|inicia)\s+(?:the |el |la |los |las )?(.+?)(?: app| application| program)?", re.I)
KEYS = re.compile(r"(?:press|hit|pulsa|presiona)\s+((?:(?:ctrl|control|alt|shift|super)\s*\+\s*)*"
                  r"(?:[a-z0-9]|f\d{1,2}|enter|return|escape|esc|tab|space|delete|backspace|home|end|pageup|pagedown|up|down|left|right))", re.I)
SCROLL = re.compile(r"(?:scroll|desplaza|baja|sube)(?:\s+(up|down|left|right|arriba|abajo|izquierda|derecha))?", re.I)
CLICK = re.compile(rf"(?:click|click on|press|haz clic en|pulsa)\s+[{QUOTES}](.+)[{QUOTES}]", re.I)
GOOGLE = [re.compile(form, re.I) for form in (
    r"(?:do a |make a )?google (?:search )?(?:for |about |on )?(.+)",
    r"(?:search|look|browse) (?:on |in |with |using )?(?:google|the web|the internet|online) (?:for|about) (.+)",
    r"(?:search for|look for|look up|search) (.+?) (?:on|in|with|using) (?:google|the web|the internet)",
    r"(?:search for|look for|look up|search) (.+?) online",
    r"(?:busca|buscar|googlea|googlear) (?:en google |en internet )?(.+?)(?: en google| en internet)?")]
# These ask for more than the page of results, or name a Google program, so they need thought.
MORE = re.compile(r"\b(and|then|y|luego)\b.*\b(tell|give|write|save|make|open|click|summari[sz]e|compare|send|dime|escribe|guarda|abre|haz)\b|"
                  r"^(chrome|docs|drive|maps|sheets|slides|calendar|earth|photos|meet|translate|play)\b", re.I)
WAYS = {"arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right"}


def plain(text):
    text = " ".join(text.split()).strip(" .!¡¿?")
    while (shorter := POLITE.sub("", text).strip(" .!")) != text:
        text = shorter
    return text


def match(text):
    """Returns {"do": stop|open|keys|scroll|click|google, ...} or None."""
    text = plain(text)
    if text.lower() in STOP:
        return {"do": "stop"}
    if found := CLICK.fullmatch(text):
        return {"do": "click", "name": found.group(1)}
    if found := KEYS.fullmatch(text):
        return {"do": "keys", "keys": re.sub(r"\s", "", found.group(1))}
    if found := SCROLL.fullmatch(text):
        verb, way = text.split()[0].lower(), (found.group(1) or "").lower()
        way = WAYS.get(way, way) or {"baja": "down", "sube": "up"}.get(verb)
        return {"do": "scroll", "direction": way} if way else None
    for form in GOOGLE:
        if found := form.fullmatch(text):
            query = found.group(1).strip(QUOTES + " ")
            return None if MORE.search(query) else {"do": "google", "query": query}
    if found := OPEN.fullmatch(text):
        return {"do": "open", "app": found.group(1).strip(QUOTES)}
    return None

"""Which control is meant? Plain code finds it by its name, the way somebody reading the screen would.

Nothing is guessed between two that fit equally well: then both are returned, and somebody else has to decide.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import re
from functools import lru_cache

from .basics import plain, words

# Different words for one thing. The first is how it is compared. Whole names only, so “New” never becomes “Nuevo León”.
SAME = [group.split("|") for group in (
    "ok|okay|accept|aceptar", "cancel|cancelar", "yes|si", "save|guardar", "save as|guardar como", "open|abrir", "close|cerrar",
    "do not save|no guardar|close without saving|cerrar sin guardar", "delete|remove|eliminar|borrar|quitar|suprimir", "search|find|buscar|busqueda", "next|siguiente",
    "back|atras|volver|previous|anterior", "forward|adelante", "file|archivo", "edit|editar|edicion", "view|ver|vista", "help|ayuda",
    "tools|herramientas",
    "insert|insertar", "format|formato", "window|ventana", "new|nuevo|nueva", "send|enviar", "reply|responder", "reply all|reply to all|responder a todos",
    "new mail|new message|new email|compose|correo nuevo|nuevo correo|mensaje nuevo|nuevo mensaje|redactar",
    "accept all|accept all cookies|aceptar todo|aceptar todas|aceptar todas las cookies",
    "reject all|reject all cookies|rechazar todo|rechazar todas|rechazar todas las cookies", "mute|silenciar", "like|me gusta",
    "download|descargar",
    "upload|subir|cargar",
    "print|imprimir", "copy|copiar", "paste|pegar", "cut|cortar", "undo|deshacer", "redo|rehacer", "bold|negrita", "italic|cursiva",
    "underline|subrayado|subrayar", "settings|preferences|options|configuracion|ajustes|preferencias|opciones",
    "sign in|log in|iniciar sesion|acceder",
    "sign out|log out|cerrar sesion", "play|reproducir", "pause|pausa|pausar", "stop|detener", "refresh|reload|actualizar|recargar", "home|inicio",
    "more|mas", "apply|aplicar", "finish|finalizar|terminar", "continue|continuar", "add|agregar|anadir", "rename|cambiar nombre|renombrar",
    "display|pantalla", "sound|sonido", "volume|volumen", "dark mode|modo oscuro|dark theme|tema oscuro", "maximize|maximizar", "minimize|minimizar",
    "address and search bar|address bar|search or enter address|search with google or enter address|barra de direcciones|url|direccion",
    "file name|filename|nombre de archivo|nombre", "subject|asunto", "to|para", "password|contrasena|clave", "user name|username|usuario",
    "select all|seleccionar todo", "new tab|nueva pestana", "share|compartir", "attach|adjuntar", "exit|quit|salir", "account|cuenta",
    "accounts|cuentas", "profile|perfil",
    "inbox|bandeja de entrada|recibidos", "sent|enviados", "drafts|borradores", "trash|bin|recycle bin|papelera|papelera de reciclaje",
    "cart|basket|carrito",
    "add to cart|add to basket|agregar al carrito|anadir al carrito", "buy now|comprar ahora", "zoom in|acercar", "zoom out|alejar",
    "full screen|fullscreen|pantalla completa",
    "downloads|descargas", "documents|documentos", "pictures|imagenes", "photos|fotos", "music|musica", "desktop|escritorio", "messages|mensajes",
    "notes|notas",
    # Pages and switches of the settings.
    "wi-fi|wifi|wi fi|wlan", "network|network & internet|network and internet|red|red e internet", "privacy|privacidad",
    "notifications|notificaciones", "battery|bateria",
    "language|idioma", "keyboard|teclado", "mouse|raton", "printers|impresoras", "brightness|brillo", "night light|luz nocturna",
    "airplane mode|flight mode|modo avion",
    "text size|font size|tamano del texto|tamano de texto|tamano de letra|tamano de la letra", "background|wallpaper|fondo|fondo de pantalla",
    "storage|almacenamiento",
    # Programs, by the names that people have for them.
    "calculator|calculadora", "notepad|bloc de notas|block de notas|blog de notas|text editor|editor de texto", "mail|email|e-mail|correo|correo electronico",
    "browser|web browser|navegador|internet",
    "camera|camara", "clock|reloj", "calendar|calendario", "task manager|administrador de tareas",
    "file explorer|file manager|files|explorador de archivos|archivos|mis archivos",
    "visual studio code|vs code|vscode", "whatsapp|whats app|wasap|guasap|wpp|wsp", "powerpoint|power point|ppt", "microsoft teams|teams|ms teams",
    # Signs and numbers, as calculators call them.
    "+|plus|mas|add|sumar", "-|−|–|minus|menos|subtract|restar", "*|×|x|times|por|multiply|multiply by|multiplicar|multiplicar por",
    "/|÷|divide|divide by|divided by|dividir|dividir por|entre", "=|equals|equal|es igual a|igual|igual a", "%|percent|porcentaje",
    ".|,|point|decimal separator|punto|coma|separador decimal",
    "√|square root|raiz cuadrada", "0|zero|cero", "1|one|uno", "2|two|dos", "3|three|tres", "4|four|cuatro", "5|five|cinco", "6|six|seis",
    "7|seven|siete", "8|eight|ocho", "9|nine|nueve", "(|open parenthesis|left parenthesis|abrir parentesis|parentesis de apertura",
    ")|close parenthesis|right parenthesis|cerrar parentesis|parentesis de cierre", "clear|c|borrar todo", "clear entry|ce|borrar entrada",
    # Shapes, drawing tools and colours.
    "circle|circulo", "oval|ellipse|ovalo|elipse", "square|cuadrado", "rectangle|rectangulo", "triangle|triangulo", "line|straight line|linea|linea "
                                                                                                                    "recta", "curve|curva",
    "arrow|right arrow|flecha|flecha derecha|flecha a la derecha", "star|five-point star|5-point star|estrella|estrella de cinco puntas|estrella de "
                                                                   "5 puntas", "heart|corazon",
    "diamond|rhombus|rombo", "polygon|poligono", "shapes|shape|formas|forma", "pencil|lapiz", "pen|lapicera|pluma", "brush|brushes|paintbrush|paint "
                                                                                                                    "brush|pincel|pinceles",
    "freehand|free draw|mano alzada", "marker|marcador", "eraser|rubber|goma|goma de borrar|borrador",
    "fill|fill with color|bucket|bucket fill|paint bucket|flood fill|relleno|rellenar|rellenar con color|balde|bote de pintura|cubo de pintura",
    "color picker|colour picker|eyedropper|pick color|pipette|selector de color|cuentagotas|gotero", "magnifier|magnifying glass|lupa",
    "text|texto", "layers|capas", "crop|recortar",
    "color|colour|colors|colours|colores", "red|rojo", "blue|azul", "green|verde", "yellow|amarillo", "orange|naranja|anaranjado", "purple|violet|"
                                                                                                                                   "purpura|violeta|"
                                                                                                                                   "morado",
    "pink|rose|rosa|rosado", "brown|marron", "black|negro", "white|blanco", "gray|grey|gris")]
MEANS = {}
for group in SAME:
    for name in group:
        MEANS.setdefault(name, set()).add(group[0])
COLOURS = {"red", "blue", "green", "yellow", "orange", "purple", "pink", "brown", "black", "white", "gray"}
# Not the same, but what somebody means when the exact one is not there: in Paint a circle is drawn with “Oval”.
RELATED = [set(group.split("|")) for group in ("circle|oval", "square|rectangle", "pencil|pen|brush|freehand|marker")]
# What belongs together. For something that is not there, its neighbours and the menu that holds them are worth naming, more than what is spelled
# alike.
FAMILIES = [set(group.split("|")) for group in (
    "circle|oval|square|rectangle|rounded rectangle|triangle|line|curve|arrow|star|heart|diamond|polygon|pentagon|hexagon|shapes",
    "pencil|pen|brush|freehand|marker|eraser|fill|color picker|magnifier|text|crop|airbrush|spray|tools|select",
    "color|red|blue|green|yellow|orange|purple|pink|brown|black|white|gray|edit colors",
    "save|save as|export|download|print|share", "delete|clear|trash|cut",
    "close|exit|cancel", "ok|yes|apply|next|continue|finish|submit|done",
    "sign in|sign out|account|profile|user name|password", "sound|volume|speakers|microphone|mute",
    "display|brightness|dark mode|night light|text size|background|resolution|personalization|themes", "network|wi-fi|bluetooth|airplane mode|"
                                                                                                       "ethernet|vpn|mobile hotspot",
    "new|open|add|insert|create", "settings|tools|more", "undo|redo|back", "bold|italic|underline|font|font size|text size", "search|find|filter")]

SHORTCUT = re.compile(r"(?:\t|\s{2,}|\s+\(|\s+)(?:(?:ctrl|alt|shift|mayus|win|super|cmd|strg)\s*\+\s*)+\S+\)?$", re.I)
HOLDERS = {"shapes", "tools", "color", "more"}      # the rest of a family is often behind these
KIND_WORD = re.compile(r"\s+(?:tool|shape|button|boton|tab|pestana|link|enlace|menu|field|campo|box|checkbox|casilla|icon|icono|option|opcion|switch|"
                       r"item|entry|"
                       r"bar|barra|list|lista)$|^(?:herramienta|forma) (?:del? )?")
PAINTED = re.compile(r"(?:colou?r (?:del? )?)?(\w+)(?: colou?r)?")
SMALL = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "el", "la", "los", "las", "de", "del", "en", "y", "un", "una", "al", "para", "my",
         "mi"}

# Words that tell no control from another. When any other word is missing in a name, something else is meant: “Shape fill” is not “Fill”.
IDLE = SMALL | set("button tab icon menu link field box option switch item entry bar list tool app application program page section window panel "
                   "dialog screen setting settings mode "
                   "file document message mail email this that here now thing one boton pestana icono enlace campo casilla opcion barra lista "
                   "herramienta aplicacion programa pagina "
                   "seccion ventana panel pantalla ajuste ajustes configuracion modo archivo documento mensaje correo esto eso este esta aqui aca "
                   "cosa".split())


@lru_cache(maxsize=4096)
def normal(text):
    """A name as it is compared: no shortcut, no trailing dots or colon, no underscore marks, and one way to write “do not”, “email” and “Wi-Fi”."""
    text = SHORTCUT.sub("", str(text).strip())
    text = re.sub(r"\bwi ?fi\b", "wi-fi", re.sub(r"\be-mail\b", "email", re.sub(r"\b(do|does|is|are|has)n['’]t\b", r"\1 not", plain(text))))
    return re.sub(r"\s*(?:\.\.\.|…|:|\*)+$", "", text).strip() or text


def kin(name):
    """The words under which a name is compared with others: “Círculo”, “circle shape” and “circle” are one."""
    whole = MEANS.get(normal(name), set())          # “address bar”
    short = KIND_WORD.sub("", normal(name))
    if (painted := PAINTED.fullmatch(short)) and MEANS.get(painted[1], set()) & COLOURS:
        short = painted[1]          # “color violeta”
    return whole | MEANS.get(short, {short})


def likeness(wanted, name, place=None):
    """How well a name fits what was said, from 0 to 1. Different numbers never fit: “Chapter 1” is not “Chapter 2”.

    `place` is given for controls. There a word that was said and is missing in the name counts, unless it stands in the place or tells nothing apart.
    """
    a, b = normal(wanted), normal(name)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if KIND_WORD.sub("", a) == KIND_WORD.sub("", b):
        return 0.97
    kin_a, kin_b = kin(a), kin(b)
    if MEANS.get(a, {a}) & MEANS.get(b, {b}):
        return 0.95
    if kin_a & kin_b:
        return 0.92                 # “C” is “Clear” rather than “Clear entry”
    have, said = words(b), words(a)
    if not have or not said:
        return 0.0
    if re.findall(r"\d+", a) and not set(re.findall(r"\d+", a)) <= set(re.findall(r"\d+", b)):
        return 0.0
    content = [w for w in said if w not in SMALL] or said
    if b.startswith(a) and not b[len(a)].isalnum():
        # “Report” is rather “Report.docx” than “Report final.docx”, and “Tom” rather “Tom: See you” than “Tom Berg: See you”.
        return 0.6 if len(a) < 3 else 0.91 if re.match(r"\.\w{1,5}$|,|:|\s+[-–—|]\s", b[len(a):]) else 0.88
    if len(content) > 1 or len(content[0]) > 2:
        if all(w in have for w in content):
            # “Save” is in “Save all my settings for later”, but hardly what is meant.
            return 0.8 - 0.02 * min(10, len(have) - len(content))
        # Every word of the name was said, small ones too: “Sign up” is not “Sign in”.
        idle = set() if place is None else IDLE | set(words(place))
        if all(w in said for w in have) and len([w for w in have if w not in SMALL] or have) * 2 >= len(content) and (
                place is None or set(said) - set(have) <= idle):
            return 0.72
        things = [set(names) & IDLE - SMALL for names in (said, have)]
        if idle and kin_b & kin(" ".join(w for w in content if w not in idle)) and (not all(things) or things[0] & things[1]):
            return 0.72             # “enviar mensaje” is “Send”, but “Close window” is not “Close tab”
    if a.replace(" ", "") == b.replace(" ", "") or len(said) == len(have) and all(x == y or typo(x, y) for x, y in zip(said, have)):
        return 0.7
    if any(kin_a & group and kin_b & group for group in RELATED):
        return 0.72 + 0.06 * SequenceMatcher(None, a, b).ratio()        # “pen” is rather “Pencil” than “Brush”
    return 0.0


def typo(x, y):
    """One slip in a word. A wrong letter in a short word is mostly another word: “Print” and “Point”, “Marta” and “Carla”. So is a word with
    something before or behind it: “Undelete” and “Delete”, “Larger” and “Large”."""
    short, long = sorted((x, y), key=len)
    if len(short) < 5 or re.search(r"\d", x + y) or long.endswith(short) and long != short or long.startswith(short) and long[len(short):] not in ("", "s", "es"):
        return False
    return slips(x, y) <= max(len(x), len(y)) // 8 + (len(x) != len(y) or sorted(x) == sorted(y))


def slips(a, b):
    """Typing mistakes between two words: letters missing, added, wrong or swapped."""
    before, row = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        before, last, row = row, before, [i]
        for j, y in enumerate(b, 1):
            cost = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (x != y))
            if last and i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, last[j - 2] + 1)
            row.append(cost)
    return row[-1]


def names_near(wanted, names, limit=5):
    """The names that come closest to what was said, best first, each once: in meaning, then in letters."""
    said, family = set(words(wanted)) - SMALL, [group for group in FAMILIES if kin(wanted) & group]
    rated = {}
    for name in names:
        if name and name not in rated:
            shared = len(said & set(words(name)))
            alike = SequenceMatcher(None, normal(wanted), normal(name)[:80]).ratio()
            holds = 0.1 * bool(kin(name) & HOLDERS)
            rated[name] = max(alike if alike > 0.6 else 0, *(0.7 + alike / 10 + holds for group in family if kin(name) & group), 0) + 0.5 * shared
    return [name for name, value in sorted(rated.items(), key=lambda item: -item[1]) if value > 0.45][:limit]


def program_window(name, windows):
    """A window that belongs to this program. Its name inside a longer title is not enough: “Word of the day” is not Word."""
    for window in windows:
        end = re.split(r"\s+[-–—|]\s+", window.title)[-1]
        if max(likeness(name, window.app), likeness(name, window.title), likeness(name, end)) >= 0.95:
            return window
    return None


def app_named(name, apps):
    """The program that is meant, and the names of others that fit as well or come close."""
    said = normal(re.sub(r"\s+(?:app|application|program|aplicacion|programa)$", "", plain(name)))
    rated = []
    for app in apps:
        own = likeness(said, app.name)
        if own < 0.7 and " " not in said and (len(said) > 3 and any(word.startswith(said) for word in words(app.name)) or len(said) > 5
                                              and slips(said, plain(app.name)) < 2):
            own = 0.7           # “calc”, “spotifi”
        # “calculadora” finds “Calculator”, “web browser” finds Firefox: a helper lists such words as hints.
        hint = max((likeness(said, part) for part in re.split(r"[,;|]", app.hint)), default=0) if app.hint else 0
        score = max(own, 0.9 * hint)
        if score >= 0.65:
            rated.append((score, -len(app.name), app))
    if not rated:
        return None, names_near(name, [a.name for a in apps])
    rated.sort(key=lambda item: item[:2], reverse=True)
    best = [app for score, _, app in rated if rated[0][0] - score < 0.02]
    if len(best) > 1 and rated[0][0] < 0.95 and len({normal(a.name) for a in best}) > 1:
        return None, [a.name for a in best][:6]
    return best[0], [a.name for _, _, a in rated[1:5]]


# Words that stand in many names of programs and in many requests, and say nothing about either.
COMMON = SMALL | set("open new app application program computer pc windows microsoft google help start play get set make write find show use with "
                     "from this that turn it is me "
                     "please abrir nuevo nueva programa aplicacion computadora ayuda con por favor quiero".split())

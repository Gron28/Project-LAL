"""Whether what the model wants to press and what lies there are two different things.

The model names what it presses, and Windows says which control lies at the place (Brake._named asks both). A miss of a few pixels presses “Delete”
instead of “Reply”, and only the names tell it before it happens. But programs call things in odd ways: with a hint instead of the words, in another
language, with the shortcut, the count and the whole row in it, or not at all. So only a clear mismatch counts, and there are two kinds of it:
the wanted name stands on something else in the same window, or both names are words for a deed, and for two different ones. Whatever is only strange
is nobody's business.
"""
from __future__ import annotations

from difflib import SequenceMatcher
import re

from ..basics import PRESSABLE, WRITABLE, plain, words
from ..guard import _label

FIELDS = ("password", *(role for role in WRITABLE if role not in ("cell", "document", "terminal")))
ENTRIES = ("list item", "tree item", "cell", "tab")         # they often have things in them that the program does not tell of: a bin, a cross
# A text or a picture is never held back: a press on it does no harm, and in web pages it often stands on the thing that is meant.
HOLDS = tuple(role for role in (*PRESSABLE, *FIELDS) if role != "image")
LONGEST = 5             # words: what is longer describes a thing and does not name it
TALLEST = 100           # pixels: what is higher holds other things, such as the card of a shop

# Words that say only what kind of thing it is, or nothing.
KIND = set("""button btn icon sign link tab menu item entry option field box text input checkbox check radio list row cell key toolbar bar dropdown
    combo combobox the a an this that to of for in on at by with and or first your my now please
    boton icono signo enlace vinculo pestana elemento entrada opcion campo cuadro casilla texto lista fila celda tecla barra desplegable
    el la los las un una este esta de del en con para y o al tu mi su ahora""".split())
# Words for deeds, English and Spanish. A line is one family: its parts, between “|”, are so close that programs and people mix them up, and the
# words of one part are the same thing.
FAMILIES = """
save guardar guarda grabar | download descargar | export exportar | keep conservar mantener
cancel cancelar cancela | close cerrar cierra x exit salir quit | dismiss descartar | no | back atras volver | abort abortar | skip omitir saltar
delete borrar borra eliminar elimina suprimir | remove quitar quita | trash bin papelera basura | clear limpiar vaciar | discard descartar | erase
open abrir abre | browse examinar explorar | choose select elegir seleccionar | run ejecutar | launch start iniciar | upload subir | load cargar
ok okay aceptar acepta accept | yes si | confirm confirmar | apply aplicar | done listo finish finalizar terminar | next siguiente | continue \
continuar seguir | agree | proceed | got | start begin iniciar comenzar empezar | submit | allow permitir
back atras volver | previous prev anterior | return regresar | undo
forward adelante reenviar | next siguiente
send enviar envia mandar | submit | post publish publicar | share compartir
share compartir | copy | invite invitar | send
search buscar busca busqueda | find encontrar | filter filtrar filtro | go ir
settings configuracion ajustes | preferences preferencias | options opciones | configure configurar | customize personalizar | menu | more mas | \
tools herramientas
new nuevo nueva | create crear | add agregar anadir | compose redactar | insert insertar | plus mas | write escribir
edit editar edicion | rename renombrar | modify modificar change cambiar | write escribir
view ver vista | show mostrar | preview | details detalles | open abrir
help ayuda | about acerca | support soporte
file archivo fichero
copy copiar copia | duplicate duplicar
paste pegar
cut cortar | trim recortar crop
undo deshacer | back
redo rehacer
print imprimir
play reproducir | pause pausa pausar | resume reanudar | stop detener parar | run | start
mute silenciar | unmute | sound sonido volume volumen
minimize minimise minimizar
maximize maximise maximizar | restore restaurar
refresh actualizar | reload recargar | update | sync sincronizar | retry reintentar | restart reiniciar
login ingresar entrar acceder
logout | exit salir
reply responder | answer contestar
archive archivar
pay pagar | buy comprar | checkout | order pedir | purchase | subscribe suscribirse
home inicio | start
0 zero cero
1 one uno
2 two dos
3 three tres
4 four cuatro
5 five cinco
6 six seis
7 seven siete
8 eight ocho
9 nine nueve
plus mas sumar suma | add
minus menos restar resta | subtract
multiply times multiplicar por x
divide dividir entre
equals equal igual result
bold negrita
italic cursiva
underline subrayado subrayar"""
MEANING = {}            # word: {(its family, its part of it)}
for _family, _line in enumerate(FAMILIES.strip().split("\n")):
    for _part, _names in enumerate(_line.split("|")):
        for _name in _names.split():
            MEANING.setdefault(_name, set()).add((_family, _part))
NUMBERS = {word for line in FAMILIES.split("\n") if line[:1].isdigit() for word in line.split()}
# “Reply” and “Reply all”, “Save” and “Save as”: with one of these in it the same words are another deed.
TURNS = {"all", "everyone", "everybody", "as", "never", "without", "todo", "todos", "todas", "como", "sin", "nunca", "don", "dont", "not", "no"}
DENIES = re.compile(r"(?:don'?t|do not|never|not|no|without|sin|nunca)\s+(?=\w)")
TOGETHER = (("(?:sign|log) (?:in|on)|iniciar sesion", "login"), ("(?:sign|log) (?:out|off)|cerrar sesion", "logout"))
TECHNICAL = re.compile(r"\S*(?:[a-z][A-Z]|_|\\|::|\w\.\w)\S*|[0-9A-Fa-f-]{12,}|[A-Za-z]{4,}\d+")       # btnSave, tool_strip, ToolBar.Item, Button3


def named(text):
    """The words of a name that say what the thing is or does."""
    text = _label(text)
    for apart, one in TOGETHER:
        text = re.sub(rf"\b(?:{apart})\b", one, text)
    found = words(text)
    return [word for word in found if word not in KIND] or found


def wants(target):
    """The words of what the model says that it presses. With a name in quotation marks it is that one: the “Save” button of the dialog."""
    marked = re.search(r"[“\"‘«]([^”\"’»]*\w[^”\"’»]*)[”\"’»]|(?<!\w)'([^']*\w[^']*)'(?!\w)", target)
    return named((marked[1] or marked[2]) if marked else target)


def families(found):
    """The deeds that these words name. A number is one only when it stands alone: “5” on a calculator, and not “the three dots”."""
    return {family for word in found if len(found) == 1 or word not in NUMBERS for family, _ in MEANING.get(word, ())}


def like(one, other):
    """Two words that are the same one: in another form, cut off, or written a little differently."""
    if one == other or min(len(one), len(other)) >= 3 and (one.startswith(other) or other.startswith(one)):
        return True
    return min(len(one), len(other)) >= 4 and SequenceMatcher(None, one, other).ratio() >= 0.75


def same(wanted, name):
    """The same name, or the same single word in the other language or as a number: “9” is “Nine”."""
    return name == wanted or len(name) == len(wanted) == 1 and bool(MEANING.get(name[0], set()) & MEANING.get(wanted[0], set()))


def alike(wanted, found):
    return any(like(one, other) for one in wanted for other in found)


def denied(one, other):
    """Whether one of two names is the other one with a “don't” before it."""
    return any(DENIES.match(a) and named(DENIES.sub("", a, count=1)) == named(b) for a, b in ((one, other), (other, one)))


def strange(target, element):
    """Whether it is worth a closer look: a name on both sides, and not the same one. This is all that nearly every press costs."""
    if not element or element.role not in HOLDS or element.box[3] > TALLEST:
        return False
    wanted, name = wants(target), element.name.strip()
    if not wanted or not words(name) or element.role in ("button", "menu", "menu item") and TECHNICAL.fullmatch(name):
        return False
    found = named(name)
    turned = bool(TURNS & (set(wanted) ^ set(found)))
    if set(wanted) <= set(words(f"{name} {element.value}")) or set(found) <= set(wanted):
        return turned                   # “Reply” for “Reply to Anna” is only shorter. “Reply” for “Reply all” is something else
    if name.endswith(("…", "...")) and " ".join(wanted).startswith(" ".join(found)):
        return False                    # cut off
    return turned or not MEANING.get(wanted[0], set()) & MEANING.get(found[0], set())       # “Guardar” is “Save” for a model that thinks in English


def other(target, element, at, around=()):
    """None when nothing clearly speaks against this press. Else the control that carries the wanted name, or False when none is known.
    `around`: what the window tells."""
    if not strange(target, element):
        return None
    wanted, found = wants(target), named(element.name)
    # What the program tells may be the frame around the thing itself, or lie under it.
    near = [e for e in around if e.key != element.key and e.role in (*HOLDS, "text", "image") and (_holds(e.box, at) or _within(e.box, element.box))]
    if any(alike(wanted, named(e.name)) for e in near):
        return None
    entry, field = element.role in ENTRIES, element.role in FIELDS
    for e in around:
        # What was wanted may be a bin in the row, or the words beside the field, and the program tells only of the row and the field.
        if e.key == element.key or e in near or e.role not in HOLDS or entry and e.role != element.role or field and e.role not in FIELDS:
            continue
        name = named(e.name)
        if same(wanted, name) or entry and not alike(wanted, found) and name[:len(wanted)] == wanted:
            return e
    if entry or field or max(len(wanted), len(found)) > LONGEST:
        return None
    if denied(plain(target), plain(element.name)):
        return False
    if wanted[1:] == found[1:]:         # “Save” and “Cancel”, “Edit note” and “Delete note”: the first word is the deed
        wanted, found = wanted[:1], found[:1]
    if not all(word in MEANING for word in wanted + found):
        return None                     # “Continue as guest” may well be “Comprar como invitado”
    ours, theirs = families(wanted), families(found)
    return False if ours and theirs and not ours & theirs and not alike(wanted, found) else None


def _holds(box, at):
    return box[0] <= at[0] < box[0] + box[2] and box[1] <= at[1] < box[1] + box[3]


def _within(box, outer):
    return box[0] >= outer[0] and box[1] >= outer[1] and box[0] + box[2] <= outer[0] + outer[2] and box[1] + box[3] <= outer[1] + outer[3]

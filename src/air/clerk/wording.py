"""What the owner reads: the sentences of the clerk in English and Spanish, and files, sizes and dates in words."""
from __future__ import annotations

from datetime import datetime
import os
import time

from ..basics import quoted
from ..brain import Stopped
from . import disk
from .disk import UNIT
from .kinds import KINDS
from .orders import MESES, MONTHS

TEXTS = {
    "bin": ("Emptying the recycle bin deletes for good, and nothing here does that. You can do it on the desktop: right-click the bin.",
            "Vaciar la papelera borra para siempre, y eso acá no se hace. Podés hacerlo en el escritorio: clic derecho en la papelera."),
    # Places
    "no folder": ("I found no folder called {name}.", "No encontré ninguna carpeta llamada {name}."),
    "no file": ("I found nothing called {name} in {where}.", "No encontré nada llamado {name} en {where}."),
    "usual": ("your usual folders", "tus carpetas habituales"), "and": ("and", "y"),
    "system": ("{name} belongs to the system or holds everything you have. I change nothing there as a whole. Name one folder or certain files "
               "in it.",
               "{name} es del sistema o contiene todo lo tuyo. Ahí no cambio nada en conjunto. Decime una carpeta o archivos puntuales."),
    "own folder": ("{name} is one of the folders the system needs. I leave it where it is.",
                   "{name} es una de las carpetas que el sistema necesita. La dejo donde está."),
    "looking": ("Looking through {name} … {count}", "Reviso {name} … {count}"),
    "comparing": ("Comparing files … {n} of {all}", "Comparo archivos … {n} de {all}"),
    "reading": ("Reading files … {n} of {all}", "Leo archivos … {n} de {all}"),
    "working": ("{n} of {all} …", "{n} de {all} …"),
    # Answers
    "none": ("There are no {what} in {where}.", "No hay {what} en {where}."),
    "count": ("There are {what} in {where} ({size}).", "Hay {what} en {where} ({size})."),
    "list": ("{what} in {where} ({size}):", "{what} en {where} ({size}):"),
    "and more": ("… and {more} more.", "… y {more} más."),
    "software": ("I left out {count} with programs or software projects.", "Dejé afuera {count} con programas o proyectos de software."),
    "closed": ("I could not look into {count}.", "No pude mirar dentro de {count}."),
    "cloud": ("{count} only in the cloud: I did not download what is not on this computer.",
              "{count} solo en la nube: no descargué lo que no está en esta computadora."),
    "unread": ("I could not read the text of {count}.", "No pude leer el texto de {count}."),
    "journal": ("I could not note down all of it, so “undo” may not take back everything.",
                "No pude anotar todo, así que “deshacer” quizás no revierta todo."),
    # Questions
    "ask move": ("Move {what} {to}?", "¿Muevo {what} {to}?"), "ask copy": ("Copy {what} {to}?", "¿Copio {what} {to}?"),
    "ask rename": ("Rename {what} in {where}?", "¿Cambio el nombre de {what} en {where}?"),
    "ask delete": ("Put {what} into the recycle bin?", "¿Mando a la papelera {what}?"),
    "ask zip": ("Pack {what} {to}?", "¿Comprimo {what} {to}?"), "ask unzip": ("Unpack {what} {to}?", "¿Descomprimo {what} {to}?"),
    "to folder": ("into {name}", "a {name}"), "to new": ("into the new folder {name}", "a la carpeta nueva {name}"),
    "to file": ("into {name}", "en {name}"),
    "from": ("From: {path}", "De: {path}"), "goes to": ("To: {path}", "A: {path}"),
    "project": ("Attention: this is a software project. It may stop working.", "Atención: es un proyecto de software. Puede dejar de funcionar."),
    # What was done
    "made": ("Made the folder {name}: {path}", "Creé la carpeta {name}: {path}"),
    "made already": ("The folder {name} was there already: {path}", "La carpeta {name} ya existía: {path}"),
    "did move": ("Moved {what} {to}.", "Moví {what} {to}."), "did copy": ("Copied {what} {to}.", "Copié {what} {to}."),
    "did rename": ("Renamed {what} in {where}.", "Cambié el nombre de {what} en {where}."),
    "did rename, one": ("{old} is called {new} now.", "{old} ahora se llama {new}."),
    "did delete": ("Put {what} into the recycle bin.", "Mandé a la papelera {what}."),
    "did zip": ("Packed {what} into {name} ({size}): {path}", "Comprimí {what} en {name} ({size}): {path}"),
    "did unzip": ("Unpacked {what} into {path} ({count}).", "Descomprimí {what} en {path} ({count})."),
    "numbered": ("The name was taken there, so I added a number: {names}.", "El nombre estaba ocupado ahí, así que agregué un número: {names}."),
    "did nothing": ("Nothing was changed.", "No cambié nada."),
    "undo hint": ("“undo” takes it back.", "“deshacer” lo revierte."),
    "nothing to do": ("There is nothing to do: {why}", "No hay nada para hacer: {why}"),
    "are there": ("they are there already.", "ya están ahí."), "so called": ("they are called like that already.", "ya se llaman así."),
    "in itself": ("{name} cannot go into itself.", "{name} no puede ir dentro de sí misma."),
    "no room": ("There is not enough room on {name}: {need} are needed and {free} are free.",
                "No hay lugar en {name}: hacen falta {need} y quedan {free}."),
    "bad name": ("{name} cannot be a name: {why}.", "{name} no puede ser un nombre: {why}."),
    "bad signs": ("the signs {signs} are not allowed", "los signos {signs} no están permitidos"),
    "reserved": ("the system uses it itself", "lo usa el propio sistema"),
    "only zip": ("I can only unpack zip files, and {name} is none.", "Solo puedo descomprimir archivos zip, y {name} no lo es."),
    "locked zip": ("{name} is protected with a password.", "{name} está protegido con una contraseña."),
    "broken zip": ("{name} is damaged and cannot be unpacked.", "{name} está dañado y no se puede descomprimir."),
    # Taking back
    "no undo": ("There is no change of files left that I could take back.", "No queda ningún cambio de archivos que pueda deshacer."),
    "undone": ("Taken back: {what}.", "Deshecho: {what}."),
    "undone partly": ("Taken back in part: {what}.", "Deshecho en parte: {what}."),
    "undone nothing": ("I could not take it back.", "No lo pude deshacer."),
    "back": ("{count} are where they were", "{count} volvieron a su lugar"), "back, one": ("{count} is where it was", "{count} volvió a su lugar"),
    "gone again": ("{count} that I had made are gone", "quité {count} que había creado"),
    "gone again, one": ("{count} that I had made is gone", "quité {count} que había creado"),
    "changed since": ("{count} changed since then, so I left them as they are.", "{count} cambiaron desde entonces, así que los dejé como están."),
    "changed since, one": ("{count} changed since then, so I left it as it is.", "{count} cambió desde entonces, así que lo dejé como está."),
    "when stopped": ("Stopped. {done}", "Detenido. {done}"),
}
# Why something could not be done: (for one, for several) in both languages.
WHY = {"open": (("it is open in another program", "they are open in another program"),
                ("está abierto en otro programa", "están abiertos en otro programa")),
       "denied": (("the system does not allow it", "the system does not allow it"), ("el sistema no lo permite", "el sistema no lo permite")),
       "gone": (("it is no longer there", "they are no longer there"), ("ya no está", "ya no están")),
       "full": (("the disk is full", "the disk is full"), ("el disco está lleno", "el disco está lleno")),
       "bin": (("there is no recycle bin for it, so it would be gone for good", "there is no recycle bin for them, so they would be gone for good"),
               ("ahí no hay papelera, así que se borraría para siempre", "ahí no hay papelera, así que se borrarían para siempre")),
       "name": (("its name is too long or not allowed there", "their names are too long or not allowed there"),
                ("su nombre es demasiado largo o no está permitido ahí", "sus nombres son demasiado largos o no están permitidos ahí")),
       "taken": (("there is another file with this name now", "there are other files with these names now"),
                 ("ahora hay otro archivo con ese nombre", "ahora hay otros archivos con esos nombres")),
       "cloud": (("it is only in the cloud", "they are only in the cloud"), ("está solo en la nube", "están solo en la nube")),
       "link": (("it is or holds a link to files in another place", "they are or hold links to files in another place"),
                ("es o contiene un enlace a archivos de otro lugar", "son o contienen enlaces a archivos de otro lugar")),
       "changed": (("it changed in between", "they changed in between"), ("cambió mientras tanto", "cambiaron mientras tanto"))}
FAILED = {"move": ("{count} could not be moved: {why}.", "{count} no se {pudo} mover: {why}."),
          "copy": ("{count} could not be copied: {why}.", "{count} no se {pudo} copiar: {why}."),
          "rename": ("{count} could not be renamed: {why}.", "{count} no se {pudo} renombrar: {why}."),
          "delete": ("{count} could not be deleted: {why}.", "{count} no se {pudo} borrar: {why}."),
          "make": ("{count} could not be made: {why}.", "{count} no se {pudo} crear: {why}."),
          "zip": ("{count} could not be packed: {why}.", "{count} no se {pudo} comprimir: {why}."),
          "unzip": ("{count} could not be unpacked: {why}.", "{count} no se {pudo} descomprimir: {why}."),
          "undo": ("{count} could not be put back: {why}.", "{count} no {pudo} volver: {why}.")}
KNOWN_NAMES = {"downloads": ("Downloads", "Descargas"), "desktop": ("Desktop", "Escritorio"), "documents": ("Documents", "Documentos"),
               "pictures": ("Pictures", "Imágenes"), "music": ("Music", "Música"), "videos": ("Videos", "Videos"),
               "home": ("Home", "Carpeta personal")}


class Wording:
    """Puts numbers, dates, files and folders into words, in the language of the request."""

    def _t(self, sentence, **parts):
        return TEXTS[sentence][self.es].format(**parts)

    def _status(self, sentence, always=False, **parts):
        """Tells what is going on, a few times a second at most, and notices a stop."""
        if self.stop.is_set():
            raise Stopped()
        if always or time.monotonic() - self.told > 0.3:
            self.told = time.monotonic()
            self.owner.tell("status", self._t(sentence, **parts))

    def _number(self, number):
        return f"{number:,}".replace(",", "." if self.es else ",")

    def _n(self, number, kind="files"):
        """“1 file”, “47 files”"""
        return f"{self._number(number)} {self._noun(kind, number == 1)}"

    def _noun(self, kind, one=False):
        if kind.startswith("*."):
            return f"archivo{'' if one else 's'} {kind[2:]}" if self.es else f"{kind[2:]} file{'' if one else 's'}"
        if kind == "all":
            return ("elemento" if self.es else "item") + ("" if one else "s")
        return KINDS[kind][1 + 2 * self.es + (not one)]

    def _list_of(self, names):
        return names[0] if len(names) < 2 else f"{', '.join(names[:-1])} {self._t('and')} {names[-1]}"

    def _names(self, names):
        """“a.txt” and “b.txt”, or 12 files (a.txt, b.txt, c.txt, …)"""
        return self._list_of([quoted(name) for name in names]) if len(names) < 4 else f"{self._n(len(names))} ({', '.join(names[:3])}, …)"

    def _sized(self, items, order=None):
        """47 photos (120 MB)"""
        size = sum(item.size for item in items)
        return self._what(items, order) + (f" ({self._big(size)})" if size else "")

    def _what(self, items, order=None):
        """What is meant, in words: “report.pdf”, 47 photos, or 3 folders and 12 files."""
        if len(items) == 1:
            return quoted(items[0].name)
        folders, kinds = sum(item.folder for item in items), order.kinds if order else []
        kind = kinds[0] if len(kinds) == 1 and kinds[0] not in ("all", "folders", "empty folders") else "files"
        parts = [self._n(folders, "empty folders" if "empty folders" in kinds else "folders")] if folders else []
        return self._list_of(parts + ([self._n(len(items) - folders, kind)] if len(items) > folders else []))

    def _big(self, size):
        """3.4 MB, or 3,4 MB"""
        unit = 0
        while size >= 999.5 and unit < 4:
            size, unit = size / UNIT, unit + 1
        text = f"{size:.0f}" if unit == 0 or size >= 99.5 else f"{size:.1f}".removesuffix(".0")
        return f"{text.replace('.', ',') if self.es else text} {('bytes', 'KB', 'MB', 'GB', 'TB')[unit]}"

    def _day(self, moment):
        """14 May 2023, or the time of day when it was today."""
        date = moment if isinstance(moment, datetime) else datetime.fromtimestamp(max(0, moment) / 10 ** 9)
        if date.date() == datetime.now().date() and not isinstance(moment, datetime):
            return f"{'hoy' if self.es else 'today'} {date:%H:%M}"
        return f"{date.day} {MESES[date.month - 1][:3] if self.es else MONTHS[date.month - 1][:3].capitalize()} {date.year}"

    def _at(self, path):
        """A folder as the owner calls it."""
        kind = next((kind for kind, known in disk.known().items() if disk.key(known) == disk.key(path)), "")
        return KNOWN_NAMES[kind][self.es] if kind else quoted(os.path.basename(path.rstrip("\\/")) or path)

    def _ats(self, bases):
        return self._t("usual") if len(bases) > 3 else self._list_of([self._at(base) for base in bases])

    def _notes(self):
        """What was left out while looking, so that nobody takes a number for more than it is."""
        kinds = {"software": "folders", "closed": "folders", "cloud": "files", "unread": "files", "journal": "files"}
        return "".join("\n" + self._t(kind, count=self._n(self.skipped[kind], noun)) for kind, noun in kinds.items() if self.skipped[kind])

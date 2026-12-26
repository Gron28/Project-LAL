"""What the owner reads about the files that were made, in English and Spanish."""
from __future__ import annotations

from ..basics import quoted

SENTENCES = {
    # What is ready
    "document": ("{name} is ready, about {words} words{more}.", "{name} está listo, unas {words} palabras{more}."),
    "letter": ("The letter {name} is ready, about {words} words.", "La carta {name} está lista, unas {words} palabras."),
    "sheet": ("The spreadsheet {name} is ready: {rows}{more}.", "La planilla {name} está lista: {rows}{more}."),
    "slides": ("The presentation {name} is ready: {slides}.", "La presentación {name} está lista: {slides}."),
    "picture": ("The picture {name} is ready.", "La imagen {name} está lista."),
    "rows": ("{count} rows", "{count} filas"),
    "one row": ("1 row", "1 fila"),
    "sheets": ("{count} sheets with {rows}", "{count} hojas con {rows}"),
    # What the owner should know
    "and more": ("{names} and {count} more", "{names} y {count} más"),
    "sheet left out": ("The sheet {name} had no rows and was left out.", "La hoja {name} no tenía filas y no está."),
    "not worked out": ("Not worked out: {names}. The table does not have what that is made from.",
                       "Sin calcular: {names}. En la tabla no está lo que hace falta para eso."),
    "no form": ("I could not make a {form} file, so here it is in another form. {why}",
                "No pude hacer un archivo {form}, así que va en otro formato. {why}"),
    "no browser": ("There is no browser on this computer that can make it. Install Chromium, Google Chrome or Microsoft Edge.",
                   "En esta computadora no hay un navegador que pueda hacerlo. Instalá Chromium, Google Chrome o Microsoft Edge."),
    "no png": ("It is an SVG picture, because nothing here can turn it into PNG. {why}",
               "Es una imagen SVG, porque acá nada puede pasarla a PNG. {why}"),
    "columns only": ("{name} is ready with the columns {names}. Its rows are empty.",
                     "{name} está listo con las columnas {names}. Sus filas están vacías."),
    # Questions about tables
    "by": ("{what} by {name}", "{what} por {name}"),
    "or": (" or ", " o "),
    "file": ("File", "Archivo"),
    "and": (" and ", " y "),
    "no totals": ("A csv file holds the rows only, without the sums below them.", "Un archivo csv solo tiene las filas, sin las sumas de abajo."),
    # The words for kinds of blocks
    "chart": ("chart", "un gráfico"), "table": ("table", "una tabla"), "diagram": ("diagram", "un diagrama"), "sketch": ("drawing", "un dibujo"),
}


class Say:
    def __init__(self, lang):
        self.lang, self.column = lang, int(lang == "es")

    def __call__(self, sentence, **parts):
        return SENTENCES[sentence][self.column].format(**parts)

    def names(self, names, most=6):
        """“Name, Address and 3 more”"""
        shown = ", ".join(names[:most])
        return self("and more", names=shown, count=len(names) - most) if len(names) > most else shown

    def rows(self, count):
        return self("one row") if count == 1 else self("rows", count=count)

    def called(self, path):
        return quoted(path.name, 90)

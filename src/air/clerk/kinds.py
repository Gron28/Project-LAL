"""Kinds of files: their endings, what they are called in both languages, and the words people use for them."""
from __future__ import annotations

import re

_word, _excel, _point = "doc docx docm dot dotx", "xls xlsx xlsm xlsb", "ppt pptx pptm pps ppsx"
_sheets, _slides = f"{_excel} ods csv tsv numbers", f"{_point} odp key"
_setup = "exe msi msix msixbundle appx appxbundle dmg pkg deb rpm appimage apk"
_photo = "jpg jpeg jpe jfif png gif bmp tif tiff webp heic heif avif raw cr2 cr3 nef arw dng orf rw2 raf svg psd"
KINDS = {       # name in the language: (endings, one and many in English, one and many in Spanish)
    "files": ("", "file", "files", "archivo", "archivos"),
    "folders": ("", "folder", "folders", "carpeta", "carpetas"),
    "empty folders": ("", "empty folder", "empty folders", "carpeta vacía", "carpetas vacías"),
    "duplicates": ("", "extra copy", "extra copies", "copia de más", "copias de más"),
    "photos": (_photo, "photo", "photos", "foto", "fotos"),
    "screenshots": ("png jpg jpeg webp", "screenshot", "screenshots", "captura de pantalla", "capturas de pantalla"),
    "videos": ("mp4 mov avi mkv wmv webm m4v mpg mpeg 3gp flv mts m2ts ogv", "video", "videos", "video", "videos"),
    "music": ("mp3 wav flac m4a aac ogg opus wma aiff aif mid midi amr", "audio file", "audio files", "archivo de audio", "archivos de audio"),
    "pdf": ("pdf", "PDF", "PDFs", "PDF", "PDF"),
    "word": (_word, "Word document", "Word documents", "documento de Word", "documentos de Word"),
    "excel": (_excel, "Excel file", "Excel files", "archivo de Excel", "archivos de Excel"),
    "spreadsheets": (_sheets, "spreadsheet", "spreadsheets", "planilla", "planillas"),
    "presentations": (_slides, "presentation", "presentations", "presentación", "presentaciones"),
    "text": ("txt md markdown log rtf tex", "text file", "text files", "archivo de texto", "archivos de texto"),
    "documents": (f"pdf {_word} odt rtf pages {_sheets} {_slides} txt md markdown tex epub mobi azw3 djvu", "document", "documents", "documento",
                  "documentos"),
    "archives": ("zip rar 7z tar gz tgz bz2 xz", "compressed file", "compressed files", "archivo comprimido", "archivos comprimidos"),
    "installers": (_setup, "installer", "installers", "instalador", "instaladores"),
    "programs": (f"{_setup} bat cmd ps1 jar iso img", "program", "programs", "programa", "programas"),
    "shortcuts": ("lnk url desktop webloc", "shortcut", "shortcuts", "acceso directo", "accesos directos")}
ENDINGS = {kind: frozenset(endings.split()) for kind, (endings, *_) in KINDS.items()}
SCREENSHOT = re.compile(r"(?:screen ?-?_?shot|screen \d{4}|screen_?\d|captura|pantallazo|bildschirmfoto|snip|scrot|image ?snip|recorte)")
OFFICE = frozenset("docx docm dotx xlsx xlsm pptx pptm ppsx odt ods odp epub".split())
READABLE = OFFICE | ENDINGS["documents"] | ENDINGS["text"] | frozenset("html htm xml json eml ics srt vtt ini cfg yaml yml".split())

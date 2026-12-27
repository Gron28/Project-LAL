"""The owner's usual folders, and files by name."""
from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path, PurePath
import re
import sys
import tempfile

from .basics import WRITABLE, plain

NAMES = {"downloads": "downloads", "download": "downloads", "descargas": "downloads", "documents": "documents", "documentos": "documents",
         "desktop": "desktop", "escritorio": "desktop", "pictures": "pictures", "imagenes": "pictures", "photos": "pictures", "fotos": "pictures",
         "music": "music", "musica": "music", "videos": "videos", "home": "home", "inicio": "home", "carpeta personal": "home"}
WINDOWS = {"downloads": "{374DE290-123F-4565-9164-39C4925E467B}", "documents": "Personal", "desktop": "Desktop", "pictures": "My Pictures",
           "music": "My Music", "videos": "My Video"}
LINUX = {"downloads": "XDG_DOWNLOAD_DIR", "documents": "XDG_DOCUMENTS_DIR", "desktop": "XDG_DESKTOP_DIR", "pictures": "XDG_PICTURES_DIR",
         "music": "XDG_MUSIC_DIR", "videos": "XDG_VIDEOS_DIR"}
# Sites that people open by their name, when there is no program of that name.
SITES = {name: f"{name}.com" for name in "youtube gmail facebook google instagram netflix amazon ebay reddit linkedin github pinterest tiktok twitch "
                                         "spotify paypal booking airbnb bing outlook dropbox "
         "canva chatgpt etsy yahoo imdb mercadolibre".split()} | {
    "wikipedia": "wikipedia.org", "whatsapp": "web.whatsapp.com", "whatsapp web": "web.whatsapp.com", "telegram": "web.telegram.org",
    "twitter": "x.com", "mercado libre": "mercadolibre.com",
    "google maps": "maps.google.com", "maps": "maps.google.com", "google drive": "drive.google.com", "google docs": "docs.google.com",
    "google sheets": "sheets.google.com",
    "google translate": "translate.google.com", "google calendar": "calendar.google.com", "google photos": "photos.google.com",
    "stack overflow": "stackoverflow.com", "prime video": "primevideo.com",
    "disney plus": "disneyplus.com"}
# Opening one of these starts a program.
RUNS = set(".exe .com .bat .cmd .ps1 .psm1 .vbs .vbe .js .jse .wsf .wsh .hta .msi .msix .appx .scr .pif .cpl .reg .lnk .url .jar .sh .bash .run "
           ".desktop "
           ".appimage .deb .rpm .py .pyw .rb .pl .command .app .dmg .pkg .iso .img .vhd .vhdx .inf .chm .msc .application .appref-ms "
           ".settingcontent-ms .docm .dotm .xlsm .xltm .xlsb "
           ".xll .pptm .ppsm .iqy .slk .appinstaller .msixbundle .appxbundle .msu .jnlp .pyz .ps1xml .library-ms .search-ms .scf .theme .themepack "
           ".diagcab .gadget .wsb .rdp .zsh .fish "
           ".flatpakref .flatpakrepo .flatpak .snap .bin .out .elf .x86_64 .aarch64 .shar .tcl .awk .kwinscript "
          ".msp .mst .ws .wsc .sct .shb .shs .ksh .csh .psd1 .cdxml .pyc .php .lua .ahk .au3 .its .hlp .grp .plg .mcf .ocx .prf .website "
          ".diagcfg .diagpkg .accdb .accde .mdb .mde .ade .adp .potm .ppam .xla .xlam .cer .crt .vsix .crx .xpi .xbap".split())
# What only shows something, wherever it comes from.
SHOWS = set(".txt .md .csv .rtf .pdf .doc .docx .odt .xls .xlsx .ods .ppt .pptx .odp .epub .jpg .jpeg .png .gif .webp .bmp .tif .tiff .heic .svg "
            ".ico .mp3 .wav .m4a .flac .ogg .opus .aac .wma "
            ".mp4 .mkv .avi .mov .webm .m4v .wmv .srt .zip .7z .rar .htm .html .ics .vcf .eml .json .xml .log".split())


def known_folder(name):
    """“Downloads”, “my documents” or “carpeta de descargas” as a path, or None."""
    name = re.sub(r"^(?:the |my |la |el |mis? |carpeta (?:de )?)+|\s+(?:folder|directory)$", "", plain(name))
    kind = NAMES.get(name)
    if not kind:
        return None
    if kind == "home":
        return Path.home()
    try:
        if sys.platform == "win32":
            import winreg
            # These folders are often moved, for example into a cloud folder.
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                return Path(os.path.expandvars(winreg.QueryValueEx(key, WINDOWS[kind])[0]))
        settings = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
        found = re.search(rf'^{LINUX[kind]}="(.+)"', settings.read_text(encoding="utf-8"), re.M)
        if found:
            return Path(found.group(1).replace("$HOME", str(Path.home())))
    except OSError:
        pass
    return Path.home() / kind.capitalize()


def whole_names(title, elements):
    """The Explorer shows a program “invoice.pdf.exe” as “invoice.pdf”. Where downloads land, the disk tells the whole name of what is listed."""
    name = re.split(r"\s[-–—]\s|:\s|\s(?:and|y)\s\d", title)[0].strip()
    desktop, bases = known_folder("desktop"), [known_folder("downloads"), known_folder("desktop"), Path(tempfile.gettempdir())]
    if not name or far(name):
        return elements
    folder = next((base for base in bases if base in (known_folder(name), Path(name)) or base.name == name), None)
    folder, whole = folder or next((base / name for base in bases if (base / name).is_dir()), None), {}
    try:
        for entry in os.scandir(folder) if folder else ():
            shown, _, kind = entry.name.rpartition(".")
            # What starts the programs of the owner stands on the desktop, and nobody has to be asked about that.
            if shown and not entry.is_dir() and not (folder == desktop and kind.lower() in ("lnk", "url")):
                whole.setdefault(shown, []).append(entry.name)
    except OSError:
        return elements
    return [replace(e, value=", ".join([*whole[e.name], *filter(None, [e.value])])) if e.name in whole and e.role not in WRITABLE else e
            for e in elements]


def site(name):
    """The address of a well-known site: “YouTube” is youtube.com. Or ""."""
    return SITES.get(re.sub(r"\s+(?:site|website|page)$|^(?:pagina|sitio) de\s+", "", plain(name)), "")


def find_files(name, limit=6, extra=(), folders=False):
    """Files, or folders, with exactly this name in the present folder and the usual ones, at most two folders deep. When there is none, those
    anywhere else on this computer, as far as the map of the owner's files knows them."""
    from .filemap import find
    found = [hit.path for hit in find(name, folders, limit=500, here=(os.curdir, *extra), exact=True)]
    bases = [Path(os.path.realpath(base)) for base in (os.curdir, *extra, *map(known_folder, ("desktop", "documents", "downloads"))) if base]
    near = [path for base in bases for up in range(3) for path in found if base in path.parents[up:up + 1]]
    return list(dict.fromkeys(near or found))[:limit]


def far(path):
    """Whether a path leads to another computer. Already to ask whether it exists signs the owner in there."""
    return bool(re.match(r"\s*(?:[\\/]{2}(?![?.][\\/])|[\\/]{2}[?.][\\/]unc\b|file:/{2}(?!/)|file:/{4,})", str(path), re.I))


def ending(name):
    """What decides how a file is opened. Windows takes “a.exe. .” and “a.exe::$DATA” for a.exe: dots and blanks at the end count for nothing."""
    return PurePath(re.sub(r"(?<=[^:/\\]{2}):[^/\\]*$", "", str(name).strip()).rstrip(". ")).suffix.lower()


def web_address(text):
    """An address the way a browser reads it, so that what is judged, shown and opened is the same one: line breaks and tabs are nothing to it, a
    backslash is a slash, and a name in letters that only look like ours has a plain form that says so."""
    text = re.sub(r"[\t\r\n]", "", str(text)).strip()
    way, place, rest = re.fullmatch(r"((?:https?:)?[/\\]*)([^/\\?#]*)(.*)", text, re.I | re.S).groups()
    owner, at, host = place.rpartition("@")
    try:
        host = host.encode("idna").decode() if not host.isascii() else host
    except UnicodeError:
        pass                # no browser can go there either
    path, mark, more = re.fullmatch(r"([^?#]*)([?#]?)(.*)", rest, re.S).groups()
    return (way.rstrip("/\\") + "//" if way else "") + owner + at + host + path.replace("\\", "/") + mark + more


def runs(path):
    """Whether opening this file could start something instead of showing a document. Windows marks what came from the internet."""
    kind = ending(path)
    if far(path):
        return kind in RUNS
    path = Path(path)
    if path.is_dir():
        return False
    if sys.platform == "win32":
        return kind in RUNS or kind not in SHOWS and os.path.exists(f"{path}:Zone.Identifier")
    return kind in RUNS or not kind and os.access(path, os.X_OK)

"""Installed applications, discovered from the desktop, plus optional script channels.

Any graphical application works through the screen. An application that also has a
scripting interface can be described by one JSON file in apps/, with no code change.
"""
import json
from pathlib import Path
import re
import shlex
import shutil

from gi.repository import Gio, GLib

ROOT = Path(__file__).resolve().parents[2]


# Private desktop only: start without crash recovery, and with the profile prepared in display.py.
PLAIN_START = {"libreoffice": ["--norestore"], "soffice": ["--norestore"], "localc": ["--norestore"],
               "lowriter": ["--norestore"], "firefox": ["--profile", "/home/sky/.config/firefox-sky"]}


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def contained(command):
    """Whether a program can run on the private desktop, where personal folders and system services are hidden."""
    parts = shlex.split(command)
    while parts and (parts[0] == "env" or "=" in parts[0].split("/")[0]):
        parts.pop(0)
    path = shutil.which(parts[0]) if parts else None
    if not path or Path(path).name in ("flatpak", "snap", "steam", "pkexec"):
        return False
    return not str(Path(path).resolve()).startswith(("/home/", "/mnt/", "/media/", "/snap/")) and not re.search(
        r"(^|\s|=)/home/", command)


class Apps:
    def __init__(self, private=False):
        self.private, self.installed, self.elsewhere = private, {}, {}
        self.names = {}
        for info in Gio.AppInfo.get_all():
            command = info.get_commandline()
            if info.should_show() and command:
                usable = not private or contained(command)
                (self.installed if usable else self.elsewhere).setdefault(info.get_display_name(), info)
        self.channels = self.scripts()

    @staticmethod
    def scripts():
        channels = {}
        for path in sorted((ROOT / "apps").glob("*.json")):
            channel = json.loads(path.read_text())
            if shutil.which(channel["run"][0]):
                channels[channel["name"]] = channel
        return channels

    def is_terminal(self, *classes):
        """Whether a window belongs to a terminal; its title can be anything."""
        known = set()
        for info in (*self.installed.values(), *self.elsewhere.values()):
            if "TerminalEmulator" in (info.get_categories() or ""):
                known |= {str(value).lower() for value in (info.get_startup_wm_class(), Path(info.get_id() or "").stem,
                          Path(info.get_commandline().split()[0]).name) if value}
        return any(name and (name.lower() in known or "term" in name.lower()) for name in classes)

    def exact(self, query):
        """The one application with exactly this name in any language it is translated to, else None."""
        wanted, found = query.strip().casefold(), []
        for name, info in self.installed.items():
            if name not in self.names:
                entry, titles = GLib.KeyFile(), {name.casefold()}
                try:
                    entry.load_from_file(info.get_filename(), GLib.KeyFileFlags.KEEP_TRANSLATIONS)
                    titles |= {entry.get_string("Desktop Entry", key).casefold() for key in entry.get_keys("Desktop Entry")[0]
                               if re.fullmatch(r"Name(\[.+\])?", key)}
                except (GLib.Error, TypeError):
                    pass
                self.names[name] = titles
            if wanted in self.names[name]:
                found.append(info)
        return found[0] if len(found) == 1 else None

    def find(self, query, elsewhere=False):
        """Best match by name, command, keywords or category; None when nothing fits."""
        if not elsewhere and (named := self.exact(query)):
            return named
        wanted = words(query)
        best, high = None, 0
        for name, info in (self.elsewhere if elsewhere else self.installed).items():
            title, command = words(name), words(Path(info.get_commandline().split()[0]).name)
            extra = words(" ".join([info.get_generic_name() or "", info.get_description() or "",
                                    " ".join(info.get_keywords() or []), info.get_categories() or ""]))
            score = sum(6 if word in title else 5 if word in command else 1 if word in extra else -2
                        for word in wanted)
            score += 5 if title == wanted else 0
            score -= len(title) * 0.1
            if score > high:
                best, high = info, score
        return best

    def command(self, info, document=None):
        """Expand the desktop entry's command line without a shell."""
        args = shlex.split(info.get_commandline())
        result, placed = [], False
        for arg in args:
            if arg in ("%f", "%F", "%u", "%U"):
                if document:
                    result.append(document)
                placed = True
            elif arg.startswith("%") and len(arg) == 2 or arg.startswith("@@"):
                continue
            else:
                result.append(arg.replace("%%", "%"))
        if document and not placed:
            result.append(document)
        extra = PLAIN_START.get(Path(result[0]).name, []) if self.private else []
        return result[:1] + extra + result[1:]

    def summary(self, limit=120):
        """Names as shown in menus, with the command when it says something the name does not."""
        shown = []
        for name, info in sorted(self.installed.items(), key=lambda item: item[0].casefold())[:limit]:
            command = Path(info.get_commandline().split()[0]).name
            other = command not in ("flatpak", "env", "sh", "bash", "snap") and not set(words(command)) <= set(words(name))
            shown.append(f"{name} ({command})" if other else name)
        return ", ".join(shown)

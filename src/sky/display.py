"""A private desktop for the agent: its own X server, window manager, session bus and home."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from . import sandbox

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "runtime/desktop/usr"
A11Y = "/usr/libexec/at-spi-bus-launcher"


FIREFOX = """// Written by Sky: no welcome pages, no reports to the maker, no restored tabs.
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.preonboarding.enabled", false);
user_pref("termsofuse.bypassNotification", true);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("datareporting.healthreport.uploadEnabled", false);
"""
OFFICE = ('<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse">'
          "<value>false</value></prop></item>")
OFFICE_FILE = ('<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
               'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n'
               "</oor:items>\n")


def prepare(home):
    """Welcome dialogs cover a program's window on first use, so the private home starts without them."""
    sandbox.put(home, ".config/firefox-sky/user.js", FIREFOX)
    # Open and save dialogs begin in the work folder, where the owner's files are and results belong.
    sandbox.put(home, ".config/user-dirs.dirs", "".join(
        f'XDG_{name}_DIR="$HOME/work"\n' for name in ("DOCUMENTS", "DOWNLOAD", "PICTURES", "MUSIC", "VIDEOS")))
    sandbox.put(home, ".config/gtk-3.0/bookmarks", "file:///home/sky/work Work folder\n")
    settings = ".config/libreoffice/4/user/registrymodifications.xcu"
    try:
        text = sandbox.take(home, settings).decode("utf-8", "replace")
    except OSError:
        text = OFFICE_FILE
    if "ShowTipOfTheDay" not in text and "</oor:items>" in text:
        sandbox.put(home, settings, text.replace("</oor:items>", OFFICE + "\n</oor:items>"))


def program(name):
    bundled = BUNDLE / "bin" / name
    found = str(bundled) if bundled.exists() else shutil.which(name)
    if not found:
        raise RuntimeError(f"{name} is missing. Run ./restore-desktop once while online.")
    return found


def free_number():
    """A display number nobody uses, far from the low numbers of login sessions.

    A server that takes a used number can replace the owner's X socket, so the
    lock, the socket file and the abstract socket must all be free.
    """
    for _ in range(200):
        number = 200 + secrets.randbelow(700)
        path = f"/tmp/.X11-unix/X{number}"
        if os.path.lexists(path) or os.path.lexists(f"/tmp/.X{number}-lock"):
            continue
        with socket.socket(socket.AF_UNIX) as probe:
            try:
                probe.connect("\0" + path)
            except OSError:
                return number
    raise RuntimeError("No free display number was found")


# Runs inside each application's sandbox and gives it an ordinary session at the usual paths:
# its own X socket, session bus, accessibility bus and Xauthority, forwarded to the private desktop.
# Programs with an AppArmor profile (LibreOffice, Evince) are refused sockets that come from another
# mount namespace, or that lie at unusual paths; without this they cannot show a window.
SESSION = r"""
import os, shutil, socket, subprocess, sys, threading
host, run, alias, number, *command = sys.argv[1:]
FDS = socket.CMSG_SPACE(64 * 4)

def pump(source, target):
    try:
        while True:
            data, extra, _, _ = source.recvmsg(262144, FDS)
            if not data:
                break
            sent = target.sendmsg([data], extra)
            for _, _, body in extra:
                for start in range(0, len(body) - 3, 4):
                    os.close(int.from_bytes(body[start:start + 4], sys.byteorder))
            target.sendall(data[sent:])
    except OSError:
        pass
    for end, how in ((target, socket.SHUT_WR), (source, socket.SHUT_RD)):
        try:
            end.shutdown(how)
        except OSError:
            pass

def join(client, path):
    server = socket.socket(socket.AF_UNIX)
    try:
        server.connect(path)
        back = threading.Thread(target=pump, args=(server, client), daemon=True)
        back.start()
        pump(client, server)
        back.join()
    except OSError:
        pass
    client.close()
    server.close()

def accept(listener, path):
    while True:
        client, _ = listener.accept()
        threading.Thread(target=join, args=(client, path), daemon=True).start()

def forward(place, path):
    os.makedirs(os.path.dirname(place), mode=0o700, exist_ok=True)
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(place)
    listener.listen(64)
    threading.Thread(target=accept, args=(listener, path), daemon=True).start()

os.makedirs(run + "/X11", mode=0o700)
shutil.copy(host + "/Xauthority", run + "/X11/Xauthority")
forward("/tmp/.X11-unix/X" + number, host + "-x11")
forward(run + "/bus", host + "/bus")
buses = host + "/at-spi"
for name in sorted(os.listdir(buses)) if os.path.isdir(buses) else []:
    forward(run + "/at-spi/" + name, buses + "/" + name)
    os.environ["AT_SPI_BUS_ADDRESS"] = "unix:path=" + run + "/at-spi/" + name
# The accessibility bus also announces its address as seen outside.
os.makedirs(os.path.dirname(alias), exist_ok=True)
os.symlink(run, alias)
try:
    code = subprocess.call(command)
except OSError as error:
    print(error, file=sys.stderr, flush=True)
    code = 127
os._exit(code if code >= 0 else 128 - code)
"""


LEAVE = """
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Wnck
Gtk.init([])
screen = Wnck.Screen.get_default()
screen.force_update()
for window in screen.get_windows():
    window.close(0)
while Gtk.events_pending():
    Gtk.main_iteration()
"""


class Display:
    """Applications started here cannot read personal files or, by default, reach a network."""

    def __init__(self, workspace, home, *, network=False, watch=False, size=(1280, 800)):
        self.workspace, self.home = Path(workspace), Path(home)
        self.network, self.watch, self.size = network, watch, size
        self.processes = []
        # "Die with parent" follows the thread that started a program, so one thread that lives as long as the desktop
        # starts them all.
        self.starter = ThreadPoolExecutor(1)
        self.number, self.services = None, 0
        self.runtime = Path(tempfile.mkdtemp(prefix="lal2-sky-", dir=os.environ.get("XDG_RUNTIME_DIR")))
        try:
            self._start()
        except BaseException:
            self.close()
            raise

    def _spawn(self, args, **options):
        process = self.starter.submit(subprocess.Popen, args, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log,
                                      start_new_session=True, **options).result()
        self.processes.append(process)
        return process

    def _start(self):
        self.log = open(self.runtime / "desktop.log", "ab")
        prepare(self.home)
        authority = self.runtime / "Xauthority"
        authority.touch(mode=0o600)
        cookie = secrets.token_hex(16)
        width, height = self.size
        if self.watch:
            server = [program("Xephyr"), "-screen", f"{width}x{height}", "-title", "LAL Sky desktop", "-no-host-grab"]
        else:
            server = [program("Xvfb"), "-screen", "0", f"{width}x{height}x24", "-extension", "MIT-SHM"]
        number = self.number = free_number()
        subprocess.run(["xauth", "-q", "-f", str(authority), "add", f":{number}", ".", cookie], check=True)
        # The abstract socket stays enabled: it is how X servers detect a number already in use.
        process = self._spawn(["setpriv", "--pdeathsig", "KILL", server[0], f":{number}", *server[1:], "-auth", str(authority),
                               "-nolisten", "tcp", "-noreset"])
        deadline = time.monotonic() + 10
        while not os.path.exists(f"/tmp/.X11-unix/X{number}"):
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("The private desktop could not start: " + self.tail())
            time.sleep(0.03)
        x11 = f"/tmp/.X11-unix/X{number}"

        services = self.runtime / "services"
        services.mkdir()
        (services / "org.a11y.Bus.service").write_text(
            f"[D-BUS Service]\nName=org.a11y.Bus\nExec={A11Y} --launch-immediately\n")
        bus = self.runtime / "bus"
        (self.runtime / "bus.conf").write_text(
            '<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" '
            '"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd"><busconfig><type>session</type>'
            f'<listen>unix:path={bus}</listen><auth>EXTERNAL</auth><servicedir>{services}</servicedir>'
            '<policy context="default"><allow send_destination="*" eavesdrop="true"/>'
            '<allow eavesdrop="true"/><allow own="*"/></policy></busconfig>')
        self.env = {
            "LAL2_OWNER_DISPLAY": os.environ.get("DISPLAY") or "none", "DISPLAY": f":{number}", "XAUTHORITY": str(authority), "XDG_RUNTIME_DIR": str(self.runtime),
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path={bus}", "GSETTINGS_BACKEND": "memory",
            "XDG_SESSION_TYPE": "x11", "GDK_BACKEND": "x11", "QT_QPA_PLATFORM": "xcb",
            # Software OpenGL paints only the upper part of a large window here, so GTK 4 draws without it.
            "GSK_RENDERER": "cairo",
            "GTK_USE_PORTAL": "0", "GIO_USE_VFS": "local", "LIBGL_ALWAYS_SOFTWARE": "1",
            "QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1", "GNOME_ACCESSIBILITY": "1", "ACCESSIBILITY_ENABLED": "1",
        }
        self.binds = [(x11, x11), (self.runtime, self.runtime)]
        self._service(["dbus-daemon", f"--config-file={self.runtime / 'bus.conf'}", "--nofork"])
        deadline = time.monotonic() + 10
        while not bus.exists():
            if time.monotonic() > deadline:
                raise RuntimeError("The private session bus could not start: " + self.tail())
            time.sleep(0.05)
        # The window manager reads what programs tell it, so it runs inside the sandbox too.
        manager, place = program("openbox"), Path("/run/bundle")
        if manager.startswith(str(BUNDLE)):
            self._service([str(place / "usr/bin/openbox"), "--config-file", str(place / "etc/xdg/openbox/rc.xml")],
                          readonly=[(BUNDLE.parent, place)], LD_LIBRARY_PATH=str(place / "usr/lib/x86_64-linux-gnu"),
                          XDG_DATA_DIRS=f"{place / 'usr/share'}:/usr/share")
        else:
            self._service([manager])
        # Applications that check whether assistive technology is present expose their controls.
        self._service(["gdbus", "call", "--session", "--dest", "org.a11y.Bus", "--object-path", "/org/a11y/bus",
                     "--method", "org.freedesktop.DBus.Properties.Set", "org.a11y.Status", "IsEnabled",
                     "<true>"]).wait(15)
        self.services = len(self.processes)

    def _service(self, command, readonly=(), **env):
        """Part of the desktop itself: shares the real runtime folder. It never needs the internet."""
        return self._spawn(sandbox.bwrap(self.workspace, self.home, binds=self.binds, readonly=readonly,
                                         env={**self.env, **env}) + ["--", *command])

    def launch(self, command):
        """An application, in a sandbox that looks like an ordinary session."""
        run, host = f"/run/user/{os.getuid()}", "/run/user/desktop"
        env = {**self.env, "XDG_RUNTIME_DIR": run, "XAUTHORITY": f"{run}/X11/Xauthority",
               "DBUS_SESSION_BUS_ADDRESS": f"unix:path={run}/bus"}
        binds = [(self.binds[0][0], host + "-x11"), (self.runtime, host)]
        return self._spawn(sandbox.bwrap(self.workspace, self.home, network=self.network, binds=binds, env=env) + [
            "--", *sandbox.guarded(["/usr/bin/python3", "-I", "-c", SESSION, host, run, str(self.runtime), str(self.number),
                                    *command], self.network)])

    def tail(self):
        try:
            return (self.runtime / "desktop.log").read_text(errors="replace")[-600:]
        except OSError:
            return ""

    def _leave(self, patience=1.5):
        """Ask windows to close, so programs store their state and do not report a crash next time."""
        applications = self.processes[self.services:]
        if not self.services or all(process.poll() is not None for process in applications):
            return
        try:
            self._service(["/usr/bin/python3", "-I", "-c", LEAVE]).wait(patience)
        except (OSError, subprocess.TimeoutExpired):
            return
        deadline = time.monotonic() + patience
        while time.monotonic() < deadline and any(process.poll() is None for process in applications):
            time.sleep(0.05)

    def close(self):
        self._leave()
        for process in reversed(self.processes):
            sandbox.kill_group(process)
        for process in self.processes:
            process.wait()
        # A killed server leaves its lock and socket behind; the number was free before we took it.
        if self.number is not None:
            for path in (f"/tmp/.X11-unix/X{self.number}", f"/tmp/.X{self.number}-lock"):
                try:
                    os.unlink(path)
                except FileNotFoundError:
                    pass
        self.starter.shutdown()
        self.log.close()
        shutil.rmtree(self.runtime, ignore_errors=True)

"""The switches of the computer itself: sound, brightness, dark mode, the lock and the power.

The most common wishes need no window, no mouse and no model: a direct call sets the switch, and a second one reads it, so what is said about it is true.
A switch that this computer does not have is simply not there, and then the settings program is the way.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
import sys
import time
from collections.abc import Callable

from .basics import Act, Trouble, plain, which

WINDOWS = sys.platform == "win32"


@dataclass(frozen=True)
class Switch:
    name: str
    names: str                      # how owners and models call it
    amount: bool                    # 0 to 100, or on and off
    read: Callable                  # the state, or None on a computer without it
    write: Callable


def run(*command, seconds=8):
    """The output of a small program of the system; Trouble when it fails."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Trouble(f"{Path(command[0]).name} did not work: {error}") from None
    if done.returncode:
        raise Trouble(f"{Path(command[0]).name} did not work: {(done.stderr or done.stdout).strip()[:200]}")
    return done.stdout


# Windows ------------------------------------------------------------------------------------------------------------------------------


@contextmanager
def _speaker():
    """Calls methods of IAudioEndpointVolume, the volume of the loudspeaker that is in use."""
    import ctypes
    ole = ctypes.windll.ole32

    class Id(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

    def name(text):
        one = Id()
        ole.CLSIDFromString(text, ctypes.byref(one))
        return one

    def call(thing, number, *values):
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        if (result := ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *(type(v) for v in values))(table[number])(thing, *values)) < 0:
            raise Trouble(f"Windows did not answer about the sound ({result & 0xffffffff:#x})")

    at = lambda value: ctypes.c_void_p(ctypes.addressof(value))
    ours = ole.CoInitializeEx(None, 0) >= 0
    things = [ctypes.c_void_p() for _ in range(3)]
    devices, device, speaker = things
    try:
        maker, kind, volume = map(name, ("{BCDE0395-E52F-467C-8E3D-C4579291692E}", "{A95664D2-9614-4F35-A746-DE8DB63617E6}",
                                         "{5CDF2C82-841E-4546-9722-0CF74078229A}"))
        if ole.CoCreateInstance(at(maker), None, 23, at(kind), at(devices)) < 0:
            raise Trouble("Windows did not answer about the sound")
        call(devices, 4, ctypes.c_int(0), ctypes.c_int(1), at(device))
        call(device, 3, at(volume), ctypes.c_ulong(23), ctypes.c_void_p(), at(speaker))
        yield lambda number, *values: call(speaker, number, *values)
    finally:
        for thing in reversed(things):
            if thing:
                call_release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
                call_release(ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0][2])(thing)
        if ours:
            ole.CoUninitialize()


def _windows_volume():
    import ctypes
    level = ctypes.c_float()
    with _speaker() as call:
        call(9, ctypes.c_void_p(ctypes.addressof(level)))
    return round(level.value * 100)


def _windows_set_volume(percent):
    import ctypes
    with _speaker() as call:
        call(7, ctypes.c_float(percent / 100), ctypes.c_void_p())


def _windows_mute():
    import ctypes
    muted = ctypes.c_int()
    with _speaker() as call:
        call(15, ctypes.c_void_p(ctypes.addressof(muted)))
    return bool(muted.value)


def _windows_set_mute(on):
    import ctypes
    with _speaker() as call:
        call(14, ctypes.c_int(on), ctypes.c_void_p())


@contextmanager
def _panel():
    """Asks the screen of a laptop. Yields None when there is none."""
    import ctypes
    from ctypes import wintypes
    system = ctypes.WinDLL("kernel32", use_last_error=True)
    system.CreateFileW.restype = wintypes.HANDLE
    handle = system.CreateFileW(r"\\.\LCD", 0x80000000, 3, None, 3, 0, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        yield None
        return

    def ask(code, data=b""):
        out, got = ctypes.create_string_buffer(256), wintypes.DWORD()
        fine = system.DeviceIoControl(wintypes.HANDLE(handle), code, data or None, len(data), out, 256, ctypes.byref(got), None)
        return out.raw[:got.value] if fine else None
    try:
        yield ask
    finally:
        system.CloseHandle(wintypes.HANDLE(handle))


@contextmanager
def _monitors():
    """Screens with a cable that can be asked for their brightness: [(handle, lowest, now, highest)]."""
    import ctypes
    from ctypes import wintypes
    user, screens = ctypes.windll.user32, ctypes.windll.dxva2

    class Physical(ctypes.Structure):
        _fields_ = [("handle", wintypes.HANDLE), ("name", ctypes.c_wchar * 128)]
    places, held, found = [], [], []
    note = ctypes.WINFUNCTYPE(ctypes.c_int, *[ctypes.c_void_p] * 4)(lambda place, *_: places.append(place) or 1)
    user.EnumDisplayMonitors(None, None, note, 0)
    try:
        for place in places:
            count = wintypes.DWORD()
            if screens.GetNumberOfPhysicalMonitorsFromHMONITOR(ctypes.c_void_p(place), ctypes.byref(count)) and count.value:
                group = (Physical * count.value)()
                if screens.GetPhysicalMonitorsFromHMONITOR(ctypes.c_void_p(place), count, group):
                    held.append((count, group))
                    for one in group:
                        low, now, high = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                        if screens.GetMonitorBrightness(wintypes.HANDLE(one.handle), ctypes.byref(low), ctypes.byref(now), ctypes.byref(high)) and high.value > low.value:
                            found.append((one.handle, low.value, now.value, high.value))
        yield found, lambda handle, value: screens.SetMonitorBrightness(wintypes.HANDLE(handle), wintypes.DWORD(value))
    finally:
        for count, group in held:
            screens.DestroyPhysicalMonitors(count, group)


def _windows_brightness():
    with _panel() as ask:
        if ask and (now := ask(0x230498)) and len(now) == 3:
            return now[2] if now[0] == 2 else now[1]            # one value with the cable in, one on battery
    with _monitors() as (found, _):
        return round(100 * (found[0][2] - found[0][1]) / (found[0][3] - found[0][1])) if found else None


def _windows_set_brightness(percent):
    with _panel() as ask:
        if ask and (levels := ask(0x230494)):
            nearest = min(levels, key=lambda level: abs(level - percent))
            if ask(0x23049C, bytes((3, nearest, nearest))) is not None:
                return
    with _monitors() as (found, put):
        for handle, low, _, high in found:
            put(handle, low + round((high - low) * percent / 100))


THEME = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def _windows_dark():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, THEME) as key:
            return not winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
    except OSError:
        return False


def _windows_set_dark(on):
    import ctypes
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, THEME) as key:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0 if on else 1)
    # Programs that are open change their colours when they are told.
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 300, None)


def _windows_power(what):
    import ctypes
    if what == "lock":
        if not ctypes.windll.user32.LockWorkStation():
            raise Trouble("Windows did not lock the screen")
    elif what == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(0, 0, 0):
            ctypes.windll.user32.PostMessageW(0xFFFF, 0x112, 0xF170, 2)         # newer laptops fall asleep when their screen goes dark
    else:
        # Without a waiting time, so that Windows lets programs with unsaved work ask first.
        run("shutdown", *{"off": ("/s", "/hybrid", "/t", "0"), "restart": ("/r", "/t", "0"), "log out": ("/l",)}[what])


# Linux --------------------------------------------------------------------------------------------------------------------------------


def _linux_sound():
    """(percent, muted), or None without a sound server."""
    if which("wpctl"):
        said = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
        found = re.search(r"([\d.]+)(.*)", said)
        return (round(float(found[1]) * 100), "MUTED" in found[2]) if found else None
    if which("pactl"):
        found = re.search(r"(\d+)%", run("pactl", "get-sink-volume", "@DEFAULT_SINK@"))
        return (int(found[1]), "yes" in run("pactl", "get-sink-mute", "@DEFAULT_SINK@")) if found else None
    return None


def _linux_set_volume(percent):
    if which("wpctl"):
        run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{percent / 100:.2f}")
    else:
        run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{percent}%")


def _linux_set_mute(on):
    if which("wpctl"):
        run("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", str(int(on)))
    else:
        run("pactl", "set-sink-mute", "@DEFAULT_SINK@", str(int(on)))


def _backlight():
    return next(iter(sorted(Path("/sys/class/backlight").glob("*"))), None)


def _linux_brightness():
    light = _backlight()
    if light:
        return round(100 * int((light / "brightness").read_text()) / max(1, int((light / "max_brightness").read_text())))
    if which("ddcutil"):
        found = re.search(r"C (\d+) (\d+)", run("ddcutil", "getvcp", "10", "--brief"))
        return round(100 * int(found[1]) / int(found[2])) if found else None
    return None


def _linux_set_brightness(percent):
    light = _backlight()
    if not light:
        run("ddcutil", "setvcp", "10", str(percent))
        return
    # The session may do this without the rights of an administrator.
    run("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session", "SetBrightness", "ssu",
        "backlight", light.name, str(round(int((light / "max_brightness").read_text()) * percent / 100)))


def _linux_dark():
    return "dark" in run("gsettings", "get", "org.gnome.desktop.interface", "color-scheme") if which("gsettings") else None


def _linux_set_dark(on):
    run("gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-dark" if on else "default")


def _linux_power(what):
    if what == "lock":
        run("loginctl", "lock-session")
    elif what == "log out":
        run("loginctl", "terminate-session", "self")
    else:
        run("systemctl", {"off": "poweroff", "restart": "reboot", "sleep": "suspend"}[what])


# For everyone -------------------------------------------------------------------------------------------------------------------------

NAMES = {"volume": "volume|sound volume|system volume|master volume|sound level|loudness|volumen|volumen del sistema|nivel de sonido",
         "mute": "mute|muted|silent|silence|silent mode|mute sound|silencio|silenciar|modo silencio",
         "brightness": "brightness|screen brightness|display brightness|backlight|brillo|brillo de la pantalla|brillo de pantalla",
         "dark mode": "dark mode|dark theme|dark|night mode|modo oscuro|tema oscuro|modo noche"}
SWITCHES = [Switch("volume", NAMES["volume"], True, _windows_volume, _windows_set_volume), Switch("mute", NAMES["mute"], False, _windows_mute, _windows_set_mute),
            Switch("brightness", NAMES["brightness"], True, _windows_brightness, _windows_set_brightness),
            Switch("dark mode", NAMES["dark mode"], False, _windows_dark, _windows_set_dark)] if WINDOWS else [
    Switch("volume", NAMES["volume"], True, lambda: (_linux_sound() or (None,))[0], _linux_set_volume),
    Switch("mute", NAMES["mute"], False, lambda: (_linux_sound() or (0, None))[1], _linux_set_mute),
    Switch("brightness", NAMES["brightness"], True, _linux_brightness, _linux_set_brightness),
    Switch("dark mode", NAMES["dark mode"], False, _linux_dark, _linux_set_dark)] if sys.platform.startswith("linux") else []
AMOUNTS = [(r"max(?:imum)?|full|all the way(?: up)?|highest|(?:el |al )?maximo|(?:a )?tope|todo", 100), (r"half|(?:the )?middle|(?:la |a la )?mitad|medio", 50),
           (r"min(?:imum)?|zero|lowest|nothing|(?:el |al )?minimo|cero", 0)]


class Switches:
    """What this computer has of them."""

    def __init__(self, switches=None, power=None):
        self.all = SWITCHES if switches is None else switches
        # With pretend switches, as in every test, nothing may lock, stop or restart the real computer.
        self._power = power or ((_windows_power if WINDOWS else _linux_power) if switches is None else lambda what: None)

    def find(self, name):
        said = re.sub(r"^(?:the|my|el|la|mi) ", "", plain(name).strip())
        return next((one for one in self.all if said in one.names.split("|") and self.read(one) is not None), None)

    @staticmethod
    def read(switch):
        try:
            return switch.read()
        except (Trouble, OSError, ValueError):
            return None

    def set(self, switch, value):
        """The state before and the one that is read afterwards. A screen needs a moment until it tells its new brightness."""
        before, wanted = self.read(switch), max(0, min(100, round(value))) if switch.amount else bool(value)
        switch.write(wanted)
        end = time.monotonic() + 1.5
        while (now := self.read(switch)) is None or abs(now - wanted) > switch.amount:
            if time.monotonic() > end:
                break
            time.sleep(0.03)
        return before, now

    def do(self, switch, value, say):
        """Set it, and say what is true afterwards. `value` may be words, such as “50 %”, “max”, “+10” or “off”."""
        before = self.read(switch)
        if isinstance(value, str):
            value = self._meant(switch, value, before)
        if value is None or before is None:
            return Act(False, say("no switch", name=switch.name), "failed")
        try:
            if switch.name == "volume" and value > before and (mute := self.find("mute")) and self.read(mute):
                self.set(mute, False)               # louder, but silent: nobody means that
            _, now = self.set(switch, value)
        except (Trouble, OSError) as problem:
            return Act(False, f"{say('no switch', name=switch.name)} {problem}", "failed")
        if switch.amount:
            wanted = max(0, min(100, round(value)))
            if now is None or abs(now - wanted) > 3 and abs(now - before) <= 1:
                return Act(False, say("switch stays", name=switch.name, now=f"{now} %"), "unchanged")
            return Act(True, say(switch.name if now != before else f"{switch.name}, same", now=now, before=before), "done" if now != before else "already")
        if now != bool(value):
            return Act(False, say("switch stays", name=switch.name, now="on" if now else "off"), "unchanged")
        volume = self.find("volume")
        return Act(True, say(f"{switch.name}, {'on' if now else 'off'}", percent=self.read(volume) if volume else "–"), "done" if now != before else "already")

    @staticmethod
    def _meant(switch, words, before):
        said = plain(words).strip(" .%")
        if not switch.amount:
            return {"on": True, "yes": True, "true": True, "1": True, "si": True, "activado": True, "prendido": True, "encendido": True, "off": False, "no": False,
                    "false": False, "0": False, "desactivado": False, "apagado": False}.get(said)
        if found := re.match(r"([+-]?)\s*(\d{1,3})\b", said):
            return {"+": before or 0, "-": before or 0}.get(found[1], 0) + int(found[2]) * (-1 if found[1] == "-" else 1)
        return next((amount for form, amount in AMOUNTS if re.fullmatch(form, said)), None)

    def power(self, what):
        """"lock", "sleep", "off", "restart" or "log out"."""
        self._power(what)


__all__ = ["Switch", "Switches"]

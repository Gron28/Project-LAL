"""What needs no model once it is clear what is meant: the reminders, the switches of the computer (sound, brightness, dark mode, power), its battery.

Claude says what is wanted (core/abilities.py), and here it is done.
"""
from __future__ import annotations

from contextlib import suppress
import sys

from .basics import Result, Stopped, Trouble
from .remind import Remind
from .switches import Switches


class Quick:
    def __init__(self, owner, store, screen=lambda: None, guide=lambda: None, switches=None, remind=None):
        """`screen()` gives the Desktop, or None; `guide()` the Guide. Both are asked only when needed."""
        self.owner, self.store, self.screen, self.guide = owner, store, screen, guide
        self.switches = switches or Switches([])
        self.remind = remind or Remind(owner, store, self.ring, screen, battery)

    @property
    def timers(self):
        """[(when, what, the thing itself)] for which the program must not end, because it said that it would tell the owner."""
        return self.remind.soon()

    def ring(self, words, say):
        """A reminder that is due, or something that was waited for."""
        self.owner.tell("note", words, bell=True)
        guide = self.guide() if self.screen() else None
        if guide:
            with suppress(Trouble, Stopped):    # it was told already; the card on the screen is only the second way
                guide.remind(words, say)

    def close(self):
        self.remind.bell.close()

    def wished(self, name, value, say):
        """Sound, brightness and dark mode are set at once. Before the power goes, the owner is asked."""
        if name != "power":
            switch = self.switches.find(name)
            if not switch:
                return None
            act = self.switches.do(switch, value, say)
            return Result("done" if act.ok else "failed", act.text, proof=[act.text] if act.ok else [], path="code")
        if value in ("off", "restart", "log out") and not self.owner.allows(say(f"power, {value}")):
            return Result("declined", say("declined"), path="code")
        self.switches.power(value)
        return Result("done", say("locked" if value == "lock" else "power, done"), path="code")


def battery():
    """(percent, whether it is plugged in), or None for a computer without a battery."""
    if sys.platform == "win32":
        import ctypes

        class Power(ctypes.Structure):
            _fields_ = [("line", ctypes.c_byte), ("flag", ctypes.c_byte), ("percent", ctypes.c_ubyte), ("saver", ctypes.c_byte),
                        ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        power = Power()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)) and power.percent <= 100:
            return power.percent, power.line == 1
        return None
    from pathlib import Path
    for folder in Path("/sys/class/power_supply").glob("BAT*"):
        try:
            return int((folder / "capacity").read_text()), (folder / "status").read_text().strip() != "Discharging"
        except (OSError, ValueError):
            continue
    return None

"""LAL Air is started by the system when a reminder is due, if the owner allowed it: by the Task Scheduler of Windows, or by a timer of systemd.

There is one entry for all reminders. It is written anew whenever the list changes and removed with the last reminder. It starts the same window as
the icon on the desktop; the microphone stays closed, and the bell in there tells what is due. A computer that is off starts nothing: then the entry
starts LAL Air when the computer is on again and the owner has signed in, and the reminder is told late.
"""
from __future__ import annotations

from datetime import timedelta
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from .basics import which

NAME = "LAL Air reminders"
UNIT = "lal-air-reminders"
MOST = 40                                   # the scheduler takes 48 beginnings for one task
WEEK = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
YEAR = "January February March April May June July August September October November December".split()


def escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class Wakeup:
    """`run(arguments)` runs a program and returns (whether it went well, what it wrote). Tests give one that only notes them."""

    def __init__(self, command=None, system=sys.platform, run=None, folder=None):
        self.system, self.run = system, run or _run
        self.command = command or _command
        self.folder = Path(folder or os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"

    def able(self):
        """Whether this system can do it at all."""
        return bool(which("schtasks") if self.system == "win32" else which("systemctl") and Path("/run/systemd/system").exists())

    def set(self, reminders):
        """Writes the entry for these reminders, or removes it when there are none. Returns "" or what went wrong."""
        if not reminders:
            return self.clear()
        try:
            return self._windows(reminders) if self.system == "win32" else self._linux(reminders)
        except (OSError, subprocess.SubprocessError) as problem:
            return str(problem)

    def clear(self):
        try:
            if self.system == "win32":
                self.run(["schtasks", "/Delete", "/TN", NAME, "/F"])        # an error only says that there was none
                return ""
            if (self.folder / f"{UNIT}.timer").exists():
                self.run(["systemctl", "--user", "disable", "--now", f"{UNIT}.timer"])
                for kind in ("timer", "service"):
                    (self.folder / f"{UNIT}.{kind}").unlink(missing_ok=True)
                self.run(["systemctl", "--user", "daemon-reload"])
            return ""
        except (OSError, subprocess.SubprocessError) as problem:
            return str(problem)

    # Windows -----------------------------------------------------------------------------------------------------------

    def _windows(self, reminders):
        handle, name = tempfile.mkstemp(prefix="lal-air-", suffix=".xml")
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(self.task(reminders).encode("utf-16"))           # the only writing that schtasks reads surely
            good, said = self.run(["schtasks", "/Create", "/TN", NAME, "/XML", name, "/F"])
        finally:
            Path(name).unlink(missing_ok=True)
        return "" if good else said or "schtasks"

    def task(self, reminders):
        """The task as the scheduler wants it described."""
        program, *arguments = self.command()
        who = "\\".join(filter(None, (os.environ.get("USERDOMAIN"), os.environ.get("USERNAME"))))
        return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
 <RegistrationInfo>
  <Description>Opens LAL Air when it has to remind you of something. You can delete this task at any time.</Description>
 </RegistrationInfo>
 <Triggers>{"".join(map(self.trigger, reminders[:MOST]))}
 </Triggers>
 <Principals><Principal id="Author">
  {f"<UserId>{escape(who)}</UserId>" if who else ""}<LogonType>InteractiveToken</LogonType>
  <RunLevel>LeastPrivilege</RunLevel>
 </Principal></Principals>
 <Settings>
  <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
  <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
  <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
  <StartWhenAvailable>true</StartWhenAvailable>
  <WakeToRun>false</WakeToRun>
  <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
 </Settings>
 <Actions Context="Author"><Exec>
  <Command>{escape(program)}</Command>
  <Arguments>{escape(subprocess.list2cmdline(arguments))}</Arguments>
 </Exec></Actions>
</Task>
"""

    @staticmethod
    def trigger(item):
        """One beginning. What comes again does so without LAL Air having to write the task anew."""
        begin, again = f"<StartBoundary>{item.when.isoformat(timespec='seconds')}</StartBoundary>", item.again
        if not again:
            return f"\n  <TimeTrigger>{begin}</TimeTrigger>"
        end = f"<EndBoundary>{again.until}T23:59:59</EndBoundary>" if again.until else ""
        if again.unit == "minute":
            often = f"<Repetition><Interval>PT{again.step}M</Interval></Repetition>" if again.step < 31 * 24 * 60 else ""      # the longest it takes
            return f"\n  <TimeTrigger>{often}{begin}{end if often else ''}</TimeTrigger>"
        if again.unit == "day":
            how = f"<ScheduleByDay><DaysInterval>{again.step}</DaysInterval></ScheduleByDay>"
        elif again.unit == "week":
            days = "".join(f"<{WEEK[day]} />" for day in again.days)
            how = f"<ScheduleByWeek><WeeksInterval>{again.step}</WeeksInterval><DaysOfWeek>{days}</DaysOfWeek></ScheduleByWeek>"
        else:
            first = item.when.month - 1
            months = [YEAR[first]] if again.unit == "year" else YEAR if 12 % again.step else [YEAR[(first + i) % 12] for i in range(0, 12,
                again.step)]
            day = f"<Day>{again.number}</Day>" if again.number < 31 else "<Day>Last</Day>"
            how = (f"<ScheduleByMonth><DaysOfMonth>{day}</DaysOfMonth><Months>{''.join(f'<{month} />' for month in YEAR if month in months)}</Months>"
                   "</ScheduleByMonth>")
        return f"\n  <CalendarTrigger>{begin}{end}{how}</CalendarTrigger>"

    # Linux -------------------------------------------------------------------------------------------------------------

    def _linux(self, reminders):
        self.folder.mkdir(parents=True, exist_ok=True)
        for kind, text in self.units(reminders).items():
            (self.folder / f"{UNIT}.{kind}").write_text(text, encoding="utf-8", newline="\n")
        for order in (["daemon-reload"], ["enable", f"{UNIT}.timer"], ["restart", f"{UNIT}.timer"]):
            good, said = self.run(["systemctl", "--user", *order])
            if not good:
                return said or "systemctl"
        return ""

    def units(self, reminders):
        """The two files of systemd. The next times are written out one by one: LAL Air writes them anew each time that it tells something."""
        times = sorted({when for item in reminders for when in _coming(item)})[:MOST]
        quoted = lambda word: '"' + word.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'
        return {"service": "[Unit]\nDescription=LAL Air tells a reminder\n\n[Service]\nType=simple\n"
                           f"ExecStart={' '.join(map(quoted, self.command()))}\n",
                "timer": "[Unit]\nDescription=Reminders of LAL Air. You can delete this file at any time.\n\n[Timer]\n"
                         + "".join(f"OnCalendar={when:%Y-%m-%d %H:%M:%S}\n" for when in times)
                         + "Persistent=true\nAccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n"}


def _coming(item, count=8):
    """The next few times of a reminder."""
    when = item.when
    while when and count:
        yield when.replace(microsecond=0) + timedelta(seconds=bool(when.microsecond))
        when, count = item.again.next(when, item.clock) if item.again else None, count - 1


def _command():
    from .shortcut import _start
    program, arguments = _start("call")
    return [program, *arguments]


def _run(arguments):
    program = which(arguments[0])
    done = subprocess.run([program or arguments[0], *arguments[1:]], capture_output=True, stdin=subprocess.DEVNULL, timeout=20, text=True,
                          errors="replace",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return done.returncode == 0, (done.stderr or done.stdout).strip()


__all__ = ["Wakeup"]

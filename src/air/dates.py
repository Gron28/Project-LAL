"""The names of the months, and how something comes again: every Monday at eight, on the last day of every month."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

MONTHS = ("january|enero", "february|febrero", "march|marzo", "april|abril", "may|mayo", "june|junio", "july|julio", "august|agosto",
          "september|septiembre|setiembre", "october|octubre",
          "november|noviembre", "december|diciembre")


@dataclass
class Again:
    """How something comes again, as it stands in a file: every `step` days, weeks, months or years, or so many minutes."""
    unit: str                               # minute, day, week, month or year
    step: int = 1
    days: tuple = ()                        # of the week, 0 is Monday
    number: int = 0                         # the day of the month; 31 is the last one of every month
    month: int = 0
    since: str = ""                         # the first date, or for minutes the first moment: from there the steps are counted
    until: str = ""                         # the last date

    def on(self, day):
        """Whether it comes on this date."""
        since = date.fromisoformat(self.since[:10]) if self.since else day
        if day < since or self.until and day > date.fromisoformat(self.until):
            return False
        if self.unit == "day":
            return (day - since).days % self.step == 0
        if self.unit == "week":
            monday = since - timedelta(days=since.weekday())
            return day.weekday() in self.days and (day - monday).days // 7 % self.step == 0
        last = (date(day.year + day.month // 12, day.month % 12 + 1, 1) - timedelta(days=1)).day
        if day.day != min(self.number, last):
            return False
        return day.month == self.month and (day.year - since.year) % self.step == 0 if self.unit == "year" else \
            ((day.year - since.year) * 12 + day.month - since.month) % self.step == 0

    def next(self, after, clock):
        """The first moment later than `after`, or None when it is over."""
        if self.unit == "minute":
            first, size = datetime.fromisoformat(self.since), timedelta(minutes=self.step)
            when = first if first > after else first + size * ((after - first) // size + 1)
            return None if self.until and when.date() > date.fromisoformat(self.until) else when
        start = max(after.date(), date.fromisoformat(self.since[:10]) if self.since else after.date())
        for far in range(366 * (4 * self.step + 1) if self.unit == "year" else 31 * self.step + 62):
            day = start + timedelta(days=far)
            when = datetime.combine(day, time(*clock))
            if when > after and self.on(day):
                return when
            if self.until and day > date.fromisoformat(self.until):
                break
        return None

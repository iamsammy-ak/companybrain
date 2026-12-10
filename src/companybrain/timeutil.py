"""Dates and timestamps.

Timestamps are stored as UTC ISO strings (``2026-03-18T09:30:00Z``); business dates as ``YYYY-MM-DD``. Periods such
as "last month" are computed from an explicit ``today`` so they can be pinned in tests.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta, timezone

MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
_MONTH_INDEX = {name: i + 1 for i, name in enumerate(MONTHS)}
_MONTH_INDEX.update({name[:3]: i + 1 for i, name in enumerate(MONTHS)})
_MONTH_INDEX["sept"] = 9


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_iso() -> str:
    return iso(utcnow())


def at(day: date, hour: int = 9, minute: int = 0) -> str:
    """A timestamp on ``day`` (used to backdate seeded records to the day they describe)."""
    return f"{day.isoformat()}T{hour:02d}:{minute:02d}:00Z"


def parse_day(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def long_date(day: date) -> str:
    """``18 March 2026`` (no locale dependence)."""
    return f"{day.day} {MONTHS[day.month - 1].capitalize()} {day.year}"


def month_name(day: date) -> str:
    return f"{MONTHS[day.month - 1].capitalize()} {day.year}"


def month_bounds(day: date) -> tuple[date, date]:
    return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])


def previous_month(day: date) -> tuple[date, date]:
    last = day.replace(day=1) - timedelta(days=1)
    return month_bounds(last)


def quarter_bounds(day: date) -> tuple[date, date]:
    first_month = 3 * ((day.month - 1) // 3) + 1
    start = date(day.year, first_month, 1)
    end_month = first_month + 2
    return start, date(day.year, end_month, calendar.monthrange(day.year, end_month)[1])


def previous_quarter(day: date) -> tuple[date, date]:
    start, _ = quarter_bounds(day)
    return quarter_bounds(start - timedelta(days=1))


def weekday_on_or_before(day: date) -> date:
    """``day`` itself, or the Friday before it when it falls on a weekend."""
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DMY_TEXT = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(sorted(_MONTH_INDEX, key=len, reverse=True))
                       + r")\.?,?\s+(\d{4})\b", re.IGNORECASE)
_MDY_TEXT = re.compile(r"\b(" + "|".join(sorted(_MONTH_INDEX, key=len, reverse=True))
                       + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?,\s*(\d{4})\b", re.IGNORECASE)
_DMY_NUM = re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](\d{4})\b")


def find_dates(text: str) -> list[tuple[int, int, date]]:
    """``(start, end, date)`` for every explicit calendar date in ``text`` (ISO, ``12 March 2026``,
    ``March 12, 2026``, ``12/03/2026`` read as day/month/year), in text order."""
    found: list[tuple[int, int, date]] = []

    def add(match: re.Match[str], year: int, month: int, day: int) -> None:
        try:
            found.append((match.start(), match.end(), date(year, month, day)))
        except ValueError:
            return

    for m in _ISO_DATE.finditer(text):
        add(m, int(m.group(1)), int(m.group(2)), int(m.group(3)))
    for m in _DMY_TEXT.finditer(text):
        add(m, int(m.group(3)), _MONTH_INDEX[m.group(2).lower()], int(m.group(1)))
    for m in _MDY_TEXT.finditer(text):
        add(m, int(m.group(3)), _MONTH_INDEX[m.group(1).lower()], int(m.group(2)))
    for m in _DMY_NUM.finditer(text):
        add(m, int(m.group(3)), int(m.group(2)), int(m.group(1)))
    found.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    out: list[tuple[int, int, date]] = []
    for start, end, value in found:
        if out and start < out[-1][1]:
            continue
        out.append((start, end, value))
    return out

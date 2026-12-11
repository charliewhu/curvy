"""Shared test helpers."""

from __future__ import annotations

import datetime as dt


def business_days(start: dt.date, count: int) -> list[dt.date]:
    """Return ``count`` consecutive weekdays starting at ``start``."""
    days: list[dt.date] = []
    day = start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += dt.timedelta(days=1)
    return days

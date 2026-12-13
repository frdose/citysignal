"""Display times in Dubai and New York. Storage stays in UTC.

* Asia/Dubai: UTC+4 all year (Gulf Standard Time, GST).
* America/New_York: EST (UTC-5) / EDT (UTC-4) with US daylight saving time.

The IANA database (``zoneinfo``) is used when available. On Windows it comes from
the ``tzdata`` package; if neither is installed, built-in rules for these two zones
are used instead (US rules since 2007: daylight time from 02:00 on the second
Sunday of March to 02:00 on the first Sunday of November). Tests check that the
built-in rules agree with the IANA database.

Deadlines are stored as dates. They are shown as the end of that day in Dubai
(23:59 Gulf Standard Time) together with the same instant in New York.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

ZONES = (('Dubai', 'Asia/Dubai'), ('New York', 'America/New_York'))
DEADLINE_ZONE = 'Asia/Dubai'


def _load_zoneinfo():
    try:
        from zoneinfo import ZoneInfo
        return {key: ZoneInfo(key) for _, key in ZONES}
    except Exception:  # ZoneInfoNotFoundError on Windows without tzdata, or no zoneinfo module
        return None


_ZONEINFO = _load_zoneinfo()
TZ_SOURCE = 'IANA time zone database' if _ZONEINFO else 'built-in rules for Dubai and New York'


def _nth_sunday(year, month, n):
    first = date(year, month, 1)
    first_sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    return first_sunday + timedelta(weeks=n - 1)


def _new_york_offset(utc_dt):
    """Built-in US Eastern rules (valid from 2007)."""
    year = utc_dt.year
    start = datetime.combine(_nth_sunday(year, 3, 2), time(7, 0), timezone.utc)   # 02:00 EST = 07:00 UTC
    end = datetime.combine(_nth_sunday(year, 11, 1), time(6, 0), timezone.utc)   # 02:00 EDT = 06:00 UTC
    if start <= utc_dt < end:
        return timedelta(hours=-4), 'EDT'
    return timedelta(hours=-5), 'EST'


def to_zone(utc_dt, key, use_builtin=False):
    """(local datetime, abbreviation) for an aware UTC datetime."""
    utc_dt = utc_dt.astimezone(timezone.utc)
    if _ZONEINFO and not use_builtin:
        local = utc_dt.astimezone(_ZONEINFO[key])
        abbr = local.tzname()
        return local, ('GST' if key == 'Asia/Dubai' and abbr in ('+04', 'GST') else abbr)
    if key == 'Asia/Dubai':
        return utc_dt.astimezone(timezone(timedelta(hours=4), 'GST')), 'GST'
    offset, abbr = _new_york_offset(utc_dt)
    return utc_dt.astimezone(timezone(offset, abbr)), abbr


def parse_utc(value):
    """Stored timestamps are ISO 8601 in UTC; naive values are treated as UTC."""
    if value in (None, ''):
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    return (dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt).astimezone(timezone.utc)


def _day(dt):
    return f"{dt.day} {dt.strftime('%b %Y')}"


def both(value, use_builtin=False):
    """{'Dubai': '31 Oct 2026, 19:40 GST', 'New York': '31 Oct 2026, 15:40 EDT', 'UTC': ...} or None."""
    dt = parse_utc(value)
    if dt is None:
        return None
    out = {}
    for label, key in ZONES:
        local, abbr = to_zone(dt, key, use_builtin)
        out[label] = f"{_day(local)}, {local.strftime('%H:%M')} {abbr}"
    out['UTC'] = dt.strftime('%Y-%m-%d %H:%M UTC')
    return out


def timestamp(value, use_builtin=False):
    """One line: '31 Oct 2026, 19:40 Dubai · 15:40 New York (EDT)'; New York date shown when it differs."""
    dt = parse_utc(value)
    if dt is None:
        return '—'
    dubai, _ = to_zone(dt, 'Asia/Dubai', use_builtin)
    ny, abbr = to_zone(dt, 'America/New_York', use_builtin)
    ny_text = (f"{ny.strftime('%H:%M')}" if ny.date() == dubai.date() else f"{_day(ny)}, {ny.strftime('%H:%M')}")
    return f"{_day(dubai)}, {dubai.strftime('%H:%M')} Dubai · {ny_text} New York ({abbr})"


def deadline_instant(value):
    """End of the stated day in Dubai, as UTC."""
    if value in (None, ''):
        return None
    day = value if isinstance(value, date) and not isinstance(value, datetime) else date.fromisoformat(str(value)[:10])
    return datetime.combine(day, time(23, 59), timezone(timedelta(hours=4))).astimezone(timezone.utc)


def deadline(value, use_builtin=False):
    """'5 Nov 2026 · 23:59 Dubai / 15:59 New York (EST)'."""
    instant = deadline_instant(value)
    if instant is None:
        return '—'
    dubai, _ = to_zone(instant, 'Asia/Dubai', use_builtin)
    ny, abbr = to_zone(instant, 'America/New_York', use_builtin)
    ny_text = ny.strftime('%H:%M') if ny.date() == dubai.date() else f"{_day(ny)} {ny.strftime('%H:%M')}"
    return f"{_day(dubai)} · 23:59 Dubai / {ny_text} New York ({abbr})"


def day_label(value):
    if value in (None, ''):
        return '—'
    return _day(date.fromisoformat(str(value)[:10]))

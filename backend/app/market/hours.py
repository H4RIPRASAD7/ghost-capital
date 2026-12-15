"""Trading session rules. NYSE holidays are hard-coded for 2026-2027: extend yearly."""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

NYSE_HOLIDAYS = {
    date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16), date(2026, 4, 3), date(2026, 5, 25),
    date(2026, 6, 19), date(2026, 7, 3), date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
    date(2027, 1, 1), date(2027, 1, 18), date(2027, 2, 15), date(2027, 3, 26), date(2027, 5, 31),
    date(2027, 6, 18), date(2027, 7, 5), date(2027, 9, 6), date(2027, 11, 25), date(2027, 12, 24),
}

# name -> (timezone, open, close, holidays modelled?)
SESSIONS = {
    "NYSE": ("America/New_York", time(9, 30), time(16, 0), True),
    "LSE": ("Europe/London", time(8, 0), time(16, 30), False),
    "XETRA": ("Europe/Berlin", time(9, 0), time(17, 30), False),
    "NSE": ("Asia/Kolkata", time(9, 15), time(15, 30), False),
    "TSE": ("Asia/Tokyo", time(9, 0), time(15, 30), False),
}


def session_open(session: str, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if session == "24x7":
        return True
    if session == "FX":
        # Spot FX: Sunday 17:00 to Friday 17:00 New York time
        ny = now.astimezone(ZoneInfo("America/New_York"))
        wd, t = ny.weekday(), ny.time()
        if wd == 5:
            return False
        if wd == 6:
            return t >= time(17, 0)
        if wd == 4:
            return t < time(17, 0)
        return True
    if session not in SESSIONS:
        return False
    tz, open_t, close_t, holidays = SESSIONS[session]
    local = now.astimezone(ZoneInfo(tz))
    if local.weekday() >= 5:
        return False
    if holidays and local.date() in NYSE_HOLIDAYS:
        return False
    return open_t <= local.time() < close_t


def next_change(session: str, now: datetime | None = None) -> datetime | None:
    """When the session next closes (if open now) or opens (if closed), in UTC. None for 24x7 / FX."""
    from datetime import timedelta
    if session not in SESSIONS:
        return None
    now = now or datetime.now(timezone.utc)
    tz, open_t, close_t, holidays = SESSIONS[session]
    z = ZoneInfo(tz)
    local = now.astimezone(z)
    if session_open(session, now):
        return datetime.combine(local.date(), close_t, z).astimezone(timezone.utc)
    for add in range(0, 10):
        d = local.date() + timedelta(days=add)
        if d.weekday() >= 5 or (holidays and d in NYSE_HOLIDAYS):
            continue
        start = datetime.combine(d, open_t, z)
        if start > local:
            return start.astimezone(timezone.utc)
    return None


def global_status(now: datetime | None = None) -> list[dict]:
    rows = []
    for name, (tz, o, c, hol) in SESSIONS.items():
        nc = next_change(name, now)
        rows.append({"market": name, "open": session_open(name, now), "timezone": tz,
                     "hours": f"{o:%H:%M}-{c:%H:%M}", "holidays_modelled": hol,
                     "next_change": nc.isoformat() if nc else None})
    rows.append({"market": "CRYPTO", "open": True, "timezone": "UTC", "hours": "24x7", "holidays_modelled": True})
    rows.append({"market": "FX", "open": session_open("FX", now), "timezone": "America/New_York",
                 "hours": "Sun 17:00 - Fri 17:00", "holidays_modelled": False})
    return rows

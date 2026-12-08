"""Time-aware availability (Swiggy 24/7).

In demo mode this reads the seeded RestaurantSchedule rows. It never claims real-time
availability: every result carries the data source so the interface can label it.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import get_settings
from app.models import RestaurantSchedule

SLOTS = ("breakfast", "lunch", "evening", "late_night")
SLOT_LABELS = {
    "breakfast": "Breakfast",
    "lunch": "Lunch",
    "evening": "Evening & dinner",
    "late_night": "Late night",
}


def tz() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def resolve_now(at: datetime | str | None = None) -> datetime:
    """Current campus time, or a simulated time for demos ('23:45' or an ISO datetime)."""
    now = datetime.now(tz())
    if at is None or at == "":
        return now
    if isinstance(at, datetime):
        return at.astimezone(tz()) if at.tzinfo else at.replace(tzinfo=tz())
    try:
        if len(at) <= 5 and ":" in at:
            hh, mm = (int(x) for x in at.split(":"))
            return now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        parsed = datetime.fromisoformat(at)
        return parsed.astimezone(tz()) if parsed.tzinfo else parsed.replace(tzinfo=tz())
    except ValueError:
        return now


def meal_slot(dt: datetime) -> str:
    h = dt.hour
    if 6 <= h < 11:
        return "breakfast"
    if 11 <= h < 16:
        return "lunch"
    if 16 <= h < 22:
        return "evening"
    return "late_night"


@dataclass
class Availability:
    is_open: bool
    closes_at: str | None  # "02:00"
    opens_at: str | None  # next opening time, when closed
    minutes_to_open: int | None
    label: str


def _windows_for(schedules: list[RestaurantSchedule], dow: int) -> list[tuple[time, time]]:
    return [(s.open_time, s.close_time) for s in schedules if s.day_of_week == dow]


def availability(schedules: list[RestaurantSchedule], dt: datetime) -> Availability:
    dow, t = dt.weekday(), dt.time()
    # Today's windows (including ones that run past midnight)
    for open_t, close_t in _windows_for(schedules, dow):
        overnight = close_t <= open_t
        if (not overnight and open_t <= t < close_t) or (overnight and t >= open_t):
            return Availability(True, close_t.strftime("%H:%M"), None, None, f"Open till {_fmt(close_t)}")
    # Yesterday's overnight windows still running after midnight
    for open_t, close_t in _windows_for(schedules, (dow - 1) % 7):
        if close_t <= open_t and t < close_t:
            return Availability(True, close_t.strftime("%H:%M"), None, None, f"Open till {_fmt(close_t)}")
    # Closed: find the next opening in the coming 7 days
    for offset in range(0, 8):
        day = dt + timedelta(days=offset)
        starts = sorted(o for o, _ in _windows_for(schedules, day.weekday()))
        for o in starts:
            candidate = day.replace(hour=o.hour, minute=o.minute, second=0, microsecond=0)
            if candidate > dt:
                mins = int((candidate - dt).total_seconds() // 60)
                when = _fmt(o) if offset == 0 else f"{candidate.strftime('%a')} {_fmt(o)}"
                return Availability(False, None, o.strftime("%H:%M"), mins, f"Opens {when}")
    return Availability(False, None, None, None, "Closed")


def _fmt(t: time) -> str:
    if t == time(0, 0):
        return "midnight"
    return datetime.combine(datetime.today(), t).strftime("%I:%M %p").lstrip("0")


def availability_score(av: Availability) -> float:
    """A in the ranking formula: open now = 1, opening within the hour tapers, otherwise 0."""
    if av.is_open:
        return 1.0
    if av.minutes_to_open is not None and av.minutes_to_open <= 60:
        return 0.5 * (1 - av.minutes_to_open / 60)
    return 0.0

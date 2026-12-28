"""Timezone-aware timestamps for app records (Indian Standard Time)."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def as_ist_timestamp(value):
    """Convert the same instant to IST; reject timestamps with unknown zones."""
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("A timezone is required to convert a timestamp to IST")
    return parsed.astimezone(IST).isoformat()

"""
Times are stored in the database in UTC (like created_at = datetime.utcnow).
Bangladesh is always UTC+6 (no daylight saving), so converting is simple.
"""
from datetime import datetime, timedelta, timezone

BD_TZ = timezone(timedelta(hours=6), "Asia/Dhaka")


def utc_now():
    """Naive UTC 'now', the same kind of value as datetime.utcnow()."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def bd_to_utc(local_naive):
    """A time typed by a user in Bangladesh -> naive UTC for the database."""
    return local_naive.replace(tzinfo=BD_TZ).astimezone(timezone.utc).replace(tzinfo=None)


def utc_to_bd(utc_naive):
    """A naive UTC time from the database -> Bangladesh time (for display)."""
    return utc_naive.replace(tzinfo=timezone.utc).astimezone(BD_TZ)

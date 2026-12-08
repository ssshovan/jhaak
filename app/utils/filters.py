"""
Jinja template filters:
  {{ product.price|taka }}        ->  ৳1,899
  {{ deal.deadline|bd_datetime }} ->  Wed 10 Dec, 9:00 PM   (Bangladesh time)
  {{ deal.deadline|time_left }}   ->  2d 4h left   /  Ended
"""
from app.utils.timezone import utc_now, utc_to_bd


def taka(amount):
    if amount is None:
        return ""
    value = float(amount)
    if value == int(value):
        return f"৳{int(value):,}"
    return f"৳{value:,.2f}"


def bd_datetime(utc_naive):
    if utc_naive is None:
        return ""
    local = utc_to_bd(utc_naive)
    return local.strftime("%a %d %b, %I:%M %p").replace(" 0", " ")


def time_left(utc_naive):
    """Short countdown text for a deadline stored in UTC."""
    seconds = int((utc_naive - utc_now()).total_seconds())
    if seconds <= 0:
        return "Ended"
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return f"{days}d {hours}h left"
    if hours:
        return f"{hours}h {minutes}m left"
    return f"{max(minutes, 1)}m left"


def iso_utc(utc_naive):
    """UTC time as text JavaScript understands: 2026-12-11T15:00:00Z (for the live countdown)."""
    return utc_naive.strftime("%Y-%m-%dT%H:%M:%SZ")


def register_filters(app):
    app.add_template_filter(taka, "taka")
    app.add_template_filter(bd_datetime, "bd_datetime")
    app.add_template_filter(time_left, "time_left")
    app.add_template_filter(iso_utc, "iso_utc")

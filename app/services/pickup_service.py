"""Business logic for pickup points and address search."""

import json
import time
from threading import Lock
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.extensions import db
from app.models.pickup_point import PickupPoint


class GeocodingUnavailable(Exception):
    """Raised when the Nominatim service cannot be reached."""


# Simple in-memory cache and rate limiter for the public Nominatim API.
_nominatim_cache = {}
_nominatim_lock = Lock()
_last_nominatim_request_at = 0.0


def search_addresses(query):
    global _last_nominatim_request_at

    query = " ".join(query.split())

    if len(query) < 3:
        return []

    cache_key = query.casefold()

    with _nominatim_lock:
        if cache_key in _nominatim_cache:
            return _nominatim_cache[cache_key]

        elapsed = time.monotonic() - _last_nominatim_request_at
        if elapsed < 1.1:
            time.sleep(1.1 - elapsed)

        params = urlencode({
            "q": query,
            "format": "jsonv2",
            "limit": 5,
            "addressdetails": 1,
        })

        req = Request(
            f"https://nominatim.openstreetmap.org/search?{params}",
            headers={
                "User-Agent": "Jhaak-CSE471/1.0 (pickup point address search)",
                "Accept": "application/json",
            },
        )

        _last_nominatim_request_at = time.monotonic()

        try:
            with urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError, OSError, ValueError, UnicodeError) as exc:
            raise GeocodingUnavailable from exc

        if not isinstance(data, list):
            raise GeocodingUnavailable

        results = []

        for item in data[:5]:
            try:
                lat = float(item["lat"])
                lon = float(item["lon"])
                address = str(item["display_name"]).strip()
            except (KeyError, TypeError, ValueError):
                continue

            if address:
                results.append({
                    "display_name": address,
                    "lat": lat,
                    "lon": lon,
                })

        _nominatim_cache[cache_key] = results
        return results


def get_all_points():
    return PickupPoint.query.order_by(
        PickupPoint.created_at.desc()
    ).all()


def create_point(form):
    point = PickupPoint(
        address=form.address.data.strip(),
        latitude=form.latitude.data,
        longitude=form.longitude.data,
        is_active=form.is_active.data
    )

    db.session.add(point)
    db.session.commit()

    return point


def update_point(point, form):
    point.address = form.address.data.strip()
    point.latitude = form.latitude.data
    point.longitude = form.longitude.data
    point.is_active = form.is_active.data

    db.session.commit()

    return point


def delete_point(point):
    db.session.delete(point)
    db.session.commit()
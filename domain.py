"""Pure business rules for Volquetear.

No Flask, no database: only plain Python, so it is easy to test and reuse.
All datetimes are timezone-aware and in UTC.
"""

import math
from datetime import datetime, timedelta, timezone

# --- Rule constants (from README) -------------------------------------------

EXPIRY_DAYS = 7               # a dumpster hides 7 days after being marked
MAX_MARK_DISTANCE_M = 200     # you can only mark within 200 m of yourself
EARTH_RADIUS_M = 6_371_000    # mean Earth radius, good enough for haversine
METERS_PER_DEG_LAT = 111_320  # approx. meters in one degree of latitude

# Stored format: fixed width, always UTC with "Z", so strings sort like dates
# (this lets SQLite compare expires_at > now as plain text).
ISO_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


# --- Time helpers -----------------------------------------------------------

def utc_now():
    """Current time in UTC, without microseconds (matches stored precision)."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def to_iso(dt):
    """datetime (UTC) -> '2026-12-07T20:50:00Z'."""
    return dt.astimezone(timezone.utc).strftime(ISO_FORMAT)


def from_iso(text):
    """'2026-12-07T20:50:00Z' -> aware datetime in UTC."""
    return datetime.strptime(text, ISO_FORMAT).replace(tzinfo=timezone.utc)


# --- Expiration and status --------------------------------------------------

def compute_expires_at(created_at):
    """expires_at = created_at + 7 days."""
    return created_at + timedelta(days=EXPIRY_DAYS)


def is_active(expires_at, now):
    """A dumpster is shown only while expires_at > now."""
    return expires_at > now


def age_in_days(created_at, now):
    """Whole days since it was marked (0 during the first 24 h)."""
    seconds = (now - created_at).total_seconds()
    return max(0, int(seconds // 86_400))  # never negative (clock skew)


def status_for_age(days):
    """Pin color by age: 0-2 green, 3-5 yellow, 6+ red."""
    if days <= 2:
        return "green"   # almost surely still there
    if days <= 5:
        return "yellow"  # maybe
    return "red"         # probably gone


# --- Geometry ---------------------------------------------------------------

def haversine_m(lat1, lng1, lat2, lng2):
    """Great-circle distance in meters between two lat/lng points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (math.sin(d_phi / 2) ** 2
         + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2)
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def is_within_radius(lat, lng, user_lat, user_lng, radius_m=MAX_MARK_DISTANCE_M):
    """True if (lat, lng) is at most radius_m away from the user."""
    return haversine_m(lat, lng, user_lat, user_lng) <= radius_m


def bounding_box(lat, lng, radius_m):
    """Square around a point, as (min_lat, max_lat, min_lng, max_lng).

    Cheap pre-filter for SQL; exact distance is checked afterwards with
    haversine. Does not handle the antimeridian (fine for this MVP).
    """
    d_lat = radius_m / METERS_PER_DEG_LAT
    # Longitude degrees shrink towards the poles; avoid dividing by ~0.
    cos_lat = max(math.cos(math.radians(lat)), 0.01)
    d_lng = radius_m / (METERS_PER_DEG_LAT * cos_lat)
    return lat - d_lat, lat + d_lat, lng - d_lng, lng + d_lng


# --- Input validation -------------------------------------------------------

def parse_coordinate(value, kind):
    """Turn value into a valid latitude or longitude float.

    kind is "lat" or "lng". Accepts numbers or numeric strings (query params).
    Raises ValueError with a readable message if invalid.
    """
    # bool is a subclass of int in Python: reject it explicitly.
    if value is None or isinstance(value, bool):
        raise ValueError(f"{kind} is required and must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{kind} must be a number")
    if not math.isfinite(number):
        raise ValueError(f"{kind} must be a finite number")
    limit = 90 if kind == "lat" else 180
    if not -limit <= number <= limit:
        raise ValueError(f"{kind} must be between -{limit} and {limit}")
    return number

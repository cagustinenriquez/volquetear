"""Tests for the pure business rules in domain.py."""

import math
import os
import sys
from datetime import datetime, timedelta, timezone

import pytest

# Make the project root importable when running "pytest" from anywhere.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import domain  # noqa: E402

T0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)

# Obelisco, Buenos Aires
OBELISCO = (-34.603722, -58.381592)


# --- Expiration -------------------------------------------------------------

def test_expires_at_is_created_plus_7_days():
    assert domain.compute_expires_at(T0) == T0 + timedelta(days=7)


def test_active_until_exactly_expiry():
    expires = domain.compute_expires_at(T0)
    assert domain.is_active(expires, expires - timedelta(seconds=1))
    assert not domain.is_active(expires, expires)  # rule is expires_at > now
    assert not domain.is_active(expires, expires + timedelta(days=1))


# --- Age and status ---------------------------------------------------------

@pytest.mark.parametrize("delta, expected_days", [
    (timedelta(0), 0),
    (timedelta(hours=23, minutes=59), 0),
    (timedelta(days=1), 1),
    (timedelta(days=2, hours=23), 2),
    (timedelta(days=6, hours=23), 6),
])
def test_age_in_days_is_floor(delta, expected_days):
    assert domain.age_in_days(T0, T0 + delta) == expected_days


def test_age_never_negative():
    assert domain.age_in_days(T0, T0 - timedelta(minutes=5)) == 0


@pytest.mark.parametrize("days, status", [
    (0, "green"), (1, "green"), (2, "green"),
    (3, "yellow"), (4, "yellow"), (5, "yellow"),
    (6, "red"), (7, "red"),
])
def test_status_by_age(days, status):
    assert domain.status_for_age(days) == status


# --- Distance ---------------------------------------------------------------

def test_haversine_same_point_is_zero():
    assert domain.haversine_m(*OBELISCO, *OBELISCO) == pytest.approx(0)


def test_haversine_one_degree_latitude():
    # 1 degree of latitude is ~111.2 km with R = 6371 km.
    assert domain.haversine_m(0, 0, 1, 0) == pytest.approx(111_195, rel=1e-3)


def test_haversine_is_symmetric():
    a, b = OBELISCO, (-34.6083, -58.3712)  # Plaza de Mayo
    assert domain.haversine_m(*a, *b) == pytest.approx(domain.haversine_m(*b, *a))


def _point_north(origin, meters):
    """Point `meters` north of origin (good enough for tests)."""
    return origin[0] + meters / 111_195, origin[1]


def test_within_radius_inside_and_outside():
    assert domain.is_within_radius(*_point_north(OBELISCO, 150), *OBELISCO)
    assert domain.is_within_radius(*_point_north(OBELISCO, 199), *OBELISCO)
    assert not domain.is_within_radius(*_point_north(OBELISCO, 201), *OBELISCO)
    assert not domain.is_within_radius(*_point_north(OBELISCO, 1000), *OBELISCO)


def test_within_custom_radius():
    assert domain.is_within_radius(*_point_north(OBELISCO, 900), *OBELISCO, radius_m=1000)


def test_bounding_box_contains_circle():
    min_lat, max_lat, min_lng, max_lng = domain.bounding_box(*OBELISCO, 2000)
    lat, lng = OBELISCO
    assert min_lat < lat < max_lat and min_lng < lng < max_lng
    # Edges are ~2000 m away from the center.
    assert domain.haversine_m(lat, lng, max_lat, lng) == pytest.approx(2000, rel=0.01)
    assert domain.haversine_m(lat, lng, lat, max_lng) == pytest.approx(2000, rel=0.01)


# --- Dates ------------------------------------------------------------------

def test_iso_round_trip_and_sortable():
    text = domain.to_iso(T0)
    assert text == "2026-12-01T12:00:00Z"
    assert domain.from_iso(text) == T0
    later = domain.to_iso(T0 + timedelta(days=3))
    assert later > text  # string order == time order (used by SQL)


def test_to_iso_converts_other_timezones_to_utc():
    buenos_aires = timezone(timedelta(hours=-3))
    local = datetime(2026, 12, 1, 9, 0, 0, tzinfo=buenos_aires)
    assert domain.to_iso(local) == "2026-12-01T12:00:00Z"


# --- Validation -------------------------------------------------------------

@pytest.mark.parametrize("value, kind, expected", [
    (-34.6, "lat", -34.6),
    ("-58.38", "lng", -58.38),
    (90, "lat", 90.0),
    (-180, "lng", -180.0),
])
def test_parse_coordinate_valid(value, kind, expected):
    assert domain.parse_coordinate(value, kind) == expected


@pytest.mark.parametrize("value, kind", [
    (None, "lat"), (True, "lat"), ("abc", "lat"), ([1], "lng"),
    (90.1, "lat"), (-180.5, "lng"), (math.nan, "lat"), (math.inf, "lng"), ("nan", "lat"),
])
def test_parse_coordinate_invalid(value, kind):
    with pytest.raises(ValueError):
        domain.parse_coordinate(value, kind)

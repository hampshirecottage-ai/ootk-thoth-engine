"""ootk.sky: the Sun and Moon's longitudes, the Moon's phase and the prompt's sky line.
Reference positions are PyEphem's apparent geocentric longitudes (of date)."""
from datetime import datetime, timezone

import pytest

from ootk import sky


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


def off(a, b):
    return abs((a - b + 180) % 360 - 180)


@pytest.mark.parametrize("when,sun,moon", [
    ("2000-01-01 12:00", 280.379, 223.328),
    ("2026-03-20 14:46", 0.004, 20.515),      # the March equinox
    ("2026-10-09 12:00", 196.218, 182.115),
    ("2044-07-15 00:00", 113.176, 345.945),
])
def test_longitudes_match_an_ephemeris(when, sun, moon):
    assert off(sky.sun_longitude(utc(when)), sun) < 0.02
    assert off(sky.moon_longitude(utc(when)), moon) < 0.1


def test_moon_phase():
    assert sky.moon_phase(0, 0) == ("New moon", 0)
    assert sky.moon_phase(10, 100) == ("First quarter", 50)
    assert sky.moon_phase(0, 60)[0] == "Waxing crescent" and sky.moon_phase(0, 120)[0] == "Waxing gibbous"
    assert sky.moon_phase(0, 180) == ("Full moon", 100)
    assert sky.moon_phase(90, 0)[0] == "Last quarter"
    assert sky.moon_phase(196.2, 182.1) == ("Waning crescent", 2)   # 9 Oct 2026, new moon on the 10th


def test_sky_line_names_each_body_with_its_decan_card():
    line = sky.sky_line(utc("2026-10-09 12:00"))
    assert line == ("Sun 16° Libra, decan 2 (3 of Swords) | Moon 2° Libra, decan 1 (2 of Swords) | "
                    "Moon waning crescent, 2% lit")

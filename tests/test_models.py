from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from pyephember2.pyephember2 import PointIndex, zone_apply_points

from custom_components.eph_controls_plus.models import (
    boost_end,
    point,
    remaining_minutes,
    supports_advance,
    supports_boost,
    temperature,
)


@pytest.mark.parametrize(
    "kind,boost,advance",
    [
        (2, True, True),
        (4, True, True),
        (514, True, True),
        (773, False, False),
        (999, False, False),
    ],
)
def test_capabilities(zone, kind, boost, advance):
    zone["deviceType"] = kind
    assert supports_boost(zone) == boost
    assert supports_advance(zone) == advance


def test_missing_point_is_unknown(zone):
    zone["pointDataList"] = []
    assert point(zone, PointIndex.BOOST_HOURS) is None
    assert remaining_minutes(zone) is None
    assert boost_end(zone) is None


def test_countdown(zone):
    now = datetime(2026, 11, 27, 12, tzinfo=UTC)
    zone_apply_points(zone, [(8, 2), (9, int(now.timestamp()))])
    assert boost_end(zone) == now + timedelta(hours=2)
    assert remaining_minutes(zone, now + timedelta(seconds=1)) == 120
    assert remaining_minutes(zone, now + timedelta(minutes=119, seconds=1)) == 1
    assert remaining_minutes(zone, now + timedelta(hours=3)) == 0
    zone_apply_points(zone, [(8, 0)])
    assert boost_end(zone) is None
    assert remaining_minutes(zone, now) == 0


def test_no_fabricated_countdown(zone):
    zone_apply_points(zone, [(8, 1), (9, 0)])
    assert remaining_minutes(zone) is None
    zone["deviceType"] = 514
    zone_apply_points(zone, [(13, 1), (9, 1795773600)])
    assert boost_end(zone) is None


@pytest.mark.parametrize("value", [float("nan"), float("inf"), 4.5, 35.5, 20.2, True])
def test_bad_temperature(value):
    with pytest.raises(ValueError):
        temperature(value)


@pytest.mark.parametrize("value", [5, 20.5, 35])
def test_valid_temperature(value):
    assert temperature(value) == value


def test_bad_raw_point(zone):
    data = deepcopy(zone)
    data["pointDataList"] = [{"pointIndex": 8, "value": "unreadable"}]
    assert point(data, PointIndex.BOOST_HOURS) is None

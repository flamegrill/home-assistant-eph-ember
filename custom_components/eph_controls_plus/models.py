"""Pure helpers: preserve unknown readings and device capability limits."""

import math
from datetime import UTC, datetime, timedelta

from pyephember2.pyephember2 import GetPointIndex, PointIndex

from .const import ADVANCE_TYPES, TIMED_BOOST_TYPES


def point(zone, index):
    """Read a point without treating an absent value as zero."""
    raw_index = GetPointIndex(zone, index)
    if zone.get("deviceType") == 514:
        raw_index = {
            PointIndex.BOILER_STATE: 18,
            PointIndex.BOOST_TIME: 15,
            PointIndex.ADVANCE_ACTIVE: 23,
        }.get(index, raw_index)
    for item in zone.get("pointDataList", []):
        if item.get("pointIndex") == raw_index:
            try:
                value = int(item["value"])
                if (
                    index == PointIndex.BOILER_STATE
                    and zone.get("deviceType") == 514
                    and value == 0
                ):
                    # PS2 programmer without a temperature probe reports its relay on 32.
                    return next(
                        (
                            int(p["value"])
                            for p in zone.get("pointDataList", [])
                            if p.get("pointIndex") == 32
                        ),
                        None,
                    )
                return value
            except KeyError, TypeError, ValueError:
                return None
    return None


def supports_boost(zone):
    """Known native timed boost protocols, including PS2 flag/end-time."""
    return zone.get("deviceType") in TIMED_BOOST_TYPES


def supports_advance(zone):
    """Advance has known semantics only on these controller types."""
    return zone.get("deviceType") in ADVANCE_TYPES


def boost_end(zone):
    """Use PS2's end timestamp, or legacy duration plus start timestamp."""
    if not supports_boost(zone):
        return None
    hours = point(zone, PointIndex.BOOST_HOURS)
    stamp = point(zone, PointIndex.BOOST_TIME)
    if hours is None or not 1 <= hours <= 3 or stamp is None or stamp <= 0:
        return None
    try:
        if zone.get("deviceType") == 514:
            return datetime.fromtimestamp(stamp, UTC) if hours == 1 else None
        return datetime.fromtimestamp(stamp, UTC) + timedelta(hours=hours)
    except OverflowError, OSError, ValueError:
        return None


def remaining_minutes(zone, now=None):
    """Round up the derived countdown; never invent a start timestamp."""
    hours = point(zone, PointIndex.BOOST_HOURS)
    if hours == 0 and supports_boost(zone):
        return 0
    end = boost_end(zone)
    if end is None:
        return None
    return max(0, math.ceil((end - (now or datetime.now(UTC))).total_seconds() / 60))


def temperature(value):
    """Validate a supported, finite temperature; reject booleans and NaN."""
    if isinstance(value, bool):
        raise ValueError("Temperature must be a number")
    number = float(value)
    if not math.isfinite(number) or not 5 <= number <= 35:
        raise ValueError("Temperature must be between 5 and 35 °C")
    if not math.isclose(number * 2, round(number * 2)):
        raise ValueError("Temperature must use 0.5 °C steps")
    return number


def boost_duration(value):
    """Validate half-hour increments; coordinator applies device limits."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or value not in (0.5, 1, 1.5, 2, 2.5, 3)
    ):
        raise ValueError("Boost duration must be 0.5 to 3 hours in half-hour steps")
    return int(value) if value == int(value) else value


def reported_temperature(raw, target=False):
    """Exclude absent probes and unconfigured targets."""
    try:
        value = int(raw)
    except ValueError, TypeError:
        return None
    if value == 4095 or (target and value == 0) or not -500 <= value <= 1500:
        return None
    return value / 10


def weekly_schedule(zone):
    """Copy only schedule fields; vendor program objects contain cycles."""
    names = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")

    def clock(raw):
        try:
            hour, tens = divmod(int(raw), 10)
        except ValueError, TypeError:
            return None
        if not 0 <= hour <= 24 or tens > 5 or (hour == 24 and tens):
            return None
        return f"{hour:02d}:{tens * 10:02d}"

    result = {}
    for day in zone.get("deviceDays", []):
        day_type = day.get("dayType")
        if not isinstance(day_type, int) or not 0 <= day_type <= 6:
            continue
        periods = []
        for number in range(1, 7):
            program = day.get(f"p{number}")
            if not isinstance(program, dict):
                continue
            start, end = clock(program.get("startTime")), clock(program.get("endTime"))
            if start is None or end is None or start == end:
                continue
            item = {"period": f"P{number}", "start": start, "end": end}
            temp = reported_temperature(program.get("temperature"), target=True)
            if temp is not None:
                item["temperature"] = temp
            periods.append(item)
        result[names[day_type]] = periods
    return result

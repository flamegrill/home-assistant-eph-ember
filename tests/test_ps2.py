"""PS2 wire encoding and state interpretation; no heating hardware is used."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock, patch

import pytest
from homeassistant.components.climate import HVACAction
from pyephember2.pyephember2 import PointIndex, zone_apply_points, zone_command_to_ints

from custom_components.eph_controls_plus.binary_sensor import EmberStatus
from custom_components.eph_controls_plus.client import EphEmber
from custom_components.eph_controls_plus.climate import EmberClimate
from custom_components.eph_controls_plus.diagnostics import async_get_config_entry_diagnostics
from custom_components.eph_controls_plus.models import boost_end, point, remaining_minutes


@pytest.fixture
def ps2(zone):
    zone["deviceType"] = 514
    zone["systemType"] = "EMBER-PS2"
    zone_apply_points(zone, [(11, 0), (13, 0), (15, 0), (18, 1)])
    return zone


@pytest.mark.parametrize("hours", [0.5, 1, 1.5, 2, 2.5, 3])
def test_ps2_boost_wire_format(ps2, hours):
    client = object.__new__(EphEmber)
    client._send_zone_commands = Mock(return_value=True)
    with patch("custom_components.eph_controls_plus.client.time.time", return_value=1800000000):
        assert client._set_zone_boost(ps2, None, hours)
    zone, commands = client._send_zone_commands.call_args.args
    assert [(c.index, c.value) for c in commands] == [(13, 1), (15, 1800000000 + int(hours * 3600))]
    assert zone_command_to_ints(zone, commands[0]) == [0, 13, 1, 1]
    encoded_end = zone_command_to_ints(zone, commands[1])
    assert encoded_end[:3] == [0, 15, 5]
    assert int.from_bytes(encoded_end[3:]) == 1800000000 + int(hours * 3600)


def test_ps2_cancel_clears_flag_and_end(ps2):
    client = object.__new__(EphEmber)
    client._send_zone_commands = Mock(return_value=True)
    assert client._set_zone_boost(ps2, None, 0, timestamp=None)
    assert [(c.index, c.value) for c in client._send_zone_commands.call_args.args[1]] == [
        (13, 0),
        (15, 0),
    ]


def test_ps2_boost_temperature_encoded_as_tenths(ps2):
    client = object.__new__(EphEmber)
    client._send_zone_commands = Mock(return_value=True)
    client._set_zone_boost(ps2, 21.5, 1)
    command = client._send_zone_commands.call_args.args[1][-1]
    assert zone_command_to_ints(ps2, command) == [0, 14, 4, 0, 215]


def test_ps2_countdown_uses_end_not_start(ps2):
    now = datetime(2026, 11, 27, 13, tzinfo=UTC)
    end = now + timedelta(hours=2)
    zone_apply_points(ps2, [(13, 1), (15, int(end.timestamp())), (9, 12345)])
    assert boost_end(ps2) == end
    assert remaining_minutes(ps2, now) == 120
    assert remaining_minutes(ps2, end + timedelta(seconds=1)) == 0
    zone_apply_points(ps2, [(13, 0)])
    assert remaining_minutes(ps2, now) == 0
    assert boost_end(ps2) is None


def test_ps2_boiler_uses_point18_not_point10(ps2):
    zone_apply_points(ps2, [(10, 0), (18, 2)])
    assert point(ps2, PointIndex.BOILER_STATE) == 2


async def test_ps2_entities_and_device_readings(hass, entry, client, ps2):
    client.zones = [ps2]
    with patch("custom_components.eph_controls_plus.coordinator.EphEmber", return_value=client):
        await hass.config_entries.async_add(entry)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data
        climate = EmberClimate(coordinator, "zone-1")
        assert climate.hvac_action == HVACAction.IDLE
        assert EmberStatus(coordinator, "zone-1", "boiler").is_on is False
        update = dict(ps2)
        update["pointDataList"] = [dict(p) for p in ps2["pointDataList"]]
        zone_apply_points(update, [(18, 2), (23, 1), (13, 1)])
        coordinator._push(update)
        assert EmberStatus(coordinator, "zone-1", "boiler").is_on is True
        assert EmberStatus(coordinator, "zone-1", "advance").is_on is True
        assert climate.hvac_action == HVACAction.HEATING
        assert len([s for s in hass.states.async_all() if s.entity_id.startswith("button.")]) == 5
        report = await async_get_config_entry_diagnostics(hass, entry)
        assert "password" not in str(report)
        assert "test-only" not in str(report)
        assert "zoneid" not in str(report)
        assert report["zones"][0]["boiler_state"] == 2
        await hass.config_entries.async_unload(entry.entry_id)


def test_ps2_advance_wire_and_programmer_demand(ps2):
    client = object.__new__(EphEmber)
    client._send_zone_commands = Mock(return_value=True)
    for active in (True, False):
        client._set_zone_advance(ps2, active)
        command = client._send_zone_commands.call_args.args[1]
        assert (command.index, command.value) == (23, int(active))
    zone_apply_points(ps2, [(18, 0), (32, 2), (4, 1), (23, 0)])
    assert point(ps2, PointIndex.BOILER_STATE) == 2
    assert point(ps2, PointIndex.ADVANCE_ACTIVE) == 0
    zone_apply_points(ps2, [(32, 1), (23, 1)])
    assert point(ps2, PointIndex.BOILER_STATE) == 1
    assert point(ps2, PointIndex.ADVANCE_ACTIVE) == 1


def test_schedule_and_temperature_sentinels(ps2):
    from custom_components.eph_controls_plus.models import reported_temperature, weekly_schedule

    program = {"startTime": 65, "endTime": 140}
    program["Next"] = program
    ps2["deviceDays"] = [{"dayType": 5, "p2": program, "p3": {"startTime": 0, "endTime": 0}}]
    assert weekly_schedule(ps2) == {"Friday": [{"period": "P2", "start": "06:50", "end": "14:00"}]}
    assert reported_temperature(4095) is None
    assert reported_temperature(0, target=True) is None
    assert reported_temperature(215) == 21.5

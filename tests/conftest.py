"""Tests use a fake EMBER client; they never contact a real heating system."""

from copy import deepcopy
from types import MappingProxyType
from unittest.mock import patch

import pytest
import pytest_asyncio
from homeassistant import loader
from homeassistant.bootstrap import async_load_base_functionality
from homeassistant.config_entries import ConfigEntries, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pyephember2.pyephember2 import ZoneMode, zone_apply_points

from custom_components.eph_controls_plus.const import DOMAIN


@pytest.fixture
def zone():
    return {
        "zoneid": "zone-1",
        "name": "Radiators",
        "deviceType": 2,
        "isonline": True,
        "pointDataList": [
            {"pointIndex": i, "value": str(v)}
            for i, v in [(4, 0), (5, 190), (6, 205), (7, 0), (8, 0), (9, 0), (10, 1), (14, 210)]
        ],
    }


class FakeEmber:
    def __init__(self, zone):
        self.zones = [
            deepcopy(zone),
            {**deepcopy(zone), "zoneid": "zone-2", "name": "Hot water", "deviceType": 4},
        ]
        self.calls = []
        self.callback = None
        self.fail = None
        self.sent = True

    def get_zones(self):
        if self.fail:
            raise self.fail
        return [{"zones": self.zones}]

    def start_listening(self, callback):
        self.callback = callback

    def stop_listening(self):
        self.callback = None

    def activate_zone_boost(self, zid, boost_temperature=None, num_hours=1):
        self.calls.append(("boost", zid, num_hours, boost_temperature))
        if self.sent:
            points = [(8, num_hours), (9, 1795773600)]
            if boost_temperature is not None:
                points.append((14, int(boost_temperature * 10)))
            zone_apply_points(self.find(zid), points)
        return self.sent

    def deactivate_zone_boost(self, zid):
        self.calls.append(("cancel", zid))
        if self.sent:
            zone_apply_points(self.find(zid), [(8, 0)])
        return self.sent

    def set_zone_advance(self, zid, active):
        self.calls.append(("advance", zid, active))
        if self.sent:
            zone_apply_points(self.find(zid), [(4, int(active))])
        return self.sent

    def set_zone_mode(self, zid, mode):
        self.calls.append(("mode", zid, mode))
        value = {ZoneMode.AUTO: 0, ZoneMode.ALL_DAY: 1, ZoneMode.ON: 2, ZoneMode.OFF: 3}[mode]
        if self.sent:
            zone_apply_points(self.find(zid), [(7, value)])
        return self.sent

    def set_zone_target_temperature(self, zid, target):
        self.calls.append(("temperature", zid, target))
        if self.sent:
            zone_apply_points(self.find(zid), [(6, int(target * 10))])
        return self.sent

    def find(self, zid):
        return next(zone for zone in self.zones if zone["zoneid"] == zid)


@pytest.fixture
def client(zone):
    return FakeEmber(zone)


@pytest.fixture
def entry():
    return ConfigEntry(
        domain=DOMAIN,
        title="EMBER test",
        unique_id="test-account",
        data={"username": "test@example.invalid", "password": "test-only"},
        options={},
        source="user",
        version=1,
        minor_version=1,
        discovery_keys=MappingProxyType({}),
        subentries_data=None,
    )


@pytest_asyncio.fixture
async def hass(tmp_path):
    from pathlib import Path

    (tmp_path / "custom_components").symlink_to(
        Path(__file__).parents[1] / "custom_components", target_is_directory=True
    )
    instance = HomeAssistant(str(tmp_path))
    loader.async_setup(instance)
    instance.config_entries = ConfigEntries(instance, {})
    assert await async_load_base_functionality(instance)
    assert await async_setup_component(instance, "homeassistant", {})
    yield instance
    await instance.async_stop(force=True)


@pytest_asyncio.fixture
async def loaded(hass, entry, client):
    with patch("custom_components.eph_controls_plus.coordinator.EphEmber", return_value=client):
        await hass.config_entries.async_add(entry)
        await hass.async_block_till_done()
        yield hass, entry, client
        if entry.state.value == "loaded":
            await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

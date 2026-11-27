"""Boost end time and a derived, minute-resolution countdown."""

from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTime
from homeassistant.helpers.event import async_track_time_interval

from .entity import EmberEntity
from .models import boost_end, remaining_minutes, supports_boost


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        EmberBoostSensor(coordinator, zid, key)
        for zid, zone in coordinator.data.items()
        if supports_boost(zone)
        for key in ("boost_end", "boost_remaining")
    )


class EmberBoostSensor(EmberEntity, SensorEntity):
    def __init__(self, coordinator, zone_id, key):
        super().__init__(coordinator, zone_id, key)
        self.key = key
        if key == "boost_end":
            self._attr_name = "Boost ends at"
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        else:
            self._attr_name = "Boost remaining"
            self._attr_native_unit_of_measurement = UnitOfTime.MINUTES
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        return boost_end(self.zone) if self.key == "boost_end" else remaining_minutes(self.zone)

    @property
    def extra_state_attributes(self):
        return {
            "derived_from": (
                "gateway boost end timestamp"
                if self.zone.get("deviceType") == 514
                else "device boost start timestamp and duration"
            )
        }

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if self.key == "boost_remaining":
            self.async_on_remove(
                async_track_time_interval(self.hass, self._tick, timedelta(minutes=1))
            )

    async def _tick(self, now):
        self.async_write_ha_state()

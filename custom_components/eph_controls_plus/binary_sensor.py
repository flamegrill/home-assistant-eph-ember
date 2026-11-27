"""Device-reported online, boiler, boost and advance status."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from pyephember2.pyephember2 import PointIndex

from .entity import EmberEntity
from .models import point, supports_advance


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        EmberStatus(coordinator, zid, key)
        for zid, zone in coordinator.data.items()
        for key in ("online", "boiler", "boost", "advance")
        if key != "advance" or supports_advance(zone)
    )


class EmberStatus(EmberEntity, BinarySensorEntity):
    def __init__(self, coordinator, zone_id, key):
        super().__init__(coordinator, zone_id, key)
        self.key = key
        self._attr_name = {
            "online": "Online",
            "boiler": "Boiler demand",
            "boost": "Boost active",
            "advance": "Advance active",
        }[key]
        if key == "online":
            self._attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        elif key == "boiler":
            self._attr_device_class = BinarySensorDeviceClass.HEAT

    @property
    def available(self):
        # Connectivity remains readable when the zone itself is offline.
        if self.key == "online":
            return self.coordinator.last_update_success and bool(self.zone)
        return super().available

    @property
    def is_on(self):
        if self.key == "online":
            value = self.zone.get("isonline")
            return value if isinstance(value, bool) else None
        if self.key == "boiler":
            value = point(self.zone, PointIndex.BOILER_STATE)
            return value == 2 if value in (1, 2) else None
        index = PointIndex.BOOST_HOURS if self.key == "boost" else PointIndex.ADVANCE_ACTIVE
        value = point(self.zone, index)
        return value > 0 if value is not None else None

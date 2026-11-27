"""Shared entity identity and availability."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class EmberEntity(CoordinatorEntity):
    """An entity attached to one EPH zone."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, zone_id, key):
        super().__init__(coordinator)
        self.zone_id = zone_id
        account = coordinator.entry.unique_id or coordinator.entry.entry_id
        self._attr_unique_id = f"{account}_{zone_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{account}_{zone_id}")},
            name=self.zone.get("name", f"Zone {zone_id}"),
            manufacturer="EPH Controls",
            model=f"EMBER zone ({self.zone.get('deviceType', 'unknown')})",
        )

    @property
    def zone(self):
        return self.coordinator.data.get(self.zone_id, {})

    @property
    def available(self):
        return super().available and bool(self.zone) and self.zone.get("isonline") is not False

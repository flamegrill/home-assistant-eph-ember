"""Convenient timed boost and cancellation buttons."""

from homeassistant.components.button import ButtonEntity

from .entity import EmberEntity
from .models import supports_boost


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        EmberBoostButton(coordinator, zid, duration)
        for zid, zone in coordinator.data.items()
        if supports_boost(zone)
        for duration in ((0.5, 1, 2, 3, 0) if zone.get("deviceType") == 514 else (1, 2, 3, 0))
    )


class EmberBoostButton(EmberEntity, ButtonEntity):
    def __init__(self, coordinator, zone_id, duration):
        super().__init__(coordinator, zone_id, f"boost_{duration}")
        self.duration = duration
        self._attr_name = (
            "Boost 30min"
            if duration == 0.5
            else (f"Boost {duration}h" if duration else "Cancel boost")
        )
        self._attr_icon = "mdi:timer-plus-outline" if duration else "mdi:timer-cancel-outline"

    async def async_press(self):
        if self.duration:
            await self.coordinator.async_command(self.zone_id, "boost", duration=self.duration)
        else:
            await self.coordinator.async_command(self.zone_id, "cancel_boost")

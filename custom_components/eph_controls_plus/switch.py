"""Advance the schedule, or cancel an active advance."""

from homeassistant.components.switch import SwitchEntity
from pyephember2.pyephember2 import PointIndex, ZoneMode, zone_mode

from .entity import EmberEntity
from .models import point, supports_advance


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(
        EmberAdvanceSwitch(coordinator, zid)
        for zid, zone in coordinator.data.items()
        if supports_advance(zone)
    )


class EmberAdvanceSwitch(EmberEntity, SwitchEntity):
    _attr_name = "Advance"
    _attr_icon = "mdi:skip-next"

    def __init__(self, coordinator, zone_id):
        super().__init__(coordinator, zone_id, "advance")

    @property
    def available(self):
        return super().available and zone_mode(self.zone) == ZoneMode.AUTO

    @property
    def is_on(self):
        value = point(self.zone, PointIndex.ADVANCE_ACTIVE)
        return bool(value) if value is not None else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_command(self.zone_id, "advance", active=True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_command(self.zone_id, "advance", active=False)

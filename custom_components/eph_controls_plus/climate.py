"""Climate controls derived from HA EPH Controls; enhanced and renamed."""

import voluptuous as vol
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from pyephember2.pyephember2 import (
    PointIndex,
    ZoneMode,
    zone_current_temperature,
    zone_is_hotwater,
    zone_mode,
    zone_target_temperature,
)

from .entity import EmberEntity
from .models import boost_duration, point, reported_temperature, weekly_schedule

MODES = {HVACMode.AUTO: ZoneMode.AUTO, HVACMode.HEAT: ZoneMode.ON, HVACMode.OFF: ZoneMode.OFF}


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    async_add_entities(EmberClimate(coordinator, zid) for zid in coordinator.data)
    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        "boost",
        {
            vol.Optional("duration", default=1): boost_duration,
            vol.Optional("temperature"): vol.All(vol.Coerce(float), vol.Range(min=5, max=35)),
        },
        "async_boost",
    )
    platform.async_register_entity_service("cancel_boost", {}, "async_cancel_boost")
    platform.async_register_entity_service(
        "set_advance", {vol.Required("active"): cv.boolean}, "async_set_advance"
    )


class EmberClimate(EmberEntity, ClimateEntity):
    """A zone, including hot water zones with no temperature adjustment."""

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = list(MODES)
    _attr_min_temp = 5.0
    _attr_max_temp = 35.0

    def __init__(self, coordinator, zone_id):
        super().__init__(coordinator, zone_id, "climate")
        self._attr_supported_features = ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        if not zone_is_hotwater(self.zone):
            self._attr_supported_features |= ClimateEntityFeature.TARGET_TEMPERATURE
            self._attr_target_temperature_step = 0.5

    @property
    def native_current_temperature(self):
        if self.zone.get("deviceType") == 514:
            raw = point(self.zone, PointIndex.CURRENT_TEMP)
            return reported_temperature(raw)
        return zone_current_temperature(self.zone)

    @property
    def native_target_temperature(self):
        if self.zone.get("deviceType") == 514:
            raw = next(
                (
                    item.get("value")
                    for item in self.zone.get("pointDataList", [])
                    if item.get("pointIndex") == 6
                ),
                None,
            )
            try:
                return reported_temperature(raw, target=True)
            except TypeError, ValueError:
                return None
        return zone_target_temperature(self.zone)

    @property
    def hvac_mode(self):
        mode = zone_mode(self.zone)
        if mode == ZoneMode.ALL_DAY:
            return HVACMode.AUTO
        return next((key for key, value in MODES.items() if value == mode), None)

    @property
    def extra_state_attributes(self):
        mode = zone_mode(self.zone)
        return {
            "ember_mode": mode.name.lower() if mode is not None else None,
            "gateway_report_timestamp": self.zone.get("timestamp"),
            "weekly_schedule": weekly_schedule(self.zone),
            "schedule_timezone": self.hass.config.time_zone
            if self.hass
            else self.coordinator.hass.config.time_zone,
        }

    @property
    def hvac_action(self):
        state = point(self.zone, PointIndex.BOILER_STATE)
        if state == 2:
            return HVACAction.HEATING
        if state == 1:
            return HVACAction.OFF if self.hvac_mode == HVACMode.OFF else HVACAction.IDLE
        return None

    async def async_set_hvac_mode(self, hvac_mode):
        if hvac_mode not in MODES:
            raise ServiceValidationError("Unsupported EPH heating mode")
        await self.coordinator.async_command(self.zone_id, "mode", mode=MODES[hvac_mode])

    async def async_turn_on(self):
        await self.async_set_hvac_mode(HVACMode.HEAT)

    async def async_turn_off(self):
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs):
        if ATTR_TEMPERATURE not in kwargs:
            raise ServiceValidationError("Temperature is required")
        await self.coordinator.async_command(
            self.zone_id, "temperature", temperature=kwargs[ATTR_TEMPERATURE]
        )

    async def async_boost(self, duration=1, temperature=None):
        await self.coordinator.async_command(
            self.zone_id, "boost", duration=duration, temperature=temperature
        )

    async def async_cancel_boost(self):
        await self.coordinator.async_command(self.zone_id, "cancel_boost")

    async def async_set_advance(self, active):
        await self.coordinator.async_command(self.zone_id, "advance", active=active)

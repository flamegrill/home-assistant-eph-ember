"""One shared cloud client, serialized writes, live updates and polling."""

import asyncio
import logging
from copy import deepcopy
from datetime import timedelta
from functools import partial
from zoneinfo import ZoneInfo

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from pyephember2.pyephember2 import EphEmberError

from .client import EphEmber
from .const import DOMAIN, POLL_INTERVAL
from .models import boost_duration, supports_advance, supports_boost, temperature

LOGGER = logging.getLogger(__name__)


class EmberCoordinator(DataUpdateCoordinator):
    """Share fresh snapshots between all entities."""

    def __init__(self, hass, entry):
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(seconds=POLL_INTERVAL),
        )
        self.entry = entry
        self.client = None
        self.lock = asyncio.Lock()
        self.stopped = False

    def _fetch(self):
        if self.client is None:
            self.client = EphEmber(
                self.entry.data[CONF_USERNAME],
                self.entry.data[CONF_PASSWORD],
                tz=ZoneInfo(self.hass.config.time_zone),
            )
        return {
            str(zone["zoneid"]): deepcopy(zone)
            for home in self.client.get_zones()
            for zone in home["zones"]
        }

    async def _async_update_data(self):
        async with self.lock:
            try:
                return await self.hass.async_add_executor_job(self._fetch)
            except EphEmberError as err:
                if str(err) == "Unable to login":
                    raise ConfigEntryAuthFailed("EMBER login rejected") from err
                raise UpdateFailed("Unable to read EPH Controls zones") from err
            except (RuntimeError, OSError, ValueError, KeyError) as err:
                # Exceptions from the vendor library can include response bodies.
                raise UpdateFailed("Unable to read EPH Controls zones") from err

    async def async_start(self):
        """Start push updates; polling remains available if MQTT fails."""

        def received(zone):
            snapshot = deepcopy(zone)
            self.hass.loop.call_soon_threadsafe(self._push, snapshot)

        try:
            await self.hass.async_add_executor_job(self.client.start_listening, received)
        except RuntimeError, OSError:
            LOGGER.warning("EPH live updates unavailable; using polling")
            await self.hass.async_add_executor_job(self.client.stop_listening)

    @callback
    def _push(self, zone):
        if self.stopped or self.lock.locked() or not self.data:
            return
        zone_id = str(zone["zoneid"])
        if zone_id in self.data:
            # A push for one zone must not mark a failed account refresh healthy.
            if not self.last_update_success:
                self.hass.async_create_task(self.async_request_refresh())
                return
            self.async_set_updated_data({**self.data, zone_id: zone})

    async def async_stop(self, event=None):
        self.stopped = True
        if self.client is not None:
            await self.hass.async_add_executor_job(self.client.stop_listening)

    async def async_command(self, zone_id, command, **kwargs):
        """Validate against current data, serialize commands, publish cached result."""
        async with self.lock:
            if self.stopped or not self.last_update_success or zone_id not in self.data:
                raise HomeAssistantError("EPH Controls is unavailable")
            zone = self.data[zone_id]
            if zone.get("isonline") is False:
                raise HomeAssistantError("The EPH zone is offline")
            if command == "boost":
                if not supports_boost(zone):
                    raise ServiceValidationError("Timed boost is not supported for this device")
                try:
                    hours = boost_duration(kwargs.get("duration", 1))
                except ValueError as err:
                    raise ServiceValidationError(str(err)) from err
                if zone.get("deviceType") != 514 and hours not in (1, 2, 3):
                    raise ServiceValidationError("This controller supports whole-hour boosts only")
                target = kwargs.get("temperature")
                if target is not None:
                    if zone["deviceType"] == 4 or (
                        zone["deviceType"] == 514
                        and zone.get("name", "").lower().replace(" ", "") == "hotwater"
                    ):
                        raise ServiceValidationError("Hot water boost has no temperature control")
                    try:
                        target = temperature(target)
                    except (ValueError, TypeError) as err:
                        raise ServiceValidationError(str(err)) from err
                call = partial(
                    self.client.activate_zone_boost,
                    zone["zoneid"],
                    boost_temperature=target,
                    num_hours=hours,
                )
            elif command == "cancel_boost":
                if not supports_boost(zone):
                    raise ServiceValidationError("Timed boost is not supported for this device")
                call = partial(self.client.deactivate_zone_boost, zone["zoneid"])
            elif command == "advance":
                if not supports_advance(zone):
                    raise ServiceValidationError("Advance is not supported for this device")
                from pyephember2.pyephember2 import ZoneMode, zone_mode

                if zone_mode(zone) != ZoneMode.AUTO:
                    raise ServiceValidationError("Advance is available only in Auto mode")
                call = partial(self.client.set_zone_advance, zone["zoneid"], kwargs["active"])
            elif command == "mode":
                call = partial(self.client.set_zone_mode, zone["zoneid"], kwargs["mode"])
            elif command == "temperature":
                if zone["deviceType"] in (4, 514):
                    raise ServiceValidationError("This hot water zone has no temperature control")
                try:
                    target = temperature(kwargs["temperature"])
                except (ValueError, TypeError) as err:
                    raise ServiceValidationError(str(err)) from err
                call = partial(self.client.set_zone_target_temperature, zone["zoneid"], target)
            else:
                raise ServiceValidationError("Unknown EPH command")
            try:
                sent = await self.hass.async_add_executor_job(call)
                if sent is not True:
                    raise HomeAssistantError("EPH did not confirm that the command was sent")
                # The library updates its cache after sending. Do not claim the
                # thermostat acknowledged execution: later reports reconcile it.
                data = await self.hass.async_add_executor_job(self._fetch)
            except (RuntimeError, OSError, ValueError, KeyError) as err:
                raise HomeAssistantError(
                    "EPH command failed; check connection and try again"
                ) from err
            self.async_set_updated_data(data)

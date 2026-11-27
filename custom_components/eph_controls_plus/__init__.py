"""EPH Controls Plus: standalone custom integration.

Derived from Home Assistant's EPH Controls integration (Apache-2.0).
Modified for a separate domain, shared coordinator and additional controls.
"""

from homeassistant.const import EVENT_HOMEASSISTANT_STOP

from .const import PLATFORMS
from .coordinator import EmberCoordinator


async def async_setup_entry(hass, entry):
    coordinator = EmberCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        await coordinator.async_start()
    except Exception:
        await coordinator.async_stop()
        raise
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, coordinator.async_stop)
    )


async def async_unload_entry(hass, entry):
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.async_stop()

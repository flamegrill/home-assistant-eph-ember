"""Small allow-listed protocol snapshots with no account or gateway identifiers."""

from pyephember2.pyephember2 import PointIndex

from .models import point, weekly_schedule


async def async_get_config_entry_diagnostics(hass, entry):
    """Never export credentials, gateway addresses, identifiers or full zone dicts."""
    return {
        "last_update_success": entry.runtime_data.last_update_success,
        "zones": [
            {
                "name": zone.get("name"),
                "device_type": zone.get("deviceType"),
                "system_type": zone.get("systemType"),
                "online": zone.get("isonline"),
                "report_timestamp": zone.get("timestamp"),
                "points": {
                    str(item["pointIndex"]): item.get("value")
                    for item in zone.get("pointDataList", [])
                },
                "boiler_state": point(zone, PointIndex.BOILER_STATE),
                "weekly_schedule": weekly_schedule(zone),
            }
            for zone in entry.runtime_data.data.values()
        ],
    }

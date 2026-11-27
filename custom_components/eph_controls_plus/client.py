"""Type-514 protocol corrections over the pinned pyephember2 0.5.0 client.

Mappings independently implemented from UtzR/pyephember2's documented
EMBER-PS2 protocol: boost flag 13, end timestamp 15, boiler state 18.
No global monkey-patching or changes to other integration clients.
"""

import time

from pyephember2.pyephember2 import EphEmber as BaseEmber
from pyephember2.pyephember2 import ZoneCommand


class EphEmber(BaseEmber):
    """Keep the upstream transport, with explicit PS2 boost encoding."""

    def _set_zone_boost(self, zone, boost_temperature, num_hours, timestamp=0):
        if zone.get("deviceType") != 514:
            return super()._set_zone_boost(zone, boost_temperature, num_hours, timestamp)
        # 514 stores a boolean flag, never a count of hours. Point 15 stores
        # the absolute end time; point 9 is not its boost timer.
        if num_hours not in (0, 0.5, 1, 1.5, 2, 2.5, 3):
            raise ValueError("Unsupported boost duration")
        end = int(time.time() + num_hours * 3600) if num_hours else 0
        commands = [
            ZoneCommand("BOOST_HOURS", int(num_hours > 0), 13),
            ZoneCommand("BOOST_TIME", end, 15),
        ]
        if boost_temperature is not None:
            commands.append(ZoneCommand("BOOST_TEMP", boost_temperature, 14))
        return self._send_zone_commands(zone, commands)

    def _set_zone_advance(self, zone, advance=True):
        if zone.get("deviceType") != 514:
            return super()._set_zone_advance(zone, advance)
        return self._send_zone_commands(zone, ZoneCommand("ADVANCE_ACTIVE", int(bool(advance)), 23))

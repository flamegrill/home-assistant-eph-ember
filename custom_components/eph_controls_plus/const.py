"""Constants for EPH Controls Plus."""

from homeassistant.const import Platform

DOMAIN = "eph_controls_plus"
PLATFORMS = [
    Platform.CLIMATE,
    Platform.BUTTON,
    Platform.SWITCH,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
]
POLL_INTERVAL = 120
TEMPERATURE_MIN = 5.0
TEMPERATURE_MAX = 35.0
# PS2 (514) has separate boost/end-time and boiler mappings in client/models.
TIMED_BOOST_TYPES = {2, 4, 514}
ADVANCE_TYPES = {2, 4, 514}

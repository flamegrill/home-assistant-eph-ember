# Validation and supported hardware

## Automated checks

56 tests passed locally on 2026-11-27 using Python 3.14.7, Home Assistant
2026.11.3 and pyephember2 0.5.0. Ruff checks and formatting passed. Five warnings
come from Home Assistant/aiohttp and backoff deprecations. GitHub Actions runs
the same tests and lint checks on pushes and pull requests.

Tests exercise actual Home Assistant setup/config-flow and entity platforms
with a simulated EMBER client: duplicate accounts, reauthentication, setup and
unload, capability guards, serialization, failed sends, missing/offline readings,
push and polling, boost/cancel, Advance, countdowns and action descriptions.
PS2 tests verify the command bytes and point mappings, schedule decoding with
cyclic vendor objects, disabled periods and unpaired temperature sentinels.

## Hardware checks

Live-tested on two type-514 EMBER-PS2 programmer zones without paired temperature
probes. Both report raw temperature 4095 and thermostat boiler state 0.

- Boost: one hour and half an hour activated and cancelled. A boost from Off
  returned approximately 30 minutes remaining. During an active programme,
  +30 minutes extended its end by 30 minutes, matching the EMBER app's choices.
- Advance: a native-app reference changed point 23, while point 4 stayed at 1.
  Home Assistant then activated and cancelled Advance successfully in Auto.
- Demand: relay point 32 changed between 1 (off) and 2 (on) on both zones as
  controls changed. This reports zone demand, not an independently measured
  boiler flame or whole-house fuel use.
- Online, Boost and Advance statuses followed the reported state.
- The weekly programme was read from gateway data and displayed correctly.
- Original zone modes and all temporary overrides were restored after testing.

Fresh cloud reads with a new client were used to distinguish gateway results
from the library's optimistic command cache. The native EMBER app provided an
independent comparison. The 0.2.3 public package changes metadata and packaging;
its runtime control logic matches the live-tested 0.2.2 version.

## Limits

Legacy types 2/4 retain upstream command behaviour and simulated test coverage;
they have not been hardware-tested for this project. Other PS2 configurations,
paired temperature probes, optional boost temperatures, longer boosts and
firmware variants need further hardware feedback. Type 773 has no enhanced write
controls. Schedule editing and local-only operation are not provided.

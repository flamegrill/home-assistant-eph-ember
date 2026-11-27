# EPH Controls Plus — EMBER for Home Assistant

A standalone custom Home Assistant integration for **EPH Controls EMBER** heating and hot water.

[![Tests](https://github.com/flamegrill/home-assistant-eph-ember/actions/workflows/tests.yml/badge.svg)](https://github.com/flamegrill/home-assistant-eph-ember/actions/workflows/tests.yml)
[Install via Marketplace](#install-via-marketplace)

Version **0.2.3**. Requires **Home Assistant 2026.11.3 or later** and an EMBER
account with a connected Wi-Fi gateway.

This is an independently maintained derivative of the Home Assistant EPH Controls
integration, using the separate domain `eph_controls_plus`. It does not replace
or edit Home Assistant's bundled code. It depends on `pyephember2==0.5.0`.

## What it adds

For each supported zone:

- A heating control with Auto, Heat (permanently on), and Off modes.
- Boost buttons for **30 minutes (type 514), 1, 2, and 3 hours**, plus **Cancel boost**.
- A boost action with optional target temperature for heating zones.
- An **Advance** switch and action to advance the schedule or cancel advance.
- Status sensors for **online**, **boiler demand**, **boost active**, and
  **advance active**.
- **Boost ends at** and **Boost remaining** sensors.
- Shared cloud polling, live gateway reports where available, and stable entity
  IDs scoped to the EMBER account.

Boost uses the controller's native timer; it does not depend on a Home Assistant
automation staying alive for the duration. Buttons use the device's configured
boost temperature. An optional temperature may be supplied through the action.

## Device support and readings

| Device type reported by EMBER | Climate and status | Timed boost | Advance |
| --- | --- | --- | --- |
| 2 | Yes | 1–3 hours, optional temperature | Yes, in Auto mode |
| 4 (hot water) | Yes, no adjustable target | 1–3 hours, no temperature parameter | Yes, in Auto mode |
| 514 (EMBER-PS2) | Climate, online/boiler/boost/advance status | 0.5–3 hours in half-hour steps via flag + end timestamp | Yes, in Auto mode |
| 773 | Basic climate, online/boiler/boost status | Not exposed in this release | Not exposed |
| Other types | Best effort through the upstream library | Not exposed | Not exposed |

Type 514 uses the PS2 protocol: point 13 is a boost flag, point 15 is its
absolute end time. Boiler demand uses point 18 for paired thermostat devices;
when it reports zero, programmer relay point 32 supplies demand (1 off, 2 on). A small client adapter
corrects the older library mappings without modifying other integrations.
Type-514 Advance uses point 23, identified by comparing native-app Advance
and cancellation with fresh gateway reports. Point 4 stays at 1 on this controller
and is not its Advance state. General mappings were informed by the documented
[PS2 protocol](https://github.com/UtzR/pyephember2/blob/mqtt/API.md).
See [validation and hardware coverage](VALIDATION.md) for the tested scope.
Type 773 remains unsupported for enhanced write controls.

The device type alone does not determine whether a zone is hot water. Type-514
normal target adjustment remains read-only in this release; existing reported
temperatures are shown when present. A zone named Hot Water rejects a boost
temperature parameter. Other PS2 zones accept an optional boost temperature.

A missing reading is **unknown**. A zone explicitly reported offline becomes
**unavailable**, while its Online sensor remains off. If the account cannot be
refreshed, all its entities become unavailable until data is refreshed.

The countdown uses the PS2 device's boost end timestamp, or legacy start timestamp and duration,
rounded up to whole minutes, and updated each minute without extra cloud calls.
No end time is fabricated when the relevant timestamp is missing. Boiler demand is the API's reported zone boiler state,
not a measurement of whole-house fuel consumption.

A successful action means the library confirmed that it sent the command;
subsequent gateway reports reconcile the resulting state. This release has
automated tests with simulated devices plus live type-514 validation recorded in
[the validation report](VALIDATION.md).

## Install and migrate from built-in EPH Controls

**Do not run both integrations at once.** Their versions of the shared
`pyephember2` dependency may conflict, and both would control the same zones.

1. Back up Home Assistant and keep a copy of the current EPH configuration.
2. Remove or comment out **only** the existing EPH platform entry:
   ```yaml
   climate:
     - platform: ephember
       username: !secret ephember_username
       password: !secret ephember_password
   ```
   Keep any other climate platform entries. If this is the only climate entry,
   remove the empty `climate:` key too. Keep your secrets for rollback.
   If your built-in EPH integration was configured through the UI, disable that
   integration entry instead.
3. Restart Home Assistant to unload the built-in integration.
4. Copy `custom_components/eph_controls_plus/` from this package into:
   ```text
   /config/custom_components/eph_controls_plus/
   ```
   The manifest must end up at
   `/config/custom_components/eph_controls_plus/manifest.json`.
   The installation ZIP has `custom_components/` at its root and can be
   extracted into your configuration directory.
5. Restart Home Assistant again.
6. Go to **Settings → Devices & services → Add integration → EPH Controls Plus**.
   Enter the same email and password you use in the EMBER app.
7. Check the new zones and readings before updating dashboard cards or automations.
   The custom integration has new entity IDs; existing cards do not migrate
   automatically. The actual IDs are shown on its integration page.

Login details are stored in Home Assistant's configuration-entry storage. They
are not read from `secrets.yaml` automatically and are not included in this
source package. No login details are included in the downloadable archives.

### Install via Marketplace

After disabling the built-in EPH integration as described above:

1. Open **Settings → Marketplace**.
2. Choose **Add from link**.
3. Paste `https://github.com/flamegrill/home-assistant-eph-ember` and select **Add**.
4. Install **EPH Controls Plus** from its Marketplace page, then restart Home Assistant.
5. Add **EPH Controls Plus** from **Settings → Devices & services** and sign in
   with your existing EMBER account.

The repository is available by GitHub link; it is not yet in the default
Marketplace catalog. The route above was checked in Home Assistant 2026.11.3.

**Older installations with a separate HACS interface:** open **HACS → ⋮ →
Custom repositories**, add the same URL as an **Integration**, download
**EPH Controls Plus**, and restart. This repository retains HACS-compatible
metadata and layout for those installations.

### Dashboard examples

[Hot Water](examples/hot-water.yaml) and [Heating](examples/heating.yaml) cards
provide boost buttons, Advance, status and timer readings. Hot Water also shows
the live weekly programme. Paste a card into the dashboard's manual card editor,
then replace example entity IDs with the ones created on your system. Advance
is disabled outside Auto mode. An inactive boost has no end time, so its timestamp
sensor may show Unknown.

## Actions

Use the EPH Controls Plus climate entity as the target. Entity IDs below are
examples; choose the actual entity from your installation.

### Boost for two hours at 21.5 °C

```yaml
action: eph_controls_plus.boost
target:
  entity_id: climate.radiators
data:
  duration: 2
  temperature: 21.5
```

`duration` defaults to 1. Type 514 accepts 0.5–3 hours in half-hour steps;
types 2 and 4 accept exactly 1, 2, or 3 hours. Temperature is
optional, must be between 5 and 35 °C in 0.5 °C steps, and must be omitted for
hot water. These actions reject unsupported device types.

### Cancel boost

```yaml
action: eph_controls_plus.cancel_boost
target:
  entity_id: climate.radiators
```

### Enable or cancel advance

```yaml
action: eph_controls_plus.set_advance
target:
  entity_id: climate.radiators
data:
  active: true
```

Set `active: false` to cancel it. Advance follows the controller's schedule
semantics; it is not an unconditional heating-on command. The zone must be in
Auto mode. The Advance switch is unavailable in other modes.

All Day is represented as Auto in the climate UI, with the exact value retained
in the `ember_mode` attribute. Setting Auto explicitly selects normal scheduled
Auto, not All Day. Schedule editing and local broker setup are outside this release.

## Restore the built-in integration

1. Remove the EPH Controls Plus entry from Devices & services.
2. Remove the `eph_controls_plus` custom integration directory and restart.
3. Restore the original EPH YAML entry (or enable the built-in UI entry).
4. Restart, and restore your original entity references in cards and automations.

Home Assistant will resolve the built-in integration's dependency version again.
Keep your existing EMBER secrets and original YAML until you have verified the
custom integration on your hardware.

## Development and tests

Use Python 3.14 and a virtual environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

Tests start actual Home Assistant platform and configuration flows, with a fake
EMBER transport. They cover entity creation/unload, duplicate accounts, reauth,
boost/cancel actions and buttons, advance, invalid inputs, hot water restrictions,
unsupported devices, live updates, polling fallback, failed commands, offline
readings, countdown calculations and serialized writes. They never operate a
real heating system.

## License and attribution

Apache-2.0; see [LICENSE](LICENSE) and [NOTICE](NOTICE). The integration was
adapted from [Home Assistant EPH Controls](https://github.com/home-assistant/core/tree/2026.11.3/homeassistant/components/ephember),
with its newer development configuration flow reviewed on 2026-11-27.
The separately installed [pyephember2](https://github.com/roberty99/pyephember2)
library is MIT licensed. This project is not affiliated with EPH Controls.


## Type-514 troubleshooting

Download diagnostics from the integration menu to inspect allow-listed point
values and the last gateway report timestamp. Diagnostics exclude account
credentials, gateway identifiers and full zone objects. A command's cached
result is provisional until a subsequent gateway/cloud report confirms it.

## Read the programmed schedule

The climate entity exposes `weekly_schedule` and `schedule_timezone` attributes.
Each weekday contains enabled periods with `period`, `start`, and `end` fields.
Equal start/end periods are omitted. This is read-only and uses gateway data;
no schedule is changed. Missing probes (raw 4095) and unconfigured targets are
shown as unknown instead of invalid temperatures.

Type-514 boost end/countdown values reflect the gateway's returned timer, which
can extend the current scheduled ON period. Live readings and the EMBER app
confirmed +30 minutes during P2 ending 14:00 reports 14:30, while a 30-minute
boost from Off reports approximately now +30 minutes. The countdown represents
time until the returned end, not only the selected extension. A sent command
alone is not hardware proof.

## Feedback and contributions

[Report a bug](https://github.com/flamegrill/home-assistant-eph-ember/issues/new/choose)
with your device type, controller model, Home Assistant version and a description
of the behaviour. Read [CONTRIBUTING.md](CONTRIBUTING.md) before collecting
protocol samples. Do not post credentials, private Home Assistant URLs or raw
configuration files. Other controller types need hardware feedback before
support can be claimed beyond the scope in the table above.

## Automated security checks

The [Security workflow](https://github.com/flamegrill/home-assistant-eph-ember/actions/workflows/security.yml)
runs on pushes, pull requests, published releases, weekly on Monday, and manually
from the Actions tab. It fails if a scanner finds an issue or cannot complete.

- **Gitleaks** scans all reachable Git history, including secrets subsequently
  deleted from the working tree. Output is redacted. On releases, scheduled runs
  and manual runs it also scans release downloads, including nested ZIP contents.
- **Bandit** checks the integration's runtime Python for unsafe code patterns.
- **pip-audit** checks the resolved integration, Home Assistant, test and scanner
  dependencies against known vulnerability advisories. Integration requirements
  are read from manifest.json as well as the test requirements file.

The workflow uses a read-only GitHub token, does not persist checkout credentials,
and has no user credentials. Third-party Actions are pinned to commit SHAs;
the Gitleaks binary has a fixed version and verified SHA-256 checksum. Keep these
pins and requirements-security.txt current when maintaining the checks.

These checks complement code review; passing does not prove the absence of all
security flaws. A failed check is visible on commits and pull requests; mandatory
merge enforcement depends on the repository's branch protection settings.

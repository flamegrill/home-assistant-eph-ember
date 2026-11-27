from copy import deepcopy
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pyephember2.pyephember2 import EphEmberError, zone_apply_points

from custom_components.eph_controls_plus.binary_sensor import EmberStatus
from custom_components.eph_controls_plus.config_flow import _get_user_id
from custom_components.eph_controls_plus.const import DOMAIN


def entity_id(hass, zid, key, domain):
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"test-account_{zid}_{key}")


async def test_platform_setup_and_unload(loaded):
    hass, entry, client = loaded
    assert entry.state == ConfigEntryState.LOADED
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(entities) == 24  # twelve entities for each supported zone
    assert client.callback is not None
    climate = entity_id(hass, "zone-1", "climate", "climate")
    state = hass.states.get(climate)
    assert state.state == "auto"
    assert state.attributes["current_temperature"] == 19
    assert state.attributes["temperature"] == 20.5
    assert "cool" not in state.attributes["hvac_modes"]
    assert (
        hass.states.get(entity_id(hass, "zone-2", "climate", "climate")).attributes[
            "supported_features"
        ]
        & 1
        == 0
    )  # no adjustable hot water target
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert client.callback is None
    assert hass.states.get(climate).state == "unavailable"


async def test_boost_service_and_cancel_button(loaded):
    hass, entry, client = loaded
    climate = entity_id(hass, "zone-1", "climate", "climate")
    await hass.services.async_call(
        DOMAIN, "boost", {"entity_id": climate, "duration": 2, "temperature": 22.5}, blocking=True
    )
    assert client.calls[-1] == ("boost", "zone-1", 2, 22.5)
    assert hass.states.get(entity_id(hass, "zone-1", "boost", "binary_sensor")).state == "on"
    button = entity_id(hass, "zone-1", "boost_0", "button")
    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert client.calls[-1] == ("cancel", "zone-1")
    assert hass.states.get(entity_id(hass, "zone-1", "boost", "binary_sensor")).state == "off"


async def test_advance_switch_and_guard(loaded):
    hass, entry, client = loaded
    switch = entity_id(hass, "zone-1", "advance", "switch")
    await hass.services.async_call("switch", "turn_on", {"entity_id": switch}, blocking=True)
    assert client.calls[-1] == ("advance", "zone-1", True)
    assert hass.states.get(switch).state == "on"
    await hass.services.async_call("switch", "turn_off", {"entity_id": switch}, blocking=True)
    assert client.calls[-1] == ("advance", "zone-1", False)
    zone_apply_points(client.zones[0], [(7, 2)])
    await entry.runtime_data.async_refresh()
    with pytest.raises(ServiceValidationError, match="Auto"):
        await entry.runtime_data.async_command("zone-1", "advance", active=True)


async def test_bad_commands_do_not_touch_gateway(loaded):
    hass, entry, client = loaded
    for params in (
        {"duration": 0},
        {"duration": 4},
        {"duration": 1.5},
        {"duration": True},
        {"temperature": float("nan")},
        {"temperature": 20.2},
    ):
        with pytest.raises(ServiceValidationError):
            await entry.runtime_data.async_command("zone-1", "boost", **params)
    with pytest.raises(ServiceValidationError, match="Hot water"):
        await entry.runtime_data.async_command("zone-2", "boost", temperature=25)
    assert not client.calls


async def test_failed_send_not_optimistic(loaded):
    hass, entry, client = loaded
    client.sent = False
    with pytest.raises(HomeAssistantError, match="confirm"):
        await entry.runtime_data.async_command("zone-1", "boost")
    state = hass.states.get(entity_id(hass, "zone-1", "boost", "binary_sensor"))
    assert state.state == "off"


async def test_offline_status_and_failed_refresh(loaded):
    hass, entry, client = loaded
    coordinator = entry.runtime_data
    client.zones[0]["isonline"] = False
    await coordinator.async_refresh()
    assert hass.states.get(entity_id(hass, "zone-1", "online", "binary_sensor")).state == "off"
    assert hass.states.get(entity_id(hass, "zone-1", "climate", "climate")).state == "unavailable"
    with pytest.raises(HomeAssistantError, match="offline"):
        await coordinator.async_command("zone-1", "boost")
    client.fail = EphEmberError("network down")
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert (
        hass.states.get(entity_id(hass, "zone-1", "online", "binary_sensor")).state == "unavailable"
    )
    client.fail = None
    client.zones[0]["isonline"] = True
    await coordinator.async_refresh()
    assert hass.states.get(entity_id(hass, "zone-1", "climate", "climate")).state == "auto"


async def test_live_update_thread_and_unload_guard(loaded):
    hass, entry, client = loaded
    update = deepcopy(client.zones[0])
    zone_apply_points(update, [(5, 215)])
    await hass.async_add_executor_job(client.callback, update)
    await hass.async_block_till_done()
    assert (
        hass.states.get(entity_id(hass, "zone-1", "climate", "climate")).attributes[
            "current_temperature"
        ]
        == 21.5
    )
    await entry.runtime_data.async_stop()
    update["name"] = "late report"
    entry.runtime_data._push(update)
    assert entry.runtime_data.data["zone-1"]["name"] == "Radiators"


async def test_unknown_status_is_unknown(loaded):
    hass, entry, client = loaded
    coordinator = entry.runtime_data
    coordinator.data["zone-1"].pop("isonline")
    assert EmberStatus(coordinator, "zone-1", "online").is_on is None
    zone_apply_points(coordinator.data["zone-1"], [(10, 0)])
    assert EmberStatus(coordinator, "zone-1", "boiler").is_on is None


async def test_ui_flow_and_duplicates(hass, client):
    with patch("custom_components.eph_controls_plus.config_flow.EphEmber") as factory:
        factory.return_value.messenging_credentials.return_value = {"user_id": "test-account"}
        with patch("custom_components.eph_controls_plus.coordinator.EphEmber", return_value=client):
            form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
            assert form["type"] == "form"
            result = await hass.config_entries.flow.async_configure(
                form["flow_id"], {"username": "test@example.invalid", "password": "test-only"}
            )
            assert result["type"] == "create_entry"
            await hass.async_block_till_done()
            duplicate = await hass.config_entries.flow.async_init(
                DOMAIN,
                context={"source": "user"},
                data={"username": "test@example.invalid", "password": "test-only"},
            )
            assert duplicate["type"] == "abort"
            assert duplicate["reason"] == "already_configured"
            await hass.config_entries.async_unload(result["result"].entry_id)


@pytest.mark.parametrize(
    "error,expected",
    [
        (EphEmberError("Unable to login"), "invalid_auth"),
        (EphEmberError("cloud down"), "cannot_connect"),
        (RuntimeError("login rejected"), "invalid_auth"),
        (ValueError("bad JSON"), "unknown"),
    ],
)
def test_login_errors(error, expected):
    with patch("custom_components.eph_controls_plus.config_flow.EphEmber", side_effect=error):
        assert _get_user_id("test@example.invalid", "test-only")[1] == {"base": expected}


async def test_push_failure_refresh_is_scheduled(loaded):
    hass, entry, client = loaded
    coordinator = entry.runtime_data
    coordinator.last_update_success = False
    with patch.object(coordinator, "async_request_refresh", new_callable=AsyncMock) as refresh:
        coordinator._push(deepcopy(client.zones[0]))
        await hass.async_block_till_done()
        refresh.assert_awaited_once()


async def test_unsupported_device_hides_controls(hass, entry, client):
    client.zones[0]["deviceType"] = 999
    # Unknown devices must not acquire write capabilities by default.
    zone_apply_points(client.zones[0], [(11, 0), (13, 0)])
    with patch("custom_components.eph_controls_plus.coordinator.EphEmber", return_value=client):
        await hass.config_entries.async_add(entry)
        await hass.async_block_till_done()
        assert entry.state == ConfigEntryState.LOADED
        assert entity_id(hass, "zone-1", "boost_1", "button") is None
        assert entity_id(hass, "zone-1", "advance", "switch") is None
        with pytest.raises(ServiceValidationError, match="not supported"):
            await entry.runtime_data.async_command("zone-1", "boost")
        await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("duration", [1.5, 4, True, 0])
async def test_boost_service_rejects_invalid_duration(loaded, duration):
    import voluptuous as vol

    hass, entry, client = loaded
    with pytest.raises((vol.Invalid, HomeAssistantError)):
        await hass.services.async_call(
            DOMAIN,
            "boost",
            {"entity_id": entity_id(hass, "zone-1", "climate", "climate"), "duration": duration},
            blocking=True,
        )
    assert not client.calls


async def test_boost_buttons_and_hot_water(loaded):
    hass, entry, client = loaded
    for duration in (1, 2, 3):
        button = entity_id(hass, "zone-2", f"boost_{duration}", "button")
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        assert client.calls[-1] == ("boost", "zone-2", duration, None)


async def test_polling_fallback(loaded):
    hass, entry, client = loaded
    coordinator = entry.runtime_data
    client.start_listening = lambda callback: (_ for _ in ()).throw(RuntimeError("MQTT down"))
    await coordinator.async_start()
    assert client.callback is None
    zone_apply_points(client.zones[0], [(5, 220)])
    await coordinator.async_refresh()
    assert (
        hass.states.get(entity_id(hass, "zone-1", "climate", "climate")).attributes[
            "current_temperature"
        ]
        == 22
    )


async def test_temperature_and_modes(loaded):
    hass, entry, client = loaded
    climate = entity_id(hass, "zone-1", "climate", "climate")
    await hass.services.async_call(
        "climate", "set_temperature", {"entity_id": climate, "temperature": 21.5}, blocking=True
    )
    assert client.calls[-1] == ("temperature", "zone-1", 21.5)
    await hass.services.async_call(
        "climate", "set_hvac_mode", {"entity_id": climate, "hvac_mode": "off"}, blocking=True
    )
    assert hass.states.get(climate).state == "off"


async def test_reauth_same_account(loaded):
    hass, entry, client = loaded
    with patch("custom_components.eph_controls_plus.config_flow.EphEmber") as factory:
        factory.return_value.messenging_credentials.return_value = {"user_id": "test-account"}
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "reauth", "entry_id": entry.entry_id}, data=entry.data
        )
        assert result["step_id"] == "reauth_confirm"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"password": "updated-test-only"}
        )
        assert result["reason"] == "reauth_successful"
        await hass.async_block_till_done()
        assert entry.data["password"] == "updated-test-only"


async def test_commands_are_serialized(loaded):

    import threading

    hass, entry, client = loaded
    coordinator = entry.runtime_data
    active = threading.Event()
    release = threading.Event()
    original = client.activate_zone_boost

    def slow_boost(*args, **kwargs):
        active.set()
        release.wait(2)
        return original(*args, **kwargs)

    client.activate_zone_boost = slow_boost
    first = hass.async_create_task(coordinator.async_command("zone-1", "boost"))
    await hass.async_add_executor_job(active.wait, 2)
    second = hass.async_create_task(coordinator.async_command("zone-1", "cancel_boost"))
    await __import__("asyncio").sleep(0)
    assert not client.calls
    release.set()
    await first
    await second
    assert [call[0] for call in client.calls] == ["boost", "cancel"]


async def test_action_descriptions(loaded):
    from pathlib import Path

    import yaml
    from homeassistant.helpers.service import _SERVICES_SCHEMA

    hass, entry, client = loaded
    path = Path(__file__).parents[1] / "custom_components" / DOMAIN / "services.yaml"
    descriptions = _SERVICES_SCHEMA(yaml.safe_load(path.read_text()))
    assert descriptions["boost"]["fields"]["duration"]["default"] == 1
    assert descriptions["set_advance"]["fields"]["active"]["required"]

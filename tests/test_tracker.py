"""The location in a running Home Assistant: settings saved from the panel, live updates, Home Structure optional, permissions."""
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import SupportsResponse
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.laa_dashboard.const import DOMAIN


async def setup_entry(hass, options=None):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, "websocket_api", {})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {})
    entry.add_to_hass(hass)
    with patch("homeassistant.components.frontend.add_extra_js_url"), patch("homeassistant.components.panel_custom.async_register_panel"):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


@pytest.fixture
async def house(hass, hass_admin_user):
    areas = ar.async_get(hass)
    office, kitchen = areas.async_create("Office"), areas.async_create("Kitchen")
    reg = er.async_get(hass)
    for eid, area in (("light.office", office.id), ("light.kitchen", kitchen.id)):
        e = reg.async_get_or_create("light", "test", eid, suggested_object_id=eid.split(".")[1])
        reg.async_update_entity(e.entity_id, area_id=area)
        hass.states.async_set(e.entity_id, "on")
    hass.states.async_set("sensor.phone_area", office.name, {"area_id": office.id})
    hass.states.async_set("device_tracker.phone_icloud", "home")
    hass.states.async_set("device_tracker.watch_icloud", "home")
    hass.states.async_set("sensor.watch_area", office.name, {"area_id": office.id})
    hass.states.async_set("person.admin", "home", {"user_id": hass_admin_user.id, "device_trackers": ["device_tracker.phone_icloud"]})
    return {"office": office.id, "kitchen": kitchen.id}


CALC = {"mode": "calculated", "stable_seconds": 5, "devices": [
    {"id": "phone", "name": "Phone", "room_entity": "sensor.phone_area", "trackers": ["device_tracker.phone_icloud"]},
    {"id": "watch", "name": "Watch", "room_entity": "sensor.watch_area", "trackers": ["device_tracker.watch_icloud"]}]}


async def call(client, **msg):
    """Sends a command and returns its answer, setting aside the events of open subscriptions."""
    client._n = getattr(client, "_n", 0) + 1
    await client.send_json({"id": client._n, **msg})
    while True:
        r = await client.receive_json()
        if r["id"] == client._n and r["type"] == "result":
            return r
        client.__dict__.setdefault("_events", []).append(r)


async def next_event(client):
    pending = client.__dict__.get("_events") or []
    msg = pending.pop(0) if pending else await client.receive_json()
    assert msg["type"] == "event", msg
    return msg["event"]


async def test_last_mover_stability_and_leaving(hass, hass_ws_client, house, hass_admin_user):
    await setup_entry(hass, {"locations": {hass_admin_user.id: CALC}})
    c = await hass_ws_client(hass)
    r = await call(c, type="laa_dashboard/subscribe_now")
    assert r["success"]
    ev = await next_event(c)
    assert ev["location"]["state"] == "home" and ev["room"] == {"id": house["office"], "name": "Office"}
    assert {e["entity_id"] for e in ev["entities"]} == {"light.office", "light.kitchen"}      # administrator: everything

    hass.states.async_set("sensor.watch_area", "Kitchen", {"area_id": house["kitchen"]})
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["area_id"] == house["office"]          # not yet: 5 s of stability
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()
    ev = await next_event(c)
    assert ev["room"]["id"] == house["kitchen"] and ev["location"]["source"] == "Watch"

    hass.states.async_set("device_tracker.watch_icloud", "Gym")                            # leaves with the watch, phone stays home
    await hass.async_block_till_done()
    ev = await next_event(c)
    assert ev["location"]["state"] == "away" and ev["location"]["zone"] == "Gym" and ev["room"] is None


async def _location(hass, user):
    return hass.data[DOMAIN]["manager"].get(user.id)


async def test_entity_mode_and_person_fallback(hass, house, hass_admin_user):
    hass.states.async_set("input_text.where_is_admin", "Kitchen")
    await setup_entry(hass, {"locations": {hass_admin_user.id: {"mode": "entity", "entity_id": "input_text.where_is_admin"}}})
    assert (await _location(hass, hass_admin_user))["area_id"] == house["kitchen"]
    hass.states.async_set("input_text.where_is_admin", "unknown")
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["state"] == "home" and loc["area_id"] is None and loc["source"] == "person.admin"   # the person still knows home/away


async def test_home_structure_usual_room(hass, house, hass_admin_user):
    async def occupants(call):
        return {"rooms": {house["office"]: [hass_admin_user.id]}, "users": [{"id": hass_admin_user.id, "area_ids": [house["office"]]}]}
    hass.services.async_register("home_structure", "get_occupants", occupants, supports_response=SupportsResponse.ONLY)
    await setup_entry(hass)
    loc = await _location(hass, hass_admin_user)                                              # nothing set up: the person says home
    assert loc["state"] == "home" and loc["area_id"] == house["office"] and loc["assumed_room"] and loc["home_structure"]


async def test_without_home_structure(hass, house, hass_admin_user):
    await setup_entry(hass)
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] is None and loc["home_structure"] is False


async def test_save_locations_and_state(hass, hass_ws_client, house, hass_admin_user):
    await setup_entry(hass)
    c = await hass_ws_client(hass)
    r = await call(c, type="laa_dashboard/save_config", profiles=[], locations={hass_admin_user.id: CALC, "nobody": {"mode": "none"}})
    assert r["success"] and list(r["result"]["locations"]) == [hass_admin_user.id]
    await hass.async_block_till_done()
    r = await call(c, type="laa_dashboard/locations_state")
    assert r["success"]
    ev = await next_event(c)
    assert ev[hass_admin_user.id]["area_id"] == house["office"] and ev[hass_admin_user.id]["mode"] == "calculated"


async def test_simulation_for_admins_only(hass, hass_ws_client, house, hass_read_only_user):
    await setup_entry(hass, {"profiles": [{"id": "kid", "name": "Kid", "user_ids": [hass_read_only_user.id], "rooms_mode": "selected",
                                           "rooms": [house["kitchen"]]}]})
    admin = await hass_ws_client(hass)
    r = await call(admin, type="laa_dashboard/subscribe_now", as_profile="kid", simulate={"state": "home", "area_id": house["kitchen"]})
    assert r["success"]
    ev = await next_event(admin)
    assert ev["location"]["simulated"] and ev["room"]["name"] == "Kitchen" and [e["entity_id"] for e in ev["entities"]] == ["light.kitchen"]

    token = await hass.auth.async_create_refresh_token(hass_read_only_user, "http://example.com")
    kid = await hass_ws_client(hass, hass.auth.async_create_access_token(token))
    assert (await call(kid, type="laa_dashboard/subscribe_now", simulate={"state": "away"}))["success"] is False
    assert (await call(kid, type="laa_dashboard/subscribe_now", as_user="x"))["success"] is False
    assert (await call(kid, type="laa_dashboard/location_catalog"))["success"] is False
    r = await call(kid, type="laa_dashboard/subscribe_now")
    ev = await next_event(kid)
    assert [e["entity_id"] for e in ev["entities"]] == ["light.kitchen"]                     # only what the profile allows


async def test_guided_proposal_from_the_person(hass, hass_ws_client, hass_admin_user):
    entry = MockConfigEntry(domain="test")
    entry.add_to_hass(hass)
    devices, reg = dr.async_get(hass), er.async_get(hass)
    phone = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("test", "phone")}, name="My phone")
    area_sensor = reg.async_get_or_create("sensor", "bermuda", "phone_area", device_id=phone.id, suggested_object_id="phone_area")
    ble = reg.async_get_or_create("device_tracker", "bermuda", "phone_ble", device_id=phone.id, suggested_object_id="phone_ble")
    app = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers={("test", "app")}, name="Companion")
    app_tracker = reg.async_get_or_create("device_tracker", "mobile_app", "app", device_id=app.id, suggested_object_id="app")
    watch_battery = reg.async_get_or_create("sensor", "mobile_app", "app_watch_battery_state", device_id=app.id, suggested_object_id="a_watch_battery_state")
    battery = reg.async_get_or_create("sensor", "mobile_app", "app_battery_state", device_id=app.id, suggested_object_id="app_battery_state")
    mac_entry = MockConfigEntry(domain="mobile_app", data={"os_name": "macOS"})
    mac_entry.add_to_hass(hass)
    mac = devices.async_get_or_create(config_entry_id=mac_entry.entry_id, identifiers={("mobile_app", "mac")}, name="Desk Mac")
    mac_tracker = reg.async_get_or_create("device_tracker", "mobile_app", "mac", device_id=mac.id, config_entry=mac_entry, suggested_object_id="mac")
    hass.states.async_set(mac_tracker.entity_id, "not_home")
    hass.states.async_set(watch_battery.entity_id, "Full")
    hass.states.async_set(area_sensor.entity_id, "Office", {"area_id": "office"})
    hass.states.async_set(ble.entity_id, "home")
    hass.states.async_set(app_tracker.entity_id, "home")
    hass.states.async_set(battery.entity_id, "Charging")
    trackers = [ble.entity_id, app_tracker.entity_id, mac_tracker.entity_id]
    hass.states.async_set("person.admin", "home", {"user_id": hass_admin_user.id, "device_trackers": trackers})
    await setup_entry(hass)
    c = await hass_ws_client(hass)
    r = await call(c, type="laa_dashboard/location_catalog")
    assert r["success"]
    me = next(u for u in r["result"]["users"] if u["id"] == hass_admin_user.id)
    prop = me["proposal"]
    assert me["person"] == "person.admin" and prop["mode"] == "calculated"
    assert prop["devices"][0] | {"id": "x"} == {"id": "x", "name": "My phone", "room_entity": area_sensor.entity_id, "trackers": [], "charging_entity": None}
    assert prop["devices"][1]["trackers"] == [app_tracker.entity_id] and prop["devices"][1]["charging_entity"] == battery.entity_id
    assert len(prop["devices"]) == 2                                                          # the desktop computer is not proposed
    assert [s["entity_id"] for s in r["result"]["room_sources"]] == [area_sensor.entity_id]
    assert r["result"]["home_structure"] is False


async def test_home_structure_that_answers_late(hass, house, hass_admin_user):
    """Home Structure announces itself while it is still starting: its service refuses, then answers. LAA Dashboard tries again."""
    from homeassistant.exceptions import ServiceValidationError
    ready = {"ok": False}

    async def occupants(call):
        if not ready["ok"]:
            raise ServiceValidationError("not loaded")
        return {"rooms": {}, "users": [{"id": hass_admin_user.id, "area_ids": [house["office"]]}]}
    MockConfigEntry(domain="home_structure").add_to_hass(hass)
    hass.services.async_register("home_structure", "get_occupants", occupants, supports_response=SupportsResponse.ONLY)
    await setup_entry(hass)
    assert (await _location(hass, hass_admin_user))["home_structure"] is False
    ready["ok"] = True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=3))
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["home_structure"] is True and loc["area_id"] == house["office"] and loc["assumed_room"]


async def test_no_retry_without_home_structure(hass, house, hass_admin_user):
    await setup_entry(hass)
    assert hass.data[DOMAIN]["manager"]._hs_retry is None                                   # not installed: nothing to wait for


async def test_start_up_uses_history(hass, house, hass_admin_user):
    """The watch's last change is a flicker back to its room, more recent than the phone's real move: history says the phone moved last."""
    from homeassistant.core import State
    now = dt_util.utcnow()
    at = lambda minutes: now - timedelta(minutes=minutes)  # noqa: E731
    office, kitchen = house["office"], house["kitchen"]
    hist = {
        "sensor.phone_area": [State("sensor.phone_area", "Office", {"area_id": office}, last_updated=at(60), last_changed=at(60)),
                              State("sensor.phone_area", "Kitchen", {"area_id": kitchen}, last_updated=at(12), last_changed=at(12))],
        "sensor.watch_area": [State("sensor.watch_area", "Office", {"area_id": office}, last_updated=at(60), last_changed=at(60)),
                              State("sensor.watch_area", "Kitchen", {"area_id": kitchen}, last_updated=at(6), last_changed=at(6)),
                              State("sensor.watch_area", "Office", {"area_id": office}, last_updated=at(6) + timedelta(seconds=2),
                                    last_changed=at(6) + timedelta(seconds=2))]}
    hass.states.async_set("sensor.phone_area", "Kitchen", {"area_id": kitchen})
    hass.states.async_set("sensor.watch_area", "Kitchen", {"area_id": kitchen})      # the flicker, then back: the watch changed last
    hass.states.async_set("sensor.watch_area", "Office", {"area_id": office})
    from custom_components.laa_dashboard.tracker import LocationManager
    with patch.object(LocationManager, "_async_history", return_value=hist):
        await setup_entry(hass, {"locations": {hass_admin_user.id: CALC}})
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] == kitchen and loc["source"] == "Phone"


async def test_activity_wins_while_it_lasts(hass, house, hass_admin_user):
    """Playing on the console of the kitchen: in the kitchen, whatever the phone says; when the game ends, back to the devices."""
    reg = er.async_get(hass)
    console = reg.async_get_or_create("sensor", "test", "now_playing", suggested_object_id="now_playing")
    reg.async_update_entity(console.entity_id, area_id=house["kitchen"])
    hass.states.async_set(console.entity_id, "unknown")
    hass.states.async_set("sensor.watch_area", "unknown", {"area_id": None})
    calc = {**CALC, "activities": [{"id": "game", "name": "Playing", "entity_id": console.entity_id, "op": "is_not", "values": []}]}
    await setup_entry(hass, {"locations": {hass_admin_user.id: calc}})
    assert (await _location(hass, hass_admin_user))["area_id"] == house["office"]               # the phone, in the office
    hass.states.async_set(console.entity_id, "Some game")
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] == house["kitchen"] and loc["source"] == "Playing" and loc["activity"] is True
    hass.states.async_set(console.entity_id, "unknown")
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] == house["office"] and loc["activity"] is False


async def test_activity_until_a_device_moves(hass, house, hass_admin_user, freezer):
    """Playing in the kitchen; the phone then moves to the office: the device that moved last wins. A device that moved before the game
    started does not."""
    hass.states.async_set("sensor.watch_area", "unknown", {"area_id": None})
    calc = {**CALC, "stable_seconds": 0, "activities": [{"id": "game", "name": "Playing", "entity_id": "sensor.psn", "op": "is_not",
                                                        "values": [], "area_id": house["kitchen"], "priority": "until_move"}]}
    await setup_entry(hass, {"locations": {hass_admin_user.id: calc}})
    freezer.tick(60)
    hass.states.async_set("sensor.psn", "Some game")
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["area_id"] == house["kitchen"]               # the phone moved before: the game wins
    freezer.tick(60)
    hass.states.async_set("sensor.phone_area", "Kitchen", {"area_id": house["kitchen"]})
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["activity"] is True                          # to the same room: still the game
    freezer.tick(60)
    hass.states.async_set("sensor.phone_area", "Office", {"area_id": house["office"]})
    await hass.async_block_till_done()
    got = await _location(hass, hass_admin_user)
    assert got["area_id"] == house["office"] and got["activity"] is False                       # moved away after: the phone wins


async def test_activity_with_a_chosen_room_and_no_device(hass, house, hass_admin_user):
    hass.states.async_set("sensor.lone_game", "Chess")                                         # no registry entry, no room of its own
    await setup_entry(hass, {"locations": {hass_admin_user.id: {"mode": "none", "activities": [
        {"id": "a", "entity_id": "sensor.lone_game", "op": "is", "values": ["Chess"], "area_id": house["kitchen"]}]}}})
    assert (await _location(hass, hass_admin_user))["area_id"] == house["kitchen"]


async def _hs_with_private_room(hass, user_id, room, sensor):
    async def occupants(call):
        return {"rooms": {room: [user_id]}, "users": [{"id": user_id, "area_ids": [room]}]}

    async def room_sensors(call):
        return {"rooms": [{"area_id": room, "types": [{"key": "binary_sensor.occupancy", "primary": sensor, "sensors": [{"entity_id": sensor}]}]}]}
    hass.services.async_register("home_structure", "get_occupants", occupants, supports_response=SupportsResponse.ONLY)
    hass.services.async_register("home_structure", "get_room_sensors", room_sensors, supports_response=SupportsResponse.ONLY)


async def test_hint_from_home_structure_only_when_devices_are_still(hass, house, hass_admin_user, freezer):
    kitchen = house["kitchen"]
    await _hs_with_private_room(hass, hass_admin_user.id, kitchen, "binary_sensor.kitchen_presence")
    hass.states.async_set("binary_sensor.kitchen_presence", "off")
    calc = {**CALC, "stable_seconds": 0, "hints": {"enabled": True, "source": "home_structure", "minutes": 30}}
    await setup_entry(hass, {"locations": {hass_admin_user.id: calc}})
    hass.states.async_set("binary_sensor.kitchen_presence", "on")
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] == house["office"] and not loc["hint"]                        # the devices moved just now: no hint
    freezer.tick(timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] == kitchen and loc["hint"] and not loc["activity"]            # devices still for 31 min: the hint counts
    hass.states.async_set("sensor.phone_area", "Kitchen", {"area_id": kitchen})        # the phone moves (no stability delay here)
    await hass.async_block_till_done()
    loc = await _location(hass, hass_admin_user)
    assert loc["area_id"] == kitchen and not loc["hint"] and loc["source"] == "Phone"  # a device moved: it wins, no hint


async def test_hint_manual_and_room_unknown(hass, house, hass_admin_user):
    hass.states.async_set("media_player.kid_speaker", "playing")
    await setup_entry(hass, {"locations": {hass_admin_user.id: {"mode": "none", "hints": {
        "enabled": True, "source": "manual", "entities": [{"entity_id": "media_player.kid_speaker", "area_id": house["kitchen"]}]}}}})
    loc = await _location(hass, hass_admin_user)                                         # the person says home, the room is unknown
    assert loc["area_id"] == house["kitchen"] and loc["hint"]


async def test_hint_never_for_a_shared_room(hass, house, hass_admin_user):
    async def occupants(call):
        return {"rooms": {}, "users": [{"id": hass_admin_user.id, "area_ids": [house["kitchen"]]}, {"id": "other", "area_ids": [house["kitchen"]]}]}
    hass.services.async_register("home_structure", "get_occupants", occupants, supports_response=SupportsResponse.ONLY)
    await setup_entry(hass, {"locations": {hass_admin_user.id: {"mode": "none", "hints": {"enabled": True}}}})
    assert hass.data[DOMAIN]["manager"].private_rooms(hass_admin_user.id) == []


async def test_switches_hidden_unless_listed(hass, hass_ws_client, house, hass_admin_user):
    reg = er.async_get(hass)
    for oid in ("server_plug", "kettle_plug"):
        e = reg.async_get_or_create("switch", "test", oid, suggested_object_id=oid)
        reg.async_update_entity(e.entity_id, area_id=house["office"])
        hass.states.async_set(e.entity_id, "on")
    await setup_entry(hass)
    c = await hass_ws_client(hass)

    async def shown():
        r = await call(c, type="laa_dashboard/view")
        room = next(r for f in r["result"]["floors"] for r in f["rooms"] if r["id"] == house["office"])
        return {e["entity_id"] for lst in room["entities"].values() for e in lst}
    assert await shown() == {"light.office"}                                                  # no plug by default, even for an administrator
    r = await call(c, type="laa_dashboard/subscribe_now")
    ev = await next_event(c)
    assert not any(e["domain"] == "switch" for e in ev["entities"])
    assert ev["essential_domains"] == ["climate", "cover", "fan", "humidifier", "light"]                    # always shown in the room where one is
    r = await call(c, type="laa_dashboard/save_config", profiles=[], essential_domains=["light", "media_player", "nope"])
    assert r["result"]["essential_domains"] == ["light", "media_player"]
    r = await call(c, type="laa_dashboard/save_config", profiles=[], shown_switches=["switch.kettle_plug", "light.not_a_switch"])
    assert r["result"]["shown_switches"] == ["switch.kettle_plug"] and r["result"]["hide_switches"] is True
    await hass.async_block_till_done()
    assert await shown() == {"light.office", "switch.kettle_plug"}
    await call(c, type="laa_dashboard/save_config", profiles=[], hide_switches=False)
    await hass.async_block_till_done()
    assert await shown() == {"light.office", "switch.kettle_plug", "switch.server_plug"}
    r = await call(c, type="laa_dashboard/catalog")
    assert {"switch.kettle_plug", "switch.server_plug"} <= {e["entity_id"] for e in r["result"]["entities"]}   # the panel can still list them


async def test_now_rooms_around_and_elsewhere_rule(hass, hass_ws_client, house, hass_admin_user, hass_read_only_user):
    areas, floors = ar.async_get(hass), __import__("homeassistant.helpers.floor_registry", fromlist=["x"]).async_get(hass)
    ground = floors.async_create("Ground")
    bath, hall = areas.async_create("Bath"), areas.async_create("Hall")
    for a in (house["office"], house["kitchen"], bath.id, hall.id):
        areas.async_update(a, floor_id=ground.floor_id)
    reg = er.async_get(hass)
    for oid, dc in (("office_temp", "temperature"), ("office_hum", "humidity"), ("office_co2", "carbon_dioxide"), ("office_power", "power")):
        e = reg.async_get_or_create("sensor", "test", oid, suggested_object_id=oid, original_device_class=dc)
        reg.async_update_entity(e.entity_id, area_id=house["office"])
        hass.states.async_set(e.entity_id, "1", {"device_class": dc})
    conns = [{"a": f"area:{house['office']}", "b": f"area:{bath.id}", "passage": "normal"},
             {"a": f"area:{house['office']}", "b": f"area:{hall.id}", "passage": "normal"},
             {"a": f"area:{hall.id}", "b": f"area:{house['kitchen']}", "passage": "normal"}]

    async def structure(call):
        return {"spaces": [], "connections": conns}

    async def occupants(call):
        return {"rooms": {}, "users": []}

    async def room_sensors(call):
        return {"rooms": [{"area_id": a, "types": [{"key": "binary_sensor.occupancy", "primary": f"binary_sensor.{a}_presence"},
                                                   {"key": "sensor.humidity", "primary": "sensor.office_hum"},
                                                   {"key": "sensor.temperature", "sensors": [{"entity_id": "sensor.office_temp"}]}]}
                          for a in (house["office"], house["kitchen"])]}
    for name, func in (("get_structure", structure), ("get_occupants", occupants), ("get_room_sensors", room_sensors)):
        hass.services.async_register("home_structure", name, func, supports_response=SupportsResponse.ONLY)
    await setup_entry(hass, {"locations": {hass_admin_user.id: CALC}, "attached_mode": "auto",
                             "profiles": [{"id": "kid", "name": "Kid", "user_ids": [hass_read_only_user.id], "elsewhere": "empty"}]})
    c = await hass_ws_client(hass)
    await call(c, type="laa_dashboard/subscribe_now")
    ev = await next_event(c)
    # the measures Home Structure retains, temperature first (its first sensor when it marks none), and no others
    assert ev["measures"] == {house["office"]: ["sensor.office_temp", "sensor.office_hum"]}
    # the bath has no sensor and one neighbour with a sensor: attached; the hall leads to two rooms with a sensor: only adjacent
    assert ev["group"] == [house["office"], bath.id] and ev["adjacent"] == [hall.id] and ev["floor"] == [house["kitchen"]]
    assert ev["elsewhere"] == "always" and "occupied" not in ev                               # an administrator: always, nothing about others
    r = await call(c, type="laa_dashboard/subscribe_now", as_profile="kid", simulate={"state": "home", "area_id": house["kitchen"]})
    ev = await next_event(c)
    assert ev["elsewhere"] == "empty" and set(ev["occupied"]) == {house["office"], bath.id} and ev["main_of"] == {bath.id: [house["office"]]}
    assert ev["presence"] == {house["office"]: "binary_sensor.office_presence", house["kitchen"]: "binary_sensor.kitchen_presence"}
    r = await call(c, type="laa_dashboard/save_config", profiles=[], attached_mode="manual", attached_rooms={house["kitchen"]: [hall.id]},
                   whole_house=True, neighbours={house["kitchen"]: [house["office"]]}, count_walls=False)
    assert r["result"]["attached_rooms"] == {house["kitchen"]: [hall.id]} and r["result"]["whole_house"] is True
    assert r["result"]["neighbours"] == {house["kitchen"]: [house["office"]]} and r["result"]["count_walls"] is False
    r = await call(c, type="laa_dashboard/save_config", profiles=[], measures_source="all", now_hidden=["sensor.office_hum"])
    await hass.async_block_till_done()
    c2 = await hass_ws_client(hass)
    await call(c2, type="laa_dashboard/subscribe_now", simulate={"state": "home", "area_id": house["office"]})
    ev = await next_event(c2)
    # every measure of the room, by class order; a hidden one and a sensor of another kind (power) left out
    assert ev["measures"] == {house["office"]: ["sensor.office_temp", "sensor.office_co2"]}
    assert (await call(c, type="laa_dashboard/view"))["result"]["whole_house"] is True


async def test_where_is_everyone_follows_the_profile(hass, hass_ws_client, house, hass_admin_user, hass_read_only_user):
    hass.states.async_set("person.kid", "home", {"user_id": hass_read_only_user.id, "friendly_name": "Kid"})
    hass.states.async_set("person.boss", "Work", {"user_id": hass_admin_user.id, "friendly_name": "Boss"})
    await setup_entry(hass, {"profiles": [{"id": "kid", "name": "Kid", "user_ids": [hass_read_only_user.id], "people": "presence"},
                                          {"id": "other", "name": "Other", "user_ids": []}]})
    c = await hass_ws_client(hass)
    await call(c, type="laa_dashboard/subscribe_people")
    ev = await next_event(c)
    got = {p["name"]: p for p in ev["people"]}
    assert ev["level"] == "room" and {"Boss", "Kid"} <= set(got) and got["Kid"]["state"] == "home" and "source" in got["Kid"]
    await call(c, type="laa_dashboard/subscribe_people", as_profile="kid")
    ev = await next_event(c)
    assert ev["level"] == "presence" and all("area_name" not in p and "source" not in p for p in ev["people"])
    await call(c, type="laa_dashboard/subscribe_people", as_profile="other")
    assert (await next_event(c)) == {"level": "hidden", "people": []}
    assert (await call(c, type="laa_dashboard/view", as_profile="kid"))["result"]["people"] == "presence"
    assert (await call(c, type="laa_dashboard/view"))["result"]["people"] == "room"
    hass.states.async_set("person.boss", "not_home", {"user_id": hass_admin_user.id, "friendly_name": "Boss"})


async def test_added_tabs_copy_a_view(hass, hass_ws_client, house, hass_read_only_user):
    await setup_entry(hass, {"profiles": [{"id": "kid", "name": "Kid", "user_ids": [hass_read_only_user.id]}]})
    c = await hass_ws_client(hass)
    r = await call(c, type="lovelace/dashboards/create", url_path="prieres-test", title="Prières", mode="storage")
    assert r["success"], r
    await call(c, type="lovelace/config/save", url_path="prieres-test",
               config={"views": [{"title": "Prières", "path": "p", "icon": "mdi:x", "cards": [{"type": "markdown", "content": "hi"}]}]})
    hass.states.async_set("light.extra", "on")
    r = await call(c, type="laa_dashboard/save_config", profiles=[{"id": "kid", "name": "Kid", "user_ids": [hass_read_only_user.id]}],
                   tabs=[{"id": "pr", "title": "Prayers", "icon": "mdi:mosque", "source": "view", "dashboard": "prieres-test", "view": "p"},
                         {"id": "ent", "title": "Extra", "source": "entities", "entities": ["light.extra", "light.gone"], "profiles": ["nobody"]},
                         {"id": "lost", "title": "Lost", "dashboard": "prieres-test", "view": "nope"}])
    assert [t["id"] for t in r["result"]["tabs"]] == ["pr", "ent", "lost"]
    got = {t["id"]: t for t in (await call(c, type="laa_dashboard/view"))["result"]["tabs"]}
    assert got["pr"]["view"] == {"cards": [{"type": "markdown", "content": "hi"}]} and got["pr"]["title"] == "Prayers"
    assert got["ent"]["entities"] == ["light.extra"] and got["lost"]["missing"] is True
    kid = (await call(c, type="laa_dashboard/view", as_profile="kid"))["result"]["tabs"]
    assert [t["id"] for t in kid] == ["pr", "lost"]


async def test_security_tab_follows_the_profile(hass, hass_ws_client, house, hass_read_only_user):
    reg = er.async_get(hass)
    reg.async_get_or_create("binary_sensor", "test", "door1", suggested_object_id="front_door", original_device_class="door")
    hass.states.async_set("binary_sensor.front_door", "off", {"device_class": "door"})
    await setup_entry(hass, {"profiles": [{"id": "kid", "name": "Kid", "user_ids": [hass_read_only_user.id], "security": "hidden"},
                                          {"id": "adult", "name": "Adult", "user_ids": []}]})
    c = await hass_ws_client(hass)
    assert [x["entity_id"] for x in (await call(c, type="laa_dashboard/view"))["result"]["security"]["opening"]] == ["binary_sensor.front_door"]
    assert "security" not in (await call(c, type="laa_dashboard/view", as_profile="kid"))["result"]
    assert "opening" in (await call(c, type="laa_dashboard/view", as_profile="adult"))["result"]["security"]
    r = await call(c, type="laa_dashboard/save_config", profiles=[], security_hidden=["binary_sensor.front_door", "junk"])
    assert r["result"]["security_hidden"] == ["binary_sensor.front_door"]
    assert "opening" not in (await call(c, type="laa_dashboard/view"))["result"]["security"]


async def _other(hass, name="Zoe", state="not_home"):
    user = await hass.auth.async_create_user(name)
    hass.states.async_set(f"person.{name.lower()}", state, {"user_id": user.id})
    return user


async def test_shared_activity(hass, house, hass_admin_user):
    other = await _other(hass)
    hass.states.async_set("sensor.psn", "unknown")
    shared = [{"id": "s", "name": "Console", "entity_id": "sensor.psn", "op": "is_not", "values": ["idle"], "area_id": house["kitchen"],
               "user_ids": [hass_admin_user.id, other.id]}]
    await setup_entry(hass, {"locations": {hass_admin_user.id: CALC}, "shared_activities": shared,
                             "presence_check": {"enabled": True, "entities": [{"entity_id": "binary_sensor.kitchen", "area_id": house["kitchen"]}]}})
    me = await _location(hass, hass_admin_user)
    assert me["area_id"] == house["office"] and not me["probable"]
    hass.states.async_set("sensor.psn", "A game")
    await hass.async_block_till_done()
    me = await _location(hass, hass_admin_user)
    assert me["area_id"] == house["kitchen"] and me["probable"] and me["activity"] and me["source"] == "Console"
    hass.states.async_set("person.zoe", "home", {"user_id": other.id})                                 # two at home: nobody is guessed
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["area_id"] == house["office"]
    assert not (await _location(hass, other))["probable"]
    for t in ("device_tracker.phone_icloud", "device_tracker.watch_icloud"):                            # I leave: it can only be Zoe
        hass.states.async_set(t, "not_home")
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["state"] == "away"
    zoe = await _location(hass, other)
    assert zoe["area_id"] == house["kitchen"] and zoe["probable"]
    hass.states.async_set("sensor.psn", "idle")
    await hass.async_block_till_done()
    assert not (await _location(hass, other))["probable"]


async def test_shared_activity_ignored_in_an_empty_room(hass, house, hass_admin_user, freezer):
    hass.states.async_set("sensor.psn", "A game")
    hass.states.async_set("binary_sensor.kitchen", "off")
    freezer.tick(400)
    await setup_entry(hass, {"locations": {hass_admin_user.id: CALC},
                             "shared_activities": [{"id": "s", "entity_id": "sensor.psn", "op": "is_not", "area_id": house["kitchen"], "user_ids": [hass_admin_user.id]}],
                             "presence_check": {"enabled": True, "entities": [{"entity_id": "binary_sensor.kitchen", "area_id": house["kitchen"]}]}})
    assert (await _location(hass, hass_admin_user))["area_id"] == house["office"]
    hass.states.async_set("binary_sensor.kitchen", "on")
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["probable"]


@pytest.mark.parametrize("source", ["manual", "home_structure"])
async def test_presence_check(hass, house, hass_admin_user, freezer, source):
    hass.states.async_set("binary_sensor.kitchen", "off")
    if source == "home_structure":
        async def occupants(call):
            return {"rooms": {}, "users": []}

        async def sensors(call):
            return {"rooms": [{"area_id": house["kitchen"], "types": [{"key": "binary_sensor.presence", "primary": "binary_sensor.kitchen"}]}]}
        hass.services.async_register("home_structure", "get_occupants", occupants, supports_response=SupportsResponse.ONLY)
        hass.services.async_register("home_structure", "get_room_sensors", sensors, supports_response=SupportsResponse.ONLY)
    freezer.tick(400)
    entities = [{"entity_id": "binary_sensor.kitchen", "area_id": house["kitchen"]}] if source == "manual" else []
    await setup_entry(hass, {"locations": {hass_admin_user.id: CALC}, "presence_check": {"enabled": True, "source": source, "entities": entities}})

    async def wait(seconds):
        freezer.tick(seconds)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        return await _location(hass, hass_admin_user)

    hass.states.async_set("sensor.watch_area", "Kitchen", {"area_id": house["kitchen"]})
    await hass.async_block_till_done()
    me = await wait(10)
    assert me["area_id"] == house["office"] and not me["to_check"]                                     # stable, but nobody is seen there: waits
    me = await wait(130)
    assert me["area_id"] == house["kitchen"] and me["to_check"]                                        # accepted, and marked
    hass.states.async_set("binary_sensor.kitchen", "on")
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["to_check"] is False
    hass.states.async_set("sensor.watch_area", "Office", {"area_id": house["office"]})                  # no sensor there: at once
    await hass.async_block_till_done()
    assert (await wait(10))["area_id"] == house["office"]
    hass.states.async_set("binary_sensor.kitchen", "off")
    await hass.async_block_till_done()
    await wait(60)
    hass.states.async_set("sensor.watch_area", "Kitchen", {"area_id": house["kitchen"]})
    await hass.async_block_till_done()
    assert (await wait(10))["area_id"] == house["office"]
    hass.states.async_set("binary_sensor.kitchen", "on")                                               # someone is seen: no more waiting
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["area_id"] == house["kitchen"]


async def test_new_options_saved_and_off_by_default(hass, hass_ws_client, house, hass_admin_user):
    await setup_entry(hass)
    c = await hass_ws_client(hass)
    r = (await call(c, type="laa_dashboard/get_config"))["result"]
    assert r["shared_activities"] == [] and r["presence_check"]["enabled"] is False
    r = await call(c, type="laa_dashboard/save_config", profiles=[], shared_activities=[{"id": "s", "entity_id": "sensor.psn", "user_ids": [hass_admin_user.id]}],
                   presence_check={"enabled": True, "hold_seconds": 60})
    assert r["result"]["shared_activities"][0]["user_ids"] == [hass_admin_user.id] and r["result"]["presence_check"]["hold_seconds"] == 60
    r = await call(c, type="laa_dashboard/save_config", profiles=[])                                    # an older panel does not erase them
    assert r["result"]["presence_check"]["enabled"] and len(r["result"]["shared_activities"]) == 1


async def test_owner_of_a_shared_account(hass, house, hass_admin_user):
    kid = await _other(hass, "Kid", "home")
    hass.states.async_set("sensor.psn", "A game")
    await setup_entry(hass, {"locations": {hass_admin_user.id: {**CALC, "stable_seconds": 0}}, "shared_activities": [
        {"id": "s", "entity_id": "sensor.psn", "op": "is_not", "area_id": house["kitchen"], "user_ids": [kid.id], "owner_id": hass_admin_user.id}]})
    assert (await _location(hass, kid))["probable"]                                                      # the owner is in the office
    hass.states.async_set("sensor.watch_area", "Kitchen", {"area_id": house["kitchen"]})
    await hass.async_block_till_done()
    assert not (await _location(hass, kid))["probable"]                                                  # the owner may be the one who plays
    hass.states.async_set("sensor.watch_area", "Office", {"area_id": house["office"]})
    await hass.async_block_till_done()
    assert (await _location(hass, kid))["probable"]


async def test_activity_survives_a_short_outage(hass, house, hass_admin_user, freezer):
    hass.states.async_set("sensor.psn", "A game")
    act = {"id": "a", "entity_id": "sensor.psn", "op": "is_not", "area_id": house["kitchen"]}
    await setup_entry(hass, {"locations": {hass_admin_user.id: {**CALC, "activities": [act]}}})
    start = (await _location(hass, hass_admin_user))["since"]

    async def wait(seconds):
        freezer.tick(seconds)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        return await _location(hass, hass_admin_user)

    await wait(600)
    for _ in range(2):                                                                                   # back in time, twice
        hass.states.async_set("sensor.psn", "unavailable")
        await hass.async_block_till_done()
        assert (await wait(32))["area_id"] == house["kitchen"]
        hass.states.async_set("sensor.psn", "A game")
        await hass.async_block_till_done()
        me = await wait(300)
        assert me["area_id"] == house["kitchen"] and me["since"] == start
    hass.states.async_set("sensor.psn", "unavailable")
    await hass.async_block_till_done()
    assert (await wait(119))["activity"] is True
    assert (await wait(2))["area_id"] == house["office"]                                                 # too long: over, without any event
    hass.states.async_set("sensor.psn", "A game")
    await hass.async_block_till_done()
    hass.states.async_set("sensor.psn", "unknown")                                                       # a real end counts at once
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["area_id"] == house["office"]


async def test_still_devices_no_longer_give_the_room(hass, house, hass_admin_user, freezer):
    await setup_entry(hass, {"locations": {hass_admin_user.id: {**CALC, "stale_hours": 12}}})
    assert (await _location(hass, hass_admin_user))["area_id"] == house["office"]
    freezer.tick(12 * 3600 + 60)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    me = await _location(hass, hass_admin_user)
    assert me["state"] == "home" and me["area_id"] is None
    hass.states.async_set("sensor.watch_area", "Kitchen", {"area_id": house["kitchen"]})                  # it moves: trusted again
    await hass.async_block_till_done()
    freezer.tick(6)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert (await _location(hass, hass_admin_user))["area_id"] == house["kitchen"]


async def test_reload_after_start_up_logs_no_error(hass, house, hass_admin_user, caplog):
    """Set up while Home Assistant starts, then saved again once it has started: the start-up listener has fired and is already gone."""
    from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
    from homeassistant.core import CoreState
    hass.set_state(CoreState.starting)
    entry = await setup_entry(hass)
    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()
    hass.config_entries.async_update_entry(entry, options={"whole_house": True})
    await hass.async_block_till_done()
    assert "Unable to remove unknown job listener" not in caplog.text

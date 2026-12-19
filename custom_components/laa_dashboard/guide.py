"""The guided location setup: what the administrators' panel offers to pick from, and a first proposal for each user.

Nothing is guessed from names: a proposal only uses links Home Assistant already holds (the trackers attached to the user's person, and the
entities that share a device with them). Nothing is created; the administrator reviews, then saves."""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from . import location as loc
from .tracker import person_of_user

ENTITY_MODE_DOMAINS = ("input_text", "input_select", "sensor", "person", "device_tracker")
COMPUTER_OS = {"macos", "windows", "linux", "chromeos"}     # a computer with the companion app stays where it is: never proposed


def _name(hass: HomeAssistant, entity_id: str) -> str:
    s = hass.states.get(entity_id)
    return (s.name if s else None) or entity_id


def _device_name(device) -> str | None:
    return (device.name_by_user or device.name) if device else None


def _is_charging_entity(entry, _state=None) -> bool:
    """A binary_sensor of class battery_charging, or a "battery state" sensor (the companion app's: Charging / Full / Not Charging)."""
    if entry.domain == "binary_sensor":
        return (entry.device_class or entry.original_device_class) == "battery_charging"
    if entry.domain == "sensor":
        return "battery_state" in (entry.unique_id or "").lower() or "battery_state" in entry.entity_id
    return False


def is_computer(hass: HomeAssistant, entry) -> bool:
    """A tracker from the companion app installed on a computer (the app reports its operating system when it registers)."""
    ce = hass.config_entries.async_get_entry(entry.config_entry_id) if entry and entry.config_entry_id else None
    return bool(ce and ce.domain == "mobile_app" and str(ce.data.get("os_name", "")).casefold() in COMPUTER_OS)


def catalog(hass: HomeAssistant, users: list[dict]) -> dict:
    """{room_sources, trackers, charging, entity_sources, users: [{id, name, person, proposal}]}."""
    ents, devs = er.async_get(hass), dr.async_get(hass)
    by_device: dict[str, list] = {}
    for e in ents.entities.values():
        if e.device_id and not e.disabled:
            by_device.setdefault(e.device_id, []).append(e)

    room_sources, trackers, charging, entity_sources = [], [], [], []
    for s in hass.states.async_all():
        e = ents.async_get(s.entity_id)
        device = devs.async_get(e.device_id) if e and e.device_id else None
        item = {"entity_id": s.entity_id, "name": s.name, "device": _device_name(device), "platform": e.platform if e else None}
        if s.domain == "sensor" and "area_id" in s.attributes:
            room_sources.append(item)
        if s.domain == "device_tracker":
            trackers.append(item)
        if e and _is_charging_entity(e, s):
            charging.append(item)
        if s.domain in ENTITY_MODE_DOMAINS and (s.domain != "sensor" or "area_id" in s.attributes):
            entity_sources.append(item)
    key = lambda i: (i["device"] or i["name"]).casefold()  # noqa: E731

    out_users = []
    for u in users:
        pid = person_of_user(hass, u["id"])
        out_users.append({"id": u["id"], "name": u["name"], "person": pid, "proposal": propose(hass, pid, ents, devs, by_device)})
    return {"room_sources": sorted(room_sources, key=key), "trackers": sorted(trackers, key=key), "charging": sorted(charging, key=key),
            "entity_sources": sorted(entity_sources, key=key), "users": out_users}


def propose(hass: HomeAssistant, person_id: str | None, ents, devs, by_device) -> dict:
    """A first "calculated" setup from the trackers of the person: one device per physical device, with its room source and charging entity
    found on the same Home Assistant device. Trackers of the person on other devices become devices of their own (presence only).
    Computers are left out (a desktop with the companion app does not follow its owner). When a device has several charging entities (the
    companion app also reports the paired watch's), the one with the shortest unique id, the device's own, is taken."""
    if not person_id or not (ps := hass.states.get(person_id)):
        return loc.normalize_location({"mode": loc.MODE_NONE})
    devices = []
    for n, t in enumerate(ps.attributes.get("device_trackers") or [], start=1):
        e = ents.async_get(t)
        if is_computer(hass, e):
            continue
        siblings = by_device.get(e.device_id, []) if e and e.device_id else []
        room = next((x.entity_id for x in siblings if x.domain == "sensor" and (st := hass.states.get(x.entity_id)) and "area_id" in st.attributes), None)
        charges = sorted((x for x in siblings if _is_charging_entity(x)), key=lambda x: (len(x.unique_id or ""), x.entity_id))
        charge = charges[0].entity_id if charges else None
        device = devs.async_get(e.device_id) if e and e.device_id else None
        devices.append(loc.new_device(f"d{n}", _device_name(device) or _name(hass, t), room_entity=room,
                                      trackers=[] if room else [t], charging_entity=charge))
    return loc.normalize_location({"mode": loc.MODE_CALCULATED if devices else loc.MODE_NONE, "devices": devices})

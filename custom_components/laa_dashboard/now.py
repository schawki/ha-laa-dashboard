"""What the "Now" section shows to one user: where they are, and the entities it may show them (already filtered by their profile).

The section itself (in the browser) decides which of these entities are active, from their live states, so that it follows Home Assistant
without a round trip. Pure over plain data."""
from __future__ import annotations

from . import rules

# Kept short on purpose: what is worth a glance on a phone. Sensors and the like belong to the room views.
NOW_DOMAINS = ["light", "switch", "fan", "media_player", "climate", "cover", "humidifier", "vacuum", "lock", "valve", "water_heater", "lawn_mower"]
# A device that is first one of these is not a switch: a switch it carries is one of its settings (camera detection, motor direction, LED…).
MAIN_DOMAINS = {"light", "fan", "media_player", "climate", "cover", "humidifier", "vacuum", "lock", "valve", "water_heater", "lawn_mower", "camera"}


def setting_switches(entities: list[dict], hidden: set[str] | None = None) -> set[str]:
    """Switches carried by a device whose main purpose is something else. An entity hidden by the administrator does not count as the main
    purpose (a plug's "do not disturb" indicator shows up as a light: once hidden, the plug's switch is the plug again)."""
    hidden = hidden or set()
    main_devices = {e["device_id"] for e in entities if e.get("device_id") and e["domain"] in MAIN_DOMAINS and e["entity_id"] not in hidden}
    return {e["entity_id"] for e in entities if e["domain"] == "switch" and e.get("device_id") in main_devices}


def build(location: dict, areas: list[dict], entities: list[dict], profile: dict | None, hidden: set[str] | None = None) -> dict:
    """location: as LocationManager.get returns it; areas [{id,name,floor_id}]; entities [{entity_id,name,domain,area_id}].

    Returns {location, room: {id, name} | None, areas: {id: name}, entities: [{entity_id, domain, area_id}]} with only the entities the profile
    may see, in the domains of NOW_DOMAINS, that are in a room, that are not a setting of a device and not in `hidden`.
    profile None = no filtering (administrator)."""
    known = {a["id"]: a["name"] for a in areas}
    left_out = setting_switches(entities, hidden) | (hidden or set())
    shown = [{"entity_id": e["entity_id"], "domain": e["domain"], "area_id": e["area_id"]}
             for e in sorted(entities, key=lambda e: (e["area_id"] or "", e["domain"], e["name"].casefold()))
             if e["domain"] in NOW_DOMAINS and e["area_id"] in known and e["entity_id"] not in left_out
             and (profile is None or rules.entity_visible(profile, e["entity_id"], e["domain"], e["area_id"]))]
    room_id = location.get("area_id") if location.get("state") == "home" else None
    room = {"id": room_id, "name": known[room_id]} if room_id in known else None
    used = {e["area_id"] for e in shown} | ({room_id} if room else set())
    return {"location": location, "room": room, "areas": {a: n for a, n in known.items() if a in used}, "entities": shown}


def measures(rooms: list[str], entities: list[dict], classes: dict[str, str | None], chosen: dict[str, dict[str, str]] | None,
             measure_classes: tuple[str, ...], hidden: set[str]) -> dict[str, list[str]]:
    """{room: [sensor]} for the rooms given, in the order of `measure_classes`.

    `chosen` ({room: {class: sensor}}, Home Structure's choice) gives one sensor per class; None takes every sensor of the room
    with one of those classes. `entities` are those the viewer may see; a sensor not among them, or hidden, is left out."""
    seen = {e["entity_id"]: e for e in entities}
    out: dict[str, list[str]] = {}
    for r in rooms:
        if chosen is not None:
            ids = [chosen.get(r, {}).get(c) for c in measure_classes]
            ids = [i for i in ids if i and i in seen and i not in hidden]
        else:
            ids = sorted((e["entity_id"] for e in entities if e["domain"] == "sensor" and e.get("area_id") == r
                          and classes.get(e["entity_id"]) in measure_classes and e["entity_id"] not in hidden),
                         key=lambda i: (measure_classes.index(classes[i]), i))
        if ids:
            out[r] = ids
    return out

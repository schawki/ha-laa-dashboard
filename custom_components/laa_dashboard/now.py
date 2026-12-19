"""What the "Now" section shows to one user: where they are, and the entities it may show them (already filtered by their profile).

The section itself (in the browser) decides which of these entities are active, from their live states, so that it follows Home Assistant
without a round trip. Pure over plain data."""
from __future__ import annotations

from . import rules

# Kept short on purpose: what is worth a glance on a phone. Sensors and the like belong to the room views.
NOW_DOMAINS = ["light", "switch", "fan", "media_player", "climate", "cover", "humidifier", "vacuum", "lock", "valve", "water_heater", "lawn_mower"]


def build(location: dict, areas: list[dict], entities: list[dict], profile: dict | None) -> dict:
    """location: as LocationManager.get returns it; areas [{id,name,floor_id}]; entities [{entity_id,name,domain,area_id}].

    Returns {location, room: {id, name} | None, areas: {id: name}, entities: [{entity_id, domain, area_id}]} with only the entities the profile
    may see, in the domains of NOW_DOMAINS, that are in a room. profile None = no filtering (administrator)."""
    known = {a["id"]: a["name"] for a in areas}
    shown = [{"entity_id": e["entity_id"], "domain": e["domain"], "area_id": e["area_id"]}
             for e in sorted(entities, key=lambda e: (e["area_id"] or "", e["domain"], e["name"].casefold()))
             if e["domain"] in NOW_DOMAINS and e["area_id"] in known
             and (profile is None or rules.entity_visible(profile, e["entity_id"], e["domain"], e["area_id"]))]
    room_id = location.get("area_id") if location.get("state") == "home" else None
    room = {"id": room_id, "name": known[room_id]} if room_id in known else None
    used = {e["area_id"] for e in shown} | ({room_id} if room else set())
    return {"location": location, "room": room, "areas": {a: n for a, n in known.items() if a in used}, "entities": shown}

"""The "Where is everyone" tab: one line per person of the home, cut to what the viewer's profile allows. Pure over plain data.

Levels (profile setting `people`): "room" (room, zone, since when, source), "presence" (home, a zone or away; nothing else is sent),
"hidden" (no tab). Administrators always get "room"."""
from __future__ import annotations

LEVELS = ("room", "presence", "hidden")
HOME, AWAY = "home", "away"


def build(persons: list[dict], results: dict[str, dict], level: str) -> list[dict]:
    """persons: [{entity_id, name, picture, user_id, state, since}] (person entities); results: {user id: LAA location}.

    A person linked to a user takes LAA's location; one that is not takes the state of its person entity."""
    if level not in ("room", "presence"):
        return []
    out = []
    for p in sorted(persons, key=lambda x: (x.get("name") or x["entity_id"]).casefold()):
        r = results.get(p.get("user_id") or "")
        if r and r.get("state") in (HOME, AWAY):
            state, zone = r["state"], r.get("zone")
            line = {"area_name": r.get("area_name"), "since": r.get("since"), "source": r.get("source"),
                    "assumed_room": bool(r.get("assumed_room")), "activity": bool(r.get("activity")), "hint": bool(r.get("hint")),
                    "probable": bool(r.get("probable")), "to_check": bool(r.get("to_check"))}
        else:
            raw = p.get("state")
            if raw in (None, "unknown", "unavailable"):
                state, zone = "unknown", None
            else:
                state, zone = (HOME, None) if raw == "home" else (AWAY, None if raw == "not_home" else raw)
            line = {"area_name": None, "since": p.get("since"), "source": None, "assumed_room": False, "activity": False, "hint": False,
                    "probable": False, "to_check": False}
        item = {"entity_id": p["entity_id"], "name": p.get("name") or p["entity_id"], "picture": p.get("picture"), "state": state, "zone": zone}
        if level == "room":
            item.update(line)
        out.append(item)
    return out

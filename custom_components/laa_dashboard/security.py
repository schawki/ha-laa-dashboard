"""The "Security" tab: locks, alarm, doors and windows, alarms of detectors, cameras. Found by type, cut to what the profile may see.
Pure over plain data (entities carry `device_class`)."""
from __future__ import annotations

from . import rules

CATEGORIES = ("lock", "alarm", "opening", "detector", "camera")
OPENING_CLASSES = {"door", "window", "garage_door", "opening"}
COVER_OPENING_CLASSES = {"door", "garage", "gate"}
DETECTOR_CLASSES = {"smoke", "gas", "carbon_monoxide", "moisture", "safety"}
LEVELS = ("shown", "hidden")


def category(e: dict) -> str | None:
    d, dc = e["domain"], e.get("device_class")
    if d == "lock":
        return "lock"
    if d == "alarm_control_panel":
        return "alarm"
    if d == "camera":
        return "camera"
    if d == "binary_sensor" and dc in OPENING_CLASSES:
        return "opening"
    if d == "cover" and dc in COVER_OPENING_CLASSES:
        return "opening"
    if d == "binary_sensor" and dc in DETECTOR_CLASSES:
        return "detector"
    return None


def build(entities: list[dict], areas: dict[str, str], profile: dict | None) -> dict[str, list[dict]]:
    """{category: [{entity_id, name, area}]}, sorted by room then name; empty categories left out."""
    out: dict[str, list[dict]] = {}
    for e in entities:
        c = category(e)
        if c is None or (profile is not None and not rules.entity_visible(profile, e["entity_id"], e["domain"], e.get("area_id"))):
            continue
        out.setdefault(c, []).append({"entity_id": e["entity_id"], "name": e.get("name") or e["entity_id"],
                                      "area": areas.get(e.get("area_id") or "", "")})
    return {c: sorted(out[c], key=lambda x: (x["area"].casefold(), x["name"].casefold())) for c in CATEGORIES if c in out}

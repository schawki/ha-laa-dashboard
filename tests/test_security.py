"""The Security tab: found by type, cut by profile."""
from custom_components.laa_dashboard import rules, security

E = [{"entity_id": "lock.front", "domain": "lock", "area_id": "hall", "name": "Front door"},
     {"entity_id": "alarm_control_panel.home", "domain": "alarm_control_panel", "area_id": None, "name": "Alarm"},
     {"entity_id": "binary_sensor.door", "domain": "binary_sensor", "device_class": "door", "area_id": "hall", "name": "Door"},
     {"entity_id": "binary_sensor.motion", "domain": "binary_sensor", "device_class": "motion", "area_id": "hall", "name": "Motion"},
     {"entity_id": "cover.garage", "domain": "cover", "device_class": "garage", "area_id": None, "name": "Garage"},
     {"entity_id": "cover.blind", "domain": "cover", "device_class": "shutter", "area_id": "hall", "name": "Blind"},
     {"entity_id": "binary_sensor.leak", "domain": "binary_sensor", "device_class": "moisture", "area_id": "bath", "name": "Leak"},
     {"entity_id": "camera.garden", "domain": "camera", "area_id": None, "name": "Garden"},
     {"entity_id": "camera.door", "domain": "camera", "area_id": "hall", "name": "Door cam"}]
AREAS = {"hall": "Hall", "bath": "Bath"}


def test_found_by_type_and_sorted_by_room():
    got = security.build(E, AREAS, None)
    assert list(got) == ["lock", "alarm", "opening", "detector", "camera"]
    assert [x["entity_id"] for x in got["opening"]] == ["cover.garage", "binary_sensor.door"]       # no room first, then Hall
    assert "binary_sensor.motion" not in str(got) and "cover.blind" not in str(got)


def test_cameras_follow_the_profile():
    p = rules.normalize({"id": "kid", "name": "Kid", "deny_domains": ["camera"], "allow_entities": ["camera.door"]})
    got = security.build(E, AREAS, p)
    assert [x["entity_id"] for x in got["camera"]] == ["camera.door"] and p["security"] == "shown"
    assert rules.normalize({"id": "x", "name": "x", "security": "hidden"})["security"] == "hidden"

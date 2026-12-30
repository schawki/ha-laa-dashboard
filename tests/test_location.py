"""The location rules, on plain data."""
from custom_components.laa_dashboard import location as loc
from custom_components.laa_dashboard import now as now_mod
from custom_components.laa_dashboard import rules

AREAS = [{"id": "office", "name": "Office", "aliases": ["Study"]}, {"id": "kitchen", "name": "Kitchen"}, {"id": "bedroom", "name": "Bedroom"}]
H = loc.Value


def test_resolve_area_by_attribute_name_id_alias():
    assert loc.resolve_area("whatever", {"area_id": "kitchen"}, AREAS) == "kitchen"
    assert loc.resolve_area("Office", {}, AREAS) == "office"
    assert loc.resolve_area("office", {}, AREAS) == "office"
    assert loc.resolve_area("study", {}, AREAS) == "office"
    assert loc.resolve_area("unknown", {}, AREAS) is None
    assert loc.resolve_area("unknown", {"area_id": "kitchen"}, AREAS) is None              # a stale attribute on an unknown reading
    assert loc.resolve_area("Garage", {"area_id": "garage"}, AREAS) is None       # an area that does not exist


def test_trackers_and_freshest():
    assert loc.tracker_value("home") == H(loc.HOME)
    assert loc.tracker_value("not_home") == H(loc.AWAY)
    assert loc.tracker_value("Gym") == H(loc.AWAY, zone="Gym")
    assert loc.tracker_value("unavailable") is None
    assert loc.freshest_tracker([("home", 10), ("Gym", 20), ("unknown", 30)]) == H(loc.AWAY, zone="Gym")
    assert loc.freshest_tracker([("unknown", 1)]) is None


def test_device_rules():
    assert loc.device_value("office", H(loc.AWAY, zone="Gym")) == H(loc.AWAY, zone="Gym")     # its own trackers say away: away
    assert loc.device_value("office", H(loc.HOME)) == H(loc.HOME, area_id="office")
    assert loc.device_value(None, H(loc.HOME)) == H(loc.HOME)
    assert loc.device_value("office", None) == H(loc.HOME, area_id="office")
    assert loc.device_value(None, None) == loc.UNKNOWN_VALUE


def test_entity_mode():
    assert loc.entity_value("Kitchen", {}, AREAS) == H(loc.HOME, area_id="kitchen")         # an input_text holding a room name
    assert loc.entity_value("home", {}, AREAS) == H(loc.HOME)
    assert loc.entity_value("Gym", {}, AREAS) == H(loc.AWAY, zone="Gym")
    assert loc.entity_value("unavailable", {}, AREAS) == loc.UNKNOWN_VALUE


def test_room_change_waits_for_stability_and_ignores_flicker():
    t = loc.UserTracker(["phone"], stable_seconds=10)
    t.start("phone", H(loc.HOME, area_id="office"), 0)
    assert t.observe("phone", H(loc.HOME, area_id="kitchen"), 100) == 110
    assert t.observe("phone", H(loc.HOME, area_id="office"), 105) is None      # back before 10 s: nothing happened
    assert not t.due(200) and t.result()[0] == H(loc.HOME, area_id="office")
    t.observe("phone", H(loc.HOME, area_id="kitchen"), 300)
    assert not t.due(305)
    assert t.due(310) and t.result() == (H(loc.HOME, area_id="kitchen"), "phone", 310)


def test_leaving_and_losing_the_room():
    t = loc.UserTracker(["phone"], stable_seconds=10)
    t.start("phone", H(loc.HOME, area_id="office"), 0)
    assert t.observe("phone", H(loc.HOME), 50) is None                         # room lost, still home: last room kept
    assert t.result()[0] == H(loc.HOME, area_id="office")
    assert t.observe("phone", loc.UNKNOWN_VALUE, 60) is None                   # no news is not a move
    assert t.result()[0] == H(loc.HOME, area_id="office")
    t.observe("phone", H(loc.AWAY, zone="Gym"), 70)                            # leaving: at once
    assert t.result() == (H(loc.AWAY, zone="Gym"), "phone", 70)
    t.observe("phone", H(loc.HOME, area_id="kitchen"), 80)                     # coming back into a room: at once
    assert t.result()[0] == H(loc.HOME, area_id="kitchen")


def test_last_mover_wins_forgotten_phone():
    t = loc.UserTracker(["phone", "watch"], stable_seconds=5)
    t.start("phone", H(loc.HOME, area_id="office"), 0)
    t.start("watch", H(loc.HOME, area_id="office"), 0)
    t.observe("watch", H(loc.HOME, area_id="kitchen"), 100)
    t.due(105)
    assert t.result()[:2] == (H(loc.HOME, area_id="kitchen"), "watch")          # the phone stayed on the desk
    t.observe("watch", H(loc.AWAY), 200)                                       # leaves with the watch
    assert t.result()[:2] == (H(loc.AWAY), "watch")


def test_charging_device_ignored_unless_alone():
    t = loc.UserTracker(["phone", "watch"], stable_seconds=0)
    t.start("phone", H(loc.HOME, area_id="bedroom"), 50)
    t.start("watch", H(loc.HOME, area_id="office"), 10)
    assert t.result()[1] == "phone"
    t.set_ignored("phone", True)
    assert t.result()[1] == "watch"
    t.set_ignored("watch", True)
    assert t.result()[1] == "phone"                                            # all ignored: better than nothing


def test_usual_room_only_when_single():
    assert loc.with_usual_room(H(loc.HOME), ["office"]) == (H(loc.HOME, area_id="office"), True)
    assert loc.with_usual_room(H(loc.HOME), ["office", "kitchen"]) == (H(loc.HOME), False)
    assert loc.with_usual_room(H(loc.HOME, area_id="kitchen"), ["office"]) == (H(loc.HOME, area_id="kitchen"), False)


def test_normalize_and_watched():
    c = loc.normalize_location({"mode": "calculated", "stable_seconds": "9999", "ignore_charging": True, "devices": [
        {"id": "a", "name": " Phone ", "room_entity": "sensor.phone_area", "trackers": ["device_tracker.p", "device_tracker.p", "bad"],
         "charging_entity": "sensor.phone_battery_state"}, {"id": "a"}, {"name": "no id"}]})
    assert c["stable_seconds"] == 600 and len(c["devices"]) == 1 and c["devices"][0]["name"] == "Phone"
    assert c["devices"][0]["trackers"] == ["device_tracker.p"]
    assert loc.watched_entities(c) == {"sensor.phone_area", "device_tracker.p", "sensor.phone_battery_state"}
    assert loc.normalize_location({"mode": "weird"})["mode"] == "none"
    assert loc.watched_entities(loc.normalize_location({"mode": "entity", "entity_id": "input_text.where"})) == {"input_text.where"}


def test_now_filters_by_profile_and_domain():
    ents = [{"entity_id": "light.a", "name": "A", "domain": "light", "area_id": "office"},
            {"entity_id": "sensor.t", "name": "T", "domain": "sensor", "area_id": "office"},
            {"entity_id": "light.k", "name": "K", "domain": "light", "area_id": "kitchen"},
            {"entity_id": "light.x", "name": "X", "domain": "light", "area_id": None}]
    p = rules.new_profile("p", "Kid", rooms_mode="selected", rooms=["office"])
    out = now_mod.build({"state": "home", "area_id": "office"}, AREAS, ents, p)
    assert out["room"] == {"id": "office", "name": "Office"}
    assert [e["entity_id"] for e in out["entities"]] == ["light.a"]
    assert out["areas"] == {"office": "Office"}
    admin = now_mod.build({"state": "away", "area_id": None}, AREAS, ents, None)
    assert admin["room"] is None and {e["entity_id"] for e in admin["entities"]} == {"light.a", "light.k"}


def test_replay_ignores_flickers_like_the_live_rules():
    """Adam's case: the watch lies in his room and flickers to the next room for 1 to 5 s every few minutes; the phone really moved to the
    living room. After a restart the phone must win, as it would have live."""
    t = loc.UserTracker(["phone", "watch"], stable_seconds=5)
    first = {"phone": (H(loc.HOME, area_id="bedroom"), 0), "watch": (H(loc.HOME, area_id="office"), 0)}
    events = [(1000, "phone", H(loc.HOME, area_id="kitchen"))]                     # the real move
    for start in (1200, 1500, 1800):                                                # watch flickers, back within 1 to 4 s
        events += [(start, "watch", H(loc.HOME, area_id="bedroom")), (start + 3, "watch", H(loc.HOME, area_id="office"))]
    loc.replay(t, first, events, now=2000)
    assert t.result()[:2] == (H(loc.HOME, area_id="kitchen"), "phone")


def test_replay_keeps_a_room_still_waiting():
    t = loc.UserTracker(["phone"], stable_seconds=5)
    loc.replay(t, {"phone": (H(loc.HOME, area_id="office"), 0)}, [(100, "phone", H(loc.HOME, area_id="kitchen"))], now=102)
    assert t.result()[0] == H(loc.HOME, area_id="office") and t.devices["phone"].pending == H(loc.HOME, area_id="kitchen")


def test_activity_conditions():
    a = loc.normalize_activity({"id": "a", "name": "Playing", "entity_id": "sensor.now_playing", "op": "is_not", "values": "idle, none"})
    assert loc.activity_active(a, "Some game", None)
    assert not loc.activity_active(a, "unknown", None) and not loc.activity_active(a, "unavailable", None)   # never an activity
    assert not loc.activity_active(a, "Idle", None)
    b = loc.normalize_activity({"id": "b", "entity_id": "media_player.console", "op": "is", "values": ["playing"],
                                "confirm_entity": "media_player.tv", "confirm_values": "on, playing"})
    assert loc.activity_active(b, "playing", "on")
    assert not loc.activity_active(b, "playing", "off") and not loc.activity_active(b, "playing", None)
    assert not loc.activity_active(b, "paused", "on")


def test_activities_are_watched():
    c = loc.normalize_location({"mode": "none", "activities": [
        {"id": "a", "entity_id": "sensor.now_playing", "confirm_entity": "media_player.tv"}, {"id": "a"}, {"name": "no id"}]})
    assert len(c["activities"]) == 1
    assert loc.watched_entities(c) == {"sensor.now_playing", "media_player.tv"}


def test_room_from_another_device_when_the_last_mover_has_none():
    t = loc.UserTracker(["phone", "watch"], stable_seconds=5)
    t.start("phone", H(loc.HOME, area_id="office"), 10)
    t.start("watch", H(loc.HOME), 20)                                      # at home, its room not seen
    assert t.result()[:2] == (H(loc.HOME, area_id="office"), "phone")
    t.observe("watch", H(loc.AWAY), 30)                                    # leaving still wins
    assert t.result()[:2] == (H(loc.AWAY), "watch")


def test_hints_only_when_uncertain():
    now = 10_000
    assert loc.hint_wanted(H(loc.HOME), now - 10, now, 30)                                    # room unknown
    assert not loc.hint_wanted(H(loc.HOME, area_id="office"), now - 600, now, 30)              # moved 10 min ago
    assert loc.hint_wanted(H(loc.HOME, area_id="office"), now - 1900, now, 30)                 # still for 31 min
    assert not loc.hint_wanted(H(loc.AWAY), now - 99999, now, 30)                              # never when away
    assert loc.hint_signal("binary_sensor", "on") and loc.hint_signal("media_player", "playing")
    assert not loc.hint_signal("media_player", "paused") and not loc.hint_signal("binary_sensor", "off")
    twice = [{"entity_id": "binary_sensor.p"}, {"entity_id": "binary_sensor.p"}]
    h = loc.normalize_hints({"enabled": True, "source": "manual", "minutes": "0", "entities": twice})
    assert h["minutes"] == 1 and len(h["entities"]) == 1 and loc.normalize_hints(None)["source"] == "home_structure"


def test_now_leaves_out_device_settings_and_hidden_entities():
    ents = [{"entity_id": "light.spots", "name": "Spots", "domain": "light", "area_id": "office", "device_id": "relay"},
            {"entity_id": "switch.relay_network_led", "name": "LED", "domain": "switch", "area_id": "office", "device_id": "relay"},
            {"entity_id": "camera.door", "name": "Door", "domain": "camera", "area_id": "office", "device_id": "cam"},
            {"entity_id": "switch.door_detect", "name": "Detect", "domain": "switch", "area_id": "office", "device_id": "cam"},
            {"entity_id": "switch.plug", "name": "Plug", "domain": "switch", "area_id": "office", "device_id": "plug"},
            {"entity_id": "light.plug_dnd", "name": "DND", "domain": "light", "area_id": "office", "device_id": "plug"}]
    out = now_mod.build({"state": "home", "area_id": "office"}, AREAS, ents, None, hidden={"light.plug_dnd"})
    assert [e["entity_id"] for e in out["entities"]] == ["light.spots", "switch.plug"]


def test_activity_priority_until_a_device_moves():
    a = loc.normalize_activity({"id": "x", "entity_id": "sensor.psn", "priority": "until_move"})
    assert a["priority"] == "until_move" and loc.normalize_activity({"id": "y"})["priority"] == "always"
    living = loc.Value(loc.HOME, area_id="living")
    assert not loc.device_overrides("living", 100, loc.Value(loc.HOME, area_id="bedroom"), 90)    # moved before the game started
    assert loc.device_overrides("living", 100, loc.Value(loc.HOME, area_id="bedroom"), 110)       # moved to another room after
    assert loc.device_overrides("living", 100, loc.Value(loc.AWAY), 110)                          # left home after
    assert not loc.device_overrides("living", 100, living, 110)                                   # came to the same room
    assert not loc.device_overrides("living", 100, loc.Value(loc.HOME), 110)                      # home, room unknown
    assert not loc.device_overrides("living", 100, loc.UNKNOWN_VALUE, 110)


def test_shared_activity_only_for_the_one_person_at_home():
    s = loc.normalize_shared([{"id": "a", "entity_id": "sensor.psn", "user_ids": ["zoe", "max", "zoe", 3]}, {"id": "a"}, {"name": "no id"}])
    assert len(s) == 1 and s[0]["user_ids"] == ["max", "zoe"] and s[0]["priority"] == "always"
    assert loc.only_candidate(["max", "zoe"], {"max": loc.AWAY, "zoe": loc.HOME}) == "zoe"
    assert loc.only_candidate(["max", "zoe"], {"max": loc.HOME, "zoe": loc.HOME}) is None
    assert loc.only_candidate(["max", "zoe"], {"max": loc.UNKNOWN, "zoe": loc.HOME}) is None        # may be at home too
    assert loc.only_candidate(["max", "zoe"], {"max": loc.AWAY, "zoe": loc.AWAY}) is None


def test_presence_check_settings():
    d = loc.normalize_presence_check(None)
    assert d == {"enabled": False, "source": "manual", "hold_seconds": 120, "empty_minutes": 5, "entities": []}
    c = loc.normalize_presence_check({"enabled": 1, "source": "x", "hold_seconds": 9999, "empty_minutes": "0",
                                      "entities": [{"entity_id": "binary_sensor.p"}, {"entity_id": "binary_sensor.p"}, {"entity_id": ""}]})
    assert c["enabled"] and c["source"] == "manual" and c["hold_seconds"] == 600 and c["empty_minutes"] == 1 and len(c["entities"]) == 1


def test_empty_room():
    assert loc.empty_since([]) is None and loc.empty_since([("unavailable", 5)]) is None                # nothing proves it is empty
    assert loc.empty_since([("off", 10), ("on", 5)]) is None
    assert loc.empty_since([("off", 10), ("off", 20), ("unknown", 30)]) == 20


def test_a_move_to_an_empty_room_waits():
    office, bed = H(loc.HOME, area_id="office"), H(loc.HOME, area_id="bed")
    assert loc.hold_until(office, bed, 1000, 500, 1010, 120) == 1120                                   # nobody seen there
    assert loc.hold_until(office, bed, 1000, 500, 1120, 120) is None                                   # waited enough
    assert loc.hold_until(office, bed, 1000, None, 1010, 120) is None                                  # someone seen, or no sensor
    assert loc.hold_until(office, bed, 1000, 990, 1010, 120) is None                                   # someone was seen just before
    assert loc.hold_until(office, H(loc.AWAY), 1000, 500, 1010, 120) is None                           # leaving never waits
    assert loc.hold_until(H(loc.AWAY), bed, 1000, 500, 1010, 120) is None                              # nor coming home
    assert loc.hold_until(None, bed, 1000, 500, 1010, 120) is None and loc.hold_until(office, bed, 1000, 500, 1010, 0) is None


def test_a_device_left_somewhere_loses_its_room():
    office, h = H(loc.HOME, area_id="office"), 3600
    assert loc.without_stale_room(office, 0, 13 * h, 12) == H(loc.HOME)
    assert loc.without_stale_room(office, 0, 11 * h, 12) == office and loc.without_stale_room(office, 0, 99 * h, 0) == office   # 0: off
    assert loc.without_stale_room(H(loc.AWAY, zone="Gym"), 0, 99 * h, 12) == H(loc.AWAY, zone="Gym")                         # away stays away
    assert loc.without_stale_room(office, None, 99 * h, 12) == office
    assert loc.normalize_location({})["stale_hours"] == 0 and loc.normalize_location({"stale_hours": 999})["stale_hours"] == 168


def test_short_outage_of_an_activity():
    r = loc.follow_reading(None, "A game", 100, 120)
    r = loc.follow_reading(r, "unavailable", 200, 120)
    assert loc.reading_at(r, 230, 120) == "A game" and loc.reading_at(r, 320, 120) == "unavailable" and loc.reading_at(r, 200, 0) == "unavailable"
    assert loc.follow_reading(r, "A game", 232, 120) == loc.ActivityReading("A game", 100)               # as if it had never left
    assert loc.follow_reading(r, "A game", 400, 120).since == 400                                       # too long: a new start
    assert loc.follow_reading(r, "unknown", 232, 120) == loc.ActivityReading("unknown", 232)             # it ended meanwhile
    assert loc.reading_at(loc.follow_reading(None, "unavailable", 5, 120), 6, 120) == "unavailable"      # nothing known before
    assert loc.normalize_activity({"id": "a"})["outage_seconds"] == 120 and loc.normalize_activity({"id": "a", "outage_seconds": 0})["outage_seconds"] == 0

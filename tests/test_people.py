"""The "Where is everyone" lines, cut to the allowed level."""
from custom_components.laa_dashboard import people

PERSONS = [{"entity_id": "person.zayn", "name": "Zayn", "picture": "/z.jpg", "user_id": "u2", "state": "home", "since": "t0"},
           {"entity_id": "person.adam", "name": "Adam", "picture": None, "user_id": "u1", "state": "not_home", "since": "t1"},
           {"entity_id": "person.guest", "name": "Guest", "picture": None, "user_id": None, "state": "Work", "since": "t2"},
           {"entity_id": "person.ghost", "name": "Ghost", "picture": None, "user_id": None, "state": "unavailable", "since": "t3"}]
RESULTS = {"u1": {"state": "away", "zone": "School", "area_name": None, "since": "t5", "source": "iPhone"},
           "u2": {"state": "home", "zone": None, "area_name": "Bedroom", "since": "t4", "source": "Watch", "assumed_room": True}}


def test_room_level_gives_everything():
    got = {p["name"]: p for p in people.build(PERSONS, RESULTS, "room")}
    assert [*got] == ["Adam", "Ghost", "Guest", "Zayn"]
    assert got["Zayn"]["area_name"] == "Bedroom" and got["Zayn"]["assumed_room"] and got["Zayn"]["source"] == "Watch"
    assert got["Adam"]["state"] == "away" and got["Adam"]["zone"] == "School" and got["Adam"]["since"] == "t5"
    assert got["Guest"]["zone"] == "Work" and got["Guest"]["since"] == "t2" and got["Ghost"]["state"] == "unknown"


def test_presence_level_sends_no_room_and_hidden_sends_nothing():
    for p in people.build(PERSONS, RESULTS, "presence"):
        assert set(p) == {"entity_id", "name", "picture", "state", "zone"}
    assert people.build(PERSONS, RESULTS, "hidden") == [] and people.build(PERSONS, RESULTS, "nope") == []

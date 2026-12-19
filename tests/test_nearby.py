"""The rooms around a person: attached, adjacent, rest of the floor."""
from custom_components.laa_dashboard import nearby

ADJ = {"bedroom": ["bathroom", "dressing", "hall"], "bathroom": ["bedroom", "dressing"], "dressing": ["bathroom", "bedroom"],
       "hall": ["bedroom", "kid", "living"], "kid": ["hall"], "living": ["hall"], "office": []}
SENSORED = {"bedroom", "kid", "living"}
AREAS = [{"id": a, "floor_id": "ground"} for a in ("bedroom", "bathroom", "dressing", "hall", "kid", "living")] + [{"id": "office", "floor_id": "up"}]


def test_auto_attaches_rooms_without_sensor_to_their_only_neighbour_with_one():
    assert nearby.auto_attached(ADJ, SENSORED) == {"bedroom": ["bathroom", "dressing"]}      # the hall leads to three rooms with a sensor


def test_a_room_belongs_to_one_group_only():
    assert nearby.clean_attached({"a": ["b", "c"], "b": ["d"], "x": ["c", "zz"]}, {"a", "b", "c", "d", "x"}) == {"a": ["b", "c"]}


def test_around_from_the_main_room_and_from_an_attached_one():
    att = {"bedroom": ["bathroom", "dressing"]}
    want = {"group": ["bedroom", "bathroom", "dressing"], "adjacent": ["hall"], "floor": ["kid", "living"]}
    assert nearby.around("bedroom", AREAS, ADJ, att) == want
    assert nearby.around("dressing", AREAS, ADJ, att) == want                                 # the bedroom comes along


def test_without_home_structure_the_floor_holds_everything():
    assert nearby.around("kid", AREAS, None, {}) == {"group": ["kid"], "adjacent": [], "floor": ["bedroom", "bathroom", "dressing", "hall", "living"]}
    assert nearby.around("office", AREAS, None, {})["floor"] == []

"""The rooms around a person: attached, adjacent, rest of the floor."""
from custom_components.laa_dashboard import nearby

ADJ = {"bedroom": ["bathroom", "dressing", "hall"], "bathroom": ["bedroom", "dressing"], "dressing": ["bathroom", "bedroom"],
       "hall": ["bedroom", "kid", "living"], "kid": ["hall"], "living": ["hall"], "office": []}
SENSORED = {"bedroom", "kid", "living"}
AREAS = [{"id": a, "floor_id": "ground"} for a in ("bedroom", "bathroom", "dressing", "hall", "kid", "living")] + [{"id": "office", "floor_id": "up"}]


def test_auto_attaches_rooms_without_sensor_to_their_only_neighbour_with_one():
    assert nearby.auto_attached(ADJ, SENSORED) == {"bedroom": ["bathroom", "dressing"]}      # the hall leads to three rooms with a sensor


def test_a_room_may_go_with_several_rooms():
    assert nearby.clean_attached({"a": ["b", "c", "a"], "x": ["c", "zz"], "y": []}, {"a", "b", "c", "x", "y"}) == {"a": ["b", "c"], "x": ["c"]}
    att = {"zayn": ["bath", "hall"], "adam": ["bath", "hall"]}
    assert nearby.group("zayn", att) == ["zayn", "bath", "hall"] and nearby.group("adam", att) == ["adam", "bath", "hall"]
    assert nearby.group("hall", att) == ["hall"]                                               # shared: the corridor alone
    assert nearby.mains_of(att) == {"bath": ["adam", "zayn"], "hall": ["adam", "zayn"]}


def test_chosen_neighbours_replace_home_structure_for_that_room():
    att = {"bedroom": ["bathroom", "dressing"]}
    got = nearby.around("bathroom", AREAS, ADJ, att, {"bedroom": ["kid", "living", "bedroom"]})
    assert got["group"] == ["bedroom", "bathroom", "dressing"] and got["adjacent"] == ["kid", "living"] and got["floor"] == ["hall"]
    assert nearby.around("kid", AREAS, ADJ, {}, {"bedroom": ["kid"]})["adjacent"] == ["hall"]   # a room without a list: Home Structure


def test_neighbours_from_connections_with_or_without_walls():
    conns = [{"a": "area:a", "b": "area:b", "passage": "normal"}, {"a": "area:a", "b": "area:c", "passage": "none"},
             {"a": "area:b", "b": "area:c", "passage": "possible"}, {"a": "area:a", "b": "street", "passage": "normal"}]
    assert nearby.neighbours_from(conns, False) == {"a": ["b"], "b": ["a", "c"], "c": ["b"]}
    assert nearby.neighbours_from(conns, True) == {"a": ["b", "c"], "b": ["a", "c"], "c": ["a", "b"]}


def test_around_from_the_main_room_and_from_an_attached_one():
    att = {"bedroom": ["bathroom", "dressing"]}
    want = {"group": ["bedroom", "bathroom", "dressing"], "adjacent": ["hall"], "floor": ["kid", "living"]}
    assert nearby.around("bedroom", AREAS, ADJ, att) == want
    assert nearby.around("dressing", AREAS, ADJ, att) == want                                 # the bedroom comes along


def test_without_home_structure_the_floor_holds_everything():
    assert nearby.around("kid", AREAS, None, {}) == {"group": ["kid"], "adjacent": [], "floor": ["bedroom", "bathroom", "dressing", "hall", "living"]}
    assert nearby.around("office", AREAS, None, {})["floor"] == []

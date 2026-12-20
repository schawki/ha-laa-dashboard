"""Tabs added after "Now"."""
from custom_components.laa_dashboard import tabs

RAW = [{"id": "prayers", "title": "Prayers", "icon": "mdi:mosque", "dashboard": "prayers", "view": "0"},
       {"id": "kids", "title": "Kids", "source": "entities", "entities": ["light.a", 3], "profiles": ["kid"]},
       {"id": "prayers"}, {"title": "no id"}]


def test_normalize_and_visibility():
    got = tabs.normalize(RAW)
    assert [t["id"] for t in got] == ["prayers", "kids"] and got[0]["source"] == "view" and got[1]["entities"] == ["light.a"]
    assert [t["id"] for t in tabs.visible(got, None)] == ["prayers", "kids"]                 # administrators: every tab
    assert [t["id"] for t in tabs.visible(got, {"id": "adult"})] == ["prayers"]
    assert [t["id"] for t in tabs.visible(got, {"id": "kid"})] == ["prayers", "kids"]


def test_pick_view_by_path_or_index():
    cfg = {"views": [{"path": "a", "cards": [1]}, {"title": "B", "cards": [2]}]}
    assert tabs.pick_view(cfg, "a")["cards"] == [1] and tabs.pick_view(cfg, "1")["cards"] == [2]
    assert tabs.pick_view(cfg, "zz") is None and tabs.pick_view(None, "0") is None

"""What is around the room a person is in: the rooms attached to it, the adjacent ones, the rest of the floor. Pure over plain data.

Attached rooms are shown with the room itself, with all their controls: a dressing or a bathroom that cannot tell anyone is there goes with
the bedroom. Two ways, chosen by the administrator:
  manual  {main room: [attached rooms]}
  auto    from Home Structure: a room without a presence sensor whose only neighbour with a sensor is room M is attached to M (a corridor
          leading to several rooms with a sensor is attached to none)
A room attached to M brings the whole group of M: in the bathroom, the bedroom and the dressing are shown too."""
from __future__ import annotations


def auto_attached(adjacency: dict[str, list[str]], sensored: set[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for room, others in adjacency.items():
        if room in sensored:
            continue
        with_sensor = [o for o in others if o in sensored]
        if len(with_sensor) == 1:
            out.setdefault(with_sensor[0], []).append(room)
    return {m: sorted(r) for m, r in sorted(out.items())}


def clean_attached(raw: dict, known: set[str]) -> dict[str, list[str]]:
    """A room is attached to one main room at most, and a main room is not attached to another (the first one listed wins)."""
    out: dict[str, list[str]] = {}
    taken: set[str] = set()
    for main in sorted(raw or {}):
        if main not in known or main in taken:
            continue
        rooms = [r for r in sorted(set(raw[main] or [])) if r in known and r != main and r not in taken and r not in out]
        if rooms:
            out[main] = rooms
            taken.update(rooms)
    return out


def main_of(attached: dict[str, list[str]]) -> dict[str, str]:
    return {r: m for m, rooms in attached.items() for r in rooms}


def group(room: str, attached: dict[str, list[str]]) -> list[str]:
    main = main_of(attached).get(room, room)
    return [main] + [r for r in attached.get(main, [])]


def around(room: str, areas: list[dict], adjacency: dict[str, list[str]] | None, attached: dict[str, list[str]]) -> dict[str, list[str]]:
    """{group, adjacent, floor}: area ids, each list without those of the lists before it. Without Home Structure (adjacency None), no
    adjacent rooms: the rest of the floor holds them."""
    floor_of = {a["id"]: a.get("floor_id") for a in areas}
    g = group(room, attached)
    adjacent: list[str] = []
    for r in g:
        for o in (adjacency or {}).get(r, []):
            if o not in g and o not in adjacent and o in floor_of:
                adjacent.append(o)
    floor = floor_of.get(g[0])
    same = [a["id"] for a in areas if floor is not None and a.get("floor_id") == floor and a["id"] not in g and a["id"] not in adjacent]
    return {"group": g, "adjacent": sorted(adjacent), "floor": same}

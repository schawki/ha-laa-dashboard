"""What is around the room a person is in: the rooms attached to it, the adjacent ones, the rest of the floor. Pure over plain data.

Attached rooms are shown with the room itself, with all their controls: a dressing or a bathroom that cannot tell anyone is there goes with
the bedroom. Two ways, chosen by the administrator:
  manual  {main room: [attached rooms]}
  auto    from Home Structure: a room without a presence sensor whose only neighbour with a sensor is room M is attached to M (a corridor
          leading to several rooms with a sensor is attached to none)
A room attached to M alone brings the whole group of M: in the bathroom, the bedroom and the dressing are shown too. A room may go with
several rooms (a bathroom and a corridor shared by two bedrooms).

Neighbours (only what is on is shown): chosen per room, or from Home Structure (ways through, and walls when the setting says so)."""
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
    """{main room: [rooms that go with it]}, known rooms only. A room may go with several rooms (a shared bathroom, a corridor)."""
    out: dict[str, list[str]] = {}
    for main in sorted(raw or {}):
        if main in known:
            rooms = sorted({r for r in raw[main] or [] if r in known and r != main})
            if rooms:
                out[main] = rooms
    return out


def mains_of(attached: dict[str, list[str]]) -> dict[str, list[str]]:
    """{room: [main rooms it goes with]}."""
    out: dict[str, list[str]] = {}
    for m, rooms in attached.items():
        for r in rooms:
            out.setdefault(r, []).append(m)
    return {r: sorted(m) for r, m in out.items()}


def group(room: str, attached: dict[str, list[str]]) -> list[str]:
    """The room and the rooms that go with it. In a room that goes with a single main room, the group of that room; in one shared by
    several (a corridor between two bedrooms), the room alone."""
    if room not in attached:
        mains = mains_of(attached).get(room, [])
        if len(mains) == 1:
            room = mains[0]
    return [room] + [r for r in attached.get(room, [])]


def neighbours_from(connections: list[dict], walls: bool) -> dict[str, list[str]]:
    """{area: [area]} from Home Structure's connections: the ways through (door, opening, window…), and the walls too when `walls`."""
    out: dict[str, set[str]] = {}
    for c in connections or []:
        a, b = c.get("a", ""), c.get("b", "")
        if not (a.startswith("area:") and b.startswith("area:")):
            continue
        if c.get("passage") in ("normal", "possible") or walls:
            out.setdefault(a[5:], set()).add(b[5:])
            out.setdefault(b[5:], set()).add(a[5:])
    return {k: sorted(v) for k, v in sorted(out.items())}


def around(room: str, areas: list[dict], adjacency: dict[str, list[str]] | None, attached: dict[str, list[str]],
           chosen: dict[str, list[str]] | None = None) -> dict[str, list[str]]:
    """{group, adjacent, floor}: area ids, each list without those of the lists before it.

    Neighbours: the list chosen for the room the group is built on, when there is one; otherwise, those of every room of the group from
    Home Structure (`adjacency`; None without it: the rest of the floor holds them)."""
    floor_of = {a["id"]: a.get("floor_id") for a in areas}
    g = group(room, attached)
    if chosen and chosen.get(g[0]):
        candidates = list(chosen[g[0]])
    else:
        candidates = [o for r in g for o in (adjacency or {}).get(r, [])]
    adjacent: list[str] = []
    for o in candidates:
        if o not in g and o not in adjacent and o in floor_of:
            adjacent.append(o)
    floor = floor_of.get(g[0])
    same = [a["id"] for a in areas if floor is not None and a.get("floor_id") == floor and a["id"] not in g and a["id"] not in adjacent]
    return {"group": g, "adjacent": sorted(adjacent), "floor": same}

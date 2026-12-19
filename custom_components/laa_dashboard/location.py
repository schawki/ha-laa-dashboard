"""Where each user is: at home in a room, at home in an unknown room, away (maybe in a known zone), or unknown.

Pure logic over plain data, no Home Assistant objects, so that every rule is tested on its own. `tracker.py` feeds it from Home Assistant.

A user's location is configured in one of two ways ("mode"):
  * "calculated": a list of the user's *devices* (phone, watch, ring…). Each device may have a room source (an entity that gives the room the device
    is in, e.g. a Bermuda "area" sensor), presence trackers (device_tracker entities from iCloud3, the companion app…) and a charging entity.
    The user is where the device that moved last is ("last mover wins"): a phone forgotten on a desk does not move, the watch that leaves does.
  * "entity": one existing entity that already gives the location (an input_text holding a room name, a sensor, a person or device_tracker).

Rules for one device:
  1. If its own trackers say it is away, it is away, whatever its room source says (a stale or false Bermuda reading does not keep it home).
     When several trackers disagree, the one updated most recently wins.
  2. Else, if its room source gives a room, it is at home in that room (seeing a device in a room means it is at home).
  3. Else, if its trackers say home, it is at home in an unknown room.
  4. Else nothing is known about it.
A move to another room is accepted only once the new room has held for `stable_seconds` (rooms flicker at boundaries). Leaving or coming home is
accepted at once (trackers are already slow). Losing the room while still at home is not a move: the last room is kept.
A device on charge can be ignored (option): a phone left charging is not where its owner is."""
from __future__ import annotations

from dataclasses import dataclass, field

HOME, AWAY, UNKNOWN = "home", "away", "unknown"
MODE_CALCULATED, MODE_ENTITY, MODE_NONE = "calculated", "entity", "none"
DEFAULT_STABLE_SECONDS = 10
UNUSABLE = {"unknown", "unavailable", "", "none"}
CHARGING_STATES = {"charging", "full", "on"}


@dataclass(frozen=True)
class Value:
    """What is known about a device or a user at one moment."""
    state: str                      # HOME, AWAY or UNKNOWN
    area_id: str | None = None      # at home: the room, when known
    zone: str | None = None         # away: the zone the trackers name, when they name one ("not_home" gives None)

    def same_place(self, other: "Value | None") -> bool:
        return other is not None and (self.state, self.area_id, self.zone) == (other.state, other.area_id, other.zone)


UNKNOWN_VALUE = Value(UNKNOWN)


# ---------- reading entity states ----------

def resolve_area(state: str | None, attrs: dict, areas: list[dict]) -> str | None:
    """The area an entity points to: its `area_id` attribute (Bermuda), else a state equal to an area id, name or alias (case-insensitive)."""
    if state is None or state.casefold() in UNUSABLE:
        return None                                   # an unknown reading is never a room, whatever stale attribute it still carries
    known = {a["id"] for a in areas}
    aid = attrs.get("area_id")
    if isinstance(aid, str) and aid in known:
        return aid
    s = state.strip().casefold()
    for a in areas:
        if s == a["id"].casefold() or s == a["name"].casefold() or s in {x.casefold() for x in a.get("aliases") or []}:
            return a["id"]
    return None


def tracker_value(state: str | None) -> Value | None:
    """A device_tracker or person state: "home" -> at home; "not_home" -> away; another zone name -> away in that zone; unusable -> None."""
    if state is None or state.casefold() in UNUSABLE:
        return None
    if state == "home":
        return Value(HOME)
    if state == "not_home":
        return Value(AWAY)
    return Value(AWAY, zone=state)


def freshest_tracker(readings: list[tuple[str | None, float]]) -> Value | None:
    """[(state, last_updated)] -> the value of the most recently updated usable tracker."""
    best: tuple[float, Value] | None = None
    for state, ts in readings:
        v = tracker_value(state)
        if v is not None and (best is None or ts > best[0]):
            best = (ts, v)
    return best[1] if best else None


def device_value(room: str | None, trackers: Value | None) -> Value:
    """Rules 1-4 above for one device."""
    if trackers is not None and trackers.state == AWAY:
        return trackers
    if room is not None:
        return Value(HOME, area_id=room)
    if trackers is not None:
        return trackers
    return UNKNOWN_VALUE


def entity_value(state: str | None, attrs: dict, areas: list[dict]) -> Value:
    """Mode "entity": a room name or id -> at home there; home / not_home / a zone -> as a tracker; else unknown."""
    area = resolve_area(state, attrs, areas)
    if area is not None:
        return Value(HOME, area_id=area)
    return tracker_value(state) or UNKNOWN_VALUE


def is_charging(state: str | None) -> bool:
    return state is not None and state.strip().casefold() in CHARGING_STATES


# ---------- following a device over time ----------

@dataclass
class DeviceState:
    accepted: Value = UNKNOWN_VALUE
    accepted_at: float = 0.0          # when the accepted value started (what "moved last" compares)
    pending: Value | None = None      # a new room waiting to hold for stable_seconds
    pending_since: float = 0.0
    ignored: bool = False             # on charge, with the option on


@dataclass
class UserTracker:
    """Follows the devices of one user in "calculated" mode."""
    device_ids: list[str]
    stable_seconds: float = DEFAULT_STABLE_SECONDS
    devices: dict[str, DeviceState] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for d in self.device_ids:
            self.devices.setdefault(d, DeviceState())

    def start(self, device_id: str, value: Value, since: float) -> None:
        """The value found at start-up, accepted as is (its own last change time, no waiting)."""
        d = self.devices[device_id]
        d.accepted, d.accepted_at, d.pending = value, since, None

    def set_ignored(self, device_id: str, ignored: bool) -> None:
        self.devices[device_id].ignored = ignored

    def observe(self, device_id: str, value: Value, now: float) -> float | None:
        """A new reading. Returns the time at which `due` must be called (a room waiting to be confirmed), else None."""
        d = self.devices[device_id]
        cur = d.accepted
        if value.state == UNKNOWN:
            d.pending = None                          # no news is not a move
            return None
        if value.state == HOME and value.area_id is None and cur.state == HOME:
            d.pending = None                          # the room is lost but the device is still home: keep the last room
            return None
        if value.same_place(cur):
            d.pending = None                          # back where it was: a flicker
            return None
        if value.state == HOME and cur.state == HOME and value.area_id is not None and cur.area_id is not None and self.stable_seconds > 0:
            if d.pending is None or not value.same_place(d.pending):
                d.pending, d.pending_since = value, now
            return d.pending_since + self.stable_seconds
        d.accepted, d.accepted_at, d.pending = value, now, None   # leaving, coming home, first room: at once
        return None

    def due(self, now: float) -> bool:
        """Accepts the rooms that have held long enough. True when something was accepted."""
        changed = False
        for d in self.devices.values():
            if d.pending is not None and now >= d.pending_since + self.stable_seconds:
                d.accepted, d.accepted_at, d.pending = d.pending, d.pending_since + self.stable_seconds, None
                changed = True
        return changed

    def result(self) -> tuple[Value, str | None, float]:
        """(value, id of the device it comes from, since). The device that moved last wins; ignored and unknown devices do not count,
        unless all known devices are ignored (then they count, rather than knowing nothing)."""
        def pick(candidates):
            best = None
            for did, d in candidates:
                if d.accepted.state != UNKNOWN and (best is None or d.accepted_at > best[1].accepted_at):
                    best = (did, d)
            return best
        best = pick((k, d) for k, d in self.devices.items() if not d.ignored) or pick(self.devices.items())
        if best is None:
            return UNKNOWN_VALUE, None, 0.0
        return best[1].accepted, best[0], best[1].accepted_at


def with_usual_room(value: Value, usual_areas: list[str]) -> tuple[Value, bool]:
    """At home in an unknown room and exactly one usual room (Home Structure): assume that room. Returns (value, assumed)."""
    if value.state == HOME and value.area_id is None and len(usual_areas) == 1:
        return Value(HOME, area_id=usual_areas[0]), True
    return value, False


# ---------- configuration ----------

def new_device(did: str, name: str = "", room_entity: str | None = None, trackers: list[str] | None = None, charging_entity: str | None = None) -> dict:
    return normalize_device({"id": did, "name": name, "room_entity": room_entity, "trackers": trackers or [], "charging_entity": charging_entity})


def normalize_device(d: dict) -> dict:
    def ent(k):
        v = d.get(k)
        return v.strip() if isinstance(v, str) and "." in v else None
    return {"id": str(d["id"]), "name": str(d.get("name") or "").strip(), "room_entity": ent("room_entity"),
            "trackers": sorted({t.strip() for t in d.get("trackers") or [] if isinstance(t, str) and "." in t}), "charging_entity": ent("charging_entity")}


def normalize_location(c: dict | None) -> dict:
    """A clean copy of one user's location settings."""
    c = c or {}
    mode = c.get("mode") if c.get("mode") in (MODE_CALCULATED, MODE_ENTITY) else MODE_NONE
    try:
        stable = max(0, min(600, int(c.get("stable_seconds", DEFAULT_STABLE_SECONDS))))
    except (TypeError, ValueError):
        stable = DEFAULT_STABLE_SECONDS
    devices, seen = [], set()
    for d in c.get("devices") or []:
        if isinstance(d, dict) and d.get("id") and str(d["id"]) not in seen:
            seen.add(str(d["id"]))
            devices.append(normalize_device(d))
    entity = c.get("entity_id")
    return {"mode": mode, "entity_id": entity.strip() if isinstance(entity, str) and "." in entity else None,
            "devices": devices, "stable_seconds": stable, "ignore_charging": bool(c.get("ignore_charging", False)),
            "use_usual_rooms": bool(c.get("use_usual_rooms", True))}


def watched_entities(c: dict) -> set[str]:
    """Every entity whose changes matter for this user's location."""
    if c["mode"] == MODE_ENTITY:
        return {c["entity_id"]} if c["entity_id"] else set()
    out: set[str] = set()
    if c["mode"] == MODE_CALCULATED:
        for d in c["devices"]:
            out.update(d["trackers"])
            out.update(x for x in (d["room_entity"], d["charging_entity"] if c["ignore_charging"] else None) if x)
    return out


def replay(tracker: UserTracker, first: dict[str, tuple[Value, float]], events: list[tuple[float, str, Value]], now: float) -> None:
    """Rebuilds a tracker from history, with exactly the rules used live: each device starts with its first known value, then every later
    reading is observed in time order. So a flicker shorter than `stable_seconds` is not a move after a restart either."""
    for did, (value, ts) in first.items():
        tracker.start(did, value, ts)
    for ts, did, value in sorted(events, key=lambda e: e[0]):
        tracker.due(ts)
        tracker.observe(did, value, ts)
    tracker.due(now)

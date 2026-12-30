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
A device on charge can be ignored (option): a phone left charging is not where its owner is.
A device that has not moved for `stale_hours` (option, off by default) still says that its owner is at home, no longer in which room.

Room hints come last and only as a hint: a presence sensor or a media player of a room only one person usually uses (their own bedroom)
says someone may be there, not who. It is used only when the room is unknown or the devices have not moved for a while, and is shown as such.

Activities come before all of that: an activity is an entity whose state says the person is busy somewhere precise (playing on the console of
the living room, for example). While one is going on, the person is in its room; when it ends, the rules above apply again.
An entity that becomes unavailable says nothing: the activity goes on for `outage_seconds` at most, and keeps its start time if it comes back.

Two options for the whole home (both off until set up):
  * *Shared activities*: an activity on an account several people use. It places someone only when exactly one of the people it may be is at home
    (the others being known to be away), and the result is marked as probable. Someone's own activity wins over it. When the owner of the
    account is named, nobody is placed while the owner is in the room: the owner may be the one who plays.
  * *Presence check*: rooms with a presence sensor one trusts. A move to such a room while its sensors see nobody waits a little (`hold_seconds`),
    a shared activity in a room empty for `empty_minutes` is ignored, and a person placed in a room empty for that long is marked "to check"."""
from __future__ import annotations

from dataclasses import dataclass, field

HOME, AWAY, UNKNOWN = "home", "away", "unknown"
MODE_CALCULATED, MODE_ENTITY, MODE_NONE = "calculated", "entity", "none"
DEFAULT_STABLE_SECONDS = 10
DEFAULT_OUTAGE_SECONDS = 120
UNAVAILABLE = "unavailable"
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
        unless all known devices are ignored (then they count, rather than knowing nothing). When it is at home without a room, the room
        comes from the device at home that moved last among those that know theirs."""
        def pick(candidates):
            best = None
            for did, d in candidates:
                if d.accepted.state != UNKNOWN and (best is None or d.accepted_at > best[1].accepted_at):
                    best = (did, d)
            return best
        counted = [(k, d) for k, d in self.devices.items() if not d.ignored] or list(self.devices.items())
        best = pick(counted)
        if best is None:
            return UNKNOWN_VALUE, None, 0.0
        if best[1].accepted.state == HOME and best[1].accepted.area_id is None:
            # at home but this device does not know the room: the room of the device at home that moved last, if one knows it
            roomed = pick((k, d) for k, d in counted if d.accepted.state == HOME and d.accepted.area_id is not None)
            if roomed is not None:
                return roomed[1].accepted, roomed[0], roomed[1].accepted_at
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


def _bounded(v, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(v)))
    except (TypeError, ValueError):
        return default


def without_stale_room(value: Value, since: float | None, now: float, stale_hours: float) -> Value:
    """The room of a device that has not moved for `stale_hours` is no longer trusted: it was probably left there. 0: always trusted."""
    if stale_hours <= 0 or since is None or value.state != HOME or value.area_id is None or now - since < stale_hours * 3600:
        return value
    return Value(HOME)


@dataclass
class ActivityReading:
    """The state of an activity's entity, seen through short outages (see `follow_reading`)."""
    state: str | None = None
    since: float = 0.0
    lost_at: float | None = None          # unavailable since then; `state` and `since` are what it said before


def follow_reading(r: ActivityReading | None, state: str | None, changed: float, longest_outage: float) -> ActivityReading:
    """The next reading of an entity. Unavailable: what it said before is kept, with the time of the loss. Back with the same state before
    `longest_outage`: as if it had never left."""
    if state == UNAVAILABLE and r is not None:
        return r if r.lost_at is not None else ActivityReading(r.state, r.since, changed)
    if r is not None and r.state == state and (r.lost_at is None or changed - r.lost_at < longest_outage):
        return ActivityReading(state, r.since)
    return ActivityReading(state, changed)


def reading_at(r: ActivityReading | None, now: float, outage_seconds: float) -> str | None:
    """What an entity says now: during an outage, what it said before, for `outage_seconds` at most."""
    if r is None:
        return None
    return r.state if r.lost_at is None or now - r.lost_at < outage_seconds else UNAVAILABLE


def _values(v) -> list[str]:
    items = v.split(",") if isinstance(v, str) else (v or [])
    return [x.strip() for x in items if isinstance(x, str) and x.strip()]


def normalize_activity(a: dict) -> dict:
    """{id, name, entity_id, op ("is" / "is_not"), values, area_id (None: the entity's own room), confirm_entity, confirm_values,
    priority}. `priority`: "always" (the activity wins while it lasts) or "until_move" (it counts as a move when it starts: a device
    that moves to another room, or leaves, after that wins)."""
    def ent(k):
        v = a.get(k)
        return v.strip() if isinstance(v, str) and "." in v else None
    area = a.get("area_id")
    return {"id": str(a["id"]), "name": str(a.get("name") or "").strip(), "entity_id": ent("entity_id"),
            "op": "is_not" if a.get("op") == "is_not" else "is", "values": _values(a.get("values")),
            "area_id": area.strip() if isinstance(area, str) and area.strip() else None,
            "confirm_entity": ent("confirm_entity"), "confirm_values": _values(a.get("confirm_values")),
            "priority": "until_move" if a.get("priority") == "until_move" else "always",
            "outage_seconds": _bounded(a.get("outage_seconds"), DEFAULT_OUTAGE_SECONDS, 0, 3600)}


def normalize_shared(items: list | None) -> list[dict]:
    """Activities on an account several people use: a normal activity plus `user_ids`, the people it may be, and `owner_id`, the owner of the
    account (optional): while the owner is in the room, nobody else is placed there."""
    out, seen = [], set()
    for a in items or []:
        if not isinstance(a, dict) or not a.get("id") or str(a["id"]) in seen:
            continue
        seen.add(str(a["id"]))
        owner = a.get("owner_id")
        out.append({**normalize_activity(a), "owner_id": owner if isinstance(owner, str) and owner else None, "user_ids": sorted({u for u in a.get("user_ids") or [] if isinstance(u, str) and u})})
    return out


def only_candidate(user_ids: list[str], states: dict[str, str]) -> str | None:
    """The one person a shared activity can be: at home, all the others being away. None as soon as there is a doubt (two at home, or
    someone whose location is unknown and who may be at home)."""
    home = [u for u in user_ids if states.get(u) == HOME]
    unknown = [u for u in user_ids if states.get(u) not in (HOME, AWAY)]
    return home[0] if len(home) == 1 and not unknown else None


CHECK_HOME_STRUCTURE, CHECK_MANUAL = "home_structure", "manual"
DEFAULT_HOLD_SECONDS, DEFAULT_EMPTY_MINUTES = 120, 5
JUST_SEEN_SECONDS = 30      # a room whose sensor stopped seeing someone this shortly before a move does not contradict it


def _sensor_list(items) -> list[dict]:
    out, seen = [], set()
    for e in items or []:
        eid = e.get("entity_id") if isinstance(e, dict) else None
        if isinstance(eid, str) and "." in eid and eid.strip() not in seen:
            seen.add(eid.strip())
            area = e.get("area_id")
            out.append({"entity_id": eid.strip(), "area_id": area.strip() if isinstance(area, str) and area.strip() else None})
    return out


def normalize_presence_check(c: dict | None) -> dict:
    c = c or {}
    return {"enabled": bool(c.get("enabled", False)), "source": CHECK_HOME_STRUCTURE if c.get("source") == CHECK_HOME_STRUCTURE else CHECK_MANUAL,
            "hold_seconds": _bounded(c.get("hold_seconds"), DEFAULT_HOLD_SECONDS, 0, 600),
            "empty_minutes": _bounded(c.get("empty_minutes"), DEFAULT_EMPTY_MINUTES, 1, 1440), "entities": _sensor_list(c.get("entities"))}


def empty_since(readings: list[tuple[str | None, float]]) -> float | None:
    """[(state, last_changed)] of the presence sensors of a room -> since when none of them sees anyone. None when one sees someone, or
    when none of them can tell (unavailable sensors prove nothing)."""
    usable = [(s.casefold(), ts) for s, ts in readings if s is not None and s.casefold() in ("on", "off")]
    if not usable or any(s == "on" for s, _ts in usable):
        return None
    return max(ts for _s, ts in usable)


def hold_until(shown: Value | None, new: Value, moved_at: float | None, room_empty_since: float | None, now: float, hold_seconds: float) -> float | None:
    """Whether a move from one room to another must wait because nobody is seen in the new room: the time until which it waits, or None."""
    if shown is None or shown.state != HOME or shown.area_id is None or new.state != HOME or new.area_id in (None, shown.area_id):
        return None
    if room_empty_since is None or moved_at is None or room_empty_since > moved_at - JUST_SEEN_SECONDS:
        return None
    until = moved_at + hold_seconds
    return until if now < until else None


def device_overrides(activity_area: str | None, activity_since: float, device: Value, device_since: float | None) -> bool:
    """With an "until_move" activity: whether the device that moved last wins over it. It does when it moved after the activity
    started and says something else: away, or another room it knows (at home without a room is no contradiction)."""
    if device_since is None or device_since <= activity_since or device.state == UNKNOWN:
        return False
    return device.state != HOME or (device.area_id is not None and device.area_id != activity_area)


def activity_active(a: dict, state: str | None, confirm_state: str | None) -> bool:
    """Whether an activity is going on. "is": the state is one of the values. "is_not": the state is known and none of the values (unknown and
    unavailable never count as an activity). With a confirmation entity, its state must also be one of the confirmation values."""
    if state is None or not a["entity_id"]:
        return False
    fold = {v.casefold() for v in a["values"]}
    s = state.casefold()
    ok = s in fold if a["op"] == "is" else (s not in UNUSABLE and s not in fold)
    if ok and a["confirm_entity"]:
        ok = confirm_state is not None and confirm_state.casefold() in {v.casefold() for v in a["confirm_values"]}
    return ok


HINTS_HOME_STRUCTURE, HINTS_MANUAL = "home_structure", "manual"
DEFAULT_HINT_MINUTES = 30
HINT_ACTIVE = {"binary_sensor": {"on"}, "media_player": {"playing"}}


def hint_signal(domain: str, state: str | None) -> bool:
    """A presence sensor that sees someone, or a media player that plays."""
    return state is not None and state.casefold() in HINT_ACTIVE.get(domain, set())


def hint_wanted(value: Value, since: float | None, now: float, minutes: float) -> bool:
    """A hint may be used only at home, when the room is unknown or nothing has moved for `minutes` (devices left lying somewhere)."""
    if value.state != HOME:
        return False
    return value.area_id is None or since is None or now - since >= minutes * 60


def normalize_hints(h: dict | None) -> dict:
    h = h or {}
    try:
        minutes = max(1, min(1440, int(h.get("minutes", DEFAULT_HINT_MINUTES))))
    except (TypeError, ValueError):
        minutes = DEFAULT_HINT_MINUTES
    entities, seen = [], set()
    for e in h.get("entities") or []:
        eid = e.get("entity_id") if isinstance(e, dict) else None
        if isinstance(eid, str) and "." in eid and eid not in seen:
            seen.add(eid)
            area = e.get("area_id")
            entities.append({"entity_id": eid.strip(), "area_id": area.strip() if isinstance(area, str) and area.strip() else None})
    return {"enabled": bool(h.get("enabled", False)), "source": HINTS_MANUAL if h.get("source") == HINTS_MANUAL else HINTS_HOME_STRUCTURE,
            "minutes": minutes, "entities": entities}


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
    activities, seen_a = [], set()
    for a in c.get("activities") or []:
        if isinstance(a, dict) and a.get("id") and str(a["id"]) not in seen_a:
            seen_a.add(str(a["id"]))
            activities.append(normalize_activity(a))
    entity = c.get("entity_id")
    return {"mode": mode, "entity_id": entity.strip() if isinstance(entity, str) and "." in entity else None,
            "devices": devices, "stable_seconds": stable, "stale_hours": _bounded(c.get("stale_hours"), 0, 0, 168), "ignore_charging": bool(c.get("ignore_charging", False)),
            "use_usual_rooms": bool(c.get("use_usual_rooms", True)),
            "activities": activities, "hints": normalize_hints(c.get("hints"))}


def watched_entities(c: dict) -> set[str]:
    """Every entity whose changes matter for this user's location."""
    out: set[str] = {e for a in c.get("activities", []) for e in (a["entity_id"], a["confirm_entity"]) if e}
    if c["mode"] == MODE_ENTITY:
        return out | ({c["entity_id"]} if c["entity_id"] else set())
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

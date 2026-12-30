"""Follows the location of every user in Home Assistant, from the settings of each user (see `location.py` for the rules).

Nothing is written to Home Assistant: no entity, no helper. The result is kept in memory and pushed to the dashboards that subscribe to it.
Home Structure is optional: when it is installed, the usual rooms of each user help when a user is at home in an unknown room."""
from __future__ import annotations

import logging
from datetime import timedelta
from collections.abc import Callable
from typing import Any

from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CALLBACK_TYPE, CoreState, Event, HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.util import dt as dt_util

from . import location as loc
from .const import MEASURE_CLASSES

_LOGGER = logging.getLogger(__name__)
HISTORY_HOURS = 24          # how far back the last real move of each device is looked for at start-up
HS_DOMAIN = "home_structure"
HS_EVENT = "home_structure_changed"
HS_RETRY_DELAYS = (2, 5, 15, 30, 60, 120)   # seconds: Home Structure announces itself before its services can answer


def area_list(hass: HomeAssistant) -> list[dict]:
    return [{"id": a.id, "name": a.name, "aliases": sorted(a.aliases or []), "floor_id": a.floor_id} for a in ar.async_get(hass).areas.values()]


def person_of_user(hass: HomeAssistant, user_id: str) -> str | None:
    for s in hass.states.async_all("person"):
        if s.attributes.get("user_id") == user_id:
            return s.entity_id
    return None


async def usual_rooms(hass: HomeAssistant) -> dict[str, list[str]] | None:
    """{user id: [area id]} from Home Structure, or None when it is not installed or cannot answer."""
    if not hass.services.has_service(HS_DOMAIN, "get_occupants"):
        return None
    try:
        resp = await hass.services.async_call(HS_DOMAIN, "get_occupants", {}, blocking=True, return_response=True)
    except Exception as err:  # noqa: BLE001 - an optional source must never break the dashboard
        _LOGGER.debug("Home Structure did not answer: %s", err)
        return None
    out: dict[str, list[str]] = {}
    for u in (resp or {}).get("users") or []:
        if isinstance(u, dict) and u.get("id"):
            out[u["id"]] = [a for a in u.get("area_ids") or [] if isinstance(a, str)]
    return out


async def room_presence(hass: HomeAssistant) -> dict[str, str]:
    """{area id: the presence sensor Home Structure chose for the room} (category occupancy, else presence, else motion), or {}."""
    return (await room_sensors(hass))[0]


async def room_sensors(hass: HomeAssistant) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """({area id: presence sensor}, {area id: {measure class: sensor}}) as Home Structure chose them, or ({}, {})."""
    if not hass.services.has_service(HS_DOMAIN, "get_room_sensors"):
        return {}, {}
    try:
        resp = await hass.services.async_call(HS_DOMAIN, "get_room_sensors", {}, blocking=True, return_response=True)
    except Exception as err:  # noqa: BLE001 - optional
        _LOGGER.debug("Home Structure did not give the room sensors: %s", err)
        return {}, {}
    out: dict[str, str] = {}
    measures: dict[str, dict[str, str]] = {}
    for room in (resp or {}).get("rooms") or []:
        by_key = {t.get("key"): t for t in room.get("types") or [] if isinstance(t, dict)}
        area = room.get("area_id")
        if not area:
            continue
        first = lambda t: (t or {}).get("primary") or next((x.get("entity_id") for x in (t or {}).get("sensors") or []), None)  # noqa: E731
        for key in ("binary_sensor.occupancy", "binary_sensor.presence", "binary_sensor.motion"):
            if chosen := first(by_key.get(key)):
                out[area] = chosen
                break
        for cls in MEASURE_CLASSES:
            if chosen := first(by_key.get(f"sensor.{cls}")):
                measures.setdefault(area, {})[cls] = chosen
    return out, measures


async def connections(hass: HomeAssistant) -> list[dict] | None:
    """The connections between rooms (ways through and walls) from Home Structure, or None."""
    if not hass.services.has_service(HS_DOMAIN, "get_structure"):
        return None
    try:
        resp = await hass.services.async_call(HS_DOMAIN, "get_structure", {}, blocking=True, return_response=True)
    except Exception as err:  # noqa: BLE001 - optional
        _LOGGER.debug("Home Structure did not give the structure: %s", err)
        return None
    raw = (resp or {}).get("connections")
    return [c for c in raw if isinstance(c, dict)] if isinstance(raw, list) else None


class LocationManager:
    def __init__(self, hass: HomeAssistant, settings: dict[str, dict], shared: list | None = None, presence_check: dict | None = None) -> None:
        self.hass = hass
        self.settings = {uid: loc.normalize_location(c) for uid, c in settings.items()}
        self.areas: list[dict] = []
        self.usual: dict[str, list[str]] | None = None
        self._trackers: dict[str, loc.UserTracker] = {}
        self._results: dict[str, dict] = {}
        self._listeners: list[Callable[[str], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self._hs_retry: CALLBACK_TYPE | None = None
        self.presence: dict[str, str] = {}             # {area id: presence sensor} from Home Structure
        self.measures: dict[str, dict[str, str]] = {}  # {area id: {measure class: sensor}} from Home Structure
        self.connections: list[dict] | None = None      # connections between rooms (ways through, walls) from Home Structure
        self._hint_unsub: CALLBACK_TYPE | None = None
        self.shared = [a for a in loc.normalize_shared(shared) if a["entity_id"] and a["user_ids"]]
        self.check = loc.normalize_presence_check(presence_check)
        self._shown: dict[str, tuple[loc.Value, float | None, str | None]] = {}   # the last location given, kept while a move waits
        self._holds: dict[str, CALLBACK_TYPE] = {}
        self._check_unsub: CALLBACK_TYPE | None = None
        self._readings: dict[str, loc.ActivityReading] = {}    # what the entities of the activities say, through short outages
        self._outages: dict[str, list[CALLBACK_TYPE]] = {}
        self._started_unsub: CALLBACK_TYPE | None = None

    # ----- life cycle -----
    async def async_start(self) -> None:
        self.areas = area_list(self.hass)
        await self._async_read_structure(0)
        self._read_activities()
        watched: set[str] = set()
        for uid, c in self.settings.items():
            watched |= loc.watched_entities(c)
            if c["mode"] == loc.MODE_CALCULATED:
                self._trackers[uid] = await self._async_build_tracker(c)
        persons = {s.entity_id for s in self.hass.states.async_all("person")}
        watched |= persons
        watched |= {e for a in self.shared for e in (a["entity_id"], a["confirm_entity"]) if e}
        if watched:
            self._unsubs.append(async_track_state_change_event(self.hass, sorted(watched), self._on_state))
        self._read_activities()                            # what changed while the history was read
        self._unsubs.append(self.hass.bus.async_listen(HS_EVENT, self._on_structure))
        if self.hass.state is not CoreState.running:       # read Home Structure again once everything has started
            self._started_unsub = self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, self._on_started)
        self._unsubs.append(self.hass.bus.async_listen(ar.EVENT_AREA_REGISTRY_UPDATED, self._on_areas))
        if self.check["enabled"] or any(c["hints"]["enabled"] or c["stale_hours"] for c in self.settings.values()):   # "nothing has moved for N minutes" happens without any event
            self._unsubs.append(async_track_time_interval(self.hass, self._on_tick, timedelta(seconds=60)))
        for uid in self.all_users():
            self._results[uid] = self._compute(uid)
        now = dt_util.utcnow().timestamp()
        for uid, tr in self._trackers.items():         # a room still waiting to hold when history ends: confirm it on time
            pending = [d.pending_since + tr.stable_seconds for d in tr.devices.values() if d.pending is not None]
            if pending:
                self._schedule(uid, max(0.0, min(pending) - now))

    async def _async_build_tracker(self, c: dict) -> loc.UserTracker:
        """The tracker of one user, rebuilt from the recorder's history when it is available, so that the device that really moved last
        is known after a restart (the time of an entity's last change also counts flickers). Without history: the current states."""
        tr = loc.UserTracker([d["id"] for d in c["devices"]], c["stable_seconds"])
        now = dt_util.utcnow()
        entity_ids = sorted({e for d in c["devices"] for e in [d["room_entity"], *d["trackers"]] if e})
        hist = await self._async_history(entity_ids, now - timedelta(hours=HISTORY_HOURS)) if entity_ids else None
        if hist is None:
            for d in c["devices"]:
                since = max([s.last_changed.timestamp() for s in self._device_states(d) if s] or [0.0])
                tr.start(d["id"], self._device_value(d), since)
        else:
            first: dict[str, tuple[loc.Value, float]] = {}
            events: list[tuple[float, str, loc.Value]] = []
            for d in c["devices"]:
                own = [e for e in [d["room_entity"], *d["trackers"]] if e]
                timeline = sorted(((s.last_updated.timestamp(), e, s) for e in own for s in hist.get(e, [])), key=lambda x: x[0])
                current: dict[str, State] = {}
                for ts, eid, st in timeline:
                    current[eid] = st
                    value = self._value_from(d, current.get)
                    if d["id"] not in first:
                        first[d["id"]] = (value, ts)
                    else:
                        events.append((ts, d["id"], value))
                first.setdefault(d["id"], (self._device_value(d), 0.0))
            loc.replay(tr, first, events, now.timestamp())
        for d in c["devices"]:
            tr.set_ignored(d["id"], self._charging(c, d))
        return tr

    async def _async_history(self, entity_ids: list[str], start) -> dict[str, list[State]] | None:
        if "recorder" not in self.hass.config.components:
            return None
        try:
            from homeassistant.components.recorder import get_instance, history  # noqa: PLC0415 - the recorder is optional
            return await get_instance(self.hass).async_add_executor_job(
                lambda: history.get_significant_states(self.hass, start, None, entity_ids, None, True, False))
        except Exception as err:  # noqa: BLE001 - history only improves the start; never block it
            _LOGGER.debug("No history for the start-up: %s", err)
            return None

    @callback
    def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        for t in self._timers.values():
            t()
        if self._hs_retry is not None:
            self._hs_retry()
            self._hs_retry = None
        if self._hint_unsub is not None:
            self._hint_unsub()
            self._hint_unsub = None
        if self._check_unsub is not None:
            self._check_unsub()
            self._check_unsub = None
        for t in self._holds.values():
            t()
        self._holds.clear()
        for eid in list(self._outages):
            self._end_outage(eid)
        if self._started_unsub is not None:
            self._started_unsub()
            self._started_unsub = None
        self._unsubs.clear()
        self._timers.clear()

    def add_listener(self, cb: Callable[[str], None]) -> CALLBACK_TYPE:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb) if cb in self._listeners else None

    # ----- reading -----
    def all_users(self) -> set[str]:
        users = set(self.settings)
        users.update(s.attributes["user_id"] for s in self.hass.states.async_all("person") if s.attributes.get("user_id"))
        return users

    def get(self, user_id: str) -> dict:
        if user_id not in self._results:
            self._results[user_id] = self._compute(user_id)
        return self._results[user_id]

    def area_name(self, area_id: str | None) -> str | None:
        return next((a["name"] for a in self.areas if a["id"] == area_id), None)

    def _device_states(self, d: dict) -> list:
        return [self.hass.states.get(e) for e in [d["room_entity"], *d["trackers"]] if e]

    def _device_value(self, d: dict) -> loc.Value:
        return self._value_from(d, self.hass.states.get)

    def _value_from(self, d: dict, get: Callable[[str], State | None]) -> loc.Value:
        """The value of a device from entity states given by `get` (the live states, or states replayed from history)."""
        room = None
        if d["room_entity"] and (s := get(d["room_entity"])):
            room = loc.resolve_area(s.state, dict(s.attributes), self.areas)
        readings = [(s.state, s.last_updated.timestamp()) for s in (get(t) for t in d["trackers"]) if s]
        return loc.device_value(room, loc.freshest_tracker(readings))

    def _charging(self, c: dict, d: dict) -> bool:
        if not c["ignore_charging"] or not d["charging_entity"]:
            return False
        s = self.hass.states.get(d["charging_entity"])
        return loc.is_charging(s.state if s else None)

    def entity_area(self, entity_id: str) -> str | None:
        """The room of an entity: its own, else its device's."""
        e = er.async_get(self.hass).async_get(entity_id)
        if e is None:
            return None
        if e.area_id:
            return e.area_id
        device = dr.async_get(self.hass).async_get(e.device_id) if e.device_id else None
        return device.area_id if device else None

    def _activity(self, c: dict) -> tuple[dict, str, float] | None:
        return self._going_on(c.get("activities", []))

    def _activity_outages(self) -> dict[str, set[int]]:
        """{entity of an activity: the outages it may have}, over every activity that uses it."""
        out: dict[str, set[int]] = {}
        for a in [*self.shared, *(a for c in self.settings.values() for a in c["activities"])]:
            for e in (a["entity_id"], a["confirm_entity"]):
                if e:
                    out.setdefault(e, set()).add(a["outage_seconds"])
        return out

    def _read_activities(self) -> None:
        for eid in self._activity_outages():
            self._follow_activity(eid, self.hass.states.get(eid))

    def _end_outage(self, eid: str) -> None:
        for u in self._outages.pop(eid, []):
            u()

    def _follow_activity(self, eid: str, state: State | None) -> None:
        """A change of an activity's entity: remembers what it said before an outage, and looks again when the outage has lasted too long."""
        outages = self._activity_outages().get(eid)
        if outages is None:
            return
        self._end_outage(eid)
        if state is None:
            self._readings.pop(eid, None)
            return
        r = self._readings[eid] = loc.follow_reading(self._readings.get(eid), state.state, state.last_changed.timestamp(), max(outages))
        if r.lost_at is not None:
            now = dt_util.utcnow().timestamp()
            self._outages[eid] = [async_call_later(self.hass, r.lost_at + o - now + 0.01, self._on_check) for o in outages if r.lost_at + o > now]

    def _going_on(self, activities: list[dict]) -> tuple[dict, str, float] | None:
        """The activity going on (the one that started last when several are), with its room and start time."""
        best, now = None, dt_util.utcnow().timestamp()
        for a in activities:
            r = self._readings.get(a["entity_id"])
            confirm = loc.reading_at(self._readings.get(a["confirm_entity"]), now, a["outage_seconds"])
            if r is None or not loc.activity_active(a, loc.reading_at(r, now, a["outage_seconds"]), confirm):
                continue
            area = a["area_id"] or self.entity_area(a["entity_id"])
            if area is None or area not in {x["id"] for x in self.areas}:
                continue                                  # an activity with no room cannot place anyone
            if best is None or r.since > best[2]:
                best = (a, area, r.since)
        return best

    def private_rooms(self, uid: str) -> list[str]:
        """The rooms this user is the only usual occupant of (Home Structure)."""
        rooms: dict[str, list[str]] = {}
        for user, areas in (self.usual or {}).items():
            for a in areas:
                rooms.setdefault(a, []).append(user)
        return sorted(a for a, users in rooms.items() if users == [uid])

    def hint_entities(self, uid: str) -> list[tuple[str, str]]:
        """[(entity id, area id)] that can hint at where this user is."""
        c = self.settings.get(uid)
        if c is None or not c["hints"]["enabled"]:
            return []
        h = c["hints"]
        if h["source"] == loc.HINTS_MANUAL:
            out = [(e["entity_id"], e["area_id"] or self.entity_area(e["entity_id"])) for e in h["entities"]]
            return [(e, a) for e, a in out if a]
        out = []
        rooms = set(self.private_rooms(uid))
        for area in sorted(rooms):
            if area in self.presence:
                out.append((self.presence[area], area))
        for e in er.async_get(self.hass).entities.values():
            if e.domain == "media_player" and not e.disabled and (area := self.entity_area(e.entity_id)) in rooms:
                out.append((e.entity_id, area))
        return out

    # ----- presence check -----
    def check_sensors(self) -> dict[str, list[str]]:
        """{area id: [presence sensor]} trusted to say that a room is empty; {} when the option is off."""
        if not self.check["enabled"]:
            return {}
        if self.check["source"] == loc.CHECK_HOME_STRUCTURE:
            return {a: [e] for a, e in self.presence.items()}
        out: dict[str, list[str]] = {}
        for e in self.check["entities"]:
            if area := e["area_id"] or self.entity_area(e["entity_id"]):
                out.setdefault(area, []).append(e["entity_id"])
        return out

    def _empty_since(self, area: str | None) -> float | None:
        states = [self.hass.states.get(e) for e in self.check_sensors().get(area, [])] if area else []
        return loc.empty_since([(s.state, s.last_changed.timestamp()) for s in states if s])

    def _long_empty(self, area: str | None, now: float) -> bool:
        since = self._empty_since(area)
        return since is not None and now - since >= self.check["empty_minutes"] * 60

    def _watch_check(self) -> None:
        if self._check_unsub is not None:
            self._check_unsub()
            self._check_unsub = None
        ids = sorted({e for sensors in self.check_sensors().values() for e in sensors})
        if ids:
            self._check_unsub = async_track_state_change_event(self.hass, ids, self._on_check)

    @callback
    def _on_check(self, _event: Any = None) -> None:
        for uid in self.all_users():
            self._publish(uid)

    def _hold(self, uid: str, delay: float | None) -> None:
        """Looks again when a move that waits has waited enough; None: nothing waits any more."""
        if (old := self._holds.pop(uid, None)) is not None:
            old()
        if delay is None:
            return

        @callback
        def fire(_now: Any) -> None:
            self._holds.pop(uid, None)
            self._publish(uid)

        self._holds[uid] = async_call_later(self.hass, delay + 0.01, fire)

    # ----- shared activities -----
    def _shared(self, uid: str, now: float) -> tuple[dict, str, float] | None:
        """The shared activity that can only be this user's, with its room and start time."""
        mine = [a for a in self.shared if uid in a["user_ids"]
                and loc.only_candidate(a["user_ids"], {u: self._own(u)[0].state for u in a["user_ids"]}) == uid]
        going = self._going_on([a for a in mine if not self._owner_there(a, uid)])
        return None if going is None or self._long_empty(going[1], now) else going

    def _owner_there(self, a: dict, uid: str) -> bool:
        """Whether the owner of a shared account is in the room of the activity, and so may be the one who plays."""
        if a["owner_id"] is None or a["owner_id"] == uid:
            return False
        v = self._own(a["owner_id"])[0]
        return v.state == loc.HOME and v.area_id is not None and v.area_id == (a["area_id"] or self.entity_area(a["entity_id"]))

    def _watch_hints(self) -> None:
        if self._hint_unsub is not None:
            self._hint_unsub()
            self._hint_unsub = None
        ids = sorted({e for uid in self.settings for e, _a in self.hint_entities(uid)})
        if ids:
            self._hint_unsub = async_track_state_change_event(self.hass, ids, self._on_hint)

    @callback
    def _on_hint(self, _event: Event) -> None:
        for uid, c in self.settings.items():
            if c["hints"]["enabled"]:
                self._publish(uid)

    @callback
    def _on_tick(self, _now: Any) -> None:
        if self.check["enabled"] or any(c["stale_hours"] for c in self.settings.values()):   # a room empty, or a device still, for long enough
            self._on_check()
        for uid, c in self.settings.items():
            if c["hints"]["enabled"]:
                self._publish(uid)

    def _hint(self, uid: str) -> tuple[str, str] | None:
        """(area, entity) of the active hint that changed last, or None."""
        best = None
        for eid, area in self.hint_entities(uid):
            s = self.hass.states.get(eid)
            if s is not None and loc.hint_signal(s.domain, s.state) and (best is None or s.last_changed > best[2]):
                best = (area, eid, s.last_changed)
        return (best[0], best[1]) if best else None

    def _wins(self, uid: str, c: dict, activity: tuple[dict, str, float] | None) -> tuple[dict, str, float] | None:
        """The activity, unless it only counts until a device moves and one has moved since it started: the last that moved wins."""
        if activity is not None and activity[0]["priority"] == "until_move" and c["mode"] == loc.MODE_CALCULATED and uid in self._trackers:
            dv, _did, dts = self._trackers[uid].result()
            if loc.device_overrides(activity[1], activity[2], dv, dts or None):
                return None
        return activity

    def _own(self, uid: str) -> tuple[loc.Value, float | None, str | None, bool]:
        """(value, since, source, own activity) from what belongs to this user alone, before the options of the whole home."""
        c = self.settings.get(uid) or loc.normalize_location(None)
        source, since, mode = None, None, c["mode"]
        activity = self._wins(uid, c, self._activity(c))
        if activity is not None:
            a, area, ts = activity
            value, since, source = loc.Value(loc.HOME, area_id=area), ts, a["name"] or a["entity_id"]
        elif mode == loc.MODE_CALCULATED and uid in self._trackers:
            value, did, ts = self._trackers[uid].result()
            source = next((d["name"] or d["id"] for d in c["devices"] if d["id"] == did), None)
            since = ts or None
            value = loc.without_stale_room(value, since, dt_util.utcnow().timestamp(), c["stale_hours"])
        elif mode == loc.MODE_ENTITY and c["entity_id"] and (s := self.hass.states.get(c["entity_id"])):
            value, since = loc.entity_value(s.state, dict(s.attributes), self.areas), s.last_changed.timestamp()
        else:
            value = loc.UNKNOWN_VALUE
        if value.state == loc.UNKNOWN:            # nothing configured or nothing known: the person linked to the user still says home or away
            pid = person_of_user(self.hass, uid)
            ps = self.hass.states.get(pid) if pid else None
            if ps and (pv := loc.tracker_value(ps.state)):
                value, since, source = pv, ps.last_changed.timestamp(), pid
        return value, since, source, activity is not None

    def _compute(self, uid: str) -> dict:
        c = self.settings.get(uid) or loc.normalize_location(None)
        now = dt_util.utcnow().timestamp()
        value, since, source, active = self._own(uid)
        probable, wait = False, None
        if not active and (shared := self._wins(uid, c, self._shared(uid, now))) is not None:
            a, area, ts = shared
            value, since, source, active, probable = loc.Value(loc.HOME, area_id=area), ts, a["name"] or a["entity_id"], True, True
        elif not active and self.check["enabled"]:
            shown = self._shown.get(uid)
            until = loc.hold_until(shown[0] if shown else None, value, since, self._empty_since(value.area_id), now, self.check["hold_seconds"])
            if until is not None:                 # nobody is seen in the new room: keep the last one a little
                (value, since, source), wait = shown, until - now
        if self.check["enabled"]:
            self._hold(uid, wait)
            self._shown[uid] = (value, since, source)
        hinted = False
        wanted = not active and c["hints"]["enabled"] and loc.hint_wanted(value, since, now, c["hints"]["minutes"])
        if wanted and (h := self._hint(uid)) is not None:
            area, eid = h
            st = self.hass.states.get(eid)
            value, source, hinted = loc.Value(loc.HOME, area_id=area), (st.name if st else eid), True
        usual = (self.usual or {}).get(uid, [])
        assumed = False
        if c["use_usual_rooms"] and not hinted:
            value, assumed = loc.with_usual_room(value, usual)
        to_check = not active and not hinted and value.state == loc.HOME and self._long_empty(value.area_id, now)
        return {"state": value.state, "area_id": value.area_id, "area_name": self.area_name(value.area_id), "zone": value.zone,
                "since": dt_util.utc_from_timestamp(since).isoformat() if since else None, "source": source, "assumed_room": assumed,
                "mode": c["mode"], "usual_area_ids": usual, "home_structure": self.usual is not None, "activity": active, "hint": hinted,
                "probable": probable, "to_check": to_check}

    # ----- events -----
    def _publish(self, uid: str, force: bool = False) -> None:
        self._publish_one(uid, force)
        for other in {u for a in self.shared if uid in (*a["user_ids"], a["owner_id"]) for u in a["user_ids"]} - {uid}:
            self._publish_one(other)            # someone coming, leaving, or the owner moving decides who a shared activity can be

    def _publish_one(self, uid: str, force: bool = False) -> None:
        new = self._compute(uid)
        if force or new != self._results.get(uid):
            self._results[uid] = new
            for cb in list(self._listeners):
                cb(uid)

    @callback
    def _on_state(self, event: Event) -> None:
        eid = event.data["entity_id"]
        now = dt_util.utcnow().timestamp()
        self._follow_activity(eid, event.data.get("new_state"))
        for uid, c in self.settings.items():
            if eid not in loc.watched_entities(c):
                continue
            tr = self._trackers.get(uid)
            if tr is not None:
                for d in c["devices"]:
                    if eid in (d["room_entity"], d["charging_entity"], *d["trackers"]):
                        tr.set_ignored(d["id"], self._charging(c, d))
                        deadline = tr.observe(d["id"], self._device_value(d), now)
                        if deadline is not None:
                            self._schedule(uid, deadline - now)
            self._publish(uid)
        for a in self.shared:
            if eid in (a["entity_id"], a["confirm_entity"]):
                self._publish(a["user_ids"][0])   # and, with it, everyone it may be
        if eid.startswith("person."):
            for uid in self.all_users():
                self._publish(uid)

    def _schedule(self, uid: str, delay: float) -> None:
        if (old := self._timers.pop(uid, None)) is not None:
            old()

        @callback
        def fire(_now: Any) -> None:
            self._timers.pop(uid, None)
            tr = self._trackers.get(uid)
            if tr is None:
                return
            tr.due(dt_util.utcnow().timestamp() + 0.001)
            pending = [d.pending_since + tr.stable_seconds for d in tr.devices.values() if d.pending is not None]
            if pending:
                self._schedule(uid, max(0.0, min(pending) - dt_util.utcnow().timestamp()))
            self._publish(uid)

        self._timers[uid] = async_call_later(self.hass, max(0.0, delay), fire)

    async def _on_started(self, _event: Event) -> None:
        self._started_unsub = None                 # a listener that has fired is already gone
        await self._async_read_structure(0)

    async def _on_structure(self, _event: Event | None = None) -> None:
        await self._async_read_structure(0)

    async def _async_read_structure(self, attempt: int) -> None:
        """Reads the usual rooms. While Home Structure is installed but does not answer yet (it is starting), tries again a little later."""
        if self._hs_retry is not None:
            self._hs_retry()
            self._hs_retry = None
        self.usual = await usual_rooms(self.hass)
        self.presence, self.measures = await room_sensors(self.hass) if self.usual is not None else ({}, {})
        self.connections = await connections(self.hass) if self.usual is not None else None
        self._watch_hints()
        self._watch_check()
        for uid in self.all_users():
            self._publish(uid, force=True)      # the rooms around each person may have changed too
        if self.usual is None and self.hass.config_entries.async_entries(HS_DOMAIN) and attempt < len(HS_RETRY_DELAYS):
            @callback
            def retry(_now: Any) -> None:
                self._hs_retry = None
                self.hass.async_create_task(self._async_read_structure(attempt + 1))
            self._hs_retry = async_call_later(self.hass, HS_RETRY_DELAYS[attempt], retry)

    @callback
    def _on_areas(self, _event: Event) -> None:
        self.areas = area_list(self.hass)
        for uid in self.all_users():
            self._publish(uid)

"""WebSocket commands. `view`, `me` and `subscribe_now` are open to every logged-in user (they only return what the user's profile allows, and
only the user's own location); everything else is for administrators."""
from __future__ import annotations

import uuid

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, floor_registry as fr

from . import guide, location as loc, nearby, now as now_mod, people as people_mod, rules, security as security_mod, tabs as tabs_mod, view
from .const import (ATTACHED_MODES, DATA_MANAGER, DEFAULT_DASHBOARD_PATH, DEFAULT_ESSENTIAL_DOMAINS, DOMAIN, OPT_ATTACHED, OPT_ATTACHED_MODE,
                    OPT_DASHBOARD_PATH, OPT_DEFAULT_PROFILE, OPT_COUNT_WALLS, OPT_ESSENTIAL_DOMAINS, OPT_MEASURES_SOURCE, OPT_TABS, MEASURE_CLASSES, MEASURES_SOURCES, OPT_HIDE_SWITCHES, OPT_NEIGHBOURS, OPT_LOCATIONS, OPT_WHOLE_HOUSE,
                    OPT_NOW_HIDDEN, OPT_PROFILES, OPT_SECURITY_HIDDEN, OPT_REDIRECT, OPT_SHARED, OPT_PRESENCE_CHECK, OPT_SHOWN_SWITCHES, SIGNAL_NOW)


def _entry(hass: HomeAssistant):
    entries = hass.config_entries.async_entries(DOMAIN)
    return entries[0] if entries else None


def get_config(hass: HomeAssistant) -> dict:
    e = _entry(hass)
    o = e.options if e else {}
    profiles = [rules.normalize(p) for p in o.get(OPT_PROFILES, [])]
    default = o.get(OPT_DEFAULT_PROFILE)
    return {"profiles": profiles, "default_profile_id": default if any(p["id"] == default for p in profiles) else None,
            "redirect_non_admins": bool(o.get(OPT_REDIRECT, False)), "dashboard_path": o.get(OPT_DASHBOARD_PATH) or DEFAULT_DASHBOARD_PATH,
            "locations": {uid: loc.normalize_location(c) for uid, c in (o.get(OPT_LOCATIONS) or {}).items()},
            "shared_activities": loc.normalize_shared(o.get(OPT_SHARED)), "presence_check": loc.normalize_presence_check(o.get(OPT_PRESENCE_CHECK)),
            "now_hidden": sorted({x for x in o.get(OPT_NOW_HIDDEN) or [] if isinstance(x, str) and "." in x}),
            "security_hidden": sorted({x for x in o.get(OPT_SECURITY_HIDDEN) or [] if isinstance(x, str) and "." in x}),
            "hide_switches": bool(o.get(OPT_HIDE_SWITCHES, True)),
            "shown_switches": sorted({x for x in o.get(OPT_SHOWN_SWITCHES) or [] if isinstance(x, str) and x.startswith("switch.")}),
            "essential_domains": sorted({d for d in o.get(OPT_ESSENTIAL_DOMAINS, DEFAULT_ESSENTIAL_DOMAINS) if d in now_mod.NOW_DOMAINS}),
            "attached_mode": o.get(OPT_ATTACHED_MODE) if o.get(OPT_ATTACHED_MODE) in ATTACHED_MODES else "manual",
            "attached_rooms": {m: sorted({r for r in rooms if isinstance(r, str)}) for m, rooms in (o.get(OPT_ATTACHED) or {}).items()
                               if isinstance(m, str) and isinstance(rooms, list)},
            "whole_house": bool(o.get(OPT_WHOLE_HOUSE, False)),
            "neighbours": {r: sorted({x for x in rooms if isinstance(x, str)}) for r, rooms in (o.get(OPT_NEIGHBOURS) or {}).items()
                           if isinstance(r, str) and isinstance(rooms, list)},
            "count_walls": bool(o.get(OPT_COUNT_WALLS, True)),
            "tabs": tabs_mod.normalize(o.get(OPT_TABS)),
            "measures_source": o.get(OPT_MEASURES_SOURCE) if o.get(OPT_MEASURES_SOURCE) in MEASURES_SOURCES else "home_structure"}


def adjacency(hass: HomeAssistant, cfg: dict) -> dict[str, list[str]] | None:
    """Neighbours from Home Structure (None without it): ways through, and walls when the setting says so."""
    m = _manager(hass)
    if m is None or m.connections is None:
        return None
    return nearby.neighbours_from(m.connections, cfg["count_walls"])


def attached_rooms(hass: HomeAssistant, cfg: dict, known: set[str]) -> dict[str, list[str]]:
    """The attached rooms in force: the manual list, or what Home Structure gives in "auto" mode (nothing without it)."""
    if cfg["attached_mode"] == "auto":
        m = _manager(hass)
        adj = adjacency(hass, {**cfg, "count_walls": False})
        if m is None or adj is None:
            return {}
        return nearby.clean_attached(nearby.auto_attached(adj, set(m.presence)), known)
    return nearby.clean_attached(cfg["attached_rooms"], known)


def shown_entities(hass: HomeAssistant, cfg: dict | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """collect(), less what the dashboard never offers (plugs and switches not listed)."""
    cfg = cfg or get_config(hass)
    floors, areas, entities = collect(hass)
    return floors, areas, rules.dashboard_entities(entities, cfg["hide_switches"], set(cfg["shown_switches"]))


def collect(hass: HomeAssistant) -> tuple[list[dict], list[dict], list[dict]]:
    """Floors, areas and entities worth showing (no disabled, hidden or diagnostic/config entities, none of this integration's own)."""
    floors = [{"id": f.floor_id, "name": f.name, "level": f.level} for f in fr.async_get(hass).floors.values()]
    areas = [{"id": a.id, "name": a.name, "floor_id": a.floor_id} for a in ar.async_get(hass).areas.values()]
    devices = dr.async_get(hass)
    entities = []
    for e in er.async_get(hass).entities.values():
        if e.platform == DOMAIN or e.disabled or e.hidden_by or e.entity_category is not None:
            continue
        device = devices.async_get(e.device_id) if e.device_id else None
        state = hass.states.get(e.entity_id)
        entities.append({"entity_id": e.entity_id, "domain": e.domain, "area_id": e.area_id or (device.area_id if device else None),
                         "name": (state.name if state else None) or e.name or e.original_name or e.entity_id, "device_id": e.device_id})
    return floors, areas, entities


def _manager(hass: HomeAssistant):
    return hass.data.get(DOMAIN, {}).get(DATA_MANAGER)


def profile_of(hass: HomeAssistant, user) -> tuple[bool, dict | None]:
    """(allowed, profile): administrators are not filtered (None); a non-administrator without any profile is not allowed anything."""
    if user.is_admin:
        return True, None
    cfg = get_config(hass)
    p = rules.profile_for_user(cfg["profiles"], cfg["default_profile_id"], user.id)
    return p is not None, p


def build_now(hass: HomeAssistant, user_id: str, profile: dict | None, simulate: dict | None = None) -> dict:
    """The "Now" content of a user. `simulate` (administrators' preview) replaces the location: {state, area_id?, zone?}."""
    manager = _manager(hass)
    location = dict(manager.get(user_id)) if manager else {"state": loc.UNKNOWN}
    if simulate:
        location.update({"state": simulate.get("state", loc.UNKNOWN), "area_id": simulate.get("area_id"), "zone": simulate.get("zone"),
                         "assumed_room": False, "probable": False, "to_check": False, "simulated": True, "since": None, "source": None})
        location["area_name"] = manager.area_name(location["area_id"]) if manager else None
    cfg = get_config(hass)
    _floors, areas, entities = shown_entities(hass, cfg)
    out = now_mod.build(location, areas, entities, profile, hidden=set(cfg["now_hidden"]))
    out["essential_domains"] = cfg["essential_domains"]
    out["elsewhere"] = profile["elsewhere"] if profile else "always"
    out.update({"group": [], "adjacent": [], "floor": []})
    if out["room"]:
        known = {a["id"] for a in areas}
        out.update(nearby.around(out["room"]["id"], areas, adjacency(hass, cfg), attached_rooms(hass, cfg, known), cfg["neighbours"]))
        names = {a["id"]: a["name"] for a in areas}
        out["areas"].update({a: names[a] for a in out["group"] if a in names})
        # the measures of the room and of the rooms that go with it: Home Structure's choice, or every sensor of the room (also when
        # Home Structure is chosen but not installed)
        visible = [e for e in entities if profile is None or rules.entity_visible(profile, e["entity_id"], e["domain"], e.get("area_id"))]
        use_hs = cfg["measures_source"] == "home_structure" and manager is not None and manager.usual is not None
        classes = {} if use_hs else {e.entity_id: e.device_class or e.original_device_class for e in er.async_get(hass).entities.values()
                                     if e.domain == "sensor"}
        out["measures"] = now_mod.measures(out["group"], visible, classes, manager.measures if use_hs else None, MEASURE_CLASSES,
                                           set(cfg["now_hidden"]))
        if out["elsewhere"] == "empty":
            # who is where, reduced to "someone is in this room or in its group": no names, and only for this rule
            attached = attached_rooms(hass, cfg, known)
            mains = nearby.mains_of(attached)
            occupied: set[str] = set()
            for uid in (manager.all_users() if manager else set()):
                r = manager.get(uid)
                if r.get("state") == loc.HOME and r.get("area_id"):
                    occupied.add(r["area_id"])
                    if r["area_id"] in attached:                  # someone in a main room: the rooms that go with it count as occupied
                        occupied.update(attached[r["area_id"]])
            out["occupied"] = sorted(occupied)
            out["presence"] = {a: e for a, e in (manager.presence if manager else {}).items() if a in known}
            out["main_of"] = mains
    return out


def build_view(hass: HomeAssistant, user, as_profile: str | None = None) -> dict:
    cfg = get_config(hass)
    floors, areas, entities = shown_entities(hass, cfg)
    profile = None
    if as_profile is not None and user.is_admin:
        profile = next((p for p in cfg["profiles"] if p["id"] == as_profile), None)
    elif not user.is_admin:
        profile = rules.profile_for_user(cfg["profiles"], cfg["default_profile_id"], user.id)
        if profile is None:        # a non-administrator with no profile and no default one sees nothing
            return {"profile": None, "floors": [], "other": {}}
    out = view.build(floors, areas, entities, profile)
    out["whole_house"] = cfg["whole_house"]
    out["people"] = "room" if profile is None else profile["people"]
    out["tabs"] = tabs_mod.visible(cfg["tabs"], profile)
    if profile is None or profile["security"] == "shown":
        # the device class tells doors and windows from other binary sensors
        classes = {e.entity_id: e.device_class or e.original_device_class for e in er.async_get(hass).entities.values()}
        names = {a["id"]: a["name"] for a in areas}
        hidden = set(cfg["security_hidden"])
        out["security"] = security_mod.build([{**e, "device_class": classes.get(e["entity_id"])} for e in entities
                                              if e["entity_id"] not in hidden], names, profile)
    out["profile"] = {"id": profile["id"], "name": profile["name"]} if profile else None
    return out


def _admin(func):
    return websocket_api.require_admin(websocket_api.async_response(func))


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_view)
    websocket_api.async_register_command(hass, ws_me)
    websocket_api.async_register_command(hass, ws_get_config)
    websocket_api.async_register_command(hass, ws_save_config)
    websocket_api.async_register_command(hass, ws_catalog)
    websocket_api.async_register_command(hass, ws_subscribe_now)
    websocket_api.async_register_command(hass, ws_subscribe_people)
    websocket_api.async_register_command(hass, ws_location_catalog)
    websocket_api.async_register_command(hass, ws_locations_state)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/view", vol.Optional("as_profile"): str})
@websocket_api.async_response
async def ws_view(hass, connection, msg):
    if msg.get("as_profile") is not None and not connection.user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Only administrators can preview a profile")
        return
    out = build_view(hass, connection.user, msg.get("as_profile"))
    if "tabs" in out:                # a user who may see nothing gets no tab either
        out["tabs"] = await tabs_mod.build(hass, out["tabs"])
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/me"})
@websocket_api.async_response
async def ws_me(hass, connection, msg):
    cfg = get_config(hass)
    u = connection.user
    connection.send_result(msg["id"], {"is_admin": u.is_admin, "redirect": cfg["redirect_non_admins"] and not u.is_admin,
                                       "dashboard_path": cfg["dashboard_path"]})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/get_config"})
@_admin
async def ws_get_config(hass, connection, msg):
    connection.send_result(msg["id"], get_config(hass))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/save_config", vol.Required("profiles"): [dict],
                                  vol.Optional("default_profile_id"): vol.Any(str, None), vol.Optional("redirect_non_admins"): bool,
                                  vol.Optional("dashboard_path"): str, vol.Optional("locations"): {str: dict},
                                  vol.Optional("shared_activities"): [dict], vol.Optional("presence_check"): dict,
                                  vol.Optional("now_hidden"): [str], vol.Optional("security_hidden"): [str], vol.Optional("hide_switches"): bool, vol.Optional("shown_switches"): [str],
                                  vol.Optional("essential_domains"): [str], vol.Optional("attached_mode"): vol.In(ATTACHED_MODES),
                                  vol.Optional("attached_rooms"): {str: [str]}, vol.Optional("whole_house"): bool,
                                  vol.Optional("neighbours"): {str: [str]}, vol.Optional("count_walls"): bool,
                                  vol.Optional("tabs"): [dict], vol.Optional("measures_source"): vol.In(MEASURES_SOURCES)})
@_admin
async def ws_save_config(hass, connection, msg):
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "LAA Dashboard is not set up")
        return
    profiles, seen = [], set()
    for raw in msg["profiles"]:
        raw = dict(raw)
        raw["id"] = str(raw.get("id") or uuid.uuid4().hex[:8])
        if raw["id"] in seen:
            connection.send_error(msg["id"], "invalid_format", "Duplicate profile id")
            return
        seen.add(raw["id"])
        profiles.append(rules.normalize(raw))
    default = msg.get("default_profile_id")
    options = {**entry.options, OPT_PROFILES: profiles, OPT_DEFAULT_PROFILE: default if default in seen else None}
    if "redirect_non_admins" in msg:
        options[OPT_REDIRECT] = msg["redirect_non_admins"]
    if msg.get("dashboard_path"):
        options[OPT_DASHBOARD_PATH] = msg["dashboard_path"].strip("/ ")
    if "essential_domains" in msg:
        options[OPT_ESSENTIAL_DOMAINS] = sorted({d for d in msg["essential_domains"] if d in now_mod.NOW_DOMAINS})
    if "attached_mode" in msg:
        options[OPT_ATTACHED_MODE] = msg["attached_mode"]
    if "attached_rooms" in msg:
        options[OPT_ATTACHED] = {m: sorted(set(r)) for m, r in msg["attached_rooms"].items() if r}
    if "neighbours" in msg:
        options[OPT_NEIGHBOURS] = {r: sorted(set(n) - {r}) for r, n in msg["neighbours"].items() if set(n) - {r}}
    if "measures_source" in msg:
        options[OPT_MEASURES_SOURCE] = msg["measures_source"]
    if "tabs" in msg:
        options[OPT_TABS] = tabs_mod.normalize(msg["tabs"])
    if "count_walls" in msg:
        options[OPT_COUNT_WALLS] = msg["count_walls"]
    if "whole_house" in msg:
        options[OPT_WHOLE_HOUSE] = msg["whole_house"]
    if "hide_switches" in msg:
        options[OPT_HIDE_SWITCHES] = msg["hide_switches"]
    if "shown_switches" in msg:
        options[OPT_SHOWN_SWITCHES] = sorted({x.strip() for x in msg["shown_switches"] if x.strip().startswith("switch.")})
    if "security_hidden" in msg:
        options[OPT_SECURITY_HIDDEN] = sorted({x.strip() for x in msg["security_hidden"] if "." in x})
    if "now_hidden" in msg:
        options[OPT_NOW_HIDDEN] = sorted({x.strip() for x in msg["now_hidden"] if "." in x})
    if "shared_activities" in msg:
        options[OPT_SHARED] = loc.normalize_shared(msg["shared_activities"])
    if "presence_check" in msg:
        options[OPT_PRESENCE_CHECK] = loc.normalize_presence_check(msg["presence_check"])
    if "locations" in msg:
        options[OPT_LOCATIONS] = {uid: c for uid, c in ((u, loc.normalize_location(raw)) for u, raw in msg["locations"].items())
                                  if c["mode"] != loc.MODE_NONE or c["devices"] or c["entity_id"] or c["activities"] or c["hints"]["enabled"]}
    hass.config_entries.async_update_entry(entry, options=options)
    connection.send_result(msg["id"], get_config(hass))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/catalog"})
@_admin
async def ws_catalog(hass, connection, msg):
    """What the panel offers to pick from: users, rooms (with their floor), domains in use, entities."""
    floors, areas, entities = collect(hass)
    users = [{"id": u.id, "name": u.name, "is_admin": u.is_admin} for u in await hass.auth.async_get_users() if u.is_active and not u.system_generated]
    domains = sorted({e["domain"] for e in entities})
    connection.send_result(msg["id"], {"users": users, "floors": floors, "areas": areas, "domains": domains,
                                       "entities": [{"entity_id": e["entity_id"], "name": e["name"], "domain": e["domain"]} for e in entities]})


SIMULATE = vol.Schema({vol.Required("state"): vol.In([loc.HOME, loc.AWAY, loc.UNKNOWN]), vol.Optional("area_id"): vol.Any(str, None),
                       vol.Optional("zone"): vol.Any(str, None)})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe_now", vol.Optional("as_user"): str, vol.Optional("as_profile"): str,
                                  vol.Optional("simulate"): SIMULATE})
@websocket_api.async_response
async def ws_subscribe_now(hass, connection, msg):
    """The "Now" content of the calling user, sent at once and again whenever it changes. Administrators may preview another user
    (`as_user`), a profile (`as_profile`) and a location (`simulate`)."""
    user = connection.user
    if (msg.keys() & {"as_user", "as_profile", "simulate"}) and not user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Only administrators can preview another user, a profile or a location")
        return
    target = msg.get("as_user") or user.id
    target_user = await hass.auth.async_get_user(target) if "as_user" in msg else user
    if target_user is None:
        connection.send_error(msg["id"], "not_found", "Unknown user")
        return
    simulate = msg.get("simulate")

    def access() -> tuple[bool, dict | None]:
        """Read again at every send: the profiles may have been saved since the subscription started."""
        if "as_profile" in msg:
            profile = next((p for p in get_config(hass)["profiles"] if p["id"] == msg["as_profile"]), None)
            return profile is not None, profile
        return profile_of(hass, target_user)

    @callback
    def send(uid=None) -> None:
        allowed, profile = access()
        if uid is not None and uid != target and not (allowed and profile and profile["elsewhere"] == "empty"):
            return
        payload = build_now(hass, target, profile, simulate) if allowed else {"location": None, "room": None, "areas": {}, "entities": [],
                                                                               "essential_domains": []}
        connection.send_message(websocket_api.event_message(msg["id"], payload))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_NOW, send)
    connection.send_result(msg["id"])
    send()


def build_people(hass: HomeAssistant, level: str) -> dict:
    manager = _manager(hass)
    persons = [{"entity_id": s.entity_id, "name": s.name, "picture": s.attributes.get("entity_picture"), "user_id": s.attributes.get("user_id"),
                "state": s.state, "since": s.last_changed.isoformat()} for s in hass.states.async_all("person")]
    results = {p["user_id"]: manager.get(p["user_id"]) for p in persons if manager and p["user_id"]}
    return {"level": level, "people": people_mod.build(persons, results, level)}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe_people", vol.Optional("as_profile"): str})
@websocket_api.async_response
async def ws_subscribe_people(hass, connection, msg):
    """Where everyone is, cut to what the calling user's profile allows, sent at once and again whenever it changes. Administrators see
    the rooms, and may preview a profile (`as_profile`). Nothing beyond the allowed level leaves Home Assistant."""
    user = connection.user
    if "as_profile" in msg and not user.is_admin:
        connection.send_error(msg["id"], "unauthorized", "Only administrators can preview a profile")
        return

    def level() -> str:
        if "as_profile" in msg:
            profile = next((p for p in get_config(hass)["profiles"] if p["id"] == msg["as_profile"]), None)
            return profile["people"] if profile else "hidden"
        allowed, profile = profile_of(hass, user)
        return "hidden" if not allowed else ("room" if profile is None else profile["people"])

    last: dict = {}

    @callback
    def send(*_args) -> None:
        payload = build_people(hass, level())
        if payload != last.get("p"):
            last["p"] = payload
            connection.send_message(websocket_api.event_message(msg["id"], payload))

    unsubs = [async_dispatcher_connect(hass, SIGNAL_NOW, send),
              async_track_state_change_event(hass, [s.entity_id for s in hass.states.async_all("person")], send)]
    connection.subscriptions[msg["id"]] = lambda: [u() for u in unsubs]
    connection.send_result(msg["id"])
    send()


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/location_catalog"})
@_admin
async def ws_location_catalog(hass, connection, msg):
    """What the guided location setup offers, with a first proposal for each user."""
    users = [{"id": u.id, "name": u.name} for u in await hass.auth.async_get_users() if u.is_active and not u.system_generated]
    out = guide.catalog(hass, users)
    manager = _manager(hass)
    out["home_structure"] = bool(manager and manager.usual is not None)
    for u in out["users"]:
        u["private_rooms"] = manager.private_rooms(u["id"]) if manager else []
    out["entities"] = sorted(({"entity_id": s.entity_id, "name": s.name} for s in hass.states.async_all()), key=lambda x: x["entity_id"])
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/locations_state"})
@_admin
async def ws_locations_state(hass, connection, msg):
    """The live location of every user, for the setup page. Sent at once and on every change."""
    @callback
    def send(_uid=None) -> None:
        m = _manager(hass)
        users = (set(m.settings) | m.all_users()) if m else set()
        connection.send_message(websocket_api.event_message(msg["id"], {uid: m.get(uid) for uid in sorted(users)} if m else {}))

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(hass, SIGNAL_NOW, send)
    connection.send_result(msg["id"])
    send()

"""Tabs added to the dashboard after "Now" and "Where is everyone": a view copied from an existing dashboard, or a list of entities.

A tab is {id, title, icon, source: "view" | "entities", dashboard, view, entities, profiles}; `dashboard` is a dashboard's url path
("" for the default one), `view` a view's path or index, `profiles` the profiles that see the tab (empty: everyone)."""
from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
SOURCES = ("view", "entities")


def normalize(raw: list | None) -> list[dict]:
    out, seen = [], set()
    for t in raw or []:
        if not isinstance(t, dict) or not t.get("id") or t["id"] in seen:
            continue
        seen.add(t["id"])
        out.append({"id": str(t["id"]), "title": str(t.get("title") or ""), "icon": str(t.get("icon") or ""),
                    "source": t.get("source") if t.get("source") in SOURCES else "view",
                    "dashboard": str(t.get("dashboard") or ""), "view": str(t.get("view") if t.get("view") is not None else ""),
                    "entities": [e for e in t.get("entities") or [] if isinstance(e, str)],
                    "profiles": [p for p in t.get("profiles") or [] if isinstance(p, str)]})
    return out


def visible(tabs: list[dict], profile: dict | None) -> list[dict]:
    """Administrators (no profile) see every tab; a profile sees the tabs open to everyone and those that name it."""
    return [t for t in tabs if profile is None or not t["profiles"] or profile["id"] in t["profiles"]]


def pick_view(config: dict | None, ref: str) -> dict | None:
    """The view whose path is `ref`, or whose index it is."""
    views = (config or {}).get("views") or []
    for v in views:
        if isinstance(v, dict) and ref and v.get("path") == ref:
            return v
    if ref.isdigit() and int(ref) < len(views) and isinstance(views[int(ref)], dict):
        return views[int(ref)]
    return None


async def load_dashboard(hass: HomeAssistant, url_path: str) -> dict | None:
    try:
        from homeassistant.components.lovelace.const import LOVELACE_DATA
        dashboards = hass.data[LOVELACE_DATA].dashboards
    except (ImportError, KeyError, AttributeError):
        return None
    dash = dashboards.get(url_path or None)
    if dash is None:
        return None
    try:
        return await dash.async_load(False)
    except Exception as err:  # noqa: BLE001 - a dashboard without config, or a broken one
        _LOGGER.debug("Dashboard %s could not be read: %s", url_path, err)
        return None


async def build(hass: HomeAssistant, tabs: list[dict]) -> list[dict]:
    """[{id, title, icon, view | entities}] for the strategy. A view that cannot be found gives an empty tab with `missing` set."""
    out = []
    for t in tabs:
        item = {"id": t["id"], "title": t["title"], "icon": t["icon"]}
        if t["source"] == "entities":
            item["entities"] = [e for e in t["entities"] if hass.states.get(e) is not None]
        else:
            v = pick_view(await load_dashboard(hass, t["dashboard"]), t["view"])
            if v is None:
                item["missing"] = True
            else:
                item["view"] = {k: val for k, val in v.items() if k not in ("title", "path", "icon")}
        out.append(item)
    return out

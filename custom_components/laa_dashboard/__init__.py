"""LAA Dashboard (Location & Activity Aware Dashboard): a dashboard that adapts to who looks at it.

0.1: profiles that limit what each user sees (rooms, domains, entities; cameras hidden by default), a dashboard strategy, a preview
("view as") and an optional redirect of non-administrators to the dashboard.
0.2: where each user is (room, at home, away), from their devices or from an existing entity, and a live "Now" section.

The filtering is cosmetic: Home Assistant's own API stays open to every logged-in user, so this is not access control."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send

from . import websocket_api as ws
from .const import DATA_MANAGER, DOMAIN, GLOBAL_FILE, OPT_LOCATIONS, OPT_PRESENCE_CHECK, OPT_SHARED, PANEL_FILE, PANEL_PATH, PANEL_URL, SIGNAL_NOW
from .tracker import LocationManager

FRONTEND_DIR = Path(__file__).parent / "frontend"


def _version(name: str) -> int:
    p = FRONTEND_DIR / name
    return p.stat().st_mtime_ns if p.exists() else 0


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not hass.data.get(f"{DOMAIN}_registered"):
        hass.data[f"{DOMAIN}_registered"] = True
        ws.async_register(hass)
        await hass.http.async_register_static_paths([StaticPathConfig(PANEL_URL, str(FRONTEND_DIR), cache_headers=False)])
        frontend.add_extra_js_url(hass, f"{PANEL_URL}/{GLOBAL_FILE}?v={_version(GLOBAL_FILE)}")      # strategy + redirect, for every user
        await panel_custom.async_register_panel(
            hass, webcomponent_name="laa-dashboard-panel", frontend_url_path=PANEL_PATH, module_url=f"{PANEL_URL}/{PANEL_FILE}?v={_version(PANEL_FILE)}",
            sidebar_title="LAA Dashboard", sidebar_icon="mdi:view-dashboard-variant", require_admin=True, config={}, embed_iframe=False)
    await _async_start_manager(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_start_manager(hass: HomeAssistant, entry: ConfigEntry) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if (old := data.pop(DATA_MANAGER, None)) is not None:
        old.async_stop()
    manager = LocationManager(hass, dict(entry.options.get(OPT_LOCATIONS) or {}), entry.options.get(OPT_SHARED), entry.options.get(OPT_PRESENCE_CHECK))
    await manager.async_start()
    manager.add_listener(callback(lambda uid: async_dispatcher_send(hass, SIGNAL_NOW, uid)))
    data[DATA_MANAGER] = manager


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Profiles or locations saved: follow the new settings, and tell every open dashboard."""
    await _async_start_manager(hass, entry)
    async_dispatcher_send(hass, SIGNAL_NOW, None)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if (manager := hass.data.get(DOMAIN, {}).pop(DATA_MANAGER, None)) is not None:
        manager.async_stop()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if hass.data.pop(f"{DOMAIN}_registered", None):
        frontend.async_remove_panel(hass, PANEL_PATH)

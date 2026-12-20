// Loaded for every user. 1) the dashboard strategy `custom:laa-dashboard`; 2) the live "Now" card; 3) the optional redirect of non-administrators.
import type { View } from "./types";
import { t, type Key } from "./i18n";
import "./now-card";
import "./people-card";
import "./security-card";

const tile = (entity: string) => ({ type: "tile", entity });

export function viewToConfig(v: View, lang?: string, title?: string, asProfile?: string) {
  const section = (name: string, entities: View["other"]) => {
    const cards: unknown[] = [{ type: "heading", heading: name }];
    for (const list of Object.values(entities)) for (const e of list) cards.push(tile(e.entity_id));
    return { type: "grid", cards };
  };
  const nowView = { title: t(lang, "now"), path: "now", icon: "mdi:map-marker-radius", type: "sections", max_columns: 2,
    sections: [{ type: "grid", column_span: 2, cards: [{ type: "custom:laa-now-card", ...(asProfile ? { as_profile: asProfile } : {}) }] }] };
  // Since 0.3, "Now" holds the room, its neighbours and its floor: the tabs of the whole home only when the administrator keeps them.
  const keep = v.whole_house !== false;
  const views: any[] = (keep ? v.floors : []).map((f) => ({
    title: f.name || t(lang, "noFloor"), path: f.id.replace(/[^a-z0-9_]/gi, "") || "floor", type: "sections", max_columns: 4,
    sections: f.rooms.map((r) => section(r.name, r.entities)),
  }));
  if (keep && Object.keys(v.other).length) views.push({ title: t(lang, "other"), path: "other", type: "sections", max_columns: 4, sections: [section(t(lang, "other"), v.other)] });
  const anything = v.profile !== null || v.floors.length || Object.keys(v.other).length;
  if (!anything) views.push({ title: title || "Maison", path: "empty", type: "sections", max_columns: 1, sections: [{ type: "grid", cards: [{ type: "markdown", content: t(lang, "previewEmpty") }] }] });
  // "Security": a live summary, then each kind of device (found by type on the server, cut to what the profile may see)
  const sec = v.security;
  if (anything && sec && Object.keys(sec).length) {
    const heads: Record<string, [Key, string]> = { lock: ["secLocks", "mdi:lock"], alarm: ["secAlarm", "mdi:shield-home"],
      opening: ["secOpenings", "mdi:door"], detector: ["secDetectors", "mdi:smoke-detector-variant"], camera: ["secCameras", "mdi:cctv"] };
    const sections: any[] = [{ type: "grid", column_span: 2, cards: [{ type: "custom:laa-security-card", groups: sec }] }];
    for (const [k, list] of Object.entries(sec)) {
      if (!list?.length) continue;
      const cards = k === "camera"
        ? list.map((e) => ({ type: "picture-entity", entity: e.entity_id, camera_view: "auto", name: e.name, grid_options: { columns: 12 } }))
        : list.map((e) => ({ ...tile(e.entity_id), name: e.area ? `${e.name} · ${e.area}` : e.name, grid_options: { columns: 6 } }));
      sections.push({ type: "grid", ...(k === "camera" ? { column_span: 2 } : {}),
        cards: [{ type: "heading", heading: t(lang, heads[k][0]), icon: heads[k][1] }, ...cards] });
    }
    views.unshift({ title: t(lang, "security"), path: "security", icon: "mdi:shield-home", type: "sections", max_columns: 2, sections });
  }
  // added tabs (a copied view, or tiles), right after "Now" and "Where is everyone"
  if (anything) [...(v.tabs ?? [])].reverse().forEach((tb) => {
    const head = { title: tb.title || tb.id, path: `tab-${tb.id.replace(/[^a-z0-9_-]/gi, "")}`, ...(tb.icon ? { icon: tb.icon } : {}) };
    if (tb.view) views.unshift({ ...tb.view, ...head });
    else if (tb.entities) views.unshift({ ...head, type: "sections", max_columns: 4, sections: [{ type: "grid", cards: tb.entities.map(tile) }] });
    else views.unshift({ ...head, type: "sections", max_columns: 1, sections: [{ type: "grid", cards: [{ type: "markdown", content: t(lang, "tabMissing") }] }] });
  });
  if (anything && (v.people === "room" || v.people === "presence"))
    views.unshift({ title: t(lang, "people"), path: "people", icon: "mdi:account-group", type: "sections", max_columns: 2,
      sections: [{ type: "grid", column_span: 2, cards: [{ type: "custom:laa-people-card", ...(asProfile ? { as_profile: asProfile } : {}) }] }] });
  if (anything) views.unshift(nowView);   // nothing at all to show: no "Now" either
  return { title: title || "Maison", views };
}

class LaaStrategy extends HTMLElement {
  static async generate(config: { as_profile?: string; title?: string }, hass: any) {
    const v: View = await hass.callWS({ type: "laa_dashboard/view", ...(config.as_profile ? { as_profile: config.as_profile } : {}) });
    return viewToConfig(v, hass.language, config.title, config.as_profile);
  }
}
// Home Assistant looks a custom strategy up as `ll-strategy-<type without "custom:">` or `ll-strategy-<config type>-<type without "custom:">`,
// so `custom:laa-dashboard` needs `ll-strategy-laa-dashboard` or `ll-strategy-dashboard-laa-dashboard`: both are registered. The wrong name
// of 0.1-0.2.4 is kept too, so nothing that used it breaks.
export const STRATEGY_TYPE = "laa-dashboard";
export const strategyElementName = (type: string) => `ll-strategy-dashboard-${type.replace(/^custom:/, "")}`;
for (const name of [`ll-strategy-${STRATEGY_TYPE}`, strategyElementName(STRATEGY_TYPE), "ll-strategy-dashboard-laa"]) {
  if (!customElements.get(name)) customElements.define(name, class extends LaaStrategy {});
}
(window as any).customStrategies = (window as any).customStrategies || [];
(window as any).customStrategies.push({ type: STRATEGY_TYPE, strategyType: "dashboard", name: "LAA Dashboard", description: "Rooms and entities filtered by user profile" });

// ---- redirect: once per browser session, only when Home Assistant is opened on its default page ----
const GUARD = "laa_dashboard_redirected";
export function shouldRedirect(path: string, done: boolean, me: { redirect: boolean }): boolean {
  return !done && me.redirect && (path === "/" || path === "/lovelace" || path.startsWith("/lovelace/"));
}
async function redirect() {
  try {
    if (sessionStorage.getItem(GUARD)) return;
  } catch { /* storage blocked: redirect at most once per page load below */ }
  const ha: any = document.querySelector("home-assistant");
  for (let i = 0; i < 50 && !(ha && ha.hass && ha.hass.connection); i++) await new Promise((r) => setTimeout(r, 200));
  if (!ha?.hass) return;
  try {
    const me = await ha.hass.callWS({ type: "laa_dashboard/me" });
    let done = false;
    try { done = !!sessionStorage.getItem(GUARD); sessionStorage.setItem(GUARD, "1"); } catch { /* ignore */ }
    if (shouldRedirect(location.pathname, done, me)) {
      history.pushState(null, "", `/${me.dashboard_path}`);
      window.dispatchEvent(new CustomEvent("location-changed"));
    }
  } catch { /* integration not ready: leave Home Assistant alone */ }
}
void redirect();

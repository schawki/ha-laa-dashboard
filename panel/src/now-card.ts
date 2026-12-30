// The live "Now" section: where the user is, what is on in that room (and what else is there), or what is still on at home when away.
// The server sends the location and the entities the user may see; which ones are on is read here from the live states.
import { LitElement, html, css, nothing, type PropertyValues } from "lit";
import { property, state } from "lit/decorators.js";
import type { Now } from "./types";
import { t, type Key } from "./i18n";

const INACTIVE = new Set(["off", "idle", "standby", "closed", "locked", "docked", "unavailable", "unknown", "none", ""]);
export const GROUP_AT = 3;                                    // this many entities of one type on in one place: one line instead of tiles
const ALL_OFF = new Set(["light", "switch", "fan"]);          // "turn all off" only where it is plainly safe

export function isActive(domain: string, st: string | undefined): boolean {
  if (st === undefined) return false;
  if (domain === "climate" || domain === "water_heater") return st !== "off" && st !== "unavailable" && st !== "unknown";
  return !INACTIVE.has(st);
}

/** [domain, entity ids] in a stable order; the caller decides what to group. */
export function byDomain(ids: { entity_id: string; domain: string }[]): [string, string[]][] {
  const m = new Map<string, string[]>();
  for (const e of ids) m.set(e.domain, [...(m.get(e.domain) || []), e.entity_id]);
  return [...m.entries()];
}

type Helpers = { createCardElement: (c: unknown) => HTMLElement & { hass?: unknown } };
let helpers: Promise<Helpers> | undefined;
const loadHelpers = (): Promise<Helpers> =>
  (helpers ||= (window as any).loadCardHelpers ? (window as any).loadCardHelpers() : Promise.reject(new Error("no card helpers")));

class LaaNowCard extends LitElement {
  @property({ attribute: false }) hass: any;
  @state() private now?: Now;
  @state() private open = new Set<string>();
  @state() private showOthers = false;
  private config: { as_profile?: string } = {};
  private unsub?: Promise<() => void>;
  private tiles = new Map<string, HTMLElement & { hass?: unknown }>();
  private helpers?: Helpers;

  setConfig(config: { as_profile?: string }) { this.config = config || {}; }
  getCardSize() { return 4; }
  getGridOptions() { return { columns: "full" }; }
  private tr = (k: Key) => t(this.hass?.language, k);

  connectedCallback() { super.connectedCallback(); this.subscribe(); }
  disconnectedCallback() {
    super.disconnectedCallback();
    this.unsub?.then((u) => u()).catch(() => undefined);
    this.unsub = undefined;
  }
  protected updated(changed: PropertyValues) {
    if (changed.has("hass")) { this.subscribe(); for (const el of this.tiles.values()) el.hass = this.hass; }
  }
  private subscribe() {
    if (this.unsub || !this.hass?.connection || !this.isConnected) return;
    const msg: Record<string, unknown> = { type: "laa_dashboard/subscribe_now" };
    if (this.config.as_profile) msg.as_profile = this.config.as_profile;
    this.unsub = this.hass.connection.subscribeMessage((n: Now) => (this.now = n), msg);
    this.unsub!.catch(() => { this.unsub = undefined; });
    loadHelpers().then((h) => { this.helpers = h; this.requestUpdate(); }).catch(() => undefined);
  }

  private media = new Map<string, HTMLElement & { hass?: unknown }>();

  /** A playing player as HA's own media card (picture, title, controls); a tap opens its details. */
  private mediaCard(entity: string) {
    let el = this.media.get(entity);
    if (!el && this.helpers) {
      el = this.helpers.createCardElement({ type: "media-control", entity });
      this.media.set(entity, el);
    }
    if (!el) return this.tile(entity);
    el.hass = this.hass;
    return el;
  }

  private tile(entity: string) {
    let el = this.tiles.get(entity);
    if (!el && this.helpers) {
      el = this.helpers.createCardElement({ type: "tile", entity });
      this.tiles.set(entity, el);
    }
    if (!el) return html`<div class="fallback">${this.hass.states[entity]?.attributes?.friendly_name ?? entity}</div>`;
    el.hass = this.hass;
    return el;
  }

  private domainName(domain: string) {
    return this.hass?.localize?.(`component.${domain}.title`) || domain;
  }

  /** Tiles, with GROUP_AT or more of one type folded into a single line (opened on tap). */
  private block(key: string, ids: { entity_id: string; domain: string }[], active: boolean) {
    return byDomain(ids).map(([domain, list]) => {
      if (!active || list.length < GROUP_AT) return html`<div class="grid">${list.map((e) => this.tile(e))}</div>`;
      const id = `${key}:${domain}`, isOpen = this.open.has(id);
      return html`<div class="group">
        <button class="line" aria-expanded=${isOpen} @click=${() => { const s = new Set(this.open); isOpen ? s.delete(id) : s.add(id); this.open = s; }}>
          <span>${this.domainName(domain)} · ${list.length} ${this.tr("isOn")}</span><span class="chev">${isOpen ? "▴" : "▾"}</span></button>
        ${ALL_OFF.has(domain) ? html`<button class="off" @click=${() => this.hass.callService("homeassistant", "turn_off", { entity_id: list })}>${this.tr("allOff")}</button>` : nothing}
        ${isOpen ? html`<div class="grid">${list.map((e) => this.tile(e))}</div>` : nothing}</div>`;
    });
  }

  private headline() {
    const l = this.now?.location;
    if (!l) return this.tr("noAccess");
    const since = l.since ? ` · ${this.tr("since")} ${new Date(l.since).toLocaleTimeString(this.hass?.language, { hour: "2-digit", minute: "2-digit" })}` : "";
    if (l.state === "home" && this.now!.room) return html`${this.tr("youAreIn")} <b>${this.now!.room.name}</b>${l.probable || l.to_check || l.assumed_room ? html` <span class="hint">(${this.tr(l.probable ? "probable" : l.to_check ? "toCheck" : "assumed")})</span>` : nothing}${since}`;
    if (l.state === "home") return html`${this.tr("youAreHome")} <span class="hint">(${this.tr("roomUnknown")})</span>${since}`;
    if (l.state === "away") return html`${this.tr("youAreAway")}${l.zone ? html` · <b>${l.zone}</b>` : nothing}${since}`;
    return this.tr("locUnknown");
  }

  render() {
    if (!this.hass) return nothing;
    const n = this.now, states = this.hass.states;
    const on = (e: { entity_id: string; domain: string }) => isActive(e.domain, states[e.entity_id]?.state);
    let body: unknown = nothing;
    if (n?.location?.state === "home" && n.room) {
      // The room where the person is and the rooms attached to it: the essential controls always (on first), the rest when it runs, the
      // others folded. Around it, only what is on: adjacent rooms, the rest of the floor (folded by room), and the rooms far away.
      const essential = new Set(n.essential_domains ?? ["light", "climate", "fan", "cover", "humidifier"]);
      const group = n.group?.length ? n.group : [n.room.id];
      const inGroup = new Set(group);
      const here = n.entities.filter((e) => inGroup.has(e.area_id));
      const ess = (e: { domain: string }) => essential.has(e.domain);
      const sorted = (list: typeof here) => [...list.filter(on), ...list.filter((e) => !on(e))];
      const lightsOn = here.filter((e) => e.domain === "light" && on(e)).map((e) => e.entity_id);
      // a player that plays (or is paused) gets a big card of its own above the controls; the others stay small
      const playingStates = new Set(["playing", "paused", "buffering"]);
      const playing = here.filter((e) => e.domain === "media_player" && playingStates.has(states[e.entity_id]?.state ?? ""));
      const big = new Set(playing.map((e) => e.entity_id));
      const rest = here.filter((e) => !ess(e) && !big.has(e.entity_id));
      const running = rest.filter(on), others = rest.filter((e) => !on(e));
      const controls = group.map((r) => [r, sorted(here.filter((e) => e.area_id === r && ess(e)))] as const)
        .filter(([r, l]) => l.length || n.measures?.[r]?.length);
      const near = new Set([...group, ...(n.adjacent ?? []), ...(n.floor ?? [])]);
      const activeIn = (r: string) => n.entities.filter((e) => e.area_id === r && on(e));
      const occupied = (r: string) => {
        return [r, ...(n.main_of?.[r] ?? [])].some((a) => n.occupied?.includes(a) || states[n.presence?.[a] ?? ""]?.state === "on");
      };
      const mode = n.elsewhere ?? "always";
      const far = mode === "never" ? [] : [...new Set(n.entities.filter((e) => !near.has(e.area_id) && on(e)).map((e) => e.area_id))]
        .filter((r) => mode === "always" || !occupied(r));
      const roomList = (key: string, rooms: string[], folded: boolean) => rooms.map((r) => {
        const act = activeIn(r);
        if (!act.length) return nothing;
        if (!folded) return html`<h4>${n.areas[r] ?? r}</h4>${this.block(`${key}:${r}`, act, true)}`;
        const id = `${key}:${r}`, isOpen = this.open.has(id);
        return html`<button class="line" aria-expanded=${isOpen} @click=${() => { const s = new Set(this.open); isOpen ? s.delete(id) : s.add(id); this.open = s; }}>
          <span>${n.areas[r] ?? r} · ${act.length} ${this.tr("isOn")}</span><span class="chev">${isOpen ? "▴" : "▾"}</span></button>
          ${isOpen ? this.block(id, act, true) : nothing}`;
      });
      const section = (title: Key, key: string, rooms: string[], folded: boolean) =>
        rooms.some((r) => activeIn(r).length) ? html`<h3>${this.tr(title)}</h3>${roomList(key, rooms, folded)}` : nothing;
      body = html`${playing.length ? html`<h3>${this.tr("playingHere")}</h3>
          <div class="players">${playing.map((e) => html`<div>${this.mediaCard(e.entity_id)}</div>`)}</div>` : nothing}
        ${controls.length ? html`<h3>${this.tr("controlsHere")}</h3>
          ${lightsOn.length >= 2 ? html`<button class="off" @click=${() => this.hass.callService("homeassistant", "turn_off", { entity_id: lightsOn })}>${this.tr("allLightsOff")}</button>` : nothing}
          ${controls.map(([r, list]) => html`${group.length > 1 ? html`<h4>${n.areas[r] ?? r}</h4>` : nothing}
            ${this.measureRow(n.measures?.[r] ?? [])}
            <div class="grid">${list.map((e) => html`<div class=${on(e) ? "on" : ""}>${this.tile(e.entity_id)}</div>`)}</div>`)}` : nothing}
        ${running.length ? html`<h3>${this.tr("activeHere")}</h3>${this.block("here", running, true)}` : nothing}
        ${!here.length ? html`<p class="hint">${this.tr("nothingHere")}</p>` : nothing}
        ${others.length ? html`<button class="line" aria-expanded=${this.showOthers} @click=${() => (this.showOthers = !this.showOthers)}>
          <span>${this.tr("alsoHere")} (${others.length})</span><span class="chev">${this.showOthers ? "▴" : "▾"}</span></button>
          ${this.showOthers ? this.block("others", others, false) : nothing}` : nothing}
        ${section("nextRooms", "adj", n.adjacent ?? [], false)}
        ${section("onThisFloor", "floor", n.floor ?? [], true)}
        ${section("elsewhereOn", "far", far, false)}`;
    } else if (n?.location) {
      const active = n.entities.filter(on);
      const rooms = [...new Set(active.map((e) => e.area_id))];
      body = html`<h3>${this.tr("stillOn")}</h3>${!active.length ? html`<p class="hint">${this.tr("nothingOn")}</p>` : nothing}
        ${rooms.map((r) => html`<h4>${n.areas[r] ?? r}</h4>${this.block(r, active.filter((e) => e.area_id === r), true)}`)}`;
    }
    return html`<ha-card><div class="wrap"><div class="head">${this.headline()}</div>${body}</div></ha-card>`;
  }

  /** The room's measures (temperature, humidity, air quality) as small chips; a tap opens the sensor and its history. */
  private measureRow(ids: string[]) {
    const states = this.hass?.states ?? {};
    const shown = ids.filter((id) => states[id]);
    if (!shown.length) return nothing;
    const icons: Record<string, string> = { temperature: "mdi:thermometer", humidity: "mdi:water-percent", carbon_dioxide: "mdi:molecule-co2",
      pm25: "mdi:blur", pm10: "mdi:blur-linear", pm1: "mdi:blur-radial", volatile_organic_compounds: "mdi:air-filter",
      volatile_organic_compounds_parts: "mdi:air-filter", aqi: "mdi:air-filter", ozone: "mdi:weather-hazy", nitrogen_dioxide: "mdi:smog",
      carbon_monoxide: "mdi:molecule-co" };
    const open = (id: string) => this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true }));
    return html`<div class="measures">${shown.map((id) => {
      const st = states[id], a = st.attributes ?? {};
      const bad = ["unavailable", "unknown"].includes(st.state);
      const value = bad ? "—" : (this.hass.formatEntityState?.(st) ?? `${st.state} ${a.unit_of_measurement ?? ""}`);
      return html`<button class="measure" title=${a.friendly_name ?? id} @click=${() => open(id)}>
        <ha-icon icon=${a.icon ?? icons[a.device_class] ?? "mdi:gauge"}></ha-icon><span>${value}</span></button>`;
    })}</div>`;
  }

  static styles = css`
    .players { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 8px; margin-bottom: 8px }
    .measures { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 8px }
    .measure { all: unset; cursor: pointer; display: inline-flex; align-items: center; gap: 4px; padding: 4px 10px; border-radius: 16px;
      background: var(--secondary-background-color); font-size: .95em }
    .measure ha-icon { --mdc-icon-size: 18px; color: var(--state-icon-color, var(--secondary-text-color)) }
    .wrap { padding: 12px 16px 16px } .head { font-size: 1.15em; margin-bottom: 8px; line-height: 1.4 }
    h3 { font-size: 1em; font-weight: 500; margin: 12px 0 8px } h4 { font-size: .95em; font-weight: 500; margin: 10px 0 6px; color: var(--secondary-text-color) }
    .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 8px; margin: 4px 0 }
    .hint { color: var(--secondary-text-color); font-size: .9em }
    .group { margin: 6px 0 } .line { display: flex; justify-content: space-between; width: 100%; padding: 10px 12px; margin: 4px 0; border-radius: 12px;
      border: 1px solid var(--divider-color); background: var(--secondary-background-color, transparent); color: var(--primary-text-color); font: inherit; cursor: pointer; text-align: left }
    .off { padding: 6px 12px; border-radius: 10px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-color); font: inherit; cursor: pointer }
    .fallback { padding: 12px; border: 1px solid var(--divider-color); border-radius: 12px }
  `;
}
if (!customElements.get("laa-now-card")) customElements.define("laa-now-card", LaaNowCard);
(window as any).customCards = (window as any).customCards || [];
if (!(window as any).customCards.some((c: any) => c.type === "laa-now-card"))
  (window as any).customCards.push({ type: "laa-now-card", name: "LAA Dashboard – Now", description: "Where you are and what is on around you" });

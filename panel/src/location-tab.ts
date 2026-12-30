// Administrators' panel, "Location" tab: how each person is located (guided), their live location, and a preview of their "Now" section.
import { LitElement, html, css, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import type { Activity, Device, Location, LocationCatalog, LocationSettings, Now, Pick, PresenceCheck, SharedActivity } from "./types";
import { t, type Key } from "./i18n";
import { isActive } from "./now-card";

const EMPTY: LocationSettings = { mode: "none", entity_id: null, devices: [], stable_seconds: 10, ignore_charging: false, use_usual_rooms: true, activities: [],
  hints: { enabled: false, source: "home_structure", minutes: 30, entities: [] } };
const NO_CHECK: PresenceCheck = { enabled: false, source: "manual", hold_seconds: 120, empty_minutes: 5, entities: [] };
const uid = () => Math.random().toString(36).slice(2, 10);

export class LaaLocationTab extends LitElement {
  @property({ attribute: false }) hass: any;
  @property({ attribute: false }) locations: Record<string, LocationSettings> = {};
  @property({ attribute: false }) shared: SharedActivity[] = [];
  @property({ attribute: false }) check?: PresenceCheck;
  @property({ attribute: false }) areas: { id: string; name: string }[] = [];
  @state() private cat?: LocationCatalog;
  @state() private live: Record<string, Location> = {};
  @state() private previewUser = "";
  @state() private sim = "";
  @state() private preview?: Now;
  @state() private note: Record<string, string> = {};
  private unsubLive?: Promise<() => void>;
  private unsubPreview?: Promise<() => void>;
  private tr = (k: Key) => t(this.hass?.language, k);

  async firstUpdated() {
    this.cat = await this.hass.callWS({ type: "laa_dashboard/location_catalog" });
    this.unsubLive = this.hass.connection.subscribeMessage((s: Record<string, Location>) => (this.live = s), { type: "laa_dashboard/locations_state" });
  }
  disconnectedCallback() {
    super.disconnectedCallback();
    this.unsubLive?.then((u) => u()).catch(() => undefined);
    this.unsubPreview?.then((u) => u()).catch(() => undefined);
    this.unsubLive = this.unsubPreview = undefined;
  }

  private settings(user: string): LocationSettings { return { ...EMPTY, ...(this.locations[user] ?? {}) }; }
  private setActivity(user: string, id: string, patch: Partial<Activity>) {
    this.set(user, { activities: this.settings(user).activities.map((a) => (a.id === id ? { ...a, ...patch } : a)) });
  }
  private csv(v: string) { return v.split(",").map((x) => x.trim()).filter(Boolean); }

  /** A list of entities, each with its room (the entity's own unless one is chosen). */
  private entityRooms(list: { entity_id: string; area_id: string | null }[], change: (l: { entity_id: string; area_id: string | null }[]) => void) {
    const T = this.tr;
    return html`${list.map((e, i) => html`<div class="row">
        <input type="text" list="laa-entities" placeholder=${T("entityPick")} .value=${e.entity_id}
          @change=${(ev: Event) => change(list.map((x, j) => (j === i ? { ...x, entity_id: (ev.target as HTMLInputElement).value.trim() } : x)))} />
        <select @change=${(ev: Event) => change(list.map((x, j) => (j === i ? { ...x, area_id: (ev.target as HTMLSelectElement).value || null } : x)))}>
          <option value="" ?selected=${!e.area_id}>${T("entityRoom")}</option>
          ${this.areas.map((r) => html`<option value=${r.id} ?selected=${r.id === e.area_id}>${r.name}</option>`)}</select>
        <button class="plain" @click=${() => change(list.filter((_x, j) => j !== i))}>${T("remove")}</button></div>`)}
      <button class="plain" @click=${() => change([...list, { entity_id: "", area_id: null }])}>+ ${T("addHint")}</button>`;
  }

  private setShared(list: SharedActivity[]) {
    this.shared = list;
    this.dispatchEvent(new CustomEvent("shared-changed", { detail: list }));
  }

  private sharedBlock() {
    const T = this.tr, list = this.shared;
    const people = this.cat!.users.filter((u) => u.person || list.some((a) => a.user_ids.includes(u.id)));
    const owners = this.cat!.users.filter((u) => u.person || list.some((a) => a.owner_id === u.id));
    const patch = (id: string, p: Partial<SharedActivity>) => this.setShared(list.map((a) => (a.id === id ? { ...a, ...p } : a)));
    return html`<h2>${T("shared")}</h2><p class="hint">${T("sharedHint")}</p>
      ${list.map((a) => html`<div class="card shared">${this.activityForm(a, (p) => patch(a.id, p), () => this.setShared(list.filter((x) => x.id !== a.id)),
        html`<div class="row"><label>${T("sharedOwner")} <select class="owner" @change=${(e: Event) => patch(a.id, { owner_id: (e.target as HTMLSelectElement).value || null })}>
            <option value="" ?selected=${!a.owner_id}>${T("sharedNoOwner")}</option>
            ${owners.map((u) => html`<option value=${u.id} ?selected=${u.id === a.owner_id}>${u.name}</option>`)}</select></label>
          <span class="hint">${T("sharedOwnerHint")}</span></div><div class="row"><span>${T("sharedPeople")}</span>${people.map((u) => html`<label><input type="checkbox" value=${u.id} .checked=${a.user_ids.includes(u.id)}
          @change=${(e: Event) => patch(a.id, { user_ids: (e.target as HTMLInputElement).checked ? [...a.user_ids, u.id] : a.user_ids.filter((x) => x !== u.id) })} /> ${u.name}</label>`)}</div>`)}</div>`)}
      <button class="plain" @click=${() => this.setShared([...list, { id: uid(), name: "", entity_id: null, op: "is_not", values: [], area_id: null, confirm_entity: null,
        confirm_values: [], priority: "always", user_ids: [] }])}>+ ${T("addShared")}</button>`;
  }

  private checkBlock() {
    const T = this.tr, c = { ...NO_CHECK, ...(this.check ?? {}) };
    const set = (p: Partial<PresenceCheck>) => {
      this.check = { ...c, ...p };
      this.dispatchEvent(new CustomEvent("check-changed", { detail: this.check }));
    };
    const num = (k: "hold_seconds" | "empty_minutes", min: number, max: number) => html`<input type="number" min=${min} max=${max} data-k=${k} .value=${String(c[k])}
      @change=${(e: Event) => { const v = parseInt((e.target as HTMLInputElement).value, 10); set({ [k]: Number.isNaN(v) ? NO_CHECK[k] : v }); }} />`;
    return html`<h2>${T("check")}</h2><p class="hint">${T("checkHint")}</p><div class="card check">
      <div class="row"><label><input type="checkbox" .checked=${c.enabled} @change=${(e: Event) => set({ enabled: (e.target as HTMLInputElement).checked })} /> ${T("checkOn")}</label></div>
      ${c.enabled ? html`
        <div class="row"><label><input type="radio" name="check-src" .checked=${c.source === "manual"} @change=${() => set({ source: "manual" })} /> ${T("checkManual")}</label></div>
        ${c.source === "manual" ? this.entityRooms(c.entities, (entities) => set({ entities })) : nothing}
        <div class="row"><label><input type="radio" name="check-src" .checked=${c.source === "home_structure"} ?disabled=${!this.cat!.home_structure}
          @change=${() => set({ source: "home_structure" })} /> ${T("checkHs")}</label></div>
        <div class="row"><label>${T("checkHold")} ${num("hold_seconds", 0, 600)}</label></div>
        <div class="row"><label>${T("checkEmpty")} ${num("empty_minutes", 1, 1440)}</label></div>` : nothing}</div>`;
  }

  private hintsBlock(user: string) {
    const T = this.tr, s = this.settings(user), h = s.hints;
    const setH = (patch: Partial<LocationSettings["hints"]>) => this.set(user, { hints: { ...h, ...patch } });
    return html`<h3>${T("hints")}</h3><p class="hint">${T("hintsHint")}</p>
      <div class="row"><label><input type="checkbox" .checked=${h.enabled} @change=${(e: Event) => setH({ enabled: (e.target as HTMLInputElement).checked })} /> ${T("hintsOn")}</label></div>
      ${h.enabled ? html`
        <div class="row"><label><input type="radio" name=${"hs-" + user} .checked=${h.source === "home_structure"} ?disabled=${!this.cat!.home_structure}
            @change=${() => setH({ source: "home_structure" })} /> ${T("hintsFromHs")}</label>
          ${h.source === "home_structure" ? html`<span class="hint">${(() => {
            const rooms = this.cat!.users.find((x) => x.id === user)?.private_rooms ?? [];
            return rooms.length ? rooms.map((r) => this.areas.find((a) => a.id === r)?.name ?? r).join(", ") : T("hintsNoRoom");
          })()}</span>` : nothing}</div>
        <div class="row"><label><input type="radio" name=${"hs-" + user} .checked=${h.source === "manual"} @change=${() => setH({ source: "manual" })} /> ${T("hintsManual")}</label></div>
        ${h.source === "manual" ? this.entityRooms(h.entities, (entities) => setH({ entities })) : nothing}
        <div class="row"><label>${T("hintsMinutes")} <input type="number" min="1" max="1440" .value=${String(h.minutes)}
          @change=${(e: Event) => setH({ minutes: Number((e.target as HTMLInputElement).value) || 30 })} /></label></div>` : nothing}`;
  }

  private activity(user: string, a: Activity) {
    return this.activityForm(a, (p) => this.setActivity(user, a.id, p), () => this.set(user, { activities: this.settings(user).activities.filter((x) => x.id !== a.id) }));
  }

  private activityForm(a: Activity, change: (p: Partial<Activity>) => void, remove: () => void, extra: unknown = nothing) {
    const T = this.tr;
    const input = (e: Event) => (e.target as HTMLInputElement).value;
    return html`<div class="device">${extra}
      <div class="row"><label>${T("activityName")} <input type="text" .value=${a.name} @input=${(e: Event) => change({ name: input(e) })} /></label>
        <button class="plain" @click=${remove}>${T("remove")}</button></div>
      <div class="row"><label>${T("activityEntity")} <input type="text" list="laa-entities" placeholder=${T("entityPick")} .value=${a.entity_id ?? ""}
          @change=${(e: Event) => change({ entity_id: input(e).trim() || null })} /></label>
        <span class="hint">${a.entity_id ? this.hass.states[a.entity_id]?.state ?? "" : ""}</span></div>
      <div class="row"><select @change=${(e: Event) => change({ op: (e.target as HTMLSelectElement).value as Activity["op"] })}>
          <option value="is" ?selected=${a.op === "is"}>${T("opIs")}</option><option value="is_not" ?selected=${a.op === "is_not"}>${T("opIsNot")}</option></select>
        <input type="text" placeholder=${T("activityValues")} .value=${a.values.join(", ")} @change=${(e: Event) => change({ values: this.csv(input(e)) })} /></div>
      <div class="row"><label>${T("activityRoom")} <select @change=${(e: Event) => change({ area_id: (e.target as HTMLSelectElement).value || null })}>
          <option value="" ?selected=${!a.area_id}>${T("entityRoom")}</option>
          ${this.areas.map((r) => html`<option value=${r.id} ?selected=${r.id === a.area_id}>${r.name}</option>`)}</select></label></div>
      <div class="row"><label>${T("activityPriority")} <select class="priority" @change=${(e: Event) => change({ priority: (e.target as HTMLSelectElement).value as Activity["priority"] })}>
          <option value="always" ?selected=${(a.priority ?? "always") === "always"}>${T("priorityAlways")}</option>
          <option value="until_move" ?selected=${a.priority === "until_move"}>${T("priorityUntilMove")}</option></select></label></div>
      <div class="row"><label>${T("confirmEntity")} <input type="text" list="laa-entities" placeholder=${T("entityPick")} .value=${a.confirm_entity ?? ""}
          @change=${(e: Event) => change({ confirm_entity: input(e).trim() || null })} /></label>
        ${a.confirm_entity ? html`<input type="text" placeholder=${T("confirmValues")} .value=${a.confirm_values.join(", ")}
          @change=${(e: Event) => change({ confirm_values: this.csv(input(e)) })} />` : nothing}</div>
      <div class="row"><label>${T("outage")} <input type="number" class="outage" min="0" max="3600" .value=${String(a.outage_seconds ?? 120)}
        @change=${(e: Event) => { const v = parseInt(input(e), 10); change({ outage_seconds: Number.isNaN(v) ? 120 : v }); }} /></label></div>
    </div>`;
  }
  private set(user: string, patch: Partial<LocationSettings>) {
    this.locations = { ...this.locations, [user]: { ...this.settings(user), ...patch } };
    this.dispatchEvent(new CustomEvent("locations-changed", { detail: this.locations }));
  }
  private setDevice(user: string, id: string, patch: Partial<Device>) {
    this.set(user, { devices: this.settings(user).devices.map((d) => (d.id === id ? { ...d, ...patch } : d)) });
  }
  private propose(user: string) {
    const u = this.cat!.users.find((x) => x.id === user)!;
    if (!u.proposal.devices.length) { this.note = { ...this.note, [user]: this.tr("proposeNone") }; return; }
    this.note = { ...this.note, [user]: "" };
    this.set(user, { ...u.proposal, mode: "calculated", devices: u.proposal.devices.map((d) => ({ ...d, id: uid() })) });
  }

  private label(p: Pick) { return p.device && p.device !== p.name ? `${p.device} – ${p.name}` : p.name; }
  private select(items: Pick[], value: string | null, onChange: (v: string | null) => void, emptyLabel: string) {
    const known = items.some((i) => i.entity_id === value);
    return html`<select @change=${(e: Event) => onChange((e.target as HTMLSelectElement).value || null)}>
      <option value="" ?selected=${!value}>${emptyLabel}</option>
      ${value && !known ? html`<option value=${value} selected>${value}</option>` : nothing}
      ${items.map((i) => html`<option value=${i.entity_id} ?selected=${i.entity_id === value}>${this.label(i)}</option>`)}</select>`;
  }

  liveText(l?: Location) {
    if (!l) return "";
    const T = this.tr;
    let s = l.state === "home" ? T("stHome") : l.state === "away" ? T("stAway") : T("stUnknown");
    if (l.state === "home") s += ` · ${l.area_name ? `${T("inRoom")} ${l.area_name}${l.assumed_room ? ` (${T("assumed")})` : ""}${l.hint ? ` (${T("hint")})` : ""}${l.probable ? ` (${T("probable")})` : ""}${l.to_check ? ` (${T("toCheck")})` : ""}` : T("roomUnknown")}`;
    if (l.state === "away" && l.zone) s += ` · ${l.zone}`;
    if (l.source) s += ` · ${T("from")} ${l.source}`;
    if (l.since) s += ` · ${T("since")} ${new Date(l.since).toLocaleTimeString(this.hass?.language, { hour: "2-digit", minute: "2-digit" })}`;
    return s;
  }

  private device(user: string, d: Device) {
    const c = this.cat!, T = this.tr;
    const mine = new Set(this.hass.states[c.users.find((u) => u.id === user)?.person ?? ""]?.attributes?.device_trackers ?? []);
    const trackers = [...c.trackers.filter((x) => mine.has(x.entity_id)), ...c.trackers.filter((x) => !mine.has(x.entity_id))].filter((x) => !d.trackers.includes(x.entity_id));
    const s = this.settings(user);
    return html`<div class="device">
      <div class="row"><label>${T("deviceName")} <input type="text" .value=${d.name} @input=${(e: Event) => this.setDevice(user, d.id, { name: (e.target as HTMLInputElement).value })} /></label>
        <button class="plain" @click=${() => this.set(user, { devices: s.devices.filter((x) => x.id !== d.id) })}>${T("remove")}</button></div>
      <div class="row"><label>${T("roomSource")} ${this.select(c.room_sources, d.room_entity, (v) => this.setDevice(user, d.id, { room_entity: v }), T("none"))}</label></div>
      <div class="row"><span>${T("trackers")}</span>
        ${d.trackers.map((tr) => html`<span class="chip">${this.label(c.trackers.find((x) => x.entity_id === tr) ?? { entity_id: tr, name: tr, device: null, platform: null })}
          <button class="x" title=${T("remove")} @click=${() => this.setDevice(user, d.id, { trackers: d.trackers.filter((x) => x !== tr) })}>×</button></span>`)}
        ${this.select(trackers, null, (v) => v && this.setDevice(user, d.id, { trackers: [...d.trackers, v] }), "+ " + T("addTracker"))}</div>
      ${s.ignore_charging ? html`<div class="row"><label>${T("chargingEntity")} ${this.select(c.charging, d.charging_entity, (v) => this.setDevice(user, d.id, { charging_entity: v }), T("none"))}</label></div>` : nothing}
    </div>`;
  }

  private user(u: LocationCatalog["users"][number]) {
    const s = this.settings(u.id), T = this.tr, c = this.cat!;
    return html`<div class="card">
      <div class="row"><b>${u.name}</b><span class="hint">${T("liveState")} : ${this.liveText(this.live[u.id])}</span></div>
      ${!u.person ? html`<p class="hint">${T("noPerson")}</p>` : nothing}
      <div class="row"><label>${T("mode")} <select @change=${(e: Event) => this.set(u.id, { mode: (e.target as HTMLSelectElement).value as LocationSettings["mode"] })}>
        <option value="none" ?selected=${s.mode === "none"}>${T("modeNone")}</option>
        <option value="calculated" ?selected=${s.mode === "calculated"}>${T("modeCalc")}</option>
        <option value="entity" ?selected=${s.mode === "entity"}>${T("modeEntity")}</option></select></label></div>
      ${s.mode === "calculated" ? html`
        <div class="row">${u.person ? html`<button class="plain" @click=${() => this.propose(u.id)}>${T("propose")}</button>` : nothing}
          <span class="hint">${this.note[u.id] ?? ""}</span></div>
        <h3>${T("devices")}</h3><p class="hint">${T("roomSourceHint")} ${T("trackersHint")}</p>
        ${s.devices.map((d) => this.device(u.id, d))}
        <button class="plain" @click=${() => this.set(u.id, { devices: [...s.devices, { id: uid(), name: "", room_entity: null, trackers: [], charging_entity: null }] })}>+ ${T("addDevice")}</button>
        <div class="row"><label>${T("stable")} <input type="number" min="0" max="600" .value=${String(s.stable_seconds)}
          @change=${(e: Event) => this.set(u.id, { stable_seconds: Number((e.target as HTMLInputElement).value) || 0 })} /></label></div>
        <div class="row"><label>${T("stale")} <input type="number" class="stale" min="0" max="168" .value=${String(s.stale_hours ?? 0)}
          @change=${(e: Event) => this.set(u.id, { stale_hours: Number((e.target as HTMLInputElement).value) || 0 })} /></label>
          <span class="hint">${T("staleHint")}</span></div>
        <div class="row"><label><input type="checkbox" .checked=${s.ignore_charging} @change=${(e: Event) => this.set(u.id, { ignore_charging: (e.target as HTMLInputElement).checked })} /> ${T("ignoreCharging")}</label></div>` : nothing}
      ${s.mode === "entity" ? html`<div class="row"><label>${this.select(c.entity_sources, s.entity_id, (v) => this.set(u.id, { entity_id: v }), T("entityNone"))}</label>
        <span class="hint">${T("entityHint")}</span></div>` : nothing}
      <h3>${T("activities")}</h3><p class="hint">${T("activitiesHint")}</p>
      ${s.activities.map((a) => this.activity(u.id, a))}
      <button class="plain" @click=${() => this.set(u.id, { activities: [...s.activities, { id: uid(), name: "", entity_id: null, op: "is_not", values: [],
        area_id: null, confirm_entity: null, confirm_values: [], priority: "always" }] })}>+ ${T("addActivity")}</button>
      ${this.hintsBlock(u.id)}
      ${c.home_structure ? html`<div class="row"><label><input type="checkbox" .checked=${s.use_usual_rooms} @change=${(e: Event) => this.set(u.id, { use_usual_rooms: (e.target as HTMLInputElement).checked })} /> ${T("useUsual")}</label></div>` : nothing}
    </div>`;
  }

  private previewNow() {
    this.unsubPreview?.then((u) => u()).catch(() => undefined);
    this.unsubPreview = undefined;
    this.preview = undefined;
    if (!this.previewUser) return;
    const msg: Record<string, unknown> = { type: "laa_dashboard/subscribe_now", as_user: this.previewUser };
    if (this.sim === "__away__") msg.simulate = { state: "away" };
    else if (this.sim) msg.simulate = { state: "home", area_id: this.sim };
    this.unsubPreview = this.hass.connection.subscribeMessage((n: Now) => (this.preview = n), msg);
  }

  private renderPreview(n: Now) {
    const st = this.hass.states, on = (e: Now["entities"][number]) => isActive(e.domain, st[e.entity_id]?.state);
    const name = (id: string) => st[id]?.attributes?.friendly_name ?? id;
    const list = (es: Now["entities"]) => html`<ul>${es.map((e) => html`<li>${name(e.entity_id)}</li>`)}</ul>`;
    const T = this.tr;
    if (!n.location) return html`<p class="hint">${T("noAccess")}</p>`;
    if (n.location.state === "home" && n.room) {
      const here = n.entities.filter((e) => e.area_id === n.room!.id);
      return html`<p>${this.liveText(n.location)}</p><b>${T("activeHere")}</b>${list(here.filter(on))}<b>${T("alsoHere")}</b>${list(here.filter((e) => !on(e)))}`;
    }
    return html`<p>${this.liveText(n.location)}</p><b>${T("stillOn")}</b>${list(n.entities.filter(on))}`;
  }

  render() {
    if (!this.cat) return nothing;
    const T = this.tr;
    const people = this.cat.users.filter((u) => u.person), others = this.cat.users.filter((u) => !u.person);
    return html`<datalist id="laa-entities">${this.cat.entities.map((e) => html`<option value=${e.entity_id}>${e.name}</option>`)}</datalist>
      <p class="hint">${T("locIntro")}</p><p class="hint">${this.cat.home_structure ? T("hsOn") : T("hsOff")}</p>
      ${people.map((u) => this.user(u))}
      ${others.length ? html`<details ?open=${others.some((u) => this.settings(u.id).mode !== "none")}>
        <summary>${T("otherAccounts")} (${others.length})</summary><p class="hint">${T("otherAccountsHint")}</p>
        ${others.map((u) => this.user(u))}</details>` : nothing}
      ${this.sharedBlock()}${this.checkBlock()}
      <h2>${T("previewNow")}</h2>
      <div class="row"><select @change=${(e: Event) => { this.previewUser = (e.target as HTMLSelectElement).value; this.previewNow(); }}>
          <option value="">${T("chooseUser")}</option>${this.cat.users.map((u) => html`<option value=${u.id} ?selected=${u.id === this.previewUser}>${u.name}</option>`)}</select>
        <label>${T("simulate")} <select @change=${(e: Event) => { this.sim = (e.target as HTMLSelectElement).value; this.previewNow(); }}>
          <option value="">${T("simReal")}</option><option value="__away__">${T("simAway")}</option>
          ${this.areas.map((a) => html`<option value=${a.id} ?selected=${a.id === this.sim}>${T("stHome")} · ${a.name}</option>`)}</select></label></div>
      ${this.preview ? html`<div class="card">${this.renderPreview(this.preview)}</div>` : nothing}`;
  }

  static styles = css`
    :host { display: block } h2 { font-size: 1.1em; margin: 20px 0 8px } h3 { font-size: 1em; margin: 12px 0 4px }
    .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 6px 0 } label { display: inline-flex; gap: 6px; align-items: center; flex-wrap: wrap }
    .card { background: var(--card-background-color); border-radius: 12px; padding: 12px 16px; margin: 8px 0; border: 1px solid var(--divider-color) }
    .device { border-left: 3px solid var(--divider-color); padding: 4px 0 4px 12px; margin: 8px 0 }
    .hint { color: var(--secondary-text-color); font-size: .9em } select { max-width: 100% }
    button { padding: 6px 12px; border-radius: 8px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-text-color); cursor: pointer }
    .chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 4px 2px 10px; border-radius: 12px; border: 1px solid var(--divider-color) }
    .chip .x { border: none; padding: 0 6px; font-size: 1.1em }
    input[type=text], input[type=number], select { padding: 6px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: inherit }
    ul { margin: 4px 0 8px 18px; padding: 0 } details { margin: 12px 0 } summary { cursor: pointer; padding: 6px 0 }
  `;
}
if (!customElements.get("laa-location-tab")) customElements.define("laa-location-tab", LaaLocationTab);

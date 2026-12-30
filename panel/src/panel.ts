// Administrators' panel: profiles, "view as" preview, dashboard creation; location of each person (tab of its own).
import { LitElement, html, css, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import type { Catalog, Config, Profile, Tab, View } from "./types";
import { t, type Key } from "./i18n";
import "./location-tab";

const uid = () => Math.random().toString(36).slice(2, 10);

class LaaPanel extends LitElement {
  @property({ attribute: false }) hass: any;
  @state() private cfg?: Config;
  @state() private cat?: Catalog;
  @state() private sel = "";
  @state() private previewAs = "";
  @state() private preview?: View;
  @state() private msg = "";
  @state() private dashboards: { url_path: string; title: string }[] = [];
  @state() private viewsOf: Record<string, { ref: string; title: string }[]> = {};
  @state() private tab: "profiles" | "location" = "profiles";
  private tr = (k: Key) => t(this.hass?.language, k);

  static styles = css`
    :host { display: block; padding: 16px; max-width: 1100px; margin: 0 auto; color: var(--primary-text-color); }
    h1 { font-weight: 400 } h2 { font-size: 1.1em; margin: 20px 0 8px } .row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 6px 0 }
    .card { background: var(--card-background-color); border-radius: 12px; padding: 12px 16px; margin: 8px 0; box-shadow: var(--ha-card-box-shadow, none); border: 1px solid var(--divider-color) }
    .checks { display: flex; flex-wrap: wrap; gap: 4px 16px; max-height: 220px; overflow: auto } label { display: inline-flex; gap: 6px; align-items: center }
    button { padding: 8px 14px; border-radius: 8px; border: 1px solid var(--divider-color); background: var(--primary-color); color: var(--text-primary-color, #fff); cursor: pointer }
    button.plain { background: transparent; color: var(--primary-text-color) } .hint { color: var(--secondary-text-color); font-size: .9em }
    input[type=text], select, textarea { padding: 6px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: inherit }
    textarea { width: 100%; min-height: 56px; box-sizing: border-box } .tabs button { margin-right: 4px } .tabs button.on { outline: 2px solid var(--primary-color) }
    ul { margin: 4px 0 8px 18px; padding: 0 } .tabs.main { margin-bottom: 12px }
  `;

  async firstUpdated() {
    this.cat = await this.hass.callWS({ type: "laa_dashboard/catalog" });
    this.cfg = await this.hass.callWS({ type: "laa_dashboard/get_config" });
    this.sel = this.cfg!.profiles[0]?.id ?? "";
    try {
      const list: any[] = await this.hass.callWS({ type: "lovelace/dashboards/list" });
      this.dashboards = list.filter((d) => d.mode === "storage" || d.mode === undefined).map((d) => ({ url_path: d.url_path, title: d.title || d.url_path }));
    } catch { this.dashboards = []; }
    for (const tb of this.cfg!.tabs ?? []) if (tb.source === "view") this.loadViews(tb.dashboard);
  }

  /** The views of a dashboard, to choose one in an added tab (a dashboard built by a strategy has none to copy). */
  private async loadViews(dashboard: string) {
    if (dashboard in this.viewsOf) return;
    this.viewsOf = { ...this.viewsOf, [dashboard]: [] };
    try {
      const cfg: any = await this.hass.callWS({ type: "lovelace/config", ...(dashboard ? { url_path: dashboard } : {}) });
      const views = (cfg?.views ?? []).map((v: any, i: number) => ({ ref: v.path || String(i), title: v.title || v.path || `#${i + 1}` }));
      this.viewsOf = { ...this.viewsOf, [dashboard]: views };
    } catch { /* no stored config: nothing to offer */ }
  }

  private setTab(i: number, patch: Partial<Tab>) {
    const list = [...(this.cfg!.tabs ?? [])];
    list[i] = { ...list[i], ...patch };
    this.cfg = { ...this.cfg!, tabs: list };
  }

  private renderTabs(T: (k: Key) => string) {
    const list = this.cfg!.tabs ?? [];
    const add = () => this.cfg = { ...this.cfg!, tabs: [...list, { id: `tab${Date.now().toString(36)}`, title: "", icon: "", source: "view", dashboard: "",
      view: "", entities: [], profiles: [] }] };
    return html`<h2>${T("tabsTitle")}</h2><p class="hint">${T("tabsHint")}</p>
      ${list.map((tb, i) => html`<div class="card tab-edit">
        <div class="row"><label>${T("tabTitle")} <input type="text" .value=${tb.title} @input=${(e: Event) => this.setTab(i, { title: (e.target as HTMLInputElement).value })} /></label>
          <label>${T("tabIcon")} <input type="text" placeholder="mdi:mosque" .value=${tb.icon} @input=${(e: Event) => this.setTab(i, { icon: (e.target as HTMLInputElement).value })} /></label>
          <button class="plain" @click=${() => (this.cfg = { ...this.cfg!, tabs: list.filter((_, j) => j !== i) })}>${T("remove")}</button></div>
        ${(["view", "entities"] as const).map((s) => html`<label><input type="radio" name=${`src-${tb.id}`} .checked=${tb.source === s}
          @change=${() => this.setTab(i, { source: s })} /> ${T(s === "view" ? "tabFromView" : "tabFromEntities")}</label> `)}
        ${tb.source === "view" ? html`<div class="row">
            <label>${T("tabDashboard")} <select @change=${(e: Event) => { const d = (e.target as HTMLSelectElement).value; this.setTab(i, { dashboard: d, view: "" }); this.loadViews(d); }}>
              <option value="" ?selected=${!tb.dashboard}>${T("defaultDashboard")}</option>
              ${this.dashboards.map((d) => html`<option value=${d.url_path} ?selected=${d.url_path === tb.dashboard}>${d.title}</option>`)}</select></label>
            <label>${T("tabView")} <select @change=${(e: Event) => this.setTab(i, { view: (e.target as HTMLSelectElement).value })}>
              <option value="" ?selected=${!tb.view}>—</option>
              ${(this.viewsOf[tb.dashboard] ?? []).map((v) => html`<option value=${v.ref} ?selected=${v.ref === tb.view}>${v.title}</option>`)}</select></label></div>`
          : html`<label>${T("tabEntities")}<textarea .value=${tb.entities.join("\n")} @change=${(e: Event) => this.setTab(i, { entities: this.lines((e.target as HTMLTextAreaElement).value) })}></textarea></label>`}
        <h4>${T("tabSeenBy")}</h4>
        ${this.checks(this.cfg!.profiles.map((p) => ({ id: p.id, name: p.name })), tb.profiles, (id, on) => this.setTab(i, { profiles: this.toggle(tb.profiles, id, on) }))}
      </div>`)}
      <button @click=${add}>+ ${T("addTab")}</button>`;
  }

  private get profile(): Profile | undefined { return this.cfg?.profiles.find((p) => p.id === this.sel); }
  private edit(patch: Partial<Profile>) {
    this.cfg = { ...this.cfg!, profiles: this.cfg!.profiles.map((p) => (p.id === this.sel ? { ...p, ...patch } : p)) };
  }
  private toggle(list: string[], v: string, on: boolean) { return on ? [...new Set([...list, v])] : list.filter((x) => x !== v); }
  private lines(s: string) { return s.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean); }

  private addProfile() {
    const p: Profile = { id: uid(), name: this.tr("profiles") + " " + ((this.cfg!.profiles.length) + 1), user_ids: [], rooms_mode: "all", rooms: [], domains_mode: "all", domains: [],
      deny_domains: ["camera"], deny_entities: [], allow_entities: [] };
    this.cfg = { ...this.cfg!, profiles: [...this.cfg!.profiles, p] };
    this.sel = p.id;
  }
  private removeProfile() {
    const profiles = this.cfg!.profiles.filter((p) => p.id !== this.sel);
    this.cfg = { ...this.cfg!, profiles, default_profile_id: this.cfg!.default_profile_id === this.sel ? null : this.cfg!.default_profile_id };
    this.sel = profiles[0]?.id ?? "";
  }
  private async save() {
    this.cfg = await this.hass.callWS({ type: "laa_dashboard/save_config", ...this.cfg });
    this.msg = this.tr("saved");
    setTimeout(() => (this.msg = ""), 2500);
    if (this.previewAs) await this.loadPreview(this.previewAs);
  }
  private async loadPreview(as: string) {
    this.previewAs = as;
    this.preview = as ? await this.hass.callWS({ type: "laa_dashboard/view", ...(as === "__admin__" ? {} : { as_profile: as }) }) : undefined;
  }
  private async createDashboard() {
    const path = this.cfg!.dashboard_path.trim().replace(/^\/+|\/+$/g, "");
    if (!path.includes("-")) { this.msg = this.tr("dashboardNeedsHyphen"); return; }      // Home Assistant refuses a new dashboard address without one
    try {
      const existing: any[] = await this.hass.callWS({ type: "lovelace/dashboards/list" });
      if (existing.some((d) => d.url_path === path)) { this.msg = this.tr("dashboardExists"); return; }
      await this.hass.callWS({ type: "lovelace/dashboards/create", url_path: path, mode: "storage", title: this.tr("dashboardTitle"), icon: "mdi:home", show_in_sidebar: true, require_admin: false });
      await this.hass.callWS({ type: "lovelace/config/save", url_path: path, config: { strategy: { type: "custom:laa-dashboard" } } });
      this.msg = this.tr("dashboardCreated");
    } catch (err: any) {
      this.msg = `${this.tr("dashboardFailed")} ${err?.message ?? err?.code ?? ""}`.trim();
    }
  }

  private checks(items: { id: string; name: string }[], chosen: string[], onChange: (id: string, on: boolean) => void) {
    return html`<div class="checks">${items.map((i) => html`<label><input type="checkbox" .checked=${chosen.includes(i.id)}
      @change=${(e: Event) => onChange(i.id, (e.target as HTMLInputElement).checked)} />${i.name}</label>`)}</div>`;
  }

  render() {
    if (!this.cfg || !this.cat) return nothing;
    const T = this.tr, p = this.profile, c = this.cat;
    const rooms = [{ id: "__none__", name: T("noRoom") }, ...c.areas.map((a) => ({ id: a.id, name: a.name }))];
    const tabs = html`<h1>${T("title")}</h1>
      <div class="tabs main">${(["profiles", "location"] as const).map((k) => html`<button class="plain ${this.tab === k ? "on" : ""}"
        @click=${() => (this.tab = k)}>${T(k === "profiles" ? "tabProfiles" : "tabLocation")}</button>`)}</div>`;
    const saveRow = html`<div class="row"><button @click=${this.save}>${T("save")}</button><span class="hint">${this.msg}</span></div>`;
    if (this.tab === "location") {
      const areas = [...c.areas].sort((a, b) => a.name.localeCompare(b.name));
      return html`${tabs}<laa-location-tab .hass=${this.hass} .locations=${this.cfg.locations ?? {}} .areas=${areas}
        .shared=${this.cfg.shared_activities ?? []} .check=${this.cfg.presence_check}
        @shared-changed=${(e: CustomEvent) => (this.cfg = { ...this.cfg!, shared_activities: e.detail })}
        @check-changed=${(e: CustomEvent) => (this.cfg = { ...this.cfg!, presence_check: e.detail })}
        @locations-changed=${(e: CustomEvent) => (this.cfg = { ...this.cfg!, locations: e.detail })}></laa-location-tab>${saveRow}`;
    }
    return html`
      ${tabs}<p class="hint">${T("intro")}</p>
      <h2>${T("profiles")}</h2>
      <div class="tabs">${this.cfg.profiles.map((x) => html`<button class="plain ${x.id === this.sel ? "on" : ""}" @click=${() => (this.sel = x.id)}>${x.name}</button>`)}
        <button @click=${this.addProfile}>+ ${T("add")}</button></div>
      ${p ? html`<div class="card">
        <div class="row"><label>${T("name")} <input type="text" .value=${p.name} @input=${(e: Event) => this.edit({ name: (e.target as HTMLInputElement).value })} /></label>
          <button class="plain" @click=${this.removeProfile}>${T("remove")}</button></div>
        <h2>${T("users")}</h2>${this.checks(c.users.map((u) => ({ id: u.id, name: u.name + (u.is_admin ? ` (${T("administrator")})` : "") })), p.user_ids,
          (id, on) => this.edit({ user_ids: this.toggle(p.user_ids, id, on) }))}
        <h2>${T("rooms")}</h2>
        <select .value=${p.rooms_mode} @change=${(e: Event) => this.edit({ rooms_mode: (e.target as HTMLSelectElement).value as "all" | "selected" })}>
          <option value="all" ?selected=${p.rooms_mode === "all"}>${T("all")}</option><option value="selected" ?selected=${p.rooms_mode === "selected"}>${T("selected")}</option></select>
        ${p.rooms_mode === "selected" ? this.checks(rooms, p.rooms, (id, on) => this.edit({ rooms: this.toggle(p.rooms, id, on) })) : nothing}
        <h2>${T("domains")}</h2>
        <select .value=${p.domains_mode} @change=${(e: Event) => this.edit({ domains_mode: (e.target as HTMLSelectElement).value as "all" | "selected" })}>
          <option value="all" ?selected=${p.domains_mode === "all"}>${T("all")}</option><option value="selected" ?selected=${p.domains_mode === "selected"}>${T("selected")}</option></select>
        ${p.domains_mode === "selected" ? this.checks(c.domains.map((d) => ({ id: d, name: d })), p.domains, (id, on) => this.edit({ domains: this.toggle(p.domains, id, on) })) : nothing}
        <h2>${T("denyDomains")}</h2>${this.checks(c.domains.map((d) => ({ id: d, name: d })), p.deny_domains, (id, on) => this.edit({ deny_domains: this.toggle(p.deny_domains, id, on) }))}
        <p class="hint">${T("cameraNote")}</p>
        <h2>${T("securityTitle")}</h2>
        <select @change=${(e: Event) => this.edit({ security: (e.target as HTMLSelectElement).value as Profile["security"] })}>
          ${(["shown", "hidden"] as const).map((m) => html`<option value=${m} ?selected=${(p.security ?? "shown") === m}>${T(m === "shown" ? "secShown" : "peopleHidden")}</option>`)}</select>
        <h2>${T("peopleTitle")}</h2>
        <select @change=${(e: Event) => this.edit({ people: (e.target as HTMLSelectElement).value as Profile["people"] })}>
          ${(["room", "presence", "hidden"] as const).map((m) => html`<option value=${m} ?selected=${(p.people ?? "hidden") === m}>${T(m === "room" ? "peopleRoom" : m === "presence" ? "peoplePresence" : "peopleHidden")}</option>`)}</select>
        <h2>${T("elsewhereTitle")}</h2>
        <select @change=${(e: Event) => this.edit({ elsewhere: (e.target as HTMLSelectElement).value as Profile["elsewhere"] })}>
          ${(["always", "empty", "never"] as const).map((m) => html`<option value=${m} ?selected=${(p.elsewhere ?? "always") === m}>${T(m === "always" ? "elsewhereAlways" : m === "empty" ? "elsewhereEmpty" : "elsewhereNever")}</option>`)}</select>
        <h2>${T("denyEntities")}</h2><textarea .value=${p.deny_entities.join("\n")} @change=${(e: Event) => this.edit({ deny_entities: this.lines((e.target as HTMLTextAreaElement).value) })}></textarea>
        <h2>${T("allowEntities")}</h2><textarea .value=${p.allow_entities.join("\n")} @change=${(e: Event) => this.edit({ allow_entities: this.lines((e.target as HTMLTextAreaElement).value) })}></textarea>
      </div>` : nothing}
      <h2>${T("defaultProfile")}</h2>
      <select @change=${(e: Event) => (this.cfg = { ...this.cfg!, default_profile_id: (e.target as HTMLSelectElement).value || null })}>
        <option value="" ?selected=${!this.cfg.default_profile_id}>${T("noneDefault")}</option>
        ${this.cfg.profiles.map((x) => html`<option value=${x.id} ?selected=${x.id === this.cfg!.default_profile_id}>${x.name}</option>`)}</select>
      <h2>${T("dashboard")}</h2>
      <div class="row"><label>${T("dashboardPath")} <input type="text" .value=${this.cfg.dashboard_path} @input=${(e: Event) => (this.cfg = { ...this.cfg!, dashboard_path: (e.target as HTMLInputElement).value })} /></label>
        <button class="plain" @click=${this.createDashboard}>${T("createDashboard")}</button></div>
      ${this.renderTabs(T)}
      <h2>${T("essentialDomains")}</h2><p class="hint">${T("essentialHint")}</p>
      <div class="checks">${["light", "climate", "fan", "cover", "media_player", "humidifier", "vacuum", "lock", "valve", "water_heater", "lawn_mower", "switch"].map((d) => html`<label>
        <input type="checkbox" .checked=${(this.cfg!.essential_domains ?? ["climate", "cover", "fan", "humidifier", "light"]).includes(d)}
          @change=${(e: Event) => (this.cfg = { ...this.cfg!, essential_domains: this.toggle(this.cfg!.essential_domains ?? ["climate", "cover", "fan", "humidifier", "light"], d, (e.target as HTMLInputElement).checked) })} />
        ${this.hass?.localize?.(`component.${d}.title`) || d}</label>`)}</div>
      <h2>${T("attachedTitle")}</h2><p class="hint">${T("attachedHint")}</p>
      ${(["manual", "auto"] as const).map((m) => html`<div class="row"><label><input type="radio" name="attached" .checked=${(this.cfg!.attached_mode ?? "manual") === m}
        @change=${() => (this.cfg = { ...this.cfg!, attached_mode: m })} /> ${T(m === "manual" ? "attachedManual" : "attachedAuto")}</label></div>`)}
      ${(this.cfg.attached_mode ?? "manual") === "auto" ? html`<p class="hint">${T("attachedNeedsHs")}</p>` : nothing}
      <div class="row"><label><input type="checkbox" .checked=${this.cfg.count_walls ?? true}
        @change=${(e: Event) => (this.cfg = { ...this.cfg!, count_walls: (e.target as HTMLInputElement).checked })} /> ${T("countWalls")}</label></div>
      <p class="hint">${T("roomsHint")}</p>
      ${rooms.filter((r) => r.id !== "__none__").map((r) => {
        const others = rooms.filter((o) => o.id !== r.id && o.id !== "__none__");
        const att = this.cfg!.attached_rooms?.[r.id] ?? [], nb = this.cfg!.neighbours?.[r.id] ?? [];
        const set = (key: "attached_rooms" | "neighbours", id: string, on: boolean) => {
          const map = { ...(this.cfg![key] ?? {}) };
          const list = this.toggle(map[r.id] ?? [], id, on);
          if (list.length) map[r.id] = list.sort(); else delete map[r.id];
          this.cfg = { ...this.cfg!, [key]: map };
        };
        const names = (ids: string[]) => ids.map((i) => others.find((o) => o.id === i)?.name ?? i).join(", ");
        return html`<details class="room" data-room=${r.id}><summary><b>${r.name}</b>
            <span class="hint">${att.length ? ` · ${T("goWith")} : ${names(att)}` : ""}${nb.length ? ` · ${T("chosenNeighbours")} : ${names(nb)}` : ""}</span></summary>
          ${(this.cfg!.attached_mode ?? "manual") === "manual" ? html`<h4>${T("goWith")}</h4>
            ${this.checks(others, att, (id, on) => set("attached_rooms", id, on))}` : nothing}
          <h4>${T("chosenNeighbours")}</h4><p class="hint">${T("chosenNeighboursHint")}</p>
          ${this.checks(others, nb, (id, on) => set("neighbours", id, on))}</details>`;
      })}
      <div class="row"><label><input type="checkbox" .checked=${this.cfg.whole_house ?? false}
        @change=${(e: Event) => (this.cfg = { ...this.cfg!, whole_house: (e.target as HTMLInputElement).checked })} /> ${T("wholeHouse")}</label></div>
      <h2>${T("shownSwitches")}</h2>
      <div class="row"><label><input type="checkbox" .checked=${this.cfg.hide_switches ?? true}
        @change=${(e: Event) => (this.cfg = { ...this.cfg!, hide_switches: (e.target as HTMLInputElement).checked })} /> ${T("hideSwitches")}</label></div>
      <p class="hint">${T("hideSwitchesHint")}</p>
      ${(this.cfg.hide_switches ?? true) ? html`<div class="checks">${c.entities.filter((x) => x.domain === "switch").map((x) => html`<label><input type="checkbox"
          .checked=${(this.cfg!.shown_switches ?? []).includes(x.entity_id)}
          @change=${(e: Event) => (this.cfg = { ...this.cfg!, shown_switches: this.toggle(this.cfg!.shown_switches ?? [], x.entity_id, (e.target as HTMLInputElement).checked) })} />
          ${x.name} <span class="hint">${x.entity_id}</span></label>`)}</div>` : nothing}
      <h2>${T("measuresTitle")}</h2>
      ${(["home_structure", "all"] as const).map((m) => html`<div class="row"><label><input type="radio" name="measures" .checked=${(this.cfg!.measures_source ?? "home_structure") === m}
        @change=${() => (this.cfg = { ...this.cfg!, measures_source: m })} /> ${T(m === "home_structure" ? "measuresHs" : "measuresAll")}</label></div>`)}
      <h2>${T("securityHidden")}</h2><p class="hint">${T("securityHiddenHint")}</p>
      <textarea class="sec-hidden" .value=${(this.cfg.security_hidden ?? []).join("\n")} @change=${(e: Event) => (this.cfg = { ...this.cfg!, security_hidden: this.lines((e.target as HTMLTextAreaElement).value) })}></textarea>
      <h2>${T("nowHidden")}</h2><p class="hint">${T("nowHiddenHint")}</p>
      <textarea .value=${(this.cfg.now_hidden ?? []).join("\n")} @change=${(e: Event) => (this.cfg = { ...this.cfg!, now_hidden: this.lines((e.target as HTMLTextAreaElement).value) })}></textarea>
      <div class="row"><label><input type="checkbox" .checked=${this.cfg.redirect_non_admins} @change=${(e: Event) => (this.cfg = { ...this.cfg!, redirect_non_admins: (e.target as HTMLInputElement).checked })} /> ${T("redirect")}</label></div>
      <p class="hint">${T("redirectHint")}</p>
      ${saveRow}
      <h2>${T("preview")}</h2>
      <select @change=${(e: Event) => this.loadPreview((e.target as HTMLSelectElement).value)}>
        <option value="">${T("previewNone")}</option><option value="__admin__" ?selected=${this.previewAs === "__admin__"}>${T("previewAdmin")}</option>
        ${this.cfg.profiles.map((x) => html`<option value=${x.id} ?selected=${x.id === this.previewAs}>${x.name}</option>`)}</select>
      ${this.preview ? this.renderPreview(this.preview) : nothing}`;
  }

  private renderPreview(v: View) {
    const dom = (m: View["other"]) => Object.entries(m).map(([d, l]) => html`<li><b>${d}</b> (${l.length}): ${l.map((e) => e.name).join(", ")}</li>`);
    const empty = !v.floors.length && !Object.keys(v.other).length;
    return html`<div class="card">${empty ? html`<span class="hint">${this.tr("previewEmpty")}</span>` : nothing}
      ${v.floors.map((f) => html`<h3>${f.name ?? this.tr("noFloor")}</h3>${f.rooms.map((r) => html`<b>${r.name}</b><ul>${dom(r.entities)}</ul>`)}`)}
      ${Object.keys(v.other).length ? html`<h3>${this.tr("other")}</h3><ul>${dom(v.other)}</ul>` : nothing}</div>`;
  }
}
customElements.define("laa-dashboard-panel", LaaPanel);

// The live summary at the top of the "Security" tab: everything is closed, or what needs attention (read from the states, no request).
import { LitElement, html, css, nothing } from "lit";
import { property } from "lit/decorators.js";
import type { SecurityGroups } from "./types";
import { t, type Key } from "./i18n";

const LOCK_ATTENTION = new Set(["unlocked", "open", "opening", "unlocking", "jammed"]);

export interface Alert { entity_id: string; name: string; area: string; what: Key; level: "alert" | "warn" }

/** What needs attention, most serious first. */
export function attention(groups: SecurityGroups, states: Record<string, { state: string }>): Alert[] {
  const out: Alert[] = [];
  const st = (id: string) => states[id]?.state;
  for (const e of groups.detector ?? []) if (st(e.entity_id) === "on") out.push({ ...e, what: "secDetected", level: "alert" });
  for (const e of groups.alarm ?? []) {
    if (st(e.entity_id) === "triggered") out.push({ ...e, what: "secTriggered", level: "alert" });
    else if (st(e.entity_id) === "disarmed") out.push({ ...e, what: "secDisarmed", level: "warn" });
  }
  for (const e of groups.lock ?? []) {
    const s = st(e.entity_id) ?? "";
    if (LOCK_ATTENTION.has(s)) out.push({ ...e, what: s === "jammed" ? "secJammed" : "secUnlocked", level: s === "jammed" ? "alert" : "warn" });
  }
  for (const e of groups.opening ?? []) {
    const s = st(e.entity_id);
    if (s === "on" || s === "open" || s === "opening") out.push({ ...e, what: "secOpen", level: "warn" });
  }
  return out;
}

class LaaSecurityCard extends LitElement {
  @property({ attribute: false }) hass: any;
  private groups: SecurityGroups = {};
  setConfig(config: { groups?: SecurityGroups }) { this.groups = config?.groups ?? {}; }
  getCardSize() { return 2; }
  getGridOptions() { return { columns: "full" }; }
  private tr = (k: Key) => t(this.hass?.language, k);

  render() {
    if (!this.hass) return nothing;
    const list = attention(this.groups, this.hass.states);
    const more = (id: string) => this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: id }, bubbles: true, composed: true }));
    return html`<ha-card><div class="wrap ${list.length ? (list.some((a) => a.level === "alert") ? "alert" : "warn") : "ok"}">
      <ha-icon icon=${list.length ? "mdi:shield-alert" : "mdi:shield-check"}></ha-icon>
      ${!list.length ? html`<div class="big">${this.tr("secAllGood")}</div>` : html`<div class="list">
        ${list.map((a) => html`<button class="row ${a.level}" @click=${() => more(a.entity_id)}>
          <b>${a.name}</b>${a.area ? html` <span class="hint">· ${a.area}</span>` : nothing} — ${this.tr(a.what)}</button>`)}</div>`}
    </div></ha-card>`;
  }

  static styles = css`
    .wrap { display: flex; gap: 14px; align-items: center; padding: 16px }
    ha-icon { --mdc-icon-size: 40px; flex: none }
    .ok ha-icon { color: var(--success-color, #43a047) } .warn ha-icon { color: var(--warning-color, #ffa600) } .alert ha-icon { color: var(--error-color, #db4437) }
    .big { font-size: 1.2em; font-weight: 500 }
    .list { display: grid; gap: 4px; width: 100% }
    .row { all: unset; cursor: pointer; padding: 6px 8px; border-radius: 8px; background: var(--secondary-background-color) }
    .row.alert { border-inline-start: 4px solid var(--error-color, #db4437) } .row.warn { border-inline-start: 4px solid var(--warning-color, #ffa600) }
    .hint { color: var(--secondary-text-color) }
  `;
}

if (!customElements.get("laa-security-card")) customElements.define("laa-security-card", LaaSecurityCard);

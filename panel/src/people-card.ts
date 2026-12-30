// The live "Where is everyone" section. The server sends only what the viewer's profile allows (the rooms, or home and away only).
import { LitElement, html, css, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import type { People, PersonLine } from "./types";
import { t, type Key } from "./i18n";

export function when(iso: string | null | undefined, lang?: string, now = new Date()): string {
  if (!iso) return "";
  const d = new Date(iso);
  const time = d.toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === now.toDateString() ? time : `${d.toLocaleDateString(lang, { day: "numeric", month: "short" })} ${time}`;
}

class LaaPeopleCard extends LitElement {
  @property({ attribute: false }) hass: any;
  @state() private data?: People;
  private config: { as_profile?: string } = {};
  private unsub?: Promise<() => void>;

  setConfig(config: { as_profile?: string }) { this.config = config || {}; }
  getCardSize() { return 3; }
  getGridOptions() { return { columns: "full" }; }
  private tr = (k: Key) => t(this.hass?.language, k);

  connectedCallback() { super.connectedCallback(); this.subscribe(); }
  disconnectedCallback() {
    super.disconnectedCallback();
    this.unsub?.then((u) => u()).catch(() => undefined);
    this.unsub = undefined;
  }
  protected updated() { this.subscribe(); }
  private subscribe() {
    if (this.unsub || !this.hass?.connection || !this.isConnected) return;
    const msg: Record<string, unknown> = { type: "laa_dashboard/subscribe_people" };
    if (this.config.as_profile) msg.as_profile = this.config.as_profile;
    this.unsub = this.hass.connection.subscribeMessage((d: People) => (this.data = d), msg);
    this.unsub!.catch(() => { this.unsub = undefined; });
  }

  private where(p: PersonLine) {
    if (p.state === "home") {
      if (!p.area_name) return html`${this.tr("atHome")}${this.data?.level === "room" ? html` <span class="hint">(${this.tr("roomUnknown")})</span>` : nothing}`;
      const mark = p.probable ? this.tr("probable") : p.to_check ? this.tr("toCheck") : p.activity ? "" : p.hint ? this.tr("hinted") : p.assumed_room ? this.tr("assumed") : "";
      return html`<b>${p.area_name}</b>${mark ? html` <span class="hint">(${mark})</span>` : nothing}`;
    }
    if (p.state === "away") return p.zone ? html`<b>${p.zone}</b>` : html`${this.tr("away")}`;
    return html`<span class="hint">${this.tr("unknownWhere")}</span>`;
  }

  render() {
    const d = this.data;
    if (!d) return html`<ha-card><div class="wrap hint">…</div></ha-card>`;
    return html`<ha-card><div class="wrap">
      ${!d.people.length ? html`<p class="hint">${this.tr("nobody")}</p>` : nothing}
      ${d.people.map((p) => html`<div class="person ${p.state}">
        ${p.picture ? html`<img src=${p.picture} alt="" />` : html`<div class="avatar">${p.name.slice(0, 1)}</div>`}
        <div class="txt"><div class="name">${p.name}</div><div>${this.where(p)}</div>
          ${d.level === "room" && (p.since || p.source) ? html`<div class="hint">${p.since ? `${this.tr("since")} ${when(p.since, this.hass?.language)}` : ""}${p.since && p.source ? " · " : ""}${p.source ?? ""}</div>` : nothing}
        </div></div>`)}
    </div></ha-card>`;
  }

  static styles = css`
    .wrap { padding: 12px 16px 16px; display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 10px }
    .person { display: flex; gap: 12px; align-items: center; padding: 8px; border-radius: 12px; background: var(--secondary-background-color) }
    .person.away, .person.unknown { opacity: .75 }
    img, .avatar { width: 44px; height: 44px; border-radius: 50%; object-fit: cover; flex: none }
    .avatar { display: grid; place-items: center; background: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 600 }
    .person.home img, .person.home .avatar { box-shadow: 0 0 0 2px var(--success-color, #43a047) }
    .name { font-weight: 500 } .hint { color: var(--secondary-text-color); font-size: .9em }
  `;
}

if (!customElements.get("laa-people-card")) customElements.define("laa-people-card", LaaPeopleCard);
(window as any).customCards = (window as any).customCards || [];
if (!(window as any).customCards.some((c: any) => c.type === "laa-people-card"))
  (window as any).customCards.push({ type: "laa-people-card", name: "LAA Dashboard – Where is everyone", description: "Where each person of the home is" });

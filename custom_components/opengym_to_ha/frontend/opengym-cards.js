/*!
 * openGym Cards for Home Assistant
 * Lovelace cards for the openGym to HA integration:
 *   custom:opengym-muscle-recovery-card
 *   custom:opengym-weekly-volume-card
 *   custom:opengym-personal-records-card
 *   custom:opengym-activity-card
 *   custom:opengym-last-workout-card
 *   custom:opengym-muscle-map-card
 * Bundled with the openGym to HA integration: https://github.com/poudenes/OpenGym-To-HA
 */
const VERSION = "1.8.0";

/* ------------------------------------------------------------------ helpers */

const esc = (v) =>
  String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const titleCase = (s) =>
  String(s ?? "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());

const DAY = 86400000;

const daysAgo = (iso) => {
  if (!iso) return null;
  const t = new Date(iso);
  if (isNaN(t)) return null;
  const a = new Date(); a.setHours(0, 0, 0, 0);
  const b = new Date(t); b.setHours(0, 0, 0, 0);
  return Math.round((a - b) / DAY);
};

const relDay = (d) => (d == null ? "" : d <= 0 ? "Today" : d === 1 ? "Yesterday" : `${d} days ago`);

const fireMoreInfo = (node, entityId) => {
  if (!entityId) return;
  node.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }));
};

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/* Animated number count-up for hero values. */
const countUp = (root) => {
  root.querySelectorAll("[data-count]").forEach((el) => {
    const target = parseFloat(el.dataset.count);
    const decimals = parseInt(el.dataset.decimals || "0", 10);
    const locale = el.dataset.locale || undefined;
    const fmt = (n) => n.toLocaleString(locale, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
    if (!isFinite(target) || reducedMotion()) { el.textContent = fmt(target || 0); return; }
    const start = performance.now();
    const dur = 900;
    const step = (now) => {
      const p = Math.min(1, (now - start) / dur);
      const e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(target * e);
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
};

/* ------------------------------------------------------------- shared styles */

const BASE_CSS = `
  :host {
    --hc-accent: #a3e635;
    --hc-accent-2: color-mix(in srgb, #a3e635 80%, black);
    --hc-text: var(--primary-text-color, #F8F9FA);
    --hc-muted: var(--secondary-text-color, #ADB5BD);
    --hc-faint: color-mix(in srgb, var(--hc-muted) 70%, transparent);
    --hc-track: color-mix(in srgb, var(--hc-text) 8%, transparent);
    --hc-line: color-mix(in srgb, var(--hc-text) 7%, transparent);
    --hc-surface: color-mix(in srgb, var(--hc-text) 4%, transparent);
    --hc-overdue: #B388FF;
    --hc-soon: #FF5C6C;
    --hc-ready: #3DDC84;
    --hc-almost: #FFA94D;
    --hc-recovering: #FFD43B;
    display: block;
  }
  * { box-sizing: border-box; }
  ha-card {
    position: relative;
    overflow: hidden;
    padding: 20px;
    container-type: inline-size;
    color: var(--hc-text);
    background-image:
      radial-gradient(560px 340px at 100% 0%, color-mix(in srgb, var(--hc-accent) 14%, transparent), transparent 70%);
  }
  .head { display: flex; align-items: center; gap: 12px; margin-bottom: 18px; }
  .head-icon {
    width: 40px; height: 40px; flex-shrink: 0; border-radius: 12px;
    display: grid; place-items: center;
    color: var(--hc-accent);
    background: color-mix(in srgb, var(--hc-accent) 15%, transparent);
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--hc-accent) 25%, transparent);
    --mdc-icon-size: 22px;
  }
  .head-text { min-width: 0; flex: 1; }
  .title { font-size: 16px; font-weight: 650; letter-spacing: -.2px; line-height: 1.25; }
  .subtitle { font-size: 12px; color: var(--hc-muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .head-badge {
    flex-shrink: 0; font-size: 11px; font-weight: 600; padding: 4px 10px; border-radius: 999px;
    color: var(--hc-accent); background: color-mix(in srgb, var(--hc-accent) 12%, transparent);
  }
  .eyebrow { font-size: 11px; font-weight: 700; letter-spacing: .6px; text-transform: uppercase; color: var(--hc-muted); }
  .big { font-size: 34px; font-weight: 750; letter-spacing: -1px; line-height: 1.05; font-variant-numeric: tabular-nums; }
  .big small { font-size: 15px; font-weight: 600; color: var(--hc-muted); letter-spacing: 0; margin-left: 4px; }
  .stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
  .stat {
    padding: 10px 12px; border-radius: 12px; background: var(--hc-surface);
    box-shadow: inset 0 0 0 1px var(--hc-line); min-width: 0;
  }
  .stat .v { font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .stat .l { font-size: 11px; color: var(--hc-muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .section { display: flex; align-items: center; gap: 8px; margin: 18px 0 8px; }
  .dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; background: var(--c, var(--hc-accent)); box-shadow: 0 0 10px var(--c, var(--hc-accent)); }
  .section .label { font-size: 11px; font-weight: 700; letter-spacing: .6px; text-transform: uppercase; color: var(--ct, var(--hc-muted)); }
  [style*="--c:"] { --ct: color-mix(in srgb, var(--c) 78%, var(--hc-text)); }
  .section .count { font-size: 11px; color: var(--hc-muted); }
  .section .rule { flex: 1; height: 1px; background: var(--hc-line); }
  .track { display: block; position: relative; height: 8px; border-radius: 999px; background: var(--hc-track); overflow: hidden; }
  .fill {
    position: absolute; inset: 0 auto 0 0; border-radius: inherit;
    background: var(--c, var(--hc-accent));
    transform-origin: left center;
  }
  .animate .fill { animation: grow .8s cubic-bezier(.2,.8,.2,1) both; animation-delay: calc(var(--i, 0) * 35ms); }
  .animate .rise { animation: rise .5s ease-out both; animation-delay: calc(var(--i, 0) * 35ms); }
  @keyframes grow { from { transform: scaleX(0); } to { transform: scaleX(1); } }
  @keyframes rise { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
  @media (prefers-reduced-motion: reduce) { .animate .fill, .animate .rise { animation: none; } }
  .empty { padding: 24px 8px; text-align: center; color: var(--hc-muted); font-size: 13px; }
  .empty ha-icon { --mdc-icon-size: 32px; display: block; margin: 0 auto 8px; opacity: .6; }
  .warn { padding: 14px; border-radius: 12px; font-size: 13px; color: var(--hc-soon); background: color-mix(in srgb, var(--hc-soon) 10%, transparent); }
  .chip {
    display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border-radius: 999px;
    font-size: 12px; font-weight: 600; white-space: nowrap;
    color: var(--ct, var(--hc-text)); background: color-mix(in srgb, var(--c, var(--hc-text)) 13%, transparent);
    box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--c, var(--hc-text)) 22%, transparent);
  }
  .clickable { cursor: pointer; }
  button { font: inherit; color: inherit; background: none; border: 0; padding: 0; cursor: pointer; }
  button:focus-visible, .clickable:focus-visible { outline: 2px solid var(--hc-accent); outline-offset: 2px; border-radius: 8px; }
  @container (max-width: 300px) {
    ha-card { padding: 16px; }
    .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .stats .stat:nth-child(3) { grid-column: 1 / -1; }
    .big { font-size: 28px; }
  }
`;

/* -------------------------------------------------------------- base class */

class OpenGymBaseCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._sig = null;
    this._rendered = false;
  }

  static get defaults() { return {}; }

  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = { ...this.constructor.defaults, ...config };
    this._sig = null;
    this._update(true);
  }

  set hass(hass) {
    this._hass = hass;
    this._update(false);
  }

  get hass() { return this._hass; }

  /** Return a string that changes whenever the card needs to re-render. */
  _signature() { return ""; }

  _update(force) {
    if (!this._config || !this._hass) return;
    // The theme is part of the signature: the default accent differs between light and dark.
    const sig = this._signature() + (this._hass.themes?.darkMode === false ? "|light" : "|dark");
    if (!force && sig === this._sig) return;
    this._sig = sig;
    this._draw();
  }

  _draw() {
    // openGym's own accent: lime #a3e635 on dark, the darker #84cc16 on light themes.
    const accent = this._config.accent_color || (this._hass.themes?.darkMode === false ? "#84cc16" : "");
    const first = !this._rendered;
    this.shadowRoot.innerHTML = `
      <style>${BASE_CSS}${this.constructor.css || ""}
      ${accent ? `:host { --hc-accent: ${esc(accent)}; --hc-accent-2: color-mix(in srgb, ${esc(accent)} 80%, black); }` : ""}
      </style>
      <ha-card class="${first ? "animate" : ""}">${this._body()}</ha-card>`;
    this._bind();
    if (first) countUp(this.shadowRoot);
    else this.shadowRoot.querySelectorAll("[data-count]").forEach((el) => {
      const d = parseInt(el.dataset.decimals || "0", 10);
      el.textContent = parseFloat(el.dataset.count).toLocaleString(el.dataset.locale || undefined, { minimumFractionDigits: d, maximumFractionDigits: d });
    });
    this._rendered = true;
  }

  _bind() {}

  get _locale() { return this._hass?.locale?.language || this._hass?.language || undefined; }

  _num(n, decimals = 0) {
    return Number(n || 0).toLocaleString(this._locale, { maximumFractionDigits: decimals });
  }

  _header(icon, title, subtitle, badge) {
    if (this._config.show_header === false) return "";
    return `
      <div class="head">
        <div class="head-icon"><ha-icon icon="${esc(icon)}"></ha-icon></div>
        <div class="head-text">
          <div class="title">${esc(title)}</div>
          ${subtitle ? `<div class="subtitle">${subtitle}</div>` : ""}
        </div>
        ${badge ? `<div class="head-badge">${badge}</div>` : ""}
      </div>`;
  }

  _missing(entityId) {
    return `<div class="warn">Entity not found: <b>${esc(entityId)}</b>. Is the openGym integration installed?</div>`;
  }

  getCardSize() { return 6; }
  getGridOptions() { return { columns: 12, min_columns: 6, rows: "auto" }; }
}

/* ===================================================== MUSCLE RECOVERY CARD */

const RECOVERY_CATS = [
  { key: "overdue",    label: "Overdue",          color: "var(--hc-overdue)",    test: (d) => d > 5 },
  { key: "soon",       label: "Train soon",       color: "var(--hc-soon)",       test: (d) => d >= 4 && d <= 5 },
  { key: "ready",      label: "Ready to train",   color: "var(--hc-ready)",      test: (d) => d >= 2 && d <= 3 },
  { key: "almost",     label: "Almost recovered", color: "var(--hc-almost)",     test: (d) => d === 1 },
  { key: "recovering", label: "Recovering",       color: "var(--hc-recovering)", test: (d) => d <= 0 },
];

class OpenGymMuscleRecoveryCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      entity: "sensor.opengym_muscle_group_summary",
      title: "Muscle recovery",
      layout: "list",
      mode: "days",           // days = days since trained (Hevy style) | fatigue = openGym's fatigue, as the muscle map
      show_header: true,
      show_summary: true,
      show_suggestions: true,
      hide_muscles: [],
      // Fatigue mode: own colours, blended from ready through recovering to fatigued. Empty = the card's colours.
      fatigue_ready_color: "", fatigue_recovering_color: "", fatigue_fatigued_color: "",
    };
  }

  static getStubConfig() { return { entity: "sensor.opengym_muscle_group_summary" }; }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
        { name: "title", selector: { text: {} } },
        { name: "layout", selector: { select: { mode: "dropdown", options: [
          { value: "list", label: "List with bars" },
          { value: "grid", label: "Tile grid" },
        ] } } },
        { name: "mode", selector: { select: { mode: "dropdown", options: [
          { value: "days", label: "Days since trained" },
          { value: "fatigue", label: "Fatigue (as the muscle map)" },
        ] } } },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_summary", selector: { boolean: {} } },
          { name: "show_suggestions", selector: { boolean: {} } },
        ] },
        { type: "expandable", name: "", title: "Fatigue colours", schema: [
          { type: "grid", name: "", schema: [
            { name: "fatigue_ready_color", selector: { text: {} } },
            { name: "fatigue_recovering_color", selector: { text: {} } },
            { name: "fatigue_fatigued_color", selector: { text: {} } },
          ] },
        ] },
        { name: "accent_color", selector: { text: {} } },
      ],
      computeLabel: (s) => ({
        entity: "Muscle group summary sensor", title: "Title", layout: "Layout", mode: "Show",
        fatigue_ready_color: "Ready", fatigue_recovering_color: "Recovering", fatigue_fatigued_color: "Fatigued",
        show_header: "Show header", show_summary: "Show summary ring", show_suggestions: "Show 'train next'",
        accent_color: "Accent colour (CSS, optional, e.g. #4ECDC4 for the Hevy teal)",
      })[s.name],
    };
  }

  _signature() {
    const s = this._hass.states[this._config.entity];
    return s ? s.last_updated + s.last_changed + JSON.stringify(s.attributes.days_since_last)
      + (this._config.mode === "fatigue" ? JSON.stringify(s.attributes.muscle_fatigue || null) : "") : "missing";
  }

  _data() {
    const st = this._hass.states[this._config.entity];
    if (!st) return null;
    const a = st.attributes;
    const hide = new Set((this._config.hide_muscles || []).map((m) => String(m).toLowerCase()));
    const due = new Set(a.muscles_due || []);
    const muscles = Object.entries(a.days_since_last || {})
      .filter(([m]) => !hide.has(m))
      .map(([m, d]) => {
        const days = Math.max(0, Math.floor(Number(d) || 0));
        const cat = RECOVERY_CATS.find((c) => c.test(days)) || RECOVERY_CATS[4];
        const recovery = days >= 2 ? 100 : days === 1 ? 60 : 20;
        return { name: m, days, cat, recovery, due: due.has(m) };
      })
      .sort((x, y) => y.days - x.days || x.name.localeCompare(y.name));
    return { st, a, muscles };
  }

  /** openGym's fatigue (0..1) as one colour: ready up to 0.25, blending to recovering at 0.5 and to fatigued at 0.8. */
  _fatigueColor(f) {
    const c = this._config;
    const g = c.fatigue_ready_color || "var(--hc-ready)";
    const o = c.fatigue_recovering_color || "var(--hc-recovering)";
    const r = c.fatigue_fatigued_color || "var(--hc-soon)";
    const mix = (a, b, t) => (t <= 0 ? a : t >= 1 ? b : `color-mix(in oklch, ${b} ${Math.round(t * 100)}%, ${a})`);
    if (f <= 0.25) return g;
    if (f <= 0.5) return mix(g, o, (f - 0.25) / 0.25);
    return mix(o, r, (f - 0.5) / 0.3);
  }

  _timeLeft(h) {
    if (h == null || h <= 0) return "Ready";
    if (h < 1) return "< 1 h";
    if (h < 24) return `${Math.round(h)} h`;
    const d = h / 24;
    return `${this._num(d, d < 10 ? 1 : 0)} days`;
  }

  _fatigueData() {
    const st = this._hass.states[this._config.entity];
    if (!st) return null;
    const a = st.attributes;
    const hide = new Set((this._config.hide_muscles || []).map((m) => String(m).toLowerCase()));
    const fat = a.muscle_fatigue || {};
    const names = new Set([...Object.keys(a.days_since_last || {}), ...Object.keys(fat)]);
    const muscles = [...names].filter((m) => !hide.has(m)).map((m) => {
      const info = fat[m] || {};
      const f = Math.max(0, Math.min(1, Number(info.fatigue) || 0));
      const hours = info.status === "ready" || f < 0.25 ? 0 : Number(info.ready_in_hours) || 0;
      return { name: m, f, hours, ready: hours <= 0, color: this._fatigueColor(f), status: info.status || "ready" };
    }).sort((x, y) => x.hours - y.hours || x.f - y.f || x.name.localeCompare(y.name));
    return { a, muscles };
  }

  _fatigueBody(subtitle) {
    const c = this._config;
    const d = this._fatigueData();
    if (!d) return this._header("mdi:arm-flex", c.title) + this._missing(c.entity);
    const { a, muscles } = d;
    if (!a.muscle_fatigue) return this._header("mdi:arm-flex", c.title, subtitle) + `<div class="empty"><ha-icon icon="mdi:update"></ha-icon>Update the openGym to HA integration to show fatigue</div>`;
    const ready = muscles.filter((m) => m.ready);
    const busy = muscles.filter((m) => !m.ready);
    const total = muscles.length || 1;
    let ring = "", next = "";
    if (c.show_summary !== false) {
      const r = 42, circ = 2 * Math.PI * r;
      let offset = 0;
      const segs = muscles.map((m) => {
        const len = circ / total, gap = total > 1 ? Math.min(2, len * 0.3) : 0;
        const seg = `<circle class="seg" cx="50" cy="50" r="${r}" fill="none" stroke="${m.color}" stroke-width="9"
          stroke-dasharray="${Math.max(0.1, len - gap)} ${circ}" stroke-dashoffset="${-offset}" transform="rotate(-90 50 50)"/>`;
        offset += len;
        return seg;
      }).join("");
      ring = `
        <div class="ring clickable" tabindex="0" title="Muscle group summary">
          <svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="${r}" fill="none" stroke="var(--hc-track)" stroke-width="9"/>${segs}</svg>
          <div class="ring-c">
            <div class="ring-v"><span data-count="${ready.length}" data-locale="${esc(this._locale || "")}">0</span><span class="of">/${muscles.length}</span></div>
            <div class="ring-l">ready</div>
          </div>
        </div>`;
    }
    if (c.show_suggestions !== false && busy.length) {
      next = `
        <div class="next">
          <div class="eyebrow">Ready next</div>
          <div class="chips">${busy.slice(0, 6).map((m, i) => `
            <span class="chip rise" style="--c:${m.color};--i:${i}">${esc(titleCase(m.name))}<span class="chip-d">${this._timeLeft(m.hours)}</span></span>`).join("")}
          </div>
        </div>`;
    }
    const summary = ring || next ? `<div class="summary">${ring}${next}</div>` : "";
    let i = 0;
    const row = (m) => `
      <div class="row rise" style="--c:${m.color};--i:${i++}">
        <div class="name">${esc(titleCase(m.name))}</div>
        <div class="track"><div class="fill" style="width:${Math.max(4, Math.round((1 - m.f) * 100))}%"></div></div>
        <div class="when">${this._timeLeft(m.hours)}</div>
      </div>`;
    const sect = (label, items, color) => items.length ? `
      <div class="section" style="--c:${color}"><span class="dot"></span><span class="label">${label}</span><span class="count">${items.length}</span><span class="rule"></span></div>
      ${items.map(row).join("")}` : "";
    const tiles = () => {
      const r = 15, circ = 2 * Math.PI * r;
      return `<div class="tiles">${muscles.map((m, k) => `
        <div class="tile rise" style="--c:${m.color};--ct:${m.color};--i:${k}">
          <svg viewBox="0 0 40 40" aria-hidden="true">
            <circle cx="20" cy="20" r="${r}" fill="none" stroke="var(--hc-track)" stroke-width="4"/>
            <circle cx="20" cy="20" r="${r}" fill="none" stroke="${m.color}" stroke-width="4" stroke-linecap="round"
              stroke-dasharray="${Math.max(0.04, 1 - m.f) * circ} ${circ}" transform="rotate(-90 20 20)"/>
            <text x="20" y="24" text-anchor="middle">${Math.round(m.f * 100)}%</text>
          </svg>
          <div class="tile-t"><div class="tile-n">${esc(titleCase(m.name))}</div><div class="tile-s">${this._timeLeft(m.hours)}</div></div>
        </div>`).join("")}</div>`;
    };
    const body = c.layout === "grid" ? tiles()
      : sect("Ready to train", ready, this._fatigueColor(0)) + sect("Still recovering", busy, this._fatigueColor(0.5));
    return `${this._header("mdi:arm-flex", c.title, subtitle, `${ready.length} ready`)}${summary}${body}`;
  }

  _body() {
    const c = this._config;
    if (c.mode === "fatigue") {
      const a = this._hass.states[c.entity]?.attributes || {};
      const lastDays = daysAgo(a.last_workout_date);
      const lastGroups = (a.last_workout_primary_groups || []).map(titleCase).join(", ");
      return this._fatigueBody(a.last_workout_date ? `Fatigue now · last session ${esc(relDay(lastDays).toLowerCase())}${lastGroups ? ` · ${esc(lastGroups)}` : ""}` : "Fatigue now");
    }
    const d = this._data();
    if (!d) return this._header("mdi:arm-flex", c.title) + this._missing(c.entity);
    const { a, muscles } = d;

    const lastDays = daysAgo(a.last_workout_date);
    const lastGroups = (a.last_workout_primary_groups || []).map(titleCase).join(", ");
    const subtitle = a.last_workout_date
      ? `Last session ${esc(relDay(lastDays).toLowerCase())}${lastGroups ? ` · ${esc(lastGroups)}` : ""}`
      : "";

    if (!muscles.length) {
      return this._header("mdi:arm-flex", c.title, subtitle) +
        `<div class="empty"><ha-icon icon="mdi:sleep"></ha-icon>No muscle data yet</div>`;
    }

    const counts = Object.fromEntries(RECOVERY_CATS.map((k) => [k.key, 0]));
    muscles.forEach((m) => counts[m.cat.key]++);
    const ready = counts.overdue + counts.soon + counts.ready;
    const total = muscles.length;

    return `
      ${this._header("mdi:arm-flex", c.title, subtitle, `${(a.muscles_due || []).length} due`)}
      ${this._summary(ready, total, counts, muscles)}
      ${c.layout === "grid" ? this._grid(muscles) : this._list(muscles)}`;
  }

  _summary(ready, total, counts, muscles) {
    const c = this._config;
    const ring = c.show_summary !== false ? this._ring(ready, total, counts) : "";
    const next = c.show_suggestions !== false ? this._suggestions(muscles) : "";
    if (!ring && !next) return "";
    return `<div class="summary">${ring}${next}</div>`;
  }

  _ring(ready, total, counts) {
    const r = 42, circ = 2 * Math.PI * r;
    // Ring built from category segments, in order of "readiness".
    let offset = 0;
    const segs = RECOVERY_CATS.map((cat) => {
      const n = counts[cat.key];
      if (!n) return "";
      const len = (n / total) * circ;
      const gap = Object.values(counts).filter(Boolean).length > 1 ? Math.min(2.5, len * 0.35) : 0;
      const s = `<circle class="seg" cx="50" cy="50" r="${r}" fill="none" stroke="${cat.color}" stroke-width="9"
        stroke-dasharray="${Math.max(0.1, len - gap)} ${circ}" stroke-dashoffset="${-offset}"
        transform="rotate(-90 50 50)"/>`;
      offset += len;
      return s;
    }).join("");

    return `
        <div class="ring clickable" tabindex="0" title="Muscle group summary">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="${r}" fill="none" stroke="var(--hc-track)" stroke-width="9"/>
            ${segs}
          </svg>
          <div class="ring-c">
            <div class="ring-v"><span data-count="${ready}" data-locale="${esc(this._locale || "")}">0</span><span class="of">/${total}</span></div>
            <div class="ring-l">ready</div>
          </div>
        </div>`;
  }

  _suggestions(muscles) {
    const next = muscles.filter((m) => m.days >= 2).slice(0, 6);
    if (!next.length) return "";
    return `
      <div class="next">
        <div class="eyebrow">Train next</div>
        <div class="chips">${next.map((m, i) => `
          <span class="chip rise" style="--c:${m.cat.color};--i:${i}">${esc(titleCase(m.name))}<span class="chip-d">${m.days}d</span></span>`).join("")}
        </div>
      </div>`;
  }

  _list(muscles) {
    let i = 0;
    return RECOVERY_CATS.map((cat) => {
      const items = muscles.filter((m) => m.cat === cat);
      if (!items.length) return "";
      return `
        <div class="section" style="--c:${cat.color}">
          <span class="dot"></span><span class="label">${cat.label}</span><span class="count">${items.length}</span><span class="rule"></span>
        </div>
        ${items.map((m) => `
          <div class="row rise ${m.due ? "due" : ""}" style="--c:${cat.color};--i:${i++}">
            <div class="name">${esc(titleCase(m.name))}</div>
            <div class="track"><div class="fill" style="width:${m.recovery}%;--i:${i}"></div></div>
            <div class="when">${relDay(m.days)}</div>
          </div>`).join("")}`;
    }).join("");
  }

  _grid(muscles) {
    const r = 15, circ = 2 * Math.PI * r;
    return `<div class="tiles">${muscles.map((m, i) => `
      <div class="tile rise ${m.due ? "due" : ""}" style="--c:${m.cat.color};--i:${i}">
        <svg viewBox="0 0 40 40" aria-hidden="true">
          <circle cx="20" cy="20" r="${r}" fill="none" stroke="var(--hc-track)" stroke-width="4"/>
          <circle cx="20" cy="20" r="${r}" fill="none" stroke="${m.cat.color}" stroke-width="4" stroke-linecap="round"
            stroke-dasharray="${(m.recovery / 100) * circ} ${circ}" transform="rotate(-90 20 20)"/>
          <text x="20" y="24" text-anchor="middle">${m.days}d</text>
        </svg>
        <div class="tile-t">
          <div class="tile-n">${esc(titleCase(m.name))}</div>
          <div class="tile-s">${m.cat.label}</div>
        </div>
      </div>`).join("")}</div>`;
  }

  _bind() {
    const ring = this.shadowRoot.querySelector(".ring");
    if (!ring) return;
    const open = () => fireMoreInfo(this, this._config.entity);
    ring.addEventListener("click", open);
    ring.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
  }

  static get css() {
    return `
      .summary { display: flex; align-items: center; gap: 18px; margin-bottom: 4px; }
      .ring { position: relative; width: 84px; height: 84px; flex-shrink: 0; border-radius: 50%; }
      .ring svg { width: 100%; height: 100%; overflow: visible; }
      .ring .seg { filter: drop-shadow(0 0 4px color-mix(in srgb, currentColor 0%, transparent)); }
      .animate .ring .seg { animation: draw 1s cubic-bezier(.2,.8,.2,1) both; }
      @keyframes draw { from { stroke-dasharray: 0 999; } }
      .ring-c { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; }
      .ring-v { color: var(--hc-accent); font-size: 20px; font-weight: 750; letter-spacing: -1px; line-height: 1; font-variant-numeric: tabular-nums; }
      .ring-v .of { font-size: 11px; font-weight: 600; color: var(--hc-muted); letter-spacing: 0; }
      .ring-l { font-size: 9px; color: var(--hc-muted); text-transform: uppercase; letter-spacing: .6px; margin-top: 2px; }
      .next { flex: 1; min-width: 0; }
      .next .eyebrow { color: var(--hc-accent); }
      .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
      .chip-d { font-weight: 500; opacity: .75; font-size: 11px; }
      .row { display: grid; grid-template-columns: 96px 1fr 76px; align-items: center; gap: 10px; padding: 5px 0; }
      .row .name { font-size: 13px; color: var(--hc-muted); text-align: right; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .row.due .name { color: var(--hc-text); font-weight: 600; }
      .row.due .name::before { content: ""; display: inline-block; width: 5px; height: 5px; border-radius: 50%; margin-right: 6px; vertical-align: middle; background: var(--hc-accent); box-shadow: 0 0 6px var(--hc-accent); }
      .section .rule { background: linear-gradient(90deg, color-mix(in srgb, var(--hc-accent) 30%, transparent), var(--hc-line)); }
      .row .fill { box-shadow: 0 0 12px color-mix(in srgb, var(--c) 55%, transparent); }
      .row .when { font-size: 12px; color: var(--hc-muted); text-align: right; font-variant-numeric: tabular-nums; }
      .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 8px; margin-top: 16px; }
      .tile { display: flex; align-items: center; gap: 10px; padding: 10px; border-radius: 12px; background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .tile.due .tile-n::after { content: ""; display: inline-block; width: 5px; height: 5px; border-radius: 50%; margin-left: 6px; vertical-align: middle; background: var(--hc-accent); }
      .tile.due { box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--c) 45%, transparent); background: color-mix(in srgb, var(--c) 7%, transparent); }
      .tile svg { width: 40px; height: 40px; flex-shrink: 0; }
      .tile text { font-size: 10px; font-weight: 700; fill: var(--hc-text); }
      .tile-t { min-width: 0; }
      .tile-n { font-size: 13px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .tile-s { font-size: 11px; color: var(--ct); }
      @container (max-width: 340px) {
        .summary { gap: 14px; }
        .ring { width: 72px; height: 72px; }
        .row { grid-template-columns: 78px 1fr 64px; gap: 8px; }
      }
    `;
  }
}

/* ======================================================= WEEKLY VOLUME CARD */

class OpenGymWeeklyVolumeCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      entity: "sensor.opengym_weekly_muscle_volume",
      title: "Weekly volume",
      unit: "kg",
      show_header: true,
      show_stats: true,
      show_share: true,
      expandable: true,
      max_items: 0,
    };
  }

  static getStubConfig() { return { entity: "sensor.opengym_weekly_muscle_volume" }; }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
        { type: "grid", name: "", schema: [
          { name: "title", selector: { text: {} } },
          { name: "unit", selector: { select: { mode: "dropdown", options: ["kg", "lbs"] } } },
        ] },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_stats", selector: { boolean: {} } },
          { name: "show_share", selector: { boolean: {} } },
          { name: "expandable", selector: { boolean: {} } },
        ] },
        { name: "max_items", selector: { number: { min: 0, max: 30, mode: "box" } } },
        { name: "accent_color", selector: { text: {} } },
      ],
      computeLabel: (s) => ({
        entity: "Weekly muscle volume sensor", title: "Title", unit: "Weight unit",
        show_header: "Show header", show_stats: "Show stat tiles", show_share: "Show % share",
        expandable: "Tap to show exercises", max_items: "Max muscle groups (0 = all)",
        accent_color: "Accent colour (CSS, optional, e.g. #4ECDC4 for the Hevy teal)",
      })[s.name],
    };
  }

  constructor() { super(); this._open = new Set(); }

  _signature() {
    const s = this._hass.states[this._config.entity];
    return s ? s.state + s.last_updated + JSON.stringify(s.attributes.muscle_groups) : "missing";
  }

  _period(a) {
    if (!a.period_start || !a.period_end) return "Last 7 days";
    const f = (iso) => new Date(iso).toLocaleDateString(this._locale, { day: "numeric", month: "short" });
    return `${esc(f(a.period_start))} – ${esc(f(a.period_end))}`;
  }

  _body() {
    const c = this._config;
    const st = this._hass.states[c.entity];
    if (!st) return this._header("mdi:chart-bar", c.title) + this._missing(c.entity);
    const a = st.attributes;
    const unit = esc(c.unit || a.unit_of_measurement || "kg");
    const total = parseFloat(st.state) || 0;
    const sets = a.total_sets || 0;
    const workouts = a.total_workouts || 0;
    let groups = Object.entries(a.muscle_groups || {}).sort((x, y) => y[1] - x[1]);
    const head = this._header("mdi:chart-bar", c.title, this._period(a));

    if (!groups.length) {
      return head + `<div class="empty"><ha-icon icon="mdi:dumbbell"></ha-icon>No training logged this week</div>`;
    }
    const max = groups[0][1] || 1;
    const groupTotal = groups.reduce((n, g) => n + g[1], 0) || 1;
    if (c.max_items > 0) groups = groups.slice(0, c.max_items);
    const breakdown = a.exercise_breakdown || {};
    const top = groups[0];

    const hero = `
      <div class="hero clickable" tabindex="0" data-more>
        <div>
          <div class="eyebrow">Total volume</div>
          <div class="big"><span data-count="${Math.round(total)}" data-locale="${esc(this._locale || "")}">0</span><small>${unit}</small></div>
        </div>
        <div class="top">
          <div class="eyebrow">Top group</div>
          <div class="top-v">${esc(titleCase(top[0]))}</div>
          <div class="top-s">${Math.round((top[1] / groupTotal) * 100)}% of volume</div>
        </div>
      </div>
      ${c.show_stats !== false ? `
      <div class="stats">
        <div class="stat"><div class="v">${workouts}</div><div class="l">Workouts</div></div>
        <div class="stat"><div class="v">${sets}</div><div class="l">Sets</div></div>
        <div class="stat"><div class="v">${workouts ? this._num(total / workouts) : 0}</div><div class="l">${unit} / workout</div></div>
      </div>` : ""}`;

    const rows = groups.map(([name, vol], i) => {
      const pct = (vol / max) * 100;
      const share = Math.round((vol / groupTotal) * 100);
      const ex = (breakdown[name] || []).slice().sort((x, y) => y.volume - x.volume);
      const canOpen = c.expandable !== false && ex.length > 0;
      const open = canOpen && this._open.has(name);
      const exMax = ex.length ? ex[0].volume || 1 : 1;
      return `
        <div class="grp rise ${open ? "open" : ""}" style="--i:${i}">
          <${canOpen ? `button class="bar" data-group="${esc(name)}" aria-expanded="${open}"` : `div class="bar"`}>
            <span class="rank">${i + 1}</span>
            <span class="gname">${esc(titleCase(name))}</span>
            <span class="track"><span class="fill" style="width:${pct}%;--i:${i}"></span></span>
            <span class="gval">${this._num(vol)}</span>
            ${c.show_share !== false ? `<span class="gshare">${share}%</span>` : ""}
            ${canOpen ? `<ha-icon class="chev" icon="mdi:chevron-down"></ha-icon>` : ""}
          </${canOpen ? "button" : "div"}>
          ${open ? `
          <div class="ex">
            ${ex.map((e) => `
              <div class="ex-row">
                <div class="ex-n">${esc(e.exercise)}</div>
                <div class="ex-m"><span class="track thin"><span class="fill" style="width:${(e.volume / exMax) * 100}%"></span></span></div>
                <div class="ex-v">${this._num(e.volume)} <span>${unit}</span></div>
                <div class="ex-s">${e.sets} sets</div>
              </div>`).join("")}
          </div>` : ""}
        </div>`;
    }).join("");

    return `${head}${hero}
      <div class="section"><span class="label">By muscle group</span><span class="count">${Object.keys(a.muscle_groups || {}).length}</span><span class="rule"></span></div>
      <div class="groups">${rows}</div>`;
  }

  _bind() {
    const root = this.shadowRoot;
    root.querySelector("[data-more]")?.addEventListener("click", () => fireMoreInfo(this, this._config.entity));
    root.querySelectorAll("button[data-group]").forEach((b) =>
      b.addEventListener("click", () => {
        const g = b.dataset.group;
        this._open.has(g) ? this._open.delete(g) : this._open.add(g);
        this._draw();
      }));
  }

  static get css() {
    return `
      .hero { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; margin-bottom: 14px; }
      .hero .big { margin-top: 4px; background: linear-gradient(90deg, var(--hc-text), color-mix(in srgb, var(--hc-accent) 70%, var(--hc-text))); -webkit-background-clip: text; background-clip: text; color: transparent; }
      .hero .big small { -webkit-text-fill-color: var(--hc-muted); }
      .top { text-align: right; min-width: 0; }
      .top-v { font-size: 15px; font-weight: 700; color: var(--hc-accent); margin-top: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .top-s { font-size: 11px; color: var(--hc-muted); }
      .groups { display: grid; gap: 0; }
      .grp { border-radius: 10px; transition: background .2s; }
      .grp.open { background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .bar { width: 100%; height: 25px; display: grid; grid-template-columns: 18px 88px 1fr auto auto auto; align-items: center; gap: 10px; padding: 0 6px; text-align: left; border-radius: 8px; }
      button.bar:hover { background: var(--hc-surface); }
      .rank { font-size: 11px; color: var(--hc-faint); font-variant-numeric: tabular-nums; text-align: right; }
      .gname { font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .bar .track { height: 8px; border-radius: 999px; }
      .bar .fill { background: linear-gradient(90deg, var(--hc-accent-2), var(--hc-accent)); box-shadow: 0 0 14px color-mix(in srgb, var(--hc-accent) 40%, transparent); }
      .grp:nth-child(n+4) .bar .fill { opacity: .8; }
      .gval { font-size: 13px; font-weight: 650; font-variant-numeric: tabular-nums; text-align: right; min-width: 48px; }
      .gshare { font-size: 11px; color: var(--hc-muted); font-variant-numeric: tabular-nums; min-width: 30px; text-align: right; }
      .chev { --mdc-icon-size: 16px; display: inline-flex; color: var(--hc-faint); transition: transform .2s; }
      .grp.open .chev { transform: rotate(180deg); color: var(--hc-accent); }
      div.bar { grid-template-columns: 18px 88px 1fr auto auto; }
      .ex { padding: 2px 10px 10px 34px; display: grid; gap: 6px; animation: rise .25s ease-out; }
      .ex-row { display: grid; grid-template-columns: 1fr 70px auto; grid-template-areas: "n m v" "s m v"; column-gap: 10px; align-items: center; }
      .ex-n { grid-area: n; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .ex-s { grid-area: s; font-size: 11px; color: var(--hc-muted); }
      .ex-m { grid-area: m; }
      .track.thin { height: 4px; }
      .ex-v { grid-area: v; font-size: 12px; font-weight: 650; text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
      .ex-v span { color: var(--hc-muted); font-weight: 500; }
      @container (max-width: 380px) {
        .bar { grid-template-columns: 14px 72px 1fr auto auto; gap: 8px; }
        .gshare { display: none; }
        .ex { padding-left: 12px; }
      }
    `;
  }
}

/* ==================================================== PERSONAL RECORDS CARD */

class OpenGymPersonalRecordsCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      title: "Personal records",
      entity_prefix: "sensor.opengym_",
      group_by: "muscle",
      sort: "name",
      show_header: true,
      show_filter: true,
      show_1rm: true,
      show_last_date: true,
      highlight_days: 7,
      max_items: 0,
      exclude: [],
    };
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [
        { type: "grid", name: "", schema: [
          { name: "title", selector: { text: {} } },
          { name: "entity_prefix", selector: { text: {} } },
          { name: "account_entity", selector: { entity: { domain: "sensor" } } },
          { name: "group_by", selector: { select: { mode: "dropdown", options: [
            { value: "muscle", label: "Muscle group" }, { value: "equipment", label: "Equipment" }, { value: "none", label: "No grouping" },
          ] } } },
          { name: "sort", selector: { select: { mode: "dropdown", options: [
            { value: "name", label: "Name" }, { value: "weight", label: "Heaviest first" },
            { value: "1rm", label: "Estimated 1RM" }, { value: "recent", label: "Most recent" },
          ] } } },
        ] },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_filter", selector: { boolean: {} } },
          { name: "show_1rm", selector: { boolean: {} } },
          { name: "show_last_date", selector: { boolean: {} } },
        ] },
        { type: "grid", name: "", schema: [
          { name: "highlight_days", selector: { number: { min: 0, max: 60, mode: "box" } } },
          { name: "max_items", selector: { number: { min: 0, max: 100, mode: "box" } } },
        ] },
        { name: "accent_color", selector: { text: {} } },
      ],
      computeLabel: (s) => ({
        title: "Title", entity_prefix: "Entity prefix", account_entity: "Account (any openGym sensor of the person, for several accounts)", group_by: "Group by", sort: "Sort by",
        show_header: "Show header", show_filter: "Show filter chips", show_1rm: "Show estimated 1RM",
        show_last_date: "Show last trained", highlight_days: "Highlight PR-level sessions (days)",
        max_items: "Max records (0 = all)", accent_color: "Accent colour (CSS, optional, e.g. #4ECDC4 for the Hevy teal)",
      })[s.name],
    };
  }

  constructor() { super(); this._filter = "__all"; }

  _entities() {
    const prefix = this._config.entity_prefix || "sensor.opengym_";
    const exclude = new Set(this._config.exclude || []);
    // With several openGym accounts, account_entity (any sensor of that account) picks whose records to show.
    const entry = this._config.account_entity ? this._hass.states[this._config.account_entity]?.attributes.opengym_entry : null;
    return Object.keys(this._hass.states).filter((e) => {
      if (exclude.has(e)) return false;
      if (entry ? this._hass.states[e].attributes.opengym_entry !== entry : !e.startsWith(prefix)) return false;
      const a = this._hass.states[e].attributes;
      return a.personal_record_weight != null || a.personal_record_distance != null;
    });
  }

  _signature() {
    return this._entities().map((e) => e + this._hass.states[e].last_updated).join("|");
  }

  _records() {
    const hl = Number(this._config.highlight_days) || 0;
    return this._entities().map((eid) => {
      const a = this._hass.states[eid].attributes;
      const full = a.exercise || String(a.friendly_name || eid).replace(/^opengym\s+/i, "");
      const m = full.match(/^(.*?)\s*\(([^)]+)\)\s*$/);
      const name = m ? m[1] : full;
      const equip = m ? m[2] : a.equipment ? titleCase(a.equipment) : "";
      const isWeight = a.personal_record_weight != null;
      const main = isWeight ? Number(a.personal_record_weight) : Number(a.personal_record_distance);
      const reps = isWeight ? a.personal_record_reps : null;
      const unit = isWeight ? a.weight_unit || "kg" : a.personal_record_distance_unit || a.distance_unit || "km";
      const e1rm = isWeight && reps ? (reps === 1 ? main : main * (1 + reps / 30)) : null;
      const last = daysAgo(a.last_workout_date);
      const current = isWeight ? Number(a.weight) : Number(a.distance);
      const hot = hl > 0 && last != null && last <= hl && isFinite(current) && current >= main;
      return {
        eid, name, equip, main, reps, unit, e1rm, last, hot, isWeight,
        muscle: a.muscle_group ? titleCase(a.muscle_group) : "Other",
        equipment: a.equipment ? titleCase(a.equipment) : equip || "Other",
      };
    });
  }

  _sortFn() {
    switch (this._config.sort) {
      case "weight": return (x, y) => y.main - x.main;
      case "1rm": return (x, y) => (y.e1rm ?? y.main) - (x.e1rm ?? x.main);
      case "recent": return (x, y) => (x.last ?? 1e9) - (y.last ?? 1e9) || x.name.localeCompare(y.name);
      default: return (x, y) => x.name.localeCompare(y.name);
    }
  }

  _body() {
    const c = this._config;
    const all = this._records();
    if (!all.length) {
      return this._header("mdi:trophy", c.title) +
        `<div class="empty"><ha-icon icon="mdi:trophy-outline"></ha-icon>No personal records yet</div>`;
    }
    const groupKey = c.group_by === "equipment" ? "equipment" : c.group_by === "none" ? null : "muscle";
    const groupNames = groupKey
      ? [...new Set(all.map((r) => r[groupKey]))].sort((a, b) => (a === "Other") - (b === "Other") || a.localeCompare(b))
      : [];
    if (this._filter !== "__all" && !groupNames.includes(this._filter)) this._filter = "__all";

    const heaviest = all.filter((r) => r.isWeight).sort((x, y) => y.main - x.main)[0];
    const hot = all.filter((r) => r.hot).length;
    const unit = heaviest?.unit || "kg";

    const hero = `
      <div class="hero">
        <div class="trophy"><ha-icon icon="mdi:trophy"></ha-icon></div>
        <div class="hero-t">
          <div class="big"><span data-count="${all.length}">0</span><small>records</small></div>
          <div class="hero-s">${groupKey ? `${groupNames.length} ${groupKey === "muscle" ? "muscle groups" : "equipment types"}` : "all exercises"}${hot ? ` · <span class="hot-t">${hot} at PR level recently</span>` : ""}</div>
        </div>
      </div>
      ${heaviest ? `
      <div class="stats">
        <div class="stat clickable" tabindex="0" data-eid="${esc(heaviest.eid)}"><div class="v">${this._num(heaviest.main, 1)} <small>${esc(unit)}</small></div><div class="l">Heaviest · ${esc(heaviest.name)}</div></div>
        ${this._bestE1rm(all)}
        <div class="stat"><div class="v">${this._num(all.filter((r) => r.isWeight).reduce((n, r) => n + r.main * (r.reps || 1), 0))} <small>${esc(unit)}</small></div><div class="l">PR set volume</div></div>
      </div>` : ""}`;

    const filter = groupKey && c.show_filter !== false && groupNames.length > 1 ? `
      <div class="filters" role="tablist">
        ${["__all", ...groupNames].map((g) => `
          <button class="f ${this._filter === g ? "on" : ""}" data-filter="${esc(g)}" role="tab" aria-selected="${this._filter === g}">${g === "__all" ? "All" : esc(g)}</button>`).join("")}
      </div>` : "";

    let shown = all.filter((r) => this._filter === "__all" || r[groupKey] === this._filter).sort(this._sortFn());
    if (c.max_items > 0) shown = shown.slice(0, c.max_items);

    let i = 0;
    const list = groupKey
      ? groupNames.map((g) => {
          const items = shown.filter((r) => r[groupKey] === g);
          if (!items.length) return "";
          return `
            <div class="section"><span class="dot"></span><span class="label" style="color:var(--hc-muted)">${esc(g)}</span><span class="count">${items.length}</span><span class="rule"></span></div>
            ${items.map((r) => this._row(r, i++)).join("")}`;
        }).join("")
      : `<div class="list">${shown.map((r) => this._row(r, i++)).join("")}</div>`;

    return `${this._header("mdi:trophy", c.title, "Best set per exercise")}${hero}${filter}${list}`;
  }

  _bestE1rm(all) {
    if (this._config.show_1rm === false) {
      const recent = all.filter((r) => r.last != null).sort((x, y) => x.last - y.last)[0];
      return `<div class="stat"><div class="v">${recent ? esc(relDay(recent.last)) : "–"}</div><div class="l">Last trained</div></div>`;
    }
    const best = all.filter((r) => r.e1rm).sort((x, y) => y.e1rm - x.e1rm)[0];
    if (!best) return `<div class="stat"><div class="v">–</div><div class="l">Best est. 1RM</div></div>`;
    return `<div class="stat clickable" tabindex="0" data-eid="${esc(best.eid)}"><div class="v">${this._num(best.e1rm, 1)} <small>${esc(best.unit)}</small></div><div class="l">Est. 1RM · ${esc(best.name)}</div></div>`;
  }

  _row(r, i) {
    const c = this._config;
    const meta = [];
    if (c.show_last_date !== false && r.last != null) meta.push(relDay(r.last));
    if (c.show_1rm !== false && r.e1rm && r.reps > 1) meta.push(`1RM ≈ ${this._num(r.e1rm, 1)} ${esc(r.unit)}`);
    return `
      <div class="pr rise clickable ${r.hot ? "hot" : ""}" tabindex="0" data-eid="${esc(r.eid)}" style="--i:${i}">
        <div class="pr-t">
          <div class="pr-n">
            <span class="pr-name">${esc(r.name)}</span>
            ${r.equip ? `<span class="pill">${esc(r.equip)}</span>` : ""}
            ${r.hot ? `<span class="flame" title="Matched PR recently"><ha-icon icon="mdi:fire"></ha-icon></span>` : ""}
          </div>
          ${meta.length ? `<div class="pr-m">${meta.join(" · ")}</div>` : ""}
        </div>
        <div class="pr-v">
          <span class="pr-w">${this._num(r.main, 2)}</span><span class="pr-u">${esc(r.unit)}</span>
          ${r.reps ? `<div class="pr-r">× ${r.reps} reps</div>` : ""}
        </div>
      </div>`;
  }

  _bind() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-filter]").forEach((b) =>
      b.addEventListener("click", () => { this._filter = b.dataset.filter; this._draw(); }));
    root.querySelectorAll("[data-eid]").forEach((el) => {
      const open = () => fireMoreInfo(this, el.dataset.eid);
      el.addEventListener("click", open);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    });
  }

  static get css() {
    return `
      .hero { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
      .trophy {
        width: 56px; height: 56px; border-radius: 16px; flex-shrink: 0; display: grid; place-items: center;
        --mdc-icon-size: 30px; color: #FFD43B;
        background: radial-gradient(circle at 30% 25%, color-mix(in srgb, #FFD43B 35%, transparent), color-mix(in srgb, #FFA94D 12%, transparent));
        box-shadow: inset 0 0 0 1px color-mix(in srgb, #FFD43B 35%, transparent), 0 6px 24px -6px color-mix(in srgb, #FFD43B 45%, transparent);
      }
      .hero-s { font-size: 12px; color: var(--hc-muted); margin-top: 4px; }
      .hot-t { color: #FF8A3D; font-weight: 600; }
      .stat small { font-size: 11px; font-weight: 600; color: var(--hc-muted); }
      .stat.clickable:hover { background: color-mix(in srgb, var(--hc-accent) 8%, transparent); }
      .filters { display: flex; gap: 6px; overflow-x: auto; margin: 16px -20px 4px; padding: 2px 20px; scrollbar-width: none; }
      .filters::-webkit-scrollbar { display: none; }
      .f { flex-shrink: 0; padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; color: var(--hc-muted); background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); transition: all .15s; }
      .f:hover { color: var(--hc-text); }
      .f.on { color: var(--text-primary-color, #0b1d1c); background: var(--hc-accent); box-shadow: 0 4px 14px -4px color-mix(in srgb, var(--hc-accent) 70%, transparent); }
      .section .dot { width: 6px; height: 6px; box-shadow: none; }
      .pr { display: flex; align-items: center; gap: 12px; padding: 9px 10px; margin: 0 -10px; border-radius: 10px; transition: background .15s; }
      .pr:hover { background: var(--hc-surface); }
      .pr + .pr { box-shadow: 0 -1px 0 var(--hc-line); }
      .pr:hover + .pr, .pr + .pr:hover { box-shadow: none; }
      .pr-t { flex: 1; min-width: 0; }
      .pr-n { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
      .pr-name { font-size: 14px; font-weight: 550; }
      .pill { font-size: 10px; font-weight: 600; padding: 2px 7px; border-radius: 999px; color: var(--hc-muted); background: var(--hc-track); text-transform: capitalize; }
      .flame { --mdc-icon-size: 15px; color: #FF8A3D; display: inline-flex; filter: drop-shadow(0 0 6px #FF8A3D88); }
      .pr-m { font-size: 11px; color: var(--hc-muted); margin-top: 2px; }
      .pr-v { flex-shrink: 0; text-align: right; }
      .pr-w { font-size: 18px; font-weight: 750; color: var(--hc-accent); font-variant-numeric: tabular-nums; letter-spacing: -.3px; }
      .pr-u { font-size: 11px; color: var(--hc-muted); margin-left: 3px; font-weight: 600; }
      .pr-r { font-size: 11px; color: var(--hc-muted); }
      .pr.hot .pr-w { background: linear-gradient(90deg, var(--hc-accent), #FFD43B); -webkit-background-clip: text; background-clip: text; color: transparent; }
      @container (max-width: 340px) {
        .filters { margin: 14px -16px 4px; padding: 2px 16px; }
        .trophy { width: 46px; height: 46px; }
      }
    `;
  }
}

/* ============================================================ ACTIVITY CARD */

const dkey = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const startOfDay = (d) => { const x = new Date(d); x.setHours(0, 0, 0, 0); return x; };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const isOn = (st) => st && ["on", "true", "home", "yes"].includes(String(st.state).toLowerCase());

const fmtDuration = (min) => {
  const m = Math.round(Number(min) || 0);
  if (m < 60) return `${m} min`;
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, "0")}m`;
};

const timeAgo = (iso) => {
  if (!iso) return "";
  const diff = Math.max(0, Date.now() - new Date(iso).getTime());
  const d = Math.floor(diff / DAY);
  const h = Math.floor((diff % DAY) / 3600000);
  if (d === 0 && h === 0) return "just now";
  const parts = [];
  if (d) parts.push(`${d} ${d === 1 ? "day" : "days"}`);
  if (h || !d) parts.push(`${h} ${h === 1 ? "hour" : "hours"}`);
  return `${parts.join(", ")} ago`;
};

class OpenGymActivityCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      title: "Activity",
      streak_entity: "sensor.opengym_current_streak",
      weekly_entity: "sensor.opengym_weekly_workout_count",
      total_entity: "sensor.opengym_workout_count",
      today_entity: "sensor.opengym_worked_out_today",
      history_entity: "sensor.opengym_last_workout_date",
      weekly_goal: 4,
      weeks: 16,
      heatmap_layout: "horizontal",  // horizontal = two weeks per row | vertical = a column per week, 7 days high, months on top
      vertical_weeks: 14,            // weeks in the vertical layout (14 = about three months, blocks as big as horizontal)
      first_day: "",  // empty = follow the week start set in openGym
      show_header: true,
      show_week: true,
      show_heatmap: true,
    };
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [
        { type: "grid", name: "", schema: [
          { name: "title", selector: { text: {} } },
          { name: "weekly_goal", selector: { number: { min: 0, max: 14, mode: "box" } } },
          { name: "weeks", selector: { number: { min: 4, max: 104, mode: "box" } } },
          { name: "heatmap_layout", selector: { select: { mode: "dropdown", options: [
            { value: "horizontal", label: "Horizontal (two weeks per row)" }, { value: "vertical", label: "Vertical (a column per week, months on top)" },
          ] } } },
          { name: "vertical_weeks", selector: { number: { min: 4, max: 53, mode: "box" } } },
          { name: "first_day", selector: { select: { mode: "dropdown", options: [
            { value: "monday", label: "Monday" }, { value: "sunday", label: "Sunday" },
          ] } } },
        ] },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_week", selector: { boolean: {} } },
          { name: "show_heatmap", selector: { boolean: {} } },
        ] },
        { type: "expandable", name: "", title: "Entities", schema: [
          { name: "streak_entity", selector: { entity: { domain: "sensor" } } },
          { name: "weekly_entity", selector: { entity: { domain: "sensor" } } },
          { name: "total_entity", selector: { entity: { domain: "sensor" } } },
          { name: "today_entity", selector: { entity: {} } },
          { name: "history_entity", selector: { entity: { domain: "sensor" } } },
        ] },
        { name: "accent_color", selector: { text: {} } },
      ],
      computeLabel: (s) => ({
        title: "Title", weekly_goal: "Weekly goal (0 = off)", weeks: "Weeks in the horizontal heatmap", heatmap_layout: "Heatmap layout", vertical_weeks: "Weeks in the vertical heatmap", first_day: "Week starts on (empty = as in openGym)",
        show_header: "Show header", show_week: "Show this week", show_heatmap: "Show heatmap",
        streak_entity: "Current streak", weekly_entity: "Weekly workout count", total_entity: "Workout count",
        today_entity: "Worked out today", history_entity: "Last workout date (history)",
        accent_color: "Accent colour (CSS, optional, e.g. #4ECDC4 for the Hevy teal)",
      })[s.name],
    };
  }

  _st(key) {
    const id = this._config[key];
    let st = this._hass.states[id];
    // The integration exposes "worked out today" as sensor or binary_sensor depending on version.
    if (!st && id && id.startsWith("sensor.")) st = this._hass.states[id.replace(/^sensor\./, "binary_sensor.")];
    return st;
  }

  _signature() {
    const ids = ["streak_entity", "weekly_entity", "total_entity", "today_entity", "history_entity"];
    return ids.map((k) => { const s = this._st(k); return s ? s.state + s.last_updated : "-"; }).join("|") + dkey(new Date());
  }

  _history() {
    const h = this._st("history_entity");
    const list = h?.attributes.workout_dates || [];
    const dates = new Set(list);
    const summaries = h?.attributes.workout_summaries || {};
    const first = h?.attributes.first_workout_date ? dkey(new Date(h.attributes.first_workout_date)) : list.length ? [...list].sort()[0] : null;
    return { dates, summaries, first };
  }

  _weekStart(d) {
    const x = startOfDay(d);
    const firstDay = this._config.first_day || this._st("history_entity")?.attributes.first_day || "monday";
    const offset = firstDay === "sunday" ? x.getDay() : (x.getDay() + 6) % 7;
    return addDays(x, -offset);
  }

  _weekStreak(dates) {
    // Consecutive weeks (including the current one, if it has a workout) with at least one workout.
    let wk = this._weekStart(new Date());
    const has = (start) => { for (let i = 0; i < 7; i++) if (dates.has(dkey(addDays(start, i)))) return true; return false; };
    if (!has(wk)) wk = addDays(wk, -7);
    let n = 0;
    while (has(wk) && n < 520) { n++; wk = addDays(wk, -7); }
    return n;
  }

  _body() {
    const c = this._config;
    const streakSt = this._st("streak_entity");
    if (!streakSt && !this._st("total_entity")) return this._header("mdi:fire", c.title) + this._missing(c.streak_entity);

    const streak = parseInt(streakSt?.state, 10) || 0;
    const weekly = parseInt(this._st("weekly_entity")?.state, 10) || 0;
    const total = parseInt(this._st("total_entity")?.state, 10) || 0;
    const todaySt = this._st("today_entity");
    const today = isOn(todaySt);
    const { dates, summaries, first } = this._history();
    const weekStreak = this._weekStreak(dates);
    const goal = Number(c.weekly_goal) || 0;

    const subtitle = today
      ? `<span class="ok">● Trained today</span>`
      : `<span class="muted-dot">○</span> No workout yet today`;

    const hero = `
      <div class="hero">
        <div class="flame ${streak > 0 ? "lit" : ""} clickable" tabindex="0" data-eid="${esc(streakSt?.entity_id || "")}">
          <ha-icon icon="${streak > 0 ? "mdi:fire" : "mdi:fire-off"}"></ha-icon>
        </div>
        <div class="hero-t">
          <div class="eyebrow">Day streak</div>
          <div class="big"><span data-count="${streak}">0</span><small>${streak === 1 ? "day" : "days"}</small></div>
          <div class="hero-s">${streak > 0 ? "Keep it going!" : weekStreak > 1 ? `${weekStreak} weeks in a row with a workout` : "Train today to start a streak"}</div>
        </div>
        ${goal ? this._goalRing(weekly, goal) : ""}
      </div>
      <div class="stats">
        <div class="stat clickable" tabindex="0" data-eid="${esc(this._st("weekly_entity")?.entity_id || "")}"><div class="v">${weekly}</div><div class="l">Last 7 days</div></div>
        <div class="stat"><div class="v">${weekStreak}</div><div class="l">Week streak</div></div>
        <div class="stat clickable" tabindex="0" data-eid="${esc(this._st("total_entity")?.entity_id || "")}"><div class="v">${this._num(total)}</div><div class="l">Total workouts</div></div>
      </div>`;

    return `${this._header("mdi:fire", c.title, subtitle, today ? "Done ✓" : "")}${hero}
      ${c.show_week !== false ? this._week(dates, summaries) : ""}
      ${c.show_heatmap !== false && dates.size ? this._heatmap(dates, summaries, first) : ""}`;
  }

  _goalRing(weekly, goal) {
    const r = 22, circ = 2 * Math.PI * r;
    const p = Math.min(1, weekly / goal);
    const done = weekly >= goal;
    return `
      <div class="goal ${done ? "done" : ""}" title="Weekly goal">
        <svg viewBox="0 0 56 56" aria-hidden="true">
          <circle cx="28" cy="28" r="${r}" fill="none" stroke="var(--hc-track)" stroke-width="5"/>
          <circle class="goal-arc" cx="28" cy="28" r="${r}" fill="none" stroke="var(--hc-accent)" stroke-width="5" stroke-linecap="round"
            stroke-dasharray="${p * circ} ${circ}" transform="rotate(-90 28 28)"/>
        </svg>
        <div class="goal-c">${done ? `<ha-icon icon="mdi:check-bold"></ha-icon>` : `<b>${weekly}</b><span>/${goal}</span>`}</div>
        <div class="goal-l">Goal</div>
      </div>`;
  }

  _week(dates, summaries) {
    const start = this._weekStart(new Date());
    const todayKey = dkey(new Date());
    const days = Array.from({ length: 7 }, (_, i) => addDays(start, i));
    return `
      <div class="section"><span class="label">This week</span><span class="rule"></span></div>
      <div class="week">${days.map((d, i) => {
        const k = dkey(d);
        const on = dates.has(k);
        const isToday = k === todayKey;
        const future = k > todayKey;
        const s = summaries[k];
        const label = d.toLocaleDateString(this._locale, { weekday: "short" }).replace(".", "");
        return `
          <div class="day rise ${on ? "on" : ""} ${isToday ? "today" : ""} ${future ? "future" : ""}" style="--i:${i}" title="${esc(s ? `${s.title} · ${fmtDuration(s.duration_minutes)}` : k)}">
            <div class="day-l">${esc(label)}</div>
            <div class="day-b">${on ? `<ha-icon icon="mdi:check-bold"></ha-icon>` : `<span>${d.getDate()}</span>`}</div>
            <div class="day-t">${s ? esc(s.title) : ""}</div>
          </div>`;
      }).join("")}</div>`;
  }

  _heatmap(dates, summaries, first) {
    // Days flow left to right like the "This week" strip: each row holds two weeks (Mon–Sun, Mon–Sun),
    // oldest at the top, the current week at the bottom right.
    const vertical = this._config.heatmap_layout === "vertical";
    // Vertical: about three months, so the blocks are as small as in the horizontal layout and the
    // heatmap about as high (a month row plus 7 days against 8 rows of two weeks).
    let weeks = vertical
      ? Math.max(4, Math.min(53, Number(this._config.vertical_weeks) || 14))
      : Math.max(4, Math.min(104, Number(this._config.weeks) || 16));
    if (!vertical && weeks % 2) weeks++;
    const todayKey = dkey(new Date());
    const thisWeek = this._weekStart(new Date());
    const start = addDays(thisWeek, -7 * (weeks - 1));
    const vols = Object.values(summaries).map((s) => Number(s.total_volume) || 0);
    const max = Math.max(1, ...vols);
    let count = 0;
    const cell = (day) => {
      const k = dkey(day);
      if (k > todayKey) return `<i class="c future"></i>`;
      if (first && k < first) return `<i class="c none" title="${esc(k)} · no data"></i>`;
      const today = k === todayKey ? " today" : "";
      if (!dates.has(k)) return `<i class="c${today}" title="${esc(k)}"></i>`;
      count++;
      const s = summaries[k];
      const v = s ? Number(s.total_volume) || 0 : max / 2;
      const lvl = Math.max(1, Math.ceil((v / max) * 4));
      return `<i class="c l${lvl}${today}" title="${esc(`${k}${s ? ` · ${s.title} · ${this._num(s.total_volume)} ${s.total_volume_unit || "kg"}` : ""}`)}"></i>`;
    };
    const week = (ws) => `<div class="wk">${Array.from({ length: 7 }, (_, d) => cell(addDays(ws, d))).join("")}</div>`;
    const labels = Array.from({ length: 7 }, (_, d) =>
      `<span>${esc(addDays(thisWeek, d).toLocaleDateString(this._locale, { weekday: "narrow" }))}</span>`).join("");
    if (vertical) {
      // GitHub style: one column per week, seven rows high (first day of the week on top), months above.
      const cols = [];
      let lastMonth = -1;
      for (let w = 0; w < weeks; w++) {
        const ws = addDays(start, w * 7);
        const has1st = Array.from({ length: 7 }, (_, d) => addDays(ws, d)).find((d) => d.getDate() === 1);
        // The first column names its month only when the next one does not start a new month (no crowding).
        const nextHas1st = Array.from({ length: 7 }, (_, d) => addDays(ws, 7 + d)).some((d) => d.getDate() === 1);
        const m = has1st || (w === 0 && !nextHas1st ? ws : null);
        let month = "";
        if (m && m.getMonth() !== lastMonth) { month = m.toLocaleDateString(this._locale, { month: "short" }).replace(".", ""); lastMonth = m.getMonth(); }
        cols.push(`<span class="vm">${esc(month)}</span>${Array.from({ length: 7 }, (_, d) => cell(addDays(ws, d))).join("")}`);
      }
      const dayLabels = Array.from({ length: 7 }, (_, d) =>
        `<span class="vd">${esc(addDays(thisWeek, d).toLocaleDateString(this._locale, { weekday: "short" }).replace(".", ""))}</span>`).join("");
      return `
        <div class="section"><span class="label">Last ${weeks} weeks</span><span class="count">${count} workouts</span><span class="rule"></span></div>
        <div class="vheat" style="grid-template-columns: auto repeat(${weeks}, minmax(0, 1fr))">
          <div class="vcol"><span class="vm"></span>${dayLabels}</div>
          ${cols.map((c) => `<div class="vcol">${c}</div>`).join("")}
        </div>
        <div class="heat-legend"><span>Less</span><i class="c"></i><i class="c l1"></i><i class="c l2"></i><i class="c l3"></i><i class="c l4"></i><span>More volume</span></div>`;
    }
    const rows = [];
    for (let w = 0; w < weeks; w += 2) {
      const a = addDays(start, w * 7);
      const b = addDays(start, (w + 1) * 7);
      const month = a.getDate() <= 14 || w === 0 ? a.toLocaleDateString(this._locale, { month: "short" }).replace(".", "") : "";
      rows.push(`<div class="hrow"><span class="hm">${esc(month)}</span>${week(a)}${week(b)}</div>`);
    }
    return `
      <div class="section"><span class="label">Last ${weeks} weeks</span><span class="count">${count} workouts</span><span class="rule"></span></div>
      <div class="heat">
        <div class="hrow hlabels"><span class="hm"></span><div class="wk">${labels}</div><div class="wk">${labels}</div></div>
        ${rows.join("")}
      </div>
      <div class="heat-legend"><span>Less</span><i class="c"></i><i class="c l1"></i><i class="c l2"></i><i class="c l3"></i><i class="c l4"></i><span>More volume</span></div>`;
  }

  _bind() {
    this.shadowRoot.querySelectorAll("[data-eid]").forEach((el) => {
      if (!el.dataset.eid) return;
      const open = () => fireMoreInfo(this, el.dataset.eid);
      el.addEventListener("click", open);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    });
  }

  static get css() {
    return `
      .ok { color: var(--hc-ready); font-weight: 600; }
      .muted-dot { color: var(--hc-faint); }
      .hero { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
      .flame {
        width: 56px; height: 56px; border-radius: 16px; flex-shrink: 0; display: grid; place-items: center;
        --mdc-icon-size: 30px; color: var(--hc-muted); background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line);
      }
      .flame.lit {
        color: #FF8A3D;
        background: radial-gradient(circle at 30% 25%, color-mix(in srgb, #FF8A3D 40%, transparent), color-mix(in srgb, #FF5C6C 14%, transparent));
        box-shadow: inset 0 0 0 1px color-mix(in srgb, #FF8A3D 40%, transparent), 0 6px 24px -6px color-mix(in srgb, #FF8A3D 55%, transparent);
      }
      .animate .flame.lit ha-icon { animation: flicker 2.4s ease-in-out infinite; }
      @keyframes flicker { 0%,100% { transform: scale(1); } 50% { transform: scale(1.08) rotate(-3deg); } }
      @media (prefers-reduced-motion: reduce) { .flame.lit ha-icon { animation: none !important; } }
      .hero-t { flex: 1; min-width: 0; }
      .hero .big { margin-top: 2px; }
      .hero-s { font-size: 12px; color: var(--hc-muted); margin-top: 3px; }
      .goal { position: relative; width: 56px; flex-shrink: 0; text-align: center; }
      .goal svg { width: 56px; height: 56px; display: block; }
      .animate .goal-arc { animation: draw 1s cubic-bezier(.2,.8,.2,1) both; }
      @keyframes draw { from { stroke-dasharray: 0 999; } }
      .goal-c { position: absolute; top: 0; left: 0; width: 56px; height: 56px; display: grid; place-content: center; font-size: 14px; font-variant-numeric: tabular-nums; }
      .goal-c b { color: var(--hc-accent); font-weight: 750; }
      .goal-c span { font-size: 10px; color: var(--hc-muted); }
      .goal.done .goal-c { color: var(--hc-accent); --mdc-icon-size: 22px; }
      .goal-l { font-size: 10px; color: var(--hc-muted); text-transform: uppercase; letter-spacing: .6px; margin-top: 2px; }
      .week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
      .day { text-align: center; min-width: 0; }
      .day-l { font-size: 10px; text-transform: uppercase; letter-spacing: .5px; color: var(--hc-muted); margin-bottom: 5px; }
      .day-b {
        aspect-ratio: 1; max-width: 40px; margin: 0 auto; border-radius: 12px; display: grid; place-items: center;
        font-size: 12px; font-weight: 600; color: var(--hc-muted); background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line);
        --mdc-icon-size: 18px;
      }
      .day.on .day-b { color: color-mix(in srgb, var(--hc-accent) 22%, #06100f); background: linear-gradient(145deg, var(--hc-accent), var(--hc-accent-2)); box-shadow: 0 4px 14px -4px color-mix(in srgb, var(--hc-accent) 70%, transparent); }
      .day.today .day-b { box-shadow: inset 0 0 0 2px var(--hc-accent); }
      .day.today.on .day-b { box-shadow: 0 0 0 2px var(--hc-accent), 0 4px 14px -4px color-mix(in srgb, var(--hc-accent) 70%, transparent); }
      .day.today .day-l { color: var(--hc-accent); font-weight: 700; }
      .day.future .day-b { opacity: .45; }
      .day-t { font-size: 10px; color: var(--hc-muted); margin-top: 4px; min-height: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .heat { display: grid; gap: 4px; }
      .hrow { display: flex; align-items: center; gap: 10px; }
      .hm { width: 26px; flex-shrink: 0; font-size: 10px; color: var(--hc-muted); text-transform: capitalize; }
      .wk { flex: 1; display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; min-width: 0; }
      .hlabels .wk span { font-size: 9px; text-align: center; color: var(--hc-muted); text-transform: uppercase; }
      .c.today { box-shadow: inset 0 0 0 1.5px var(--hc-accent); }
      .c { display: block; aspect-ratio: 1; border-radius: 4px; background: var(--hc-track); }
      .c.future { background: transparent; }
      .c.none { background: transparent; box-shadow: inset 0 0 0 1px var(--hc-line); }
      .c.l1 { background: color-mix(in srgb, var(--hc-accent) 35%, transparent); }
      .c.l2 { background: color-mix(in srgb, var(--hc-accent) 55%, transparent); }
      .c.l3 { background: color-mix(in srgb, var(--hc-accent) 78%, transparent); }
      .c.l4 { background: var(--hc-accent); box-shadow: 0 0 8px color-mix(in srgb, var(--hc-accent) 50%, transparent); }
      .vheat { display: grid; column-gap: 4px; }
      .vheat > .vcol:first-child { width: 32px; }
      .vcol { display: grid; grid-template-rows: 14px repeat(7, auto); gap: 4px; min-width: 0; }
      .vm { font-size: 10px; color: var(--hc-muted); text-transform: capitalize; white-space: nowrap; overflow: visible; line-height: 14px; }
      .vd { font-size: 9px; color: var(--hc-muted); text-transform: capitalize; padding-right: 4px; display: flex; align-items: center; }
      .vheat .c { border-radius: 4px; }
      .heat-legend { display: flex; align-items: center; justify-content: flex-end; gap: 4px; margin-top: 8px; font-size: 10px; color: var(--hc-muted); }
      .heat-legend .c { width: 10px; }
      .heat-legend span { margin: 0 2px; }
      @container (max-width: 300px) { .goal { display: none; } .day-t { display: none; } .hm { display: none; } }
    `;
  }
}

/* ======================================================== LAST WORKOUT CARD */

class OpenGymLastWorkoutCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      entity: "sensor.opengym_last_workout_summary",
      history_entity: "sensor.opengym_last_workout_date",
      next_entity: "sensor.opengym_next_workout",
      entity_prefix: "sensor.opengym_",
      show_header: true,
      show_compare: true,
      show_exercises: true,
      show_sets: true,
      show_next: true,
      show_heart_rate: true,
    };
  }

  static getStubConfig() { return { entity: "sensor.opengym_last_workout_summary" }; }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
        { name: "title", selector: { text: {} } },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_compare", selector: { boolean: {} } },
          { name: "show_exercises", selector: { boolean: {} } },
          { name: "show_sets", selector: { boolean: {} } },
          { name: "show_next", selector: { boolean: {} } },
          { name: "show_heart_rate", selector: { boolean: {} } },
        ] },
        { type: "expandable", name: "", title: "Entities", schema: [
          { name: "history_entity", selector: { entity: { domain: "sensor" } } },
          { name: "next_entity", selector: { entity: { domain: "sensor" } } },
        ] },
        { name: "accent_color", selector: { text: {} } },
      ],
      computeLabel: (s) => ({
        entity: "Last workout summary sensor", title: "Title (default: workout name)",
        show_header: "Show header", show_compare: "Compare with previous session", show_exercises: "Show exercises",
        show_sets: "Show set bars", show_next: "Show next workout", show_heart_rate: "Show heart rate",
        history_entity: "Last workout date (history)", next_entity: "Next workout",
        accent_color: "Accent colour (CSS, optional, e.g. #4ECDC4 for the Hevy teal)",
      })[s.name],
    };
  }

  _signature() {
    const s = this._hass.states[this._config.entity];
    const n = this._hass.states[this._config.next_entity];
    // Include the hour so "x hours ago" stays fresh.
    return (s ? s.state + s.last_updated : "missing") + (n ? n.state : "") + Math.floor(Date.now() / 3600000);
  }

  /** Previous session with the same title, from the history sensor. */
  _previous(a, title) {
    const sums = this._hass.states[this._config.history_entity]?.attributes.workout_summaries || {};
    const lastKey = a.date ? dkey(new Date(a.date)) : null;
    const keys = Object.keys(sums).filter((k) => k !== lastKey && sums[k].title === title).sort();
    return keys.length ? { date: keys[keys.length - 1], ...sums[keys[keys.length - 1]] } : null;
  }

  _prMap() {
    const prefix = this._config.entity_prefix || "sensor.opengym_";
    const entry = this._hass.states[this._config.entity]?.attributes.opengym_entry;
    const map = {};
    for (const [eid, st] of Object.entries(this._hass.states)) {
      if (st.attributes.personal_record_weight == null) continue;
      if (entry ? st.attributes.opengym_entry !== entry : !eid.startsWith(prefix)) continue;
      const name = st.attributes.exercise || String(st.attributes.friendly_name || "").replace(/^opengym\s+/i, "");
      map[name] = { eid, pr: Number(st.attributes.personal_record_weight), equip: st.attributes.equipment };
    }
    return map;
  }

  _delta(cur, prev, fmt) {
    if (prev == null || !isFinite(prev) || prev === 0) return "";
    const d = ((cur - prev) / prev) * 100;
    if (Math.abs(d) < 0.5) return `<span class="delta flat">= ${fmt(prev)}</span>`;
    return `<span class="delta ${d > 0 ? "up" : "down"}">${d > 0 ? "▲" : "▼"} ${Math.abs(d).toFixed(1)}%</span>`;
  }

  _body() {
    const c = this._config;
    const st = this._hass.states[c.entity];
    if (!st) return this._header("mdi:dumbbell", c.title || "Last workout") + this._missing(c.entity);
    const a = st.attributes;
    if (!a.date) {
      return this._header("mdi:dumbbell", c.title || "Last workout") +
        `<div class="empty"><ha-icon icon="mdi:dumbbell"></ha-icon>No workouts yet</div>`;
    }

    const title = st.state;
    const when = new Date(a.date);
    const dateLabel = when.toLocaleDateString(this._locale, { weekday: "short", day: "numeric", month: "short" });
    const timeLabel = when.toLocaleTimeString(this._locale, { hour: "2-digit", minute: "2-digit" });
    const exercises = a.exercises || [];
    const sets = exercises.reduce((n, e) => n + (e.sets || []).length, 0);
    const reps = exercises.reduce((n, e) => n + (Number(e.total_reps) || 0), 0);
    const unit = a.total_volume_unit || "kg";
    const prev = c.show_compare !== false ? this._previous(a, title) : null;
    const prs = this._prMap();

    const head = this._header("mdi:dumbbell", c.title || title,
      `${esc(dateLabel)} · ${esc(timeLabel)} · ${esc(timeAgo(a.date))}`,
      exercises.length ? `${exercises.length} exercises` : "");

    const hero = `
      <div class="hero clickable" tabindex="0" data-eid="${esc(c.entity)}">
        <div>
          <div class="eyebrow">Volume</div>
          <div class="big"><span data-count="${Math.round(Number(a.total_volume) || 0)}" data-locale="${esc(this._locale || "")}">0</span><small>${esc(unit)}</small></div>
          ${prev ? `<div class="cmp">${this._delta(Number(a.total_volume), Number(prev.total_volume), (v) => this._num(v))}<span>vs ${esc(new Date(prev.date).toLocaleDateString(this._locale, { day: "numeric", month: "short" }))}</span></div>` : ""}
        </div>
        <div class="clock">
          <div class="eyebrow">Duration</div>
          <div class="dur">${esc(fmtDuration(a.duration_minutes))}</div>
          ${prev ? `<div class="cmp right">${this._delta(Number(a.duration_minutes), Number(prev.duration_minutes), (v) => fmtDuration(v))}</div>` : ""}
        </div>
      </div>
      <div class="stats">
        <div class="stat"><div class="v">${exercises.length || a.exercise_count || 0}</div><div class="l">Exercises</div></div>
        <div class="stat"><div class="v">${sets}</div><div class="l">Sets</div></div>
        <div class="stat"><div class="v">${this._num(reps)}</div><div class="l">Reps</div></div>
      </div>${this._heartRate(a)}`;

    const list = c.show_exercises !== false && exercises.length ? `
      <div class="section"><span class="label">Exercises</span><span class="count">${exercises.length}</span><span class="rule"></span></div>
      ${exercises.map((e, i) => this._exercise(e, i, prs)).join("")}` : "";

    return `${head}${hero}${list}${c.show_next !== false ? this._next() : ""}`;
  }

  /** Average and max heart rate, when openGym recorded them for this session. */
  _heartRate(a) {
    if (this._config.show_heart_rate === false || a.heart_rate_avg == null) return "";
    const max = a.heart_rate_max != null ? `<span class="hr-max">max ${this._num(a.heart_rate_max)} bpm</span>` : "";
    return `
      <div class="hr">
        <ha-icon icon="mdi:heart-pulse"></ha-icon>
        <span class="hr-avg"><b>${this._num(a.heart_rate_avg)}</b> bpm avg</span>${max}
      </div>`;
  }

  _exercise(e, i, prs) {
    const full = String(e.name || "");
    const m = full.match(/^(.*?)\s*\(([^)]+)\)\s*$/);
    const name = m ? m[1] : full;
    const equip = m ? m[2] : "";
    const ws = (e.sets || []).map((s) => Number(s.weight) || 0);
    const maxW = Math.max(0, ...ws);
    const pr = prs[full];
    const isPr = pr && maxW > 0 && maxW >= pr.pr;
    const bars = this._config.show_sets !== false && ws.some((w) => w > 0) ? `
      <div class="sets" aria-hidden="true">${(e.sets || []).map((s) => {
        const h = maxW ? Math.max(18, ((Number(s.weight) || 0) / maxW) * 100) : 30;
        return `<span class="set ${s.type && s.type !== "normal" ? `t-${esc(s.type)}` : ""}" style="height:${h}%" title="${esc(`${s.weight ?? "–"} ${s.weight_unit || ""} × ${s.reps ?? "–"}`)}"></span>`;
      }).join("")}</div>` : "";
    const best = String(e.best_set || "").split("×").map((x) => x.trim());
    return `
      <div class="ex rise ${pr ? "clickable" : ""}" style="--i:${i}" ${pr ? `tabindex="0" data-eid="${esc(pr.eid)}"` : ""}>
        <div class="ex-t">
          <div class="ex-n"><span class="ex-name">${esc(name)}</span>${equip ? `<span class="pill">${esc(equip)}</span>` : ""}${isPr ? `<span class="pr-badge" title="Matches your personal record"><ha-icon icon="mdi:trophy"></ha-icon>PR</span>` : ""}</div>
          <div class="ex-m">${(e.sets || []).length} sets · ${e.total_reps ?? 0} reps</div>
        </div>
        ${bars}
        <div class="ex-best">
          <div class="ex-w">${esc(best[0] || "–")}</div>
          ${best[1] ? `<div class="ex-r">× ${esc(best[1])}</div>` : ""}
        </div>
      </div>`;
  }

  _next() {
    const n = this._hass.states[this._config.next_entity];
    if (!n || !n.state || ["unknown", "unavailable"].includes(n.state)) return "";
    const a = n.attributes;
    const preview = (a.exercises_preview || []).map((x) => String(x).replace(/\s*\([^)]*\)\s*$/, ""));
    // openGym knows when the next session is planned; Hevy only knew the order.
    const d = a.days_until_next_workout;
    const when = a.is_rest_day || d == null ? "" : d <= 0 ? "today" : d === 1 ? "tomorrow" : `in ${d} days`;
    return `
      <div class="next clickable" tabindex="0" data-eid="${esc(n.entity_id)}">
        <div class="next-i"><ha-icon icon="${a.is_rest_day ? "mdi:sleep" : "mdi:calendar-arrow-right"}"></ha-icon></div>
        <div class="next-t">
          <div class="eyebrow">Up next${when ? ` · ${esc(when)}` : ""}</div>
          <div class="next-n">${a.routine_emoji ? `${esc(a.routine_emoji)} ` : ""}${esc(n.state)}</div>
          ${preview.length ? `<div class="next-p">${esc(preview.slice(0, 4).join(" · "))}${preview.length > 4 ? ` +${preview.length - 4}` : ""}</div>` : ""}
        </div>
        <ha-icon class="next-c" icon="mdi:chevron-right"></ha-icon>
      </div>`;
  }

  _bind() {
    this.shadowRoot.querySelectorAll("[data-eid]").forEach((el) => {
      const open = () => fireMoreInfo(this, el.dataset.eid);
      el.addEventListener("click", open);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    });
  }

  static get css() {
    return `
      .hr { display: flex; align-items: center; gap: 10px; margin-top: 8px; padding: 9px 12px; border-radius: 12px; background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); font-size: 13px; font-variant-numeric: tabular-nums; }
      .hr ha-icon { color: var(--hc-soon); --mdc-icon-size: 20px; }
      .hr-avg b { font-size: 15px; }
      .hr-max { margin-left: auto; color: var(--hc-muted); }
      .hero { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 14px; }
      .hero .big { margin-top: 4px; }
      .clock { text-align: right; }
      .dur { font-size: 22px; font-weight: 700; color: var(--hc-accent); margin-top: 6px; font-variant-numeric: tabular-nums; white-space: nowrap; }
      .cmp { display: flex; align-items: center; gap: 6px; margin-top: 6px; font-size: 11px; color: var(--hc-muted); }
      .cmp.right { justify-content: flex-end; }
      .delta { font-weight: 700; padding: 2px 7px; border-radius: 999px; }
      .delta.up { color: var(--hc-ready); background: color-mix(in srgb, var(--hc-ready) 13%, transparent); }
      .delta.down { color: var(--hc-soon); background: color-mix(in srgb, var(--hc-soon) 13%, transparent); }
      .delta.flat { color: var(--hc-muted); background: var(--hc-track); }
      .ex { display: flex; align-items: center; gap: 12px; padding: 9px 10px; margin: 0 -10px; border-radius: 10px; transition: background .15s; }
      .ex + .ex { box-shadow: 0 -1px 0 var(--hc-line); }
      .ex.clickable:hover { background: var(--hc-surface); box-shadow: none; }
      .ex-t { flex: 1; min-width: 0; }
      .ex-n { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
      .ex-name { font-size: 14px; font-weight: 550; }
      .pill { font-size: 10px; font-weight: 600; padding: 2px 7px; border-radius: 999px; color: var(--hc-muted); background: var(--hc-track); }
      .pr-badge { display: inline-flex; align-items: center; gap: 3px; font-size: 10px; font-weight: 700; padding: 2px 7px 2px 5px; border-radius: 999px; color: #FFD43B; background: color-mix(in srgb, #FFD43B 15%, transparent); --mdc-icon-size: 12px; }
      .ex-m { font-size: 11px; color: var(--hc-muted); margin-top: 2px; }
      .sets { display: flex; align-items: flex-end; gap: 3px; height: 26px; flex-shrink: 0; }
      .set { width: 6px; border-radius: 2px; background: linear-gradient(180deg, var(--hc-accent), var(--hc-accent-2)); opacity: .9; transform-origin: bottom; }
      .animate .set { animation: up .6s cubic-bezier(.2,.8,.2,1) both; animation-delay: calc(var(--i, 0) * 40ms); }
      @keyframes up { from { transform: scaleY(0); } }
      .set.t-warmup { background: var(--hc-recovering); }
      .set.t-failure { background: var(--hc-soon); }
      .set.t-dropset { background: var(--hc-overdue); }
      .ex-best { flex-shrink: 0; text-align: right; min-width: 64px; }
      .ex-w { font-size: 15px; font-weight: 750; color: var(--hc-accent); font-variant-numeric: tabular-nums; white-space: nowrap; }
      .ex-r { font-size: 11px; color: var(--hc-muted); }
      .next {
        display: flex; align-items: center; gap: 12px; margin-top: 16px; padding: 12px; border-radius: 14px;
        background: linear-gradient(110deg, color-mix(in srgb, var(--hc-accent) 14%, transparent), transparent 75%);
        box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--hc-accent) 22%, transparent);
      }
      .next-i { width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; flex-shrink: 0; color: var(--hc-accent); background: color-mix(in srgb, var(--hc-accent) 16%, transparent); --mdc-icon-size: 20px; }
      .next-t { flex: 1; min-width: 0; }
      .next-n { font-size: 15px; font-weight: 700; margin-top: 2px; }
      .next-p { font-size: 11px; color: var(--hc-muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .next-c { color: var(--hc-faint); --mdc-icon-size: 20px; }
      @container (max-width: 340px) { .sets { display: none; } }
    `;
  }
}

/* ========================================================= MUSCLE MAP CARD */

/*
 * The body is drawn for one half (x >= 100 in a 200 x 420 box) and mirrored.
 * Every path uses absolute M/L/C/Q/Z commands only, so the female figure can be
 * derived by moving each point sideways with a height-dependent width profile.
 * Each muscle shape carries the muscle group it belongs to.
 */
const MM_HEAD = "M100,4 C110,4 116,12 116,25 C116,38 110,50 100,50 Z";
const MM_FRONT = [
  // [group, path]  (group null = body part without a muscle group)
  [null, "M100,44 L110,44 C110,53 112,60 118,65 L100,67 Z"],
  ["neck", "M110,40 C111,49 109,58 104,67 L101,67 C104,58 106,49 106,41 Z"],
  ["traps", "M111,52 C115,60 127,66 141,70 C133,73 122,73 112,71 C113,65 112,58 111,52 Z"],
  ["shoulders", "M135,73 C147,69 158,75 161,89 C163,101 160,113 156,121 C152,112 146,104 140,99 C137,91 134,83 135,73 Z"],
  ["chest", "M101,75 C112,71 126,71 133,74 C138,84 140,94 141,102 C135,113 125,120 113,121 C107,121 103,119 101,117 Z"],
  ["biceps", "M143,104 C151,104 157,111 159,123 C161,135 161,146 159,155 C155,156 150,154 147,149 C144,137 142,116 143,104 Z"],
  ["triceps", "M160,113 C164,120 166,128 166,136 C167,144 165,150 162,155 C163,142 163,127 160,113 Z"],
  ["forearms", "M148,158 C154,155 162,156 168,159 C175,171 180,192 182,211 C183,218 182,224 181,227 L172,228 C167,213 160,197 155,185 C151,177 148,167 148,158 Z"],
  [null, "M172,231 L182,230 C186,238 188,248 187,258 C186,264 181,267 177,264 C174,258 172,250 171,242 C170,238 171,234 172,231 Z"],
  ["abdominals", "M101,124 C107,123 113,123 117,125 C118,147 118,172 116,196 C113,204 107,210 101,214 Z"],
  ["abdominals", "M121,126 C127,123 134,118 139,112 C140,128 138,148 135,166 C133,180 129,190 124,198 C121,190 120,176 120,160 C120,148 120,137 121,126 Z"],
  ["abductors", "M128,201 C133,195 136,189 138,184 C141,196 142,210 140,224 C136,218 131,210 128,201 Z"],
  ["adductors", "M101,216 C104,216 108,218 111,223 C108,240 107,258 107,276 C104,262 102,248 101,236 Z"],
  ["quadriceps", "M114,226 C120,214 132,212 139,228 C143,250 142,280 136,304 C132,314 126,319 119,319 C114,315 111,302 110,286 C109,264 110,242 114,226 Z"],
  [null, "M110,322 C114,326 118,327 122,327 C127,327 131,324 134,320 C135,328 134,335 132,340 C125,342 117,342 111,339 C109,334 109,328 110,322 Z"],
  ["calves", "M129,342 C135,350 137,363 135,377 C133,387 129,395 126,399 L124,399 C125,381 127,359 129,342 Z"],
  ["calves", "M111,342 C107,353 106,367 108,381 L112,397 C112,377 112,359 111,342 Z"],
  [null, "M114,342 L127,342 C125,361 124,381 123,399 L114,399 C114,380 114,361 114,342 Z"],
  [null, "M113,402 L124,402 C128,407 131,412 129,417 L111,417 C110,412 111,406 113,402 Z"],
];

const MM_BACK = [
  [null, "M100,44 L110,44 C110,52 111,58 114,62 L100,62 Z"],
  ["traps", "M100,50 C104,52 108,51 110,48 C111,56 116,62 124,65 C131,67 137,69 142,72 C132,78 121,87 114,99 C109,110 104,123 100,136 Z"],
  ["shoulders", "M140,72 C151,71 159,80 161,92 C162,101 160,108 157,113 C152,104 146,96 140,90 C136,84 136,77 140,72 Z"],
  ["upper_back", "M116,101 C122,90 132,81 142,78 C146,86 148,94 146,102 C140,109 130,114 119,120 C117,113 116,107 116,101 Z"],
  ["lats", "M112,122 C125,115 137,109 145,106 C147,122 145,142 140,160 C134,176 126,188 117,196 C115,171 113,146 112,122 Z"],
  ["lower_back", "M101,139 C104,133 107,127 110,122 C112,150 114,177 116,198 C112,207 106,212 101,215 Z"],
  ["triceps", "M145,103 C153,103 160,111 163,122 C166,134 166,146 163,155 C158,157 152,155 149,150 C146,136 144,114 145,103 Z"],
  ["forearms", "M148,158 C154,155 162,156 168,159 C175,171 180,192 182,211 C183,218 182,224 181,227 L172,228 C167,213 160,197 155,185 C151,177 148,167 148,158 Z"],
  [null, "M172,231 L182,230 C186,238 188,248 187,258 C186,264 181,267 177,264 C174,258 172,250 171,242 C170,238 171,234 172,231 Z"],
  ["abductors", "M119,200 C127,197 134,193 139,196 C141,204 142,212 140,220 C132,215 124,209 119,205 Z"],
  ["glutes", "M101,216 C109,206 124,207 139,222 C143,235 141,250 134,259 C124,265 111,265 101,261 Z"],
  ["adductors", "M101,265 C103,266 106,266 108,267 C107,283 107,297 109,309 C104,297 101,282 101,265 Z"],
  ["hamstrings", "M111,267 C120,269 129,267 138,262 C142,280 140,301 134,318 C128,324 120,324 114,320 C110,303 109,285 111,267 Z"],
  [null, "M112,323 C118,326 126,326 133,322 C134,328 134,333 133,337 C126,339 118,339 112,337 C111,332 111,327 112,323 Z"],
  ["calves", "M111,340 C119,335 129,337 134,346 C138,359 136,373 130,384 C126,390 122,392 120,392 C116,392 112,388 110,382 C106,368 106,351 111,340 Z"],
  [null, "M116,393 L124,393 L123,403 L117,403 Z"],
  [null, "M113,404 L125,404 C127,409 127,414 125,417 L114,417 C112,413 112,408 113,404 Z"],
];

// Decorative lines (six-pack, quad and hamstring splits, calf heads): drawn over the muscles.
const MM_LINES = {
  front: [
    "M102,143 C107,142 112,142 117,143", "M102,162 C107,161 112,161 117,162", "M102,181 C107,180 112,180 116,182",
    "M127,228 C129,254 128,282 122,312",
  ],
  back: [
    "M122,336 C122,352 121,370 121,390", "M124,271 C125,291 124,307 122,321",
  ],
};

// Width profile for the female figure: [y, factor] (linear in between).
const MM_FEMALE_PROFILE = [[0, 0.95], [50, 0.95], [70, 0.88], [110, 0.88], [150, 0.86], [180, 0.82], [205, 0.98], [228, 1.08], [270, 1.05], [320, 0.96], [420, 0.93]];
const MM_FEMALE_CHEST = "M101,77 C112,73 125,73 133,76 C139,86 143,99 141,109 C136,119 124,124 113,122 C107,121 103,118 101,115 Z";
const MM_HAIR = {
  front: { back: "M116,20 C121,30 122,46 119,60 L113,58 C115,46 116,32 116,20 Z", top: "M100,3 C112,3 119,11 118,24 C114,17 108,14 100,14 Z" },
  back: { back: "", top: "M100,3 C113,3 119,13 118,28 C117,40 113,50 107,56 L100,57 Z" },
};

const mmFactor = (y) => {
  const p = MM_FEMALE_PROFILE;
  for (let i = 1; i < p.length; i++) {
    if (y <= p[i][0]) {
      const [y0, f0] = p[i - 1], [y1, f1] = p[i];
      return f0 + (f1 - f0) * ((y - y0) / (y1 - y0));
    }
  }
  return p[p.length - 1][1];
};

/** Move every point of an absolute path sideways (female figure). */
const mmWarp = (d) => {
  const nums = d.match(/-?\d+(\.\d+)?/g) || [];
  const cmds = d.match(/[A-Za-z][^A-Za-z]*/g) || [];
  let k = 0;
  return cmds.map((seg) => {
    const c = seg[0];
    const n = (seg.match(/-?\d+(\.\d+)?/g) || []).length;
    const pts = [];
    for (let j = 0; j < n; j += 2) {
      const x = parseFloat(nums[k + j]), y = parseFloat(nums[k + j + 1]);
      pts.push(`${(100 + (x - 100) * mmFactor(y)).toFixed(1)},${y}`);
    }
    k += n;
    return c + pts.join(" ");
  }).join(" ");
};

const MM_GROUPS_ON_MAP = new Set([...MM_FRONT, ...MM_BACK].map(([g]) => g).filter(Boolean));

class OpenGymMuscleMapCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      entity: "sensor.opengym_muscle_group_summary",
      title: "Muscle map",
      body: "",  // empty = follow the body type set in openGym
      view: "both",
      period: "week",     // week | 30d | 90d | all | planned (as in openGym; all but week are sets per week)
      mode: "sets",       // sets | fatigue | strength
      show_modes: true,   // Sets / Fatigue / Strength switch in the card
      target_sets: 0,
      color: "",
      // Own colour ranges per mode (any CSS colour); empty = the accent colour / openGym's colours.
      sets_low_color: "", sets_high_color: "",
      planned_low_color: "", planned_high_color: "",
      strength_floor_color: "", strength_full_color: "",
      fatigue_ready_color: "", fatigue_recovering_color: "", fatigue_fatigued_color: "",
      show_header: true,
      show_legend: true,
      show_details: true,
    };
  }

  static getStubConfig() { return { entity: "sensor.opengym_muscle_group_summary" }; }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
        { name: "title", selector: { text: {} } },
        { type: "grid", name: "", schema: [
          { name: "body", selector: { select: { mode: "dropdown", options: [
            { value: "male", label: "Male" }, { value: "female", label: "Female" },
          ] } } },
          { name: "view", selector: { select: { mode: "dropdown", options: [
            { value: "both", label: "Front and back" }, { value: "front", label: "Front" }, { value: "back", label: "Back" },
          ] } } },
          { name: "mode", selector: { select: { mode: "dropdown", options: [
            { value: "sets", label: "Sets" }, { value: "fatigue", label: "Fatigue (as in openGym)" },
            { value: "strength", label: "Strength (as in openGym)" },
          ] } } },
          { name: "period", selector: { select: { mode: "dropdown", options: [
            { value: "week", label: "This week" }, { value: "30d", label: "30 days (per week)" },
            { value: "90d", label: "90 days (per week)" }, { value: "all", label: "All time (per week)" },
            { value: "planned", label: "Planned (per week, from your plan)" },
          ] } } },
          { name: "target_sets", selector: { number: { min: 0, max: 100, mode: "box" } } },
        ] },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_legend", selector: { boolean: {} } },
          { name: "show_details", selector: { boolean: {} } },
          { name: "show_modes", selector: { boolean: {} } },
        ] },
        { name: "color", selector: { text: {} } },
        { type: "expandable", name: "", title: "Colours per mode", schema: [
          { type: "grid", name: "", schema: [
            { name: "sets_low_color", selector: { text: {} } }, { name: "sets_high_color", selector: { text: {} } },
            { name: "planned_low_color", selector: { text: {} } }, { name: "planned_high_color", selector: { text: {} } },
            { name: "strength_floor_color", selector: { text: {} } }, { name: "strength_full_color", selector: { text: {} } },
          ] },
          { type: "grid", name: "", schema: [
            { name: "fatigue_ready_color", selector: { text: {} } },
            { name: "fatigue_recovering_color", selector: { text: {} } },
            { name: "fatigue_fatigued_color", selector: { text: {} } },
          ] },
        ] },
      ],
      computeLabel: (s) => ({
        entity: "Muscle group summary sensor", title: "Title", body: "Body", view: "View", period: "Period (sets)", mode: "Show",
        show_modes: "Show the Sets / Fatigue / Strength switch",
        target_sets: "Sets for the darkest colour (0 = most trained muscle)",
        show_header: "Show header", show_legend: "Show legend", show_details: "Show details",
        color: "Colour (CSS, optional)",
        sets_low_color: "Sets: fewest", sets_high_color: "Sets: most",
        planned_low_color: "Planned: fewest", planned_high_color: "Planned: most",
        strength_floor_color: "Strength: floor (50%)", strength_full_color: "Strength: full (100%)",
        fatigue_ready_color: "Fatigue: ready", fatigue_recovering_color: "Fatigue: recovering", fatigue_fatigued_color: "Fatigue: fatigued",
      })[s.name],
    };
  }

  _signature() {
    const s = this._hass.states[this._config.entity];
    return s ? s.last_updated + JSON.stringify(s.attributes.muscle_load || null) + JSON.stringify(s.attributes.muscle_fatigue || null) + JSON.stringify(s.attributes.muscle_strength || null) + JSON.stringify(s.attributes.muscle_sets || null) + (this._period || "") + (this._selected || "") + this._modeNow + !!this._hass.themes?.darkMode : "missing";
  }

  /** The mode picked in the card wins over the configured one until the dashboard reloads. */
  get _modeNow() {
    const m = this._mode || this._config.mode;
    return m === "fatigue" && this._fatigue ? "fatigue" : m === "strength" && this._strength ? "strength" : "sets";
  }

  get _fatigue() { return this._hass.states[this._config.entity]?.attributes.muscle_fatigue || null; }

  get _strength() { return this._hass.states[this._config.entity]?.attributes.muscle_strength || null; }

  /** openGym's five strength steps (level 0 = floor at 50%, level 4 = full) on the accent colour. */
  _strengthFill(info) {
    const c = this._config;
    const level = info?.level ?? 0;
    if (c.strength_floor_color || c.strength_full_color) {
      return this._range(level / 4, c.strength_floor_color, c.strength_full_color);
    }
    return this._fill([0.12, 0.3, 0.5, 0.75, 1][level] ?? 0.12);
  }

  /** A point 0..1 between two colours; a missing end falls back to a faint or full accent. */
  _range(t, low, high) {
    const hi = high || "var(--mm-color)";
    const lo = low || `color-mix(in srgb, ${hi} 18%, var(--mm-idle))`;
    return `color-mix(in srgb, ${hi} ${Math.round(Math.max(0, Math.min(1, t)) * 100)}%, ${lo})`;
  }

  /** Fill for a sets level 0..1: the mode's own colour range when one is set, else the accent shades. */
  _setsFill(level) {
    if (!level) return "var(--mm-idle)";
    const c = this._config;
    const planned = this._periodNow === "planned";
    const low = (planned && c.planned_low_color) || c.sets_low_color;
    const high = (planned && c.planned_high_color) || c.sets_high_color;
    if (!low && !high) return this._fill(level);
    return this._range((level - 0.12) / 0.88, low, high);
  }

  _sinceTrained(info) {
    const w = info?.weeks_since;
    if (w == null) return "not trained";
    return w === 0 ? "trained this week" : `${w} week${w === 1 ? "" : "s"} since training`;
  }

  /** Fill for a fatigue value: green when ready, yellow while recovering, red when fatigued; stronger the higher it is. */
  _fatigueFill(info) {
    if (!info || !(info.fatigue >= 0.03)) return "var(--mm-idle)";
    const c = this._config;
    const col = info.status === "fatigued" ? (c.fatigue_fatigued_color || "var(--hc-soon)")
      : info.status === "recovering" ? (c.fatigue_recovering_color || "var(--hc-recovering)")
      : (c.fatigue_ready_color || "var(--hc-ready)");
    const strength = Math.round(35 + Math.min(1, info.fatigue) * 65);
    return `color-mix(in srgb, ${col} ${strength}%, var(--mm-idle))`;
  }

  _readyIn(info) {
    const h = info?.ready_in_hours;
    if (h == null) return "ready";
    return h < 1 ? "ready within the hour" : h < 48 ? `ready in ~${Math.round(h)} h` : `ready in ~${Math.round(h / 24)} days`;
  }

  /** The period picked in the card wins over the configured one; "7d" from older configs means this week. */
  get _periodNow() {
    const p = this._period || this._config.period;
    const v = p === "7d" ? "week" : p;
    return ["week", "30d", "90d", "all", "planned"].includes(v) ? v : "week";
  }

  _periodLabel(period) {
    return { week: "This week", "30d": "Last 30 days", "90d": "Last 90 days", all: "All time", planned: "Planned", "7d": "Last 7 days" }[period] || period;
  }

  _data() {
    const st = this._hass.states[this._config.entity];
    if (!st) return null;
    const ms = st.attributes.muscle_sets;
    if (ms) {
      const period = this._periodNow;
      const p = period === "planned" ? st.attributes.muscle_planned : ms[period];
      return { st, period, load: p || null, exercises: p?.exercises || {}, perWeek: !!p?.per_week };
    }
    // Older integration versions: rolling 7 or 30 days.
    const period = this._config.period === "30d" ? "30d" : "7d";
    const load = (st.attributes.muscle_load || {})[period] || null;
    const exercises = (st.attributes.muscle_load_exercises || {})[period] || {};
    return { st, period, load, exercises };
  }

  _level(sets, max) {
    if (!sets) return 0;
    const target = Number(this._config.target_sets) > 0 ? Number(this._config.target_sets) : max;
    return Math.max(0.12, Math.min(1, sets / (target || 1)));
  }

  /** Colour for a training level 0..1: a light tint for a few sets, a deep shade for the most. */
  _fill(level) {
    if (!level) return "var(--mm-idle)";
    const strength = Math.round(18 + level * 82);
    // On a light theme the most-trained muscles also get darker; on a dark theme full colour already stands out most.
    const deep = this._hass?.themes?.darkMode ? 0 : Math.round(Math.max(0, level - 0.5) * 2 * 30);
    return `color-mix(in srgb, color-mix(in srgb, var(--mm-color) ${100 - deep}%, black) ${strength}%, var(--mm-idle))`;
  }

  _figure(side, sets, max) {
    const female = (this._config.body || this._hass.states[this._config.entity]?.attributes.body) === "female";
    let shapes = side === "front" ? MM_FRONT : MM_BACK;
    if (female && side === "front") shapes = shapes.map(([g, d]) => [g, g === "chest" ? MM_FEMALE_CHEST : d]);
    const tf = (d) => (female ? mmWarp(d) : d);
    const sel = this._selected;
    const half = shapes.map(([g, d]) => {
      const path = tf(d);
      if (!g) return `<path class="base" d="${path}"/>`;
      if (this._modeNow === "fatigue") {
        const info = (this._fatigue || {})[g];
        const pct = Math.round((info?.fatigue || 0) * 100);
        return `<path class="m${sel === g ? " sel" : ""}${pct ? " on" : ""}" data-g="${g}" d="${path}" style="fill:${this._fatigueFill(info)}"><title>${esc(titleCase(g))}: ${pct}% fatigue · ${esc(this._readyIn(info))}</title></path>`;
      }
      if (this._modeNow === "strength") {
        const info = (this._strength || {})[g];
        const pct = Math.round((info?.strength ?? 0.5) * 100);
        return `<path class="m${sel === g ? " sel" : ""} on" data-g="${g}" d="${path}" style="fill:${this._strengthFill(info)}"><title>${esc(titleCase(g))}: ${pct}% strength · ${esc(this._sinceTrained(info))}</title></path>`;
      }
      const v = sets[g] || 0;
      return `<path class="m${sel === g ? " sel" : ""}${v ? " on" : ""}" data-g="${g}" d="${path}" style="fill:${this._setsFill(this._level(v, max))}"><title>${esc(titleCase(g))}: ${this._num(v, 1)} sets${this._wk ? " per week" : ""}</title></path>`;
    }).join("");
    const lines = (MM_LINES[side] || []).map((d) => `<path class="ln" d="${tf(d)}"/>`).join("");
    const hair = female ? MM_HAIR[side] : null;
    const hairBack = hair?.back ? `<path class="hair" d="${tf(hair.back)}"/>` : "";
    const hairTop = hair ? `<path class="hair" d="${tf(hair.top)}"/>` : "";
    const headFill = `<path class="base head" d="${tf(MM_HEAD)}"/>`;
    const halfSvg = `${hairBack}${headFill}${hairTop}${half}${lines}`;
    return `
      <figure class="fig">
        <svg viewBox="0 0 200 420" role="img" aria-label="${side === "front" ? "Front" : "Back"} view">
          <g>${halfSvg}</g>
          <g transform="matrix(-1 0 0 1 200 0)">${halfSvg}</g>
        </svg>
        <figcaption>${side === "front" ? "Front" : "Back"}</figcaption>
      </figure>`;
  }

  _modes() {
    if (this._config.show_modes === false || (!this._fatigue && !this._strength)) return "";
    const m = this._modeNow;
    const tab = (value, label) => `<button role="tab" class="${m === value ? "act" : ""}" data-mode="${value}" aria-selected="${m === value}">${label}</button>`;
    return `<div class="modes" role="tablist">
      ${tab("sets", "Sets")}${this._fatigue ? tab("fatigue", "Fatigue") : ""}${this._strength ? tab("strength", "Strength") : ""}
    </div>`;
  }

  _bodyStrength() {
    const c = this._config;
    const str = this._strength;
    const views = c.view === "front" ? ["front"] : c.view === "back" ? ["back"] : ["front", "back"];
    const onMap = Object.entries(str).filter(([g]) => MM_GROUPS_ON_MAP.has(g)).sort((a, b) => a[1].strength - b[1].strength);
    const full = onMap.filter(([, i]) => i.strength >= 1).length;
    const subtitle = `Retained strength · ${full} of ${onMap.length} at full`;
    const legend = c.show_legend !== false ? `
      <div class="legend steps">
        <span>50% <em>floor</em></span>
        ${[0, 1, 2, 3, 4].map((l) => `<i style="background:${this._strengthFill({ level: l })}"></i>`).join("")}
        <span>100% <em>full</em></span>
      </div>` : "";
    let details = "";
    if (c.show_details !== false) {
      const g = this._selected;
      if (!g) {
        const low = onMap.filter(([, i]) => i.strength < 1).slice(0, 5);
        details = low.length ? `<div class="top">${low.map(([m, i], n) => `
          <button class="chip rise" data-pick="${esc(m)}" style="--i:${n}">${esc(titleCase(m))} <b>${Math.round(i.strength * 100)}%</b></button>`).join("")}
          <span class="hint">Train again to reset it · tap a muscle for details</span></div>` : `<div class="hint">Every muscle is at full strength. Keep it up! 💪</div>`;
      } else {
        const info = str[g] || { strength: 0.5, level: 0, weeks_since: null };
        const pct = Math.round(info.strength * 100);
        details = `
          <div class="detail rise">
            <div class="detail-h">
              <span class="dot" style="--c:${this._strengthFill({ level: 4 })}"></span>
              <b>${esc(titleCase(g))}</b>
              <span class="detail-v">${pct}%</span>
              <button class="x" data-pick="" aria-label="Close"><ha-icon icon="mdi:close"></ha-icon></button>
            </div>
            <div class="fbar"><span style="width:${pct}%;background:${this._strengthFill(info)}"></span></div>
            <div class="hint">${esc(this._sinceTrained(info))} · train it again to reset it</div>
          </div>`;
      }
    }
    return `
      ${this._header("mdi:human", c.title, subtitle, `${onMap.length - full} below full`)}
      ${this._modes()}
      <div class="figs n${views.length}">${views.map((v) => this._figure(v, {}, 0)).join("")}</div>
      ${legend}
      ${details}`;
  }

  _bodyFatigue() {
    const c = this._config;
    const fat = this._fatigue;
    const views = c.view === "front" ? ["front"] : c.view === "back" ? ["back"] : ["front", "back"];
    const onMap = Object.entries(fat).filter(([g]) => MM_GROUPS_ON_MAP.has(g)).sort((a, b) => b[1].fatigue - a[1].fatigue);
    const count = (st) => onMap.filter(([, i]) => i.status === st).length;
    const subtitle = `Fatigue now · ${count("fatigued")} fatigued · ${count("recovering")} recovering`;
    const legend = c.show_legend !== false ? `
      <div class="legend zones">
        <span class="z"><i style="background:${this._fatigueFill({ fatigue: 0.15, status: "ready" })}"></i>Ready</span>
        <span class="z"><i style="background:${this._fatigueFill({ fatigue: 0.4, status: "recovering" })}"></i>Recovering</span>
        <span class="z"><i style="background:${this._fatigueFill({ fatigue: 0.8, status: "fatigued" })}"></i>Fatigued</span>
      </div>` : "";
    let details = "";
    if (c.show_details !== false) {
      const g = this._selected;
      if (!g) {
        const top = onMap.filter(([, i]) => i.fatigue >= 0.03).slice(0, 5);
        details = top.length ? `<div class="top">${top.map(([m, i], n) => `
          <button class="chip rise" data-pick="${esc(m)}" style="--i:${n}">${esc(titleCase(m))} <b style="color:${this._fatigueFill({ ...i, fatigue: 1 })}">${Math.round(i.fatigue * 100)}%</b></button>`).join("")}
          <span class="hint">Tap a muscle for details</span></div>` : `<div class="hint">Everything is recovered. Go train! 💪</div>`;
      } else {
        const info = fat[g] || { fatigue: 0, status: "ready" };
        const pct = Math.round(info.fatigue * 100);
        const ex = ((this._data()?.exercises) || {})[g] || [];
        details = `
          <div class="detail rise">
            <div class="detail-h">
              <span class="dot" style="--c:${this._fatigueFill({ ...info, fatigue: 1 })}"></span>
              <b>${esc(titleCase(g))}</b>
              <span class="detail-v" style="color:${this._fatigueFill({ ...info, fatigue: 1 })}">${pct}% · ${esc(info.status)}</span>
              <button class="x" data-pick="" aria-label="Close"><ha-icon icon="mdi:close"></ha-icon></button>
            </div>
            <div class="fbar"><span style="width:${pct}%;background:${this._fatigueFill({ ...info, fatigue: 1 })}"></span></div>
            <div class="hint">${esc(this._readyIn(info))}${info.recovering_in_hours != null ? ` · recovering in ~${Math.round(info.recovering_in_hours)} h` : ""}</div>
            ${ex.map((e) => `<div class="ex"><span>${esc(e.exercise)}${e.role === "secondary" ? ` <em>secondary</em>` : ""}</span><span>${this._num(e.sets)} sets</span></div>`).join("")}
          </div>`;
      }
    }
    return `
      ${this._header("mdi:human", c.title, subtitle, `${count("ready")} ready`)}
      ${this._modes()}
      <div class="figs n${views.length}">${views.map((v) => this._figure(v, {}, 0)).join("")}</div>
      ${legend}
      ${details}`;
  }

  _body() {
    const c = this._config;
    const d = this._data();
    if (!d) return this._header("mdi:human", c.title) + this._missing(c.entity);
    if (this._modeNow === "fatigue") return this._bodyFatigue();
    if (this._modeNow === "strength") return this._bodyStrength();
    const periodLabel = this._periodLabel(d.period);
    const wk = d.perWeek ? "/wk" : "";
    this._wk = wk;
    if (!d.load) {
      return this._header("mdi:human", c.title, periodLabel) +
        `<div class="empty"><ha-icon icon="mdi:update"></ha-icon>Update the openGym to HA integration to show the muscle map</div>`;
    }
    const sets = d.load.sets || {};
    const mapped = Object.entries(sets).filter(([g]) => MM_GROUPS_ON_MAP.has(g));
    const max = Math.max(0, ...mapped.map(([, v]) => v));
    const views = c.view === "front" ? ["front"] : c.view === "back" ? ["back"] : ["front", "back"];
    const subtitle = d.period === "planned"
      ? `Planned · ${this._num(d.load.total_sets, 1)} sets/wk · ${this._num(d.load.sessions, 1)} sessions`
      : `${periodLabel} · ${this._num(d.load.total_sets, 1)} sets${wk} · ${this._num(d.load.workouts)} workouts`;
    const badge = `${mapped.length} muscles`;

    const legendMax = Number(c.target_sets) > 0 ? Number(c.target_sets) : max;
    const legend = c.show_legend !== false ? `
      <div class="legend">
        <span>0</span><span class="grad" style="background:linear-gradient(90deg, ${this._setsFill(0.12)}, ${this._setsFill(0.55)}, ${this._setsFill(1)})"></span><span>${this._num(legendMax, 1)}${Number(c.target_sets) > 0 ? "+" : ""} sets${wk}</span>
      </div>` : "";

    const other = Object.entries(sets).filter(([g]) => !MM_GROUPS_ON_MAP.has(g));
    const otherHtml = other.length ? `<div class="other">${other.map(([g, v]) =>
      `<span class="chip">${esc(titleCase(g))} <b>${this._num(v, 1)}</b></span>`).join("")}</div>` : "";

    return `
      ${this._header("mdi:human", c.title, subtitle, badge)}
      ${this._modes()}${this._periods(d)}
      <div class="figs n${views.length}">${views.map((v) => this._figure(v, sets, max)).join("")}</div>
      ${legend}
      ${c.show_details !== false ? this._details(d, sets, mapped) : ""}
      ${otherHtml}`;
  }

  /** Week / 30d / 90d / All, like openGym's period picker (only with an integration that sends muscle_sets). */
  _periods(d) {
    if (this._config.show_modes === false || !d.st.attributes.muscle_sets) return "";
    const tab = (value, label) => `<button role="tab" class="${d.period === value ? "act" : ""}" data-period="${value}" aria-selected="${d.period === value}">${label}</button>`;
    const planned = d.st.attributes.muscle_planned ? tab("planned", "Planned") : "";
    return `<div class="modes periods" role="tablist">${tab("week", "Week")}${tab("30d", "30d")}${tab("90d", "90d")}${tab("all", "All")}${planned}</div>`;
  }

  _details(d, sets, mapped) {
    const g = this._selected;
    if (!g) {
      const top = mapped.slice(0, 5);
      if (!top.length) return `<div class="hint">${d.period === "planned" ? "No plan with routines yet" : "No training in this period"}</div>`;
      return `<div class="top">${top.map(([m, v], i) => `
        <button class="chip rise" data-pick="${esc(m)}" style="--i:${i}">${esc(titleCase(m))} <b>${this._num(v, 1)}</b></button>`).join("")}
        <span class="hint">Tap a muscle for details</span></div>`;
    }
    const list = d.exercises[g] || [];
    return `
      <div class="detail rise">
        <div class="detail-h">
          <span class="dot" style="--c:var(--mm-color)"></span>
          <b>${esc(titleCase(g))}</b>
          <span class="detail-v">${this._num(sets[g] || 0, 1)} sets${d.perWeek ? " / week" : ""}</span>
          <button class="x" data-pick="" aria-label="Close"><ha-icon icon="mdi:close"></ha-icon></button>
        </div>
        ${list.length ? list.map((e) => `
          <div class="ex"><span>${esc(e.exercise)}${e.role === "secondary" ? ` <em>secondary</em>` : ""}</span><span>${this._num(e.sets, 1)} sets${d.perWeek ? "/wk" : ""}</span></div>`).join("")
          : `<div class="hint">${d.period === "planned" ? "Not in your plan" : "Not trained in this period"}</div>`}
      </div>`;
  }

  _pick(g) {
    this._selected = g && g !== this._selected ? g : null;
    this._sig = null;
    this._update(true);
  }

  _bind() {
    const root = this.shadowRoot;
    root.querySelectorAll("path.m").forEach((p) => p.addEventListener("click", () => this._pick(p.dataset.g)));
    root.querySelectorAll("[data-pick]").forEach((b) => b.addEventListener("click", () => this._pick(b.dataset.pick)));
    root.querySelectorAll("[data-period]").forEach((b) => b.addEventListener("click", () => {
      this._period = b.dataset.period;
      this._selected = null;
      this._sig = null;
      this._update(true);
    }));
    root.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => {
      this._mode = b.dataset.mode;
      this._selected = null;
      this._sig = null;
      this._update(true);
    }));
    root.querySelector(".head-icon")?.addEventListener("click", () => fireMoreInfo(this, this._config.entity));
  }

  _draw() {
    super._draw();
    const color = this._config.color;
    if (color) this.style.setProperty("--mm-color", color);
    else this.style.removeProperty("--mm-color");
  }

  static get css() {
    return `
      :host { --mm-color: var(--hc-accent); --mm-idle: color-mix(in srgb, var(--hc-text) 11%, transparent); --mm-gap: var(--ha-card-background, var(--card-background-color, #1c1f23)); }
      .figs { display: grid; gap: 8px; justify-items: center; }
      .figs.n2 { grid-template-columns: 1fr 1fr; }
      .fig { margin: 0; width: 100%; max-width: 230px; text-align: center; }
      .fig svg { width: 100%; height: auto; display: block; overflow: visible; }
      .fig figcaption { font-size: 11px; font-weight: 700; letter-spacing: .6px; text-transform: uppercase; color: var(--hc-muted); margin-top: 4px; }
      .base { fill: color-mix(in srgb, var(--hc-text) 7%, transparent); }
      .hair { fill: color-mix(in srgb, var(--hc-text) 16%, transparent); }
      .m { stroke: var(--mm-gap); stroke-width: 1.2; stroke-linejoin: round; cursor: pointer; transition: fill .4s ease, opacity .2s; }
      .m:hover { opacity: .8; }
      .m.sel { stroke: var(--hc-text); stroke-width: 1.6; }
      .ln { fill: none; stroke: var(--mm-gap); stroke-width: 1.1; stroke-linecap: round; opacity: .7; pointer-events: none; }
      .legend { display: flex; align-items: center; gap: 8px; margin: 14px auto 0; max-width: 320px; font-size: 11px; color: var(--hc-muted); font-variant-numeric: tabular-nums; }
      .legend .grad { flex: 1; height: 8px; border-radius: 999px; }
      .top { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 16px; }
      .top .chip b, .other .chip b { font-weight: 700; color: var(--mm-color); }
      .hint { font-size: 12px; color: var(--hc-muted); }
      .top .hint { margin-left: 4px; }
      .detail { margin-top: 16px; padding: 12px 14px; border-radius: 12px; background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .detail-h { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
      .detail-h b { font-size: 14px; }
      .detail-v { color: var(--mm-color); font-weight: 650; font-size: 13px; }
      .detail-h .x { margin-left: auto; color: var(--hc-muted); --mdc-icon-size: 18px; display: grid; }
      .ex { display: flex; justify-content: space-between; gap: 12px; padding: 5px 0; font-size: 13px; border-top: 1px solid var(--hc-line); }
      .ex span:last-child { color: var(--hc-muted); white-space: nowrap; font-variant-numeric: tabular-nums; }
      .ex em { font-style: normal; font-size: 11px; color: var(--hc-muted); margin-left: 4px; }
      .other { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
      .other .chip { font-weight: 500; color: var(--hc-muted); }
      .head-icon { cursor: pointer; }
      .modes { display: inline-flex; gap: 2px; padding: 3px; margin: -6px 0 10px; border-radius: 999px; background: var(--hc-track); }
      .modes button { padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; color: var(--hc-muted); }
      .modes.periods { margin-left: 6px; }
      .modes button.act { color: var(--hc-text); background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .legend.zones { justify-content: center; gap: 14px; }
      .legend .z { display: inline-flex; align-items: center; gap: 6px; }
      .legend .z i { width: 12px; height: 12px; border-radius: 4px; }
      .legend.steps { justify-content: center; gap: 4px; }
      .legend.steps i { width: 18px; height: 12px; border-radius: 4px; }
      .legend.steps span { margin: 0 4px; }
      .legend.steps em { font-style: normal; opacity: .7; }
      .fbar { height: 8px; border-radius: 999px; background: var(--hc-track); overflow: hidden; margin: 6px 0 6px; }
      .fbar span { display: block; height: 100%; border-radius: inherit; }
    `;
  }
}

/* ============================================================== EFFORT CARD */

const EFFORT_BINS = [
  { key: "10", label: "RPE 10", opt: "rpe10_color", mix: 100 },
  { key: "9", label: "RPE 9", opt: "rpe9_color", mix: 72 },
  { key: "8", label: "RPE 8", opt: "rpe8_color", mix: 50 },
  { key: "7", label: "RPE 7", opt: "rpe7_color", mix: 34 },
  { key: "6", label: "RPE ≤ 6", opt: "rpe6_color", mix: 0 },
];
const EFFORT_PERIODS = [["30d", "30d"], ["90d", "90d"], ["1y", "1Y"], ["all", "All"]];

class OpenGymEffortCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      entity: "sensor.opengym_effort",
      title: "Effort",
      period: "90d",          // 30d | 90d | 1y | all
      show_header: true,
      show_periods: true,
      show_chart: true,
      show_distribution: true,
      // Own colours (any CSS colour); empty = openGym's ramp on the accent colour, grey for RPE 6 and below.
      rpe10_color: "", rpe9_color: "", rpe8_color: "", rpe7_color: "", rpe6_color: "",
      line_color: "",         // the week-by-week line; empty = the RPE 10 colour
    };
  }

  static getStubConfig() { return { entity: "sensor.opengym_effort" }; }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { domain: "sensor" } } },
        { name: "title", selector: { text: {} } },
        { name: "period", selector: { select: { mode: "dropdown", options: [
          { value: "30d", label: "30 days" }, { value: "90d", label: "90 days" },
          { value: "1y", label: "1 year" }, { value: "all", label: "All time" },
        ] } } },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_periods", selector: { boolean: {} } },
          { name: "show_chart", selector: { boolean: {} } },
          { name: "show_distribution", selector: { boolean: {} } },
        ] },
        { type: "expandable", name: "", title: "Colours", schema: [
          { type: "grid", name: "", schema: [
            { name: "rpe10_color", selector: { text: {} } }, { name: "rpe9_color", selector: { text: {} } },
            { name: "rpe8_color", selector: { text: {} } }, { name: "rpe7_color", selector: { text: {} } },
            { name: "rpe6_color", selector: { text: {} } }, { name: "line_color", selector: { text: {} } },
          ] },
        ] },
      ],
      computeLabel: (s) => ({
        entity: "Effort sensor", title: "Title", period: "Period",
        show_header: "Show header", show_periods: "Show the period switch", show_chart: "Show week by week", show_distribution: "Show where the sets land",
        rpe10_color: "RPE 10", rpe9_color: "RPE 9", rpe8_color: "RPE 8", rpe7_color: "RPE 7", rpe6_color: "RPE 6 and below",
        line_color: "Line (week by week)",
      })[s.name],
    };
  }

  _signature() {
    const s = this._hass.states[this._config.entity];
    return s ? s.last_updated + JSON.stringify(s.attributes.periods || null) + (this._period || "") : "missing";
  }

  get _periodNow() {
    const p = this._period || this._config.period;
    return EFFORT_PERIODS.some(([v]) => v === p) ? p : "90d";
  }

  _binColor(bin) {
    const own = this._config[bin.opt];
    if (own) return own;
    return bin.mix ? `color-mix(in srgb, var(--hc-accent) ${bin.mix}%, var(--ef-dim))` : "var(--ef-tail)";
  }

  _chart(weeks) {
    if (weeks.length < 2) return "";
    const W = 320, H = 130, L = 46, R = 8, T = 8, B = 22;
    const t0 = Date.parse(weeks[0].week), t1 = Date.parse(weeks[weeks.length - 1].week);
    const lo = Math.min(7, ...weeks.map((w) => w.rpe)), hi = 10;
    const x = (w) => L + ((Date.parse(w.week) - t0) / Math.max(1, t1 - t0)) * (W - L - R);
    const y = (v) => T + (1 - (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * (H - T - B);
    const pts = weeks.map((w) => `${x(w).toFixed(1)},${y(w.rpe).toFixed(1)}`);
    const line = this._config.line_color || this._binColor(EFFORT_BINS[0]);
    const grid = [10, 8].filter((v) => v >= lo).map((v) =>
      `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="gl"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">RPE ${v}</text>`).join("");
    // A label at the start of every other month that the chart spans.
    const months = [];
    const d = new Date(t0); d.setDate(1); d.setMonth(d.getMonth() + 1);
    const span = (t1 - t0) / 86400000;
    const step = span > 400 ? 3 : span > 120 ? 2 : 1;
    for (; d.getTime() <= t1; d.setMonth(d.getMonth() + step)) {
      const xx = L + ((d.getTime() - t0) / Math.max(1, t1 - t0)) * (W - L - R);
      months.push(`<line x1="${xx}" x2="${xx}" y1="${T}" y2="${H - B}" class="gl v"/><text x="${xx}" y="${H - 6}" text-anchor="middle">${esc(d.toLocaleDateString(this._locale, { month: "short" }))}</text>`);
    }
    const last = weeks[weeks.length - 1];
    const tip = (w) => `${esc(new Date(w.week).toLocaleDateString(this._locale, { day: "numeric", month: "short" }))}: RPE ${this._num(w.rpe, 1)} · ${w.sets} sets`;
    return `
      <div class="sec">Week by week <span class="hint">↑ harder</span></div>
      <svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Week by week">
        <defs><linearGradient id="efg" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stop-color="${esc(line)}" stop-opacity=".28"/><stop offset="1" stop-color="${esc(line)}" stop-opacity="0"/>
        </linearGradient></defs>
        ${months.join("")}${grid}
        <polygon points="${L},${H - B} ${pts.join(" ")} ${x(last).toFixed(1)},${H - B}" fill="url(#efg)"/>
        <polyline points="${pts.join(" ")}" fill="none" stroke="${esc(line)}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>
        ${weeks.map((w) => `<circle cx="${x(w).toFixed(1)}" cy="${y(w.rpe).toFixed(1)}" r="6" class="hit"><title>${tip(w)}</title></circle>`).join("")}
        <circle cx="${x(last).toFixed(1)}" cy="${y(last.rpe).toFixed(1)}" r="4.5" fill="${esc(line)}"/>
      </svg>`;
  }

  _body() {
    const c = this._config;
    const st = this._hass.states[c.entity];
    if (!st) return this._header("mdi:speedometer", c.title) + this._missing(c.entity);
    const periods = st.attributes.periods;
    if (!periods) return this._header("mdi:speedometer", c.title) + `<div class="empty">Update the openGym to HA integration to show effort</div>`;
    const period = this._periodNow;
    const p = periods[period] || {};
    const est = p.estimated;
    const tabs = c.show_periods !== false ? `<div class="modes" role="tablist">${EFFORT_PERIODS.map(([v, l]) =>
      `<button role="tab" class="${v === period ? "act" : ""}" data-period="${v}" aria-selected="${v === period}">${l}</button>`).join("")}</div>` : "";
    const subtitle = `How close to failure${est ? " · estimated" : ""}`;
    if (!p.sets) return `${this._header("mdi:speedometer", c.title, subtitle)}${tabs}<div class="hint">No finished sets in this period.</div>`;
    const avg = p.average_rpe;
    const hero = `
      <div class="hero">
        <span class="big">${avg == null ? "–" : `<span data-count="${avg}" data-decimals="${Number.isInteger(avg) ? 0 : 1}" data-locale="${esc(this._locale || "")}">${this._num(avg, 1)}</span>`} <small>RPE</small></span>
        <span class="hint">average effort</span>
      </div>
      <div class="sub">${p.hard_pct != null ? `<b>${p.hard_pct}%</b> at RPE 7 or harder · ` : ""}<span class="hint">${est
        ? `${this._num(p.rated)} rated · ${this._num(p.estimated_sets)} estimated of ${this._num(p.sets)} sets`
        : `${this._num(p.rated)} of ${this._num(p.sets)} finished sets rated`}</span></div>
      ${est ? `<div class="hint note">Estimated from your weights, taking your best set of the last 90 days as all-out. Rate a few sets and this turns into the real thing.</div>` : ""}`;
    const chart = c.show_chart !== false ? this._chart(p.weeks || []) : "";
    let dist = "";
    if (c.show_distribution !== false) {
      const hist = p.histogram || {};
      const bins = EFFORT_BINS.map((b) => ({ ...b, color: this._binColor(b), n: hist[b.key]?.sets || 0, pct: hist[b.key]?.pct || 0 }));
      const total = bins.reduce((s, b) => s + b.n, 0) || 1;
      dist = `
        <div class="sec">Where the sets land</div>
        <div class="stack">${bins.filter((b) => b.n).map((b) => `<span style="flex:${b.n / total};background:${b.color}" title="${b.label}: ${b.n}"></span>`).join("")}</div>
        <div class="bins">${bins.map((b) => `
          <div class="bin"><i style="background:${b.color}"></i><span>${b.label}</span><b>${b.n ? `${this._num(b.n)} · ${b.pct}%` : "–"}</b></div>`).join("")}
        </div>
        <div class="hint foot">Most working sets belong close to failure, not at it. Half at the floor and half at the top still average out to a healthy-looking middle.</div>`;
    }
    return `${this._header("mdi:speedometer", c.title, subtitle)}${tabs}${hero}${chart}${dist}`;
  }

  _bind() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-period]").forEach((b) => b.addEventListener("click", () => {
      this._period = b.dataset.period;
      this._sig = null;
      this._update(true);
    }));
    root.querySelector(".head-icon")?.addEventListener("click", () => fireMoreInfo(this, this._config.entity));
  }

  static get css() {
    return `
      :host { --ef-dim: color-mix(in srgb, var(--hc-text) 14%, transparent); --ef-tail: color-mix(in srgb, var(--hc-text) 30%, transparent); }
      .head-icon { cursor: pointer; }
      .modes { display: inline-flex; gap: 2px; padding: 3px; margin: -6px 0 12px; border-radius: 999px; background: var(--hc-track); }
      .modes button { padding: 4px 14px; border-radius: 999px; font-size: 12px; font-weight: 600; color: var(--hc-muted); }
      .modes button.act { color: var(--hc-text); background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .hero { display: flex; align-items: baseline; gap: 10px; }
      .big { font-size: 34px; font-weight: 800; letter-spacing: -.5px; font-variant-numeric: tabular-nums; }
      .big small { font-size: 22px; font-weight: 800; }
      .sub { font-size: 13px; margin-top: 2px; }
      .hint { font-size: 12px; color: var(--hc-muted); }
      .note { margin-top: 6px; line-height: 1.4; }
      .sec { font-size: 12px; font-weight: 650; color: var(--hc-muted); margin: 16px 0 6px; }
      .sec .hint { font-weight: 500; margin-left: 6px; }
      .chart { width: 100%; height: auto; display: block; overflow: visible; }
      .chart text { font-size: 9.5px; fill: var(--hc-muted); font-variant-numeric: tabular-nums; }
      .chart .gl { stroke: var(--hc-line); stroke-width: 1; }
      .chart .gl.v { opacity: .6; }
      .chart .hit { fill: transparent; cursor: default; }
      .stack { display: flex; gap: 2px; height: 12px; border-radius: 999px; overflow: hidden; background: var(--hc-track); }
      .stack span { display: block; height: 100%; min-width: 3px; }
      .bins { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 18px; margin-top: 10px; font-size: 13px; }
      .bin { display: flex; align-items: center; gap: 8px; }
      .bin i { width: 11px; height: 11px; border-radius: 3px; flex: none; }
      .bin span { color: var(--hc-muted); }
      .bin b { margin-left: auto; font-weight: 600; font-variant-numeric: tabular-nums; }
      .foot { margin-top: 12px; line-height: 1.4; }
      .empty { padding: 14px; color: var(--hc-muted); font-size: 13px; }
    `;
  }
}

/* =================================================== EXERCISE PROGRESS CARD */

const PROGRESS_PERIODS = [["1m", "1M", 30], ["3m", "3M", 91], ["1y", "1Y", 365], ["all", "All", 0]];
const PROGRESS_CHARTS = [["top", "Top set"], ["e1rm", "Est. 1RM"], ["effort", "Effort"], ["max", "Max reps"]];

class OpenGymExerciseProgressCard extends OpenGymBaseCard {
  static get defaults() {
    return {
      title: "Exercise progress",
      entity_prefix: "sensor.opengym_",
      account_entity: "",
      exercise: "",           // exercise sensor or name to open on; empty = your first key lift, else the heaviest
      chart: "top",           // top | e1rm | effort | max
      period: "all",          // 1m | 3m | 1y | all
      show_header: true,
      show_picker: true,
      show_charts: true,
      show_periods: true,
      show_sessions: true,
      sessions: 5,
      show_start: true,       // on All: your first session under the recent ones
      line_color: "",         // empty = the accent colour
      rpe_color: "",          // the RPE tag in the session list; empty = openGym's gold
    };
  }

  static getStubConfig() { return {}; }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "exercise", selector: { entity: { domain: "sensor" } } },
        { type: "grid", name: "", schema: [
          { name: "chart", selector: { select: { mode: "dropdown", options: PROGRESS_CHARTS.map(([value, label]) => ({ value, label })) } } },
          { name: "period", selector: { select: { mode: "dropdown", options: PROGRESS_PERIODS.map(([value, label]) => ({ value, label })) } } },
        ] },
        { type: "grid", name: "", schema: [
          { name: "show_header", selector: { boolean: {} } },
          { name: "show_picker", selector: { boolean: {} } },
          { name: "show_charts", selector: { boolean: {} } },
          { name: "show_periods", selector: { boolean: {} } },
          { name: "show_sessions", selector: { boolean: {} } },
          { name: "sessions", selector: { number: { min: 0, max: 20, mode: "box" } } },
          { name: "show_start", selector: { boolean: {} } },
        ] },
        { type: "expandable", name: "", title: "Colours and accounts", schema: [
          { type: "grid", name: "", schema: [
            { name: "line_color", selector: { text: {} } },
            { name: "rpe_color", selector: { text: {} } },
          ] },
          { name: "account_entity", selector: { entity: { domain: "sensor" } } },
          { name: "entity_prefix", selector: { text: {} } },
        ] },
      ],
      computeLabel: (s) => ({
        title: "Title", exercise: "Open on exercise (optional)", chart: "Chart", period: "Period",
        show_header: "Show header", show_picker: "Show the exercise picker", show_charts: "Show the chart switch",
        show_periods: "Show the period switch", show_sessions: "Show recent sessions", sessions: "Recent sessions", show_start: "Show your first session on All",
        line_color: "Line colour", rpe_color: "RPE tag colour",
        account_entity: "Account (any openGym sensor of the person, for several accounts)", entity_prefix: "Entity prefix",
      })[s.name],
    };
  }

  _entities() {
    const prefix = this._config.entity_prefix || "sensor.opengym_";
    const entry = this._config.account_entity ? this._hass.states[this._config.account_entity]?.attributes.opengym_entry : null;
    return Object.keys(this._hass.states).filter((e) => {
      const a = this._hass.states[e].attributes;
      if (entry ? a.opengym_entry !== entry : !e.startsWith(prefix)) return false;
      return Array.isArray(a.progress) && a.progress.length > 0;
    });
  }

  /** Key lifts first (in your openGym order), then heaviest first, as openGym's picker. */
  _ordered(ents) {
    const cur = (e) => { const p = this._hass.states[e].attributes.progress; const l = p[p.length - 1]; return l.w || l.max_reps || 0; };
    const name = (e) => this._hass.states[e].attributes.exercise || e;
    return ents.sort((a, b) => {
      const ka = this._hass.states[a].attributes.key_lift || 99, kb = this._hass.states[b].attributes.key_lift || 99;
      return ka - kb || cur(b) - cur(a) || name(a).localeCompare(name(b));
    });
  }

  _signature() {
    const ents = this._entities();
    return ents.map((e) => e + this._hass.states[e].last_updated).join("|") + `|${this._ex || ""}|${this._chartPick || ""}|${this._period || ""}`;
  }

  _current(ents) {
    if (this._ex && ents.includes(this._ex)) return this._ex;
    const want = String(this._config.exercise || "").toLowerCase();
    if (want) {
      const hit = ents.find((e) => e === want || String(this._hass.states[e].attributes.exercise || "").toLowerCase() === want);
      if (hit) return hit;
    }
    return ents[0];
  }

  _axis(lo, hi) {
    const span = hi - lo || Math.abs(hi) || 1;
    const raw = span / 4, mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
    const ticks = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) ticks.push(Math.round(v * 1000) / 1000);
    return ticks;
  }

  _chart(pts, unit, dots) {
    if (pts.length < 2) return `<div class="hint empty">A line needs two workouts in this period.</div>`;
    const W = 320, H = 150, L = 34, R = 10, T = 10, B = 22;
    const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
    let lo = Math.min(...pts.map((p) => p.y)), hi = Math.max(...pts.map((p) => p.y));
    const pad = (hi - lo) * 0.12 || Math.max(1, hi * 0.1);
    lo = Math.max(0, lo - pad); hi += pad;
    const x = (t) => L + ((t - t0) / Math.max(1, t1 - t0)) * (W - L - R);
    const y = (v) => T + (1 - (v - lo) / Math.max(1e-9, hi - lo)) * (H - T - B);
    const line = this._config.line_color || "var(--hc-accent)";
    const grid = this._axis(lo, hi).map((v) =>
      `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" class="gl"/><text x="${L - 6}" y="${(y(v) + 3.5).toFixed(1)}" text-anchor="end">${this._num(v, 1)}</text>`).join("");
    const months = [];
    const span = (t1 - t0) / DAY;
    const step = span > 500 ? 3 : span > 200 ? 2 : 1;
    if (span > 45) {
      const d = new Date(t0); d.setDate(1); d.setMonth(d.getMonth() + 1); d.setHours(0, 0, 0, 0);
      for (; d.getTime() <= t1; d.setMonth(d.getMonth() + step)) {
        const xx = x(d.getTime());
        months.push(`<line x1="${xx.toFixed(1)}" x2="${xx.toFixed(1)}" y1="${T}" y2="${H - B}" class="gl v"/><text x="${xx.toFixed(1)}" y="${H - 6}" text-anchor="middle">${esc(d.toLocaleDateString(this._locale, { month: "short" }))}</text>`);
      }
    } else {
      [pts[0], pts[pts.length - 1]].forEach((p, i) => months.push(`<text x="${x(p.t).toFixed(1)}" y="${H - 6}" text-anchor="${i ? "end" : "start"}">${esc(new Date(p.t).toLocaleDateString(this._locale, { day: "numeric", month: "short" }))}</text>`));
    }
    const xy = pts.map((p) => `${x(p.t).toFixed(1)},${y(p.y).toFixed(1)}`);
    const last = pts[pts.length - 1];
    const tip = (p) => `${esc(new Date(p.t).toLocaleDateString(this._locale, { day: "numeric", month: "short", year: "numeric" }))}: ${esc(p.label)}`;
    // A fuller dot means less left in the tank (openGym: RIR 0 full, 4+ faint); unrated sessions get none.
    const marks = dots ? pts.filter((p) => p.m != null).map((p) =>
      `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.y).toFixed(1)}" r="${(3 + 4 * p.m).toFixed(1)}" fill="${esc(line)}" fill-opacity="${(0.25 + 0.75 * p.m).toFixed(2)}"/>`).join("") : "";
    return `
      <svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Exercise progress (${esc(unit)})">
        <defs><linearGradient id="epg" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0" stop-color="${esc(line)}" stop-opacity=".25"/><stop offset="1" stop-color="${esc(line)}" stop-opacity="0"/>
        </linearGradient></defs>
        ${months.join("")}${grid}
        <polygon points="${x(t0).toFixed(1)},${H - B} ${xy.join(" ")} ${x(last.t).toFixed(1)},${H - B}" fill="url(#epg)"/>
        <polyline points="${xy.join(" ")}" fill="none" stroke="${esc(line)}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>
        ${marks}
        ${dots && last.m != null ? "" : `<circle cx="${x(last.t).toFixed(1)}" cy="${y(last.y).toFixed(1)}" r="4.5" fill="${esc(line)}"/>`}
        ${pts.map((p) => `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.y).toFixed(1)}" r="7" class="hit"><title>${tip(p)}</title></circle>`).join("")}
      </svg>`;
  }

  _body() {
    const c = this._config;
    const icon = "mdi:chart-line";
    const ents = this._ordered(this._entities());
    if (!ents.length) return this._header(icon, c.title) + `<div class="empty">No exercise history yet. Update the openGym to HA integration to 1.6.0 or newer.</div>`;
    const cur = this._current(ents);
    const a = this._hass.states[cur].attributes;
    const unit = a.weight_unit || "kg";
    const prog = a.progress.map((p) => ({ ...p, t: Date.parse(`${p.date}T12:00:00`) }));
    const loaded = prog.some((p) => p.w);
    const rated = prog.filter((p) => p.rpe != null).length;
    const charts = PROGRESS_CHARTS.filter(([k]) =>
      k === "top" || (k === "e1rm" && prog.some((p) => p.e1rm)) || (k === "effort" && rated >= 3) || (k === "max" && loaded));
    const want = this._chartPick || c.chart;
    const chart = charts.some(([k]) => k === want) ? want : "top";
    const per = PROGRESS_PERIODS.find(([k]) => k === (this._period || c.period)) || PROGRESS_PERIODS[3];
    const from = per[2] ? Date.now() - per[2] * DAY : -Infinity;
    const label = (e) => { const s = this._hass.states[e].attributes; const l = s.progress[s.progress.length - 1];
      return `${s.exercise || e}${l.w ? ` · ${this._num(l.w, 2)} ${s.weight_unit || "kg"}` : l.max_reps ? ` · ${l.max_reps} reps` : ""}`; };

    const picker = c.show_picker !== false ? `
      <label class="pick"><span>Exercise</span>
        <select data-ex>${ents.map((e) => `<option value="${esc(e)}"${e === cur ? " selected" : ""}>${esc(label(e))}</option>`).join("")}</select>
      </label>` : "";
    const keys = ents.filter((e) => this._hass.states[e].attributes.key_lift);
    const chips = c.show_picker !== false && keys.length > 1 ? `<div class="chips">${keys.map((e) =>
      `<button class="chip${e === cur ? " act" : ""}" data-key="${esc(e)}">${esc(this._hass.states[e].attributes.exercise || e)}</button>`).join("")}</div>` : "";
    const chartTabs = c.show_charts !== false && charts.length > 1 ? `<div class="modes" role="tablist">${charts.map(([k, l]) =>
      `<button role="tab" class="${k === chart ? "act" : ""}" data-chart="${k}">${l}</button>`).join("")}</div>` : "";
    const periodTabs = c.show_periods !== false ? `<div class="modes wide" role="tablist">${PROGRESS_PERIODS.map(([k, l]) =>
      `<button role="tab" class="${k === per[0] ? "act" : ""}" data-period="${k}">${l}</button>`).join("")}</div>` : "";

    let pts, yUnit, caption, best;
    const rpeTxt = (p) => (p.rpe != null ? ` · RPE ${this._num(p.rpe, 1)}` : "");
    if (chart === "e1rm") {
      pts = prog.filter((p) => p.e1rm).map((p) => ({ t: p.t, y: p.e1rm, label: `${this._num(p.e1rm, 1)} ${unit} (from ${this._num(p.w, 2)}×${p.r})` }));
      yUnit = unit; best = Math.max(...pts.map((p) => p.y));
      caption = `Estimated 1RM per workout (Epley) · Best: <b>${this._num(best, 1)} ${esc(unit)}</b>`;
    } else if (chart === "effort") {
      pts = prog.filter((p) => p.rpe != null).map((p) => ({ t: p.t, y: p.rpe, label: `RPE ${this._num(p.rpe, 1)}` }));
      yUnit = "RPE"; caption = "Average RPE of the rated sets per workout · ↑ harder";
    } else if (chart === "max") {
      pts = prog.map((p) => ({ t: p.t, y: p.max_reps, label: `${p.max_reps} reps` }));
      yUnit = "reps"; best = Math.max(...pts.map((p) => p.y));
      caption = `Most reps in one set per workout · Best: <b>${best}</b>`;
    } else if (loaded) {
      pts = prog.filter((p) => p.w).map((p) => ({ t: p.t, y: p.w, m: p.rpe == null ? null : 1 - Math.min(4, Math.max(0, 10 - p.rpe)) / 4, label: `${this._num(p.w, 2)}×${p.r}${rpeTxt(p)}` }));
      yUnit = unit; best = Math.max(...pts.map((p) => p.y));
      caption = `Best set weight per workout · Best: <b>${this._num(best, 2)} ${esc(unit)}</b>`
        + (rated ? `<div class="hint note">A fuller dot means less left in the tank. The same weight at a lower RPE is progress the line alone doesn't show.</div>` : "");
    } else {
      pts = prog.map((p) => ({ t: p.t, y: p.max_reps, m: p.rpe == null ? null : 1 - Math.min(4, Math.max(0, 10 - p.rpe)) / 4, label: `${p.max_reps} reps${rpeTxt(p)}` }));
      yUnit = "reps"; best = Math.max(...pts.map((p) => p.y));
      caption = `Most reps per workout · Best: <b>${best}</b>`;
    }
    const shown = pts.filter((p) => p.t >= from);
    const graph = this._chart(shown, yUnit, chart === "top");

    let rows = "";
    const n = Math.max(0, Number(c.sessions ?? 5));
    if (c.show_sessions !== false && n) {
      const tag = c.rpe_color || "var(--og-gold)";
      const row = (p, start) => `
        <div class="row${start ? " start" : ""}"><span class="d">${esc(new Date(p.t).toLocaleDateString(this._locale, { weekday: "short", day: "numeric", month: "short", ...(start ? { year: "numeric" } : {}) }))}${start ? ` <span class="tag">Start</span>` : ""}</span>
          <b>${p.w ? `${this._num(p.w, 2)}×${p.r}` : `${p.max_reps} reps`}</b>
          <span class="rpe">${p.rpe != null ? `<i style="background:${esc(tag)}"></i>RPE ${this._num(p.rpe, 1)}` : ""}</span></div>`;
      // On All, the very first session closes the list under a divider: where you started next to where you are.
      const first = per[0] === "all" && c.show_start !== false && prog.length > n ? row(prog[0], true) : "";
      rows = `<div class="rows">${prog.slice(-n).reverse().map((p) => row(p, false)).join("")}${first}</div>`;
    }
    return `${this._header(icon, c.title, c.show_picker === false ? esc(a.exercise || "") : "")}${picker}${chips}${chartTabs}${periodTabs}${graph}<div class="cap">${caption}</div>${rows}`;
  }

  _bind() {
    const root = this.shadowRoot;
    const redraw = () => { this._sig = null; this._update(true); };
    root.querySelector("[data-ex]")?.addEventListener("change", (e) => { this._ex = e.target.value; redraw(); });
    root.querySelectorAll("[data-key]").forEach((b) => b.addEventListener("click", () => { this._ex = b.dataset.key; redraw(); }));
    root.querySelectorAll("[data-chart]").forEach((b) => b.addEventListener("click", () => { this._chartPick = b.dataset.chart; redraw(); }));
    root.querySelectorAll("[data-period]").forEach((b) => b.addEventListener("click", () => { this._period = b.dataset.period; redraw(); }));
    root.querySelector(".head-icon")?.addEventListener("click", () => {
      const sel = root.querySelector("[data-ex]");
      fireMoreInfo(this, sel ? sel.value : this._current(this._ordered(this._entities())));
    });
  }

  static get css() {
    return `
      :host { --og-gold: #facc15; }
      .head-icon { cursor: pointer; }
      .pick { display: flex; flex-direction: column; gap: 4px; padding: 10px 12px; margin: -4px 0 10px; border-radius: 12px; background: var(--hc-track); }
      .pick span { font-size: 12px; color: var(--hc-muted); }
      .pick select { font: inherit; font-size: 15px; font-weight: 600; color: var(--hc-text); background: transparent; border: 0; padding: 0; outline: none; cursor: pointer; }
      .pick option { color: initial; }
      .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 10px; }
      .chip { padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; color: var(--hc-muted); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .chip.act { color: var(--hc-text); background: color-mix(in srgb, var(--hc-accent) 22%, transparent); box-shadow: inset 0 0 0 1px var(--hc-accent); }
      .modes { display: inline-flex; flex-wrap: wrap; gap: 2px; padding: 3px; margin: 0 6px 10px 0; border-radius: 999px; background: var(--hc-track); }
      .modes.wide { display: flex; }
      .modes.wide button { flex: 1; }
      .modes button { padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; color: var(--hc-muted); }
      .modes button.act { color: var(--hc-text); background: var(--hc-surface); box-shadow: inset 0 0 0 1px var(--hc-line); }
      .hint { font-size: 12px; color: var(--hc-muted); }
      .note { margin-top: 4px; line-height: 1.4; }
      .cap { font-size: 13px; color: var(--hc-muted); margin-top: 8px; }
      .cap b { color: var(--hc-text); }
      .chart { width: 100%; height: auto; display: block; overflow: visible; }
      .chart text { font-size: 9.5px; fill: var(--hc-muted); font-variant-numeric: tabular-nums; }
      .chart .gl { stroke: var(--hc-line); stroke-width: 1; }
      .chart .gl.v { opacity: .6; }
      .chart .hit { fill: transparent; }
      .rows { margin-top: 10px; }
      .row { display: grid; grid-template-columns: 1fr auto 80px; align-items: center; gap: 10px; padding: 9px 0; border-top: 1px solid var(--hc-line); font-size: 13px; }
      .row .d { color: var(--hc-muted); }
      .row.start { margin-top: 6px; border-top: 2px solid var(--hc-line); padding-top: 12px; }
      .row .tag { display: inline-block; margin-left: 6px; padding: 1px 7px; border-radius: 999px; font-size: 10.5px; font-weight: 650; color: var(--hc-accent); background: color-mix(in srgb, var(--hc-accent) 16%, transparent); }
      .row b { font-weight: 650; font-variant-numeric: tabular-nums; }
      .row .rpe { font-size: 12px; color: var(--hc-muted); text-align: right; white-space: nowrap; }
      .row .rpe i { display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 5px; vertical-align: 1px; }
      .empty { padding: 14px 0; color: var(--hc-muted); font-size: 13px; }
    `;
  }
}

/* --------------------------------------------------------------- register */

const CARDS = [
  ["opengym-muscle-recovery-card", OpenGymMuscleRecoveryCard, "openGym Muscle Recovery", "Recovery status per muscle group with a readiness ring and 'train next' suggestions."],
  ["opengym-weekly-volume-card", OpenGymWeeklyVolumeCard, "openGym Weekly Volume", "Weekly training volume per muscle group, with expandable exercise breakdown."],
  ["opengym-muscle-map-card", OpenGymMuscleMapCard, "openGym Muscle Map", "Front and back body map coloured by sets per muscle, or by fatigue or retained strength the way openGym computes them."],
  ["opengym-personal-records-card", OpenGymPersonalRecordsCard, "openGym Personal Records", "All personal records grouped by muscle, with estimated 1RM and filter chips."],
  ["opengym-activity-card", OpenGymActivityCard, "openGym Activity", "Streak, weekly goal, this week's sessions and a training heatmap."],
  ["opengym-effort-card", OpenGymEffortCard, "openGym Effort", "How close to failure you train: average RPE, week by week and where the sets land, as in openGym."],
  ["opengym-exercise-progress-card", OpenGymExerciseProgressCard, "openGym Exercise Progress", "Progress per exercise as in openGym: top set, estimated 1RM, effort or max reps over time, with your key lifts first."],
  ["opengym-last-workout-card", OpenGymLastWorkoutCard, "openGym Last Workout", "Your last session with volume, duration, comparison, exercises and what's up next."],
];

window.customCards = window.customCards || [];
for (const [tag, cls, name, description] of CARDS) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
  if (!window.customCards.some((c) => c.type === tag)) {
    window.customCards.push({ type: tag, name, description, preview: true, documentationURL: "https://github.com/poudenes/OpenGym-To-HA" });
  }
}

console.info(
  `%c OPENGYM-CARDS %c v${VERSION} `,
  "color:#1a2e05;background:#a3e635;font-weight:700;border-radius:4px 0 0 4px;padding:2px 4px",
  "color:#a3e635;background:#1c2125;border-radius:0 4px 4px 0;padding:2px 4px"
);

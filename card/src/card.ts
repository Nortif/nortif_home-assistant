// The Nortif antenna card: the antenna and its target on a polar map centred on the station (or a compass rose) and
// on the elevation gauge, drawn like Nortif Control; click or drag to point, a typed bearing with Go / Stop, presets.

import { geoGraticule10, geoPath } from 'd3-geo';
import { css, html, LitElement, nothing, type PropertyValues, svg, type TemplateResult } from 'lit';
import { feature } from 'topojson-client';
import type { GeometryCollection, Topology } from 'topojson-specification';
import landTopo from 'world-atlas/land-110m.json';
import {
  azimuthAt,
  elevationAt,
  elevationPoint,
  nightPolygon,
  type Palette,
  palette,
  polarPoint,
  polarProjection,
  tenth,
} from './geometry';
import { type Texts, textsFor } from './i18n';
import type { CardConfig, DriveInfo, Hass, RotatorInfo } from './types';

const topology = landTopo as unknown as Topology<{ land: GeometryCollection }>;
const LAND = feature(topology, topology.objects.land);
const GRATICULE = geoGraticule10();
const SPHERE = { type: 'Sphere' } as const;
const GLOBE = 600; // Control's polar view: 600 units, a 44-unit margin for the scale
const MARGIN = 44;
const ROSE = 360; // Control's rose: 360 units
const MOVING = new Set(['moving_cw', 'moving_ccw', 'stopping']);
const PICK_HOLD_MS = 8000; // a picked target stays drawn until the Drive reports it, at most this long
const f = (v: number) => Math.round(v * 10) / 10;

type Axis = 'az' | 'el';

interface RotatorView {
  info: RotatorInfo;
  position: number | null;
  target: number | null;
  state: string | null;
}

function numberOf(hass: Hass, entity: string | null): number | null {
  const state = entity ? hass.states[entity]?.state : undefined;
  if (state === undefined || state === '' || state === 'unknown' || state === 'unavailable') return null;
  const n = Number(state);
  return Number.isFinite(n) ? n : null;
}

export class NortifAntennaCard extends LitElement {
  static properties = {
    hass: { attribute: false },
    _config: { state: true },
    _drive: { state: true },
    _missing: { state: true },
    _picked: { state: true },
    _dragging: { state: true },
    _azInput: { state: true },
    _elInput: { state: true },
    _error: { state: true },
    _side: { state: true },
    _now: { state: true },
  };

  hass?: Hass;
  _config?: CardConfig;
  _drive: DriveInfo | null = null;
  _missing = false;
  _picked: { axis: Axis; value: number; until: number } | null = null;
  _dragging: Axis | null = null;
  _azInput = '';
  _elInput = '';
  _error = '';
  _side: number | null = null;
  _now = Date.now();

  private _loading = false;
  private _presetKey = '';
  private _clock?: number;
  private _resize?: ResizeObserver;
  private _pickTimer?: number;

  static getConfigElement(): HTMLElement {
    return document.createElement('nortif-antenna-card-editor');
  }

  static async getStubConfig(hass: Hass): Promise<CardConfig> {
    let deviceId = '';
    try {
      const drives = await hass.callWS<{ device_id: string }[]>({ type: 'nortif/drives' });
      deviceId = drives[0]?.device_id ?? '';
    } catch {
      // the integration is not loaded: the editor asks for a Drive
    }
    return { type: 'custom:nortif-antenna-card', device_id: deviceId, view: 'globe', show_presets: true };
  }

  setConfig(config: CardConfig): void {
    if (!config || typeof config !== 'object') throw new Error('Invalid configuration');
    if (config.view !== undefined && config.view !== 'globe' && config.view !== 'rose') {
      throw new Error('view must be globe or rose');
    }
    const changed = config.device_id !== this._config?.device_id;
    this._config = config;
    if (changed) {
      this._drive = null;
      this._missing = false;
      this._presetKey = '';
    }
  }

  getCardSize(): number {
    return 9;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: 'auto' };
  }

  connectedCallback(): void {
    super.connectedCallback();
    // the night side moves with the Sun: redraw it every minute
    this._clock = window.setInterval(() => {
      this._now = Date.now();
    }, 60_000);
  }

  disconnectedCallback(): void {
    super.disconnectedCallback();
    window.clearInterval(this._clock);
    window.clearTimeout(this._pickTimer);
    this._resize?.disconnect();
    this._resize = undefined;
  }

  // ------------------------------------------------------------------------------------------------- data

  private get texts(): Texts {
    return textsFor(this.hass?.locale?.language ?? this.hass?.language);
  }

  private get colours(): Palette {
    return palette(this.hass?.themes?.darkMode === true);
  }

  /** Entity IDs whose state the card draws: only their changes re-render it. */
  private get tracked(): string[] {
    const d = this._drive;
    if (!d) return [];
    const ids = [d.entities.online, d.entities.preset];
    for (const r of d.rotators) ids.push(r.entities.position, r.entities.state, r.entities.target);
    return ids.filter((id): id is string => typeof id === 'string');
  }

  protected shouldUpdate(changed: PropertyValues): boolean {
    if (changed.size !== 1 || !changed.has('hass')) return true;
    const old = changed.get('hass') as Hass | undefined;
    if (!old || !this.hass || !this._drive) return true;
    if (old.themes?.darkMode !== this.hass.themes?.darkMode) return true;
    return this.tracked.some((id) => old.states[id] !== this.hass?.states[id]);
  }

  protected willUpdate(): void {
    this._maybeLoad();
  }

  /** Read the Drive's rotators and presets; again when its preset list changes. */
  private _maybeLoad(): void {
    const hass = this.hass;
    const id = this._config?.device_id;
    if (!hass || !id || this._loading) return;
    const presetEntity = this._drive?.entities.preset;
    const options = presetEntity ? hass.states[presetEntity]?.attributes.options : undefined;
    const key = Array.isArray(options) ? options.join('\u0000') : '';
    if (this._drive && key === this._presetKey) return;
    if (this._missing) return;
    this._loading = true;
    hass
      .callWS<DriveInfo>({ type: 'nortif/drive', device_id: id })
      .then((drive) => {
        this._drive = drive;
        const opts = drive.entities.preset ? hass.states[drive.entities.preset]?.attributes.options : undefined;
        this._presetKey = Array.isArray(opts) ? opts.join('\u0000') : '';
        this._missing = false;
      })
      .catch(() => {
        this._missing = true;
      })
      .finally(() => {
        this._loading = false;
      });
  }

  private rotator(axis: Axis): RotatorView | null {
    const d = this._drive;
    const hass = this.hass;
    if (!d || !hass) return null;
    const role = axis === 'az' ? 'azimuth' : 'elevation';
    let info = d.rotators.find((r) => r.role === role);
    if (!info && axis === 'az') info = d.rotators.find((r) => r.role !== 'elevation');
    if (!info) return null;
    const stateId = info.entities.state;
    return {
      info,
      position: numberOf(hass, info.entities.position),
      target: numberOf(hass, info.entities.target),
      state: stateId ? (hass.states[stateId]?.state ?? null) : null,
    };
  }

  private get offline(): boolean {
    const id = this._drive?.entities.online;
    return !!id && this.hass?.states[id]?.state !== 'on';
  }

  private get moving(): boolean {
    return (['az', 'el'] as Axis[]).some((a) => {
      const r = this.rotator(a);
      return r?.state ? MOVING.has(r.state) : false;
    });
  }

  /** Target drawn for an axis: the pick while dragging or until the Drive reports it, else the Drive's target. */
  private targetOf(axis: Axis, r: RotatorView): number | null {
    const p = this._picked;
    if (p && p.axis === axis) {
      if (this._dragging === axis) return p.value;
      if (r.target === null && Date.now() < p.until) return p.value;
    }
    return r.target;
  }

  // ------------------------------------------------------------------------------------------------- actions

  private async _call(domain: string, service: string, data: Record<string, unknown>): Promise<void> {
    if (!this.hass) return;
    this._error = '';
    try {
      await this.hass.callService(domain, service, data);
    } catch (err) {
      this._error = (err as { message?: string })?.message || String(err);
    }
  }

  private _rotate(data: { azimuth?: number; elevation?: number }): Promise<void> {
    return this._call('nortif', 'rotate', { device_id: this._config?.device_id, ...data });
  }

  private _stop(): Promise<void> {
    return this._call('nortif', 'stop', { device_id: this._config?.device_id });
  }

  private _preset(id: string): Promise<void> {
    return this._call('nortif', 'goto_preset', { device_id: this._config?.device_id, preset: id });
  }

  private _typed(): { azimuth?: number; elevation?: number; error?: string } {
    const out: { azimuth?: number; elevation?: number; error?: string } = {};
    const az = this._azInput.trim().replace(',', '.');
    const el = this._elInput.trim().replace(',', '.');
    if (az !== '') {
      const v = Number(az);
      if (!Number.isFinite(v) || v < 0 || v >= 360) return { error: this.texts.azimuthRange };
      out.azimuth = tenth(v);
    }
    if (el !== '') {
      const max = this.elevationMax();
      const v = Number(el);
      if (!Number.isFinite(v) || v < 0 || v > max) {
        return { error: this.texts.elevationRange.replace('{max}', String(max)) };
      }
      out.elevation = tenth(v);
    }
    return out;
  }

  private async _goOrStop(): Promise<void> {
    if (this.moving) {
      await this._stop();
      return;
    }
    const typed = this._typed();
    if (typed.error) {
      this._error = typed.error;
      return;
    }
    if (typed.azimuth === undefined && typed.elevation === undefined) return;
    this._azInput = '';
    this._elInput = '';
    await this._rotate(typed);
  }

  // ------------------------------------------------------------------------------------------------- pointer

  private _pointAt(e: PointerEvent): { x: number; y: number } | null {
    const el = e.currentTarget as SVGSVGElement;
    const m = el.getScreenCTM?.();
    if (!m) return null;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    return { x: p.x, y: p.y };
  }

  private _valueAt(axis: Axis, e: PointerEvent): number | null {
    const p = this._pointAt(e);
    if (!p) return null;
    if (axis === 'az') {
      const c = this.globe ? GLOBE / 2 : ROSE / 2;
      return azimuthAt(p.x, p.y, c, c, 12);
    }
    const g = this.gauge();
    return elevationAt(p.x, p.y, g.cx, g.cy, this.elevationMax(), 8);
  }

  private _canPick(axis: Axis): boolean {
    const r = this.rotator(axis);
    return !!r && r.position !== null && !this.offline;
  }

  private _down(axis: Axis, e: PointerEvent): void {
    if (!this._canPick(axis)) return;
    const v = this._valueAt(axis, e);
    if (v === null) return;
    // no text selection while dragging (Control)
    e.preventDefault();
    (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
    this._dragging = axis;
    this._picked = { axis, value: v, until: Date.now() + PICK_HOLD_MS };
  }

  private _move(axis: Axis, e: PointerEvent): void {
    if (this._dragging !== axis) return;
    const v = this._valueAt(axis, e);
    if (v !== null) this._picked = { axis, value: v, until: Date.now() + PICK_HOLD_MS };
  }

  private _up(axis: Axis): void {
    if (this._dragging !== axis || !this._picked) return;
    this._dragging = null;
    const value = this._picked.value;
    this._picked = { axis, value, until: Date.now() + PICK_HOLD_MS };
    window.clearTimeout(this._pickTimer);
    this._pickTimer = window.setTimeout(() => this.requestUpdate(), PICK_HOLD_MS + 50);
    // one move per pick, on release; the integration's shaper merges the rest
    void this._rotate(axis === 'az' ? { azimuth: value } : { elevation: value });
  }

  private _cancel(): void {
    this._dragging = null;
    this._picked = null;
  }

  // ------------------------------------------------------------------------------------------------- drawing

  private get globe(): boolean {
    return this._config?.view !== 'rose' && !!this._drive?.station.position;
  }

  private elevationMax(): 90 | 180 {
    const cw = this.rotator('el')?.info.limits.cw_deg;
    return typeof cw === 'number' && cw > 90 ? 180 : 90;
  }

  private gauge(): { W: number; H: number; cx: number; cy: number; r: number } {
    return this.elevationMax() === 180
      ? { W: 400, H: 200, cx: 200, cy: 184, r: 168 }
      : { W: 200, H: 200, cx: 16, cy: 184, r: 168 };
  }

  protected updated(): void {
    const el = this.renderRoot.querySelector<SVGSVGElement>('svg.az');
    if (el && !this._resize && typeof ResizeObserver !== 'undefined') {
      this._resize = new ResizeObserver(([entry]) => {
        const r = entry?.contentRect;
        this._side = r && r.width > 0 && r.height > 0 ? Math.min(r.width, r.height) : null;
      });
      this._resize.observe(el);
    }
  }

  private azimuthView(r: RotatorView): TemplateResult {
    const t = this.texts;
    const globe = this.globe;
    const size = globe ? GLOBE : ROSE;
    const c = size / 2;
    const side = this._side;
    const compact = side !== null && side < 240;
    const unit = side ? size / side : 1;
    const letter = compact ? Math.min(48, Math.max(20, (13 * ROSE) / (side || 120))) : 18;
    const gCardinal = Math.min(48, Math.max(16, 12.5 * unit));
    const gNumber = Math.min(28, Math.max(12, 10 * unit));
    const gOffset = Math.max(26, 8 + 0.75 * gCardinal);
    const gMargin = Math.max(MARGIN, gOffset + 0.6 * gCardinal + 4);
    const radius = globe ? GLOBE / 2 - gMargin : compact ? ROSE / 2 - 1.05 * letter : 142;
    const k = globe ? Math.max(1, 0.8 * unit) : letter / 18;
    const ray = (az: number) => {
      const [x2, y2] = polarPoint(az, radius, c, c);
      return { x1: c, y1: c, x2: f(x2), y2: f(y2) };
    };
    const line = (az: number, cls: string, width: number) => {
      const p = ray(az);
      return svg`<line class=${cls} x1=${p.x1} y1=${p.y1} x2=${p.x2} y2=${p.y2} style="stroke-width:${width}" />`;
    };

    let base: TemplateResult;
    if (globe && this._drive?.station.position) {
      const projection = polarProjection(this._drive.station.position, GLOBE, gMargin);
      const path = geoPath(projection);
      const ticks: TemplateResult[] = [];
      for (let az = 0; az < 360; az += 10) {
        const major = az % 30 === 0;
        if (!major && compact) continue;
        const [x1, y1] = polarPoint(az, radius, c, c);
        const [x2, y2] = polarPoint(az, major ? radius + 10 : radius + 5, c, c);
        ticks.push(svg`<line x1=${f(x1)} y1=${f(y1)} x2=${f(x2)} y2=${f(y2)} />`);
        const cardinal = az % 90 === 0;
        if (!major || (!cardinal && compact)) continue;
        const [x, y] = polarPoint(az, radius + gOffset, c, c);
        ticks.push(
          svg`<text class=${cardinal ? 'cardinal' : 'ticklabel'} x=${f(x)} y=${f(y)}
            style="font-size:${cardinal ? gCardinal : gNumber}px" text-anchor="middle" dominant-baseline="central"
            >${cardinal ? t.cardinals[az / 90] : String(az)}</text>`,
        );
      }
      base = svg`
        <path class="sea" d=${path(SPHERE) || ''} />
        <path class="grid" d=${path(GRATICULE) || ''} />
        <path class="land" d=${path(LAND) || ''} />
        <path class="night" d=${path(nightPolygon(new Date(this._now))) || ''} />
        <path class="edge" d=${path(SPHERE) || ''} />
        <g class="scale">${ticks}</g>`;
    } else {
      const parts: TemplateResult[] = [svg`<circle class="ring" cx=${c} cy=${c} r=${radius} />`];
      for (let az = 0; az < 360; az += 10) {
        const major = az % 30 === 0;
        if (!major && compact) continue;
        const [x1, y1] = polarPoint(az, radius, c, c);
        const [x2, y2] = polarPoint(az, major ? radius - 12 : radius - 6, c, c);
        parts.push(
          svg`<line class=${major ? 'tick major' : 'tick'} x1=${f(x1)} y1=${f(y1)} x2=${f(x2)} y2=${f(y2)} />`,
        );
        if (az % 90 === 0) {
          const [x, y] = polarPoint(az, compact ? ROSE / 2 - letter * 0.48 : radius + 21, c, c);
          parts.push(
            svg`<text class="cardinal" x=${f(x)} y=${f(y)} style="font-size:${letter}px" text-anchor="middle"
              dominant-baseline="central">${t.cardinals[az / 90]}</text>`,
          );
        } else if (major && !compact) {
          const [x, y] = polarPoint(az, radius + 19, c, c);
          parts.push(
            svg`<text class="ticklabel" x=${f(x)} y=${f(y)} text-anchor="middle" dominant-baseline="central"
              >${String(az)}</text>`,
          );
        }
      }
      base = svg`${parts}`;
    }

    const target = this.targetOf('az', r);
    const heading = r.position;
    const offline = this.offline;
    const pick = this._canPick('az');
    return html`<svg
      class="az ${pick ? 'pick' : ''}"
      viewBox="0 0 ${size} ${size}"
      role="img"
      aria-label=${t.azimuth}
      @pointerdown=${(e: PointerEvent) => this._down('az', e)}
      @pointermove=${(e: PointerEvent) => this._move('az', e)}
      @pointerup=${() => this._up('az')}
      @pointercancel=${() => this._cancel()}
    >
      ${base}
      ${target !== null ? line(target, 'target', 2 * k) : nothing}
      ${heading !== null && r.info.bidirectional ? line(heading + 180, `antenna back ${offline ? 'estimated' : ''}`, 2.5 * k) : nothing}
      ${heading !== null ? line(heading, `antenna ${offline ? 'estimated' : ''}`, (offline ? 2 : 3) * k) : nothing}
      <circle class="hub" cx=${c} cy=${c} r=${globe ? 5 : 4} />
    </svg>`;
  }

  private elevationView(r: RotatorView): TemplateResult {
    const g = this.gauge();
    const max = this.elevationMax();
    const k = 1;
    const [ex, ey] = elevationPoint(max, g.r, g.cx, g.cy, max);
    const arc = `M${f(g.cx + g.r)},${f(g.cy)} A${g.r},${g.r} 0 0 0 ${f(ex)},${f(ey)}`;
    const ticks: TemplateResult[] = [];
    for (let d = 0; d <= max; d += 10) {
      const major = d % 30 === 0;
      const [x1, y1] = elevationPoint(d, g.r, g.cx, g.cy, max);
      const [x2, y2] = elevationPoint(d, major ? g.r - 12 : g.r - 6, g.cx, g.cy, max);
      ticks.push(svg`<line class=${major ? 'tick major' : 'tick'} x1=${f(x1)} y1=${f(y1)} x2=${f(x2)} y2=${f(y2)} />`);
    }
    const ray = (deg: number, cls: string, width: number) => {
      const [x2, y2] = elevationPoint(deg, g.r, g.cx, g.cy, max);
      return svg`<line class=${cls} x1=${g.cx} y1=${g.cy} x2=${f(x2)} y2=${f(y2)} style="stroke-width:${width}" />`;
    };
    const target = this.targetOf('el', r);
    const offline = this.offline;
    const pick = this._canPick('el');
    return html`<svg
      class="el ${pick ? 'pick' : ''}"
      viewBox="0 0 ${g.W} ${g.H}"
      role="img"
      aria-label=${this.texts.elevation}
      @pointerdown=${(e: PointerEvent) => this._down('el', e)}
      @pointermove=${(e: PointerEvent) => this._move('el', e)}
      @pointerup=${() => this._up('el')}
      @pointercancel=${() => this._cancel()}
    >
      <path class="ring" d=${arc} />
      <line class="horizon" x1=${max === 180 ? g.cx - g.r : g.cx} y1=${g.cy} x2=${g.cx + g.r} y2=${g.cy} />
      ${ticks}
      ${target !== null ? ray(target, 'target', 2 * k) : nothing}
      ${r.position !== null ? ray(r.position, `antenna ${offline ? 'estimated' : ''}`, (offline ? 2 : 3) * k) : nothing}
      <circle class="hub" cx=${g.cx} cy=${g.cy} r=${4 * k} />
    </svg>`;
  }

  private readout(label: string, r: RotatorView, axis: Axis): TemplateResult {
    const target = this.targetOf(axis, r);
    return html`<div class="readout">
      <div class="eyebrow">${label}</div>
      <div class="value">
        ${r.position === null ? '—' : r.position.toFixed(1)}<span class="deg">°</span>
      </div>
      <div class="sub">${target === null ? nothing : html`${this.texts.target} ${target.toFixed(1)}°`}</div>
    </div>`;
  }

  protected render() {
    const t = this.texts;
    if (!this._config?.device_id) {
      return html`<ha-card><div class="message">${t.noDrive}</div></ha-card>`;
    }
    if (this._missing) return html`<ha-card><div class="message">${t.notFound}</div></ha-card>`;
    const d = this._drive;
    if (!d || !this.hass) return html`<ha-card><div class="message">…</div></ha-card>`;
    const p = this.colours;
    const az = this.rotator('az');
    const el = this.rotator('el');
    const offline = this.offline;
    const waiting = !offline && !!az && az.position === null;
    const moving = this.moving;
    const typed = this._typed();
    const canGo = !offline && !typed.error && (typed.azimuth !== undefined || typed.elevation !== undefined);
    const presetEntity = d.entities.preset;
    const current = presetEntity ? this.hass.states[presetEntity]?.state : undefined;
    const station =
      d.station.callsign && d.station.callsign !== d.station.name
        ? `${d.station.name} (${d.station.callsign})`
        : d.station.name;
    let note = '';
    if (offline) note = t.offline;
    else if (waiting) note = t.waiting;
    else if (this._config.view !== 'rose' && !d.station.position) note = t.noStation;
    const style = [
      `--nt-primary:${p.antenna}`,
      `--nt-target:${p.target}`,
      `--nt-ring:${p.ring}`,
      `--nt-grid:${p.grid}`,
      `--nt-text:${p.text}`,
      `--nt-muted:${p.muted}`,
      `--nt-land:${p.land}`,
      `--nt-sea:${p.sea}`,
      `--nt-night:${p.night}`,
      `--nt-success:${p.success}`,
      `--nt-danger:${p.danger}`,
      `--nt-on-action:${p.onAction}`,
    ].join(';');
    return html`<ha-card style=${style}>
      <div class="head">
        <div>
          <div class="title">${this._config.title || d.name}</div>
          <div class="station">${station}</div>
        </div>
        ${offline ? html`<span class="badge">${t.offline}</span>` : nothing}
      </div>
      <div class="views ${el ? 'two' : ''} ${this.elevationMax() === 180 ? 'half' : ''}">
        ${az ? this.azimuthView(az) : nothing} ${el ? this.elevationView(el) : nothing}
      </div>
      <div class="legend">
        <span><i class="sw antenna"></i>${t.antenna}</span><span><i class="sw target"></i>${t.target}</span>
        ${note ? html`<span class="note">${note}</span>` : nothing}
      </div>
      <div class="readouts">
        ${az ? this.readout(t.azimuth, az, 'az') : nothing} ${el ? this.readout(t.elevation, el, 'el') : nothing}
      </div>
      <div class="controls">
        ${
          az
            ? html`<label
                >${t.azimuth}<input
                  type="text"
                  inputmode="decimal"
                  .value=${this._azInput}
                  placeholder=${az.position === null ? '' : az.position.toFixed(1)}
                  @input=${(e: Event) => {
                    this._azInput = (e.target as HTMLInputElement).value;
                    this._error = '';
                  }}
                  @keydown=${(e: KeyboardEvent) => e.key === 'Enter' && this._goOrStop()}
              /></label>`
            : nothing
        }
        ${
          el
            ? html`<label
                >${t.elevation}<input
                  type="text"
                  inputmode="decimal"
                  .value=${this._elInput}
                  placeholder=${el.position === null ? '' : el.position.toFixed(1)}
                  @input=${(e: Event) => {
                    this._elInput = (e.target as HTMLInputElement).value;
                    this._error = '';
                  }}
                  @keydown=${(e: KeyboardEvent) => e.key === 'Enter' && this._goOrStop()}
              /></label>`
            : nothing
        }
        <button
          class="action ${moving ? 'stop' : 'go'}"
          ?disabled=${!moving && !canGo}
          @click=${() => this._goOrStop()}
        >
          <ha-icon icon=${moving ? 'mdi:square' : 'mdi:crosshairs'}></ha-icon>${moving ? t.stop : t.go}
        </button>
      </div>
      ${this._error ? html`<div class="error" role="alert">${this._error}</div>` : nothing}
      ${
        this._config.show_presets !== false && d.presets.length > 0
          ? html`<div class="presets" role="group" aria-label=${t.presets}>
              ${d.presets.map(
                (preset) =>
                  html`<button
                    class="chip ${preset.label === current ? 'on' : ''}"
                    ?disabled=${offline}
                    @click=${() => this._preset(preset.id)}
                  >
                    ${preset.label}
                  </button>`,
              )}
            </div>`
          : nothing
      }
    </ha-card>`;
  }

  static styles = css`
    ha-card {
      padding: 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .message {
      color: var(--secondary-text-color);
    }
    .head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 8px;
    }
    .title {
      font: 600 1.1rem 'Montserrat', 'Inter', var(--ha-font-family-body, sans-serif);
      color: var(--primary-text-color);
    }
    .station {
      font-size: 0.85rem;
      color: var(--secondary-text-color);
    }
    .badge {
      font-size: 0.8rem;
      padding: 2px 10px;
      border-radius: 9999px;
      color: var(--primary-text-color);
      background: color-mix(in srgb, var(--nt-danger) 15%, transparent);
    }
    .views {
      display: grid;
      grid-template-columns: 1fr;
      gap: 12px;
      align-items: end;
    }
    .views.two {
      grid-template-columns: 3fr 2fr;
    }
    .views.two.half {
      grid-template-columns: 1fr;
    }
    svg {
      display: block;
      width: 100%;
      height: auto;
      overflow: visible;
    }
    svg.pick {
      cursor: crosshair;
      touch-action: none;
      user-select: none;
      -webkit-user-select: none;
    }
    .sea {
      fill: var(--nt-sea);
    }
    .grid {
      fill: none;
      stroke: var(--nt-grid);
      stroke-width: 0.5;
    }
    .land {
      fill: var(--nt-land);
      stroke: var(--nt-ring);
      stroke-width: 0.6;
    }
    .night {
      fill: var(--nt-night);
      stroke: none;
      pointer-events: none;
    }
    .edge {
      fill: none;
      stroke: var(--nt-primary);
      stroke-width: 1;
    }
    .scale line {
      stroke: var(--nt-ring);
      stroke-width: 1.5;
    }
    .ring {
      fill: none;
      stroke: var(--nt-ring);
      stroke-width: 1.5;
    }
    .horizon {
      stroke: var(--nt-ring);
      stroke-width: 1;
    }
    .tick {
      stroke: var(--nt-ring);
      stroke-width: 1;
    }
    .tick.major {
      stroke-width: 2;
    }
    .cardinal {
      font: 600 18px 'Montserrat', 'Inter', ui-sans-serif, system-ui, sans-serif;
      fill: var(--nt-text);
    }
    .ticklabel {
      font: 400 12px 'JetBrains Mono', ui-monospace, 'SF Mono', Consolas, 'Liberation Mono', monospace;
      fill: var(--nt-muted);
    }
    .target {
      stroke: var(--nt-target);
      stroke-dasharray: 6 4;
    }
    .antenna {
      stroke: var(--nt-primary);
      stroke-linecap: round;
    }
    .antenna.estimated {
      stroke: var(--nt-muted);
      stroke-dasharray: 6 4;
    }
    .antenna.back {
      stroke-dasharray: 8 6;
      stroke-opacity: 0.55;
    }
    .hub {
      fill: var(--nt-text);
    }
    .legend {
      display: flex;
      flex-wrap: wrap;
      gap: 4px 16px;
      font-size: 0.8rem;
      color: var(--secondary-text-color);
    }
    .legend span {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .sw {
      display: inline-block;
      width: 18px;
      height: 0;
      border-top: 3px solid var(--nt-primary);
    }
    .sw.target {
      border-top: 2px dashed var(--nt-target);
    }
    .note {
      color: var(--secondary-text-color);
      font-style: italic;
    }
    .readouts {
      display: flex;
      gap: 24px;
      flex-wrap: wrap;
    }
    .eyebrow {
      font-size: 0.7rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--secondary-text-color);
    }
    .value {
      font: 500 2rem 'JetBrains Mono', ui-monospace, 'SF Mono', Consolas, monospace;
      font-variant-numeric: tabular-nums;
      color: var(--primary-text-color);
      line-height: 1.1;
    }
    .deg {
      color: var(--nt-primary);
    }
    .sub {
      min-height: 1.2em;
      font: 0.85rem 'JetBrains Mono', ui-monospace, monospace;
      color: var(--secondary-text-color);
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      gap: 8px;
    }
    label {
      display: flex;
      flex-direction: column;
      gap: 2px;
      font-size: 0.8rem;
      color: var(--secondary-text-color);
    }
    input {
      width: 6.5em;
      box-sizing: border-box;
      min-height: 48px;
      padding: 0 10px;
      font: 1rem 'JetBrains Mono', ui-monospace, monospace;
      color: var(--primary-text-color);
      background: var(--card-background-color, transparent);
      border: 1px solid var(--nt-ring);
      border-radius: 8px;
    }
    input:focus {
      outline: 2px solid var(--nt-primary);
      outline-offset: 1px;
    }
    button {
      font: inherit;
      cursor: pointer;
    }
    .action {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      min-width: 96px;
      min-height: 48px;
      padding: 0 16px;
      border: none;
      border-radius: 8px;
      font-weight: 600;
      color: var(--nt-on-action);
    }
    .action.go {
      background: var(--nt-success);
    }
    .action.stop {
      background: var(--nt-danger);
    }
    .action:disabled {
      cursor: default;
      color: var(--disabled-text-color, var(--nt-muted));
      background: color-mix(in srgb, var(--nt-muted) 18%, transparent);
    }
    .action ha-icon {
      --mdc-icon-size: 20px;
    }
    .error {
      font-size: 0.85rem;
      color: var(--nt-danger);
    }
    .presets {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .chip {
      min-height: 36px;
      padding: 0 14px;
      border-radius: 9999px;
      border: 1px solid var(--nt-ring);
      background: transparent;
      color: var(--primary-text-color);
    }
    .chip.on {
      border-color: var(--nt-primary);
      background: color-mix(in srgb, var(--nt-primary) 15%, transparent);
    }
    .chip:disabled {
      cursor: default;
      opacity: 0.5;
    }
  `;
}

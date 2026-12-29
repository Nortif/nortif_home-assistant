// The card's visual editor: Drive, view, presets and title, with Home Assistant's own form.

import { html, LitElement, nothing } from 'lit';
import { textsFor } from './i18n';
import type { CardConfig, Hass } from './types';

interface SchemaItem {
  name: keyof CardConfig;
  selector: Record<string, unknown>;
}

export class NortifAntennaCardEditor extends LitElement {
  static properties = { hass: { attribute: false }, _config: { state: true } };

  hass?: Hass;
  _config?: CardConfig;

  setConfig(config: CardConfig): void {
    this._config = config;
  }

  private get schema(): SchemaItem[] {
    const t = textsFor(this.hass?.locale?.language ?? this.hass?.language);
    return [
      { name: 'device_id', selector: { device: { filter: { integration: 'nortif' } } } },
      {
        name: 'view',
        selector: {
          select: {
            mode: 'dropdown',
            options: [
              { value: 'globe', label: t.globe },
              { value: 'rose', label: t.rose },
            ],
          },
        },
      },
      { name: 'show_presets', selector: { boolean: {} } },
      { name: 'title', selector: { text: {} } },
    ];
  }

  private label = (item: SchemaItem): string => {
    const t = textsFor(this.hass?.locale?.language ?? this.hass?.language);
    const labels: Record<string, string> = {
      device_id: t.drive,
      view: t.view,
      show_presets: t.showPresets,
      title: t.title,
    };
    return labels[item.name] ?? item.name;
  };

  private changed(e: CustomEvent<{ value: CardConfig }>): void {
    const config = { ...e.detail.value };
    if (!config.title) delete config.title;
    this.dispatchEvent(new CustomEvent('config-changed', { detail: { config }, bubbles: true, composed: true }));
  }

  protected render() {
    if (!this.hass || !this._config) return nothing;
    const data = { view: 'globe', show_presets: true, ...this._config };
    return html`<ha-form
      .hass=${this.hass}
      .data=${data}
      .schema=${this.schema}
      .computeLabel=${this.label}
      @value-changed=${this.changed}
    ></ha-form>`;
  }
}

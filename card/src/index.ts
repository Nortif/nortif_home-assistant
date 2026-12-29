// Entry of the Nortif antenna card bundle (custom_components/nortif/frontend/nortif-card.js).
// The integration serves this file and adds it to every dashboard, so users never add a resource by hand.
import { css, html, LitElement } from 'lit';

/** Card type in dashboard YAML: `type: custom:nortif-antenna-card`. */
export const CARD_TYPE = 'nortif-antenna-card';

interface CardConfig {
  type: string;
}

/** Placeholder until the antenna view, presets and bearing input arrive (in development). */
class NortifAntennaCard extends LitElement {
  static properties = { config: { attribute: false } };

  config?: CardConfig;

  setConfig(config: CardConfig): void {
    this.config = config;
  }

  getCardSize(): number {
    return 6;
  }

  static styles = css`
    ha-card {
      padding: 16px;
    }
  `;

  render() {
    return html`<ha-card header="Nortif"></ha-card>`;
  }
}

if (!customElements.get(CARD_TYPE)) customElements.define(CARD_TYPE, NortifAntennaCard);

// Lists the card in the dashboard card picker.
const w = window as unknown as { customCards?: { type: string; name: string; description: string }[] };
w.customCards = w.customCards || [];
if (!w.customCards.some((c) => c.type === CARD_TYPE)) {
  w.customCards.push({
    type: CARD_TYPE,
    name: 'Nortif antenna',
    description: 'Azimuth and elevation of a Nortif Drive',
  });
}

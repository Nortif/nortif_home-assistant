// Entry of the Nortif antenna card bundle (custom_components/nortif/frontend/nortif-card.js).
// The integration serves this file and adds it to every dashboard, so users never add a resource by hand.
import { NortifAntennaCard } from './card';
import { NortifAntennaCardEditor } from './editor';
import { textsFor } from './i18n';

/** Card type in dashboard YAML: `type: custom:nortif-antenna-card`. */
export const CARD_TYPE = 'nortif-antenna-card';

if (!customElements.get(CARD_TYPE)) customElements.define(CARD_TYPE, NortifAntennaCard);
if (!customElements.get(`${CARD_TYPE}-editor`)) customElements.define(`${CARD_TYPE}-editor`, NortifAntennaCardEditor);

// Lists the card in the dashboard card picker, in the browser's language.
const t = textsFor(navigator.language);
const w = window as unknown as {
  customCards?: { type: string; name: string; description: string; preview?: boolean; documentationURL?: string }[];
};
w.customCards = w.customCards || [];
if (!w.customCards.some((c) => c.type === CARD_TYPE)) {
  w.customCards.push({
    type: CARD_TYPE,
    name: t.name,
    description: t.description,
    preview: true,
    documentationURL: 'https://github.com/Nortif/nortif_home-assistant',
  });
}

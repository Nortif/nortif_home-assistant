// The card's texts: every language has every text, placeholders match English, and the language follows Home
// Assistant's (run with `pnpm test`: Node strips the types).
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CATALOG, LANGUAGES, languageOf } from '../src/i18n.ts';

test('seven languages with the same texts and placeholders', () => {
  assert.deepEqual([...LANGUAGES].sort(), ['de', 'en', 'es', 'fr', 'it', 'ja', 'pt']);
  const keys = Object.keys(CATALOG.en).sort();
  for (const lang of LANGUAGES) {
    const texts = CATALOG[lang] as unknown as Record<string, string | string[]>;
    assert.deepEqual(Object.keys(texts).sort(), keys, lang);
    for (const key of keys) {
      const en = (CATALOG.en as unknown as Record<string, string | string[]>)[key];
      const value = texts[key];
      assert.ok(value.length > 0, `${lang}.${key} is empty`);
      if (typeof en === 'string' && typeof value === 'string') {
        assert.deepEqual(value.match(/\{\w+\}/g) ?? [], en.match(/\{\w+\}/g) ?? [], `${lang}.${key} placeholders`);
      }
    }
    assert.equal(CATALOG[lang].cardinals.length, 4, lang);
  }
});

test('cardinal letters of the brand guide', () => {
  assert.deepEqual(CATALOG.de.cardinals, ['N', 'O', 'S', 'W']);
  assert.deepEqual(CATALOG.es.cardinals, ['N', 'E', 'S', 'O']);
  assert.deepEqual(CATALOG.fr.cardinals, ['N', 'E', 'S', 'O']);
});

test('language from the Home Assistant tag', () => {
  assert.equal(languageOf('pt-BR'), 'pt');
  assert.equal(languageOf('de'), 'de');
  assert.equal(languageOf('zh-Hans'), 'en');
  assert.equal(languageOf(undefined), 'en');
});

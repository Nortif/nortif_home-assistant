// Pictures for the Home Assistant guide and README from nortif-ha-shots (README.md; HA on the fake Control:
// Home, N0CALL, Drive Tower). Usage: node shots.js <playwright package> <out dir> <langs csv> <themes csv> [explore]
// Writes <out>/<name>.<lang>.<theme>.png at 1.5x: setup, device, card, editor. "explore" also saves full pages.
const fs = require('node:fs');
const [pw, out, langsCsv, themesCsv, explore] = process.argv.slice(2);
const { chromium } = require(pw);
const BASE = 'http://127.0.0.1:18124';
const FAKE = 'http://127.0.0.1:8765';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const hassReady = (page) =>
  page.waitForFunction(() => document.querySelector('home-assistant')?.hass?.connected, null, { timeout: 60000 });

// The simulation lives inside the container: reach it through docker exec.
const { execFileSync } = require('node:child_process');
const sim = (body) =>
  execFileSync(
    'docker',
    [
      'exec',
      'nortif-ha-shots',
      'python3',
      '-c',
      `import urllib.request,json;r=urllib.request.Request('${FAKE}/_sim',data=${JSON.stringify(JSON.stringify(body))}.encode(),method='POST');print(urllib.request.urlopen(r).read().decode())`,
    ],
    { encoding: 'utf8' },
  );

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({
    viewport: { width: 1280, height: 860 },
    deviceScaleFactor: 1.5,
    locale: 'en-US', // the login page follows the browser; the script sets each language after it
    colorScheme: 'light',
  });
  const page = await ctx.newPage();
  await page.goto(`${BASE}/`);
  await page.getByLabel('Username').fill('test');
  await page.getByLabel('Password', { exact: true }).fill('test-pass-1234');
  await page.keyboard.press('Enter');
  await hassReady(page);
  const device = await page.evaluate(async () => {
    const hass = document.querySelector('home-assistant').hass;
    const boards = await hass.callWS({ type: 'lovelace/dashboards/list' });
    if (!boards.some((b) => b.url_path === 'nortif-antenna')) {
      await hass.callWS({
        type: 'lovelace/dashboards/create',
        url_path: 'nortif-antenna',
        title: 'Antenna',
        icon: 'mdi:antenna',
        mode: 'storage',
        show_in_sidebar: true,
        require_admin: false,
      });
    }
    const drives = await hass.callWS({ type: 'nortif/drives' });
    const id = drives[0].device_id;
    await hass.callWS({
      type: 'lovelace/config/save',
      url_path: 'nortif-antenna',
      config: {
        views: [
          {
            title: 'Antenna',
            path: 'home',
            type: 'sections',
            max_columns: 2,
            sections: [{ type: 'grid', cards: [{ type: 'custom:nortif-antenna-card', device_id: id }] }],
          },
        ],
      },
    });
    return id;
  });
  // Positions are set in the fake and held still: at rest on the preset USA (300 deg, 10 deg) for the device page,
  // on its way there for the card.
  const atRest = () => sim({ pos: { 1: 300, 2: 10 }, target: { 1: null, 2: null }, freeze: true });
  const moving = () => sim({ pos: { 1: 212, 2: 14 }, target: { 1: 300, 2: 10 }, freeze: true });

  const shots = {
    async setup() {
      await page.goto(`${BASE}/_my_redirect/config_flow_start?domain=nortif`);
      await page.locator('dialog-box').getByRole('button').last().waitFor({ timeout: 30000 });
      await sleep(800);
      await page.locator('dialog-box').getByRole('button').last().click(); // OK to "Do you want to set up Nortif?"
      await page.locator('dialog-data-entry-flow input').first().waitFor({ timeout: 30000 });
      // hide the page behind the dialog, so its rounded corners show only the backdrop
      await page.evaluate(() => {
        const main = document.querySelector('home-assistant').shadowRoot.querySelector('home-assistant-main');
        if (main) main.style.visibility = 'hidden';
      });
      await sleep(1500);
      return page.getByRole('dialog').last();
    },
    async device() {
      atRest();
      await sleep(1500);
      await page.setViewportSize({ width: 1060, height: 860 });
      await page.goto(`${BASE}/config/devices/device/${device}`);
      await page.locator('ha-device-entities-card').last().waitFor({ timeout: 30000 });
      await sleep(2500);
      // Two columns with the brand logo; the Activity card (it shows the simulation's jumps) is hidden
      await page.locator('ha-logbook').evaluateAll((els) => {
        for (const el of els) (el.closest('ha-card') || el).style.display = 'none';
      });
      await sleep(500);
      const info = await page.locator('ha-device-info-card').boundingBox();
      const cards = await page
        .locator('ha-device-entities-card')
        .evaluateAll((els) => els.map((e) => e.getBoundingClientRect().bottom));
      const bottom = Math.max(info.y + info.height, ...cards) + 16;
      const x = info.x - 16;
      return { clip: { x, y: 0, width: 1060 - x, height: bottom }, restore: true };
    },
    async card() {
      moving();
      await sleep(1500);
      await page.goto(`${BASE}/nortif-antenna/home`);
      await page.locator('nortif-antenna-card svg.az').waitFor({ timeout: 30000 });
      await sleep(2500);
      return page.locator('nortif-antenna-card ha-card');
    },
    async editor() {
      await page.goto(`${BASE}/nortif-antenna/home?edit=1`);
      await page.locator('nortif-antenna-card svg.az').waitFor({ timeout: 30000 });
      await sleep(1500);
      const box = await page.locator('nortif-antenna-card').boundingBox();
      await page.mouse.click(box.x + box.width / 2, box.y + Math.min(box.height / 2, 300));
      await page.locator('nortif-antenna-card-editor').waitFor({ timeout: 30000 });
      await page.evaluate(() => {
        const main = document.querySelector('home-assistant').shadowRoot.querySelector('home-assistant-main');
        if (main) main.style.visibility = 'hidden';
      });
      await sleep(2500);
      return page.getByRole('dialog').last();
    },
  };

  for (const lang of langsCsv.split(',')) {
    await page.evaluate(async (l) => {
      const hass = document.querySelector('home-assistant').hass;
      await hass.callWS({
        type: 'frontend/set_user_data',
        key: 'language',
        value: { language: l, number_format: 'language' },
      });
      // entity names come from the system language: set it too and reload Nortif
      await hass.callWS({ type: 'config/core/update', language: l });
      const entries = await hass.callWS({ type: 'config_entries/get', domain: 'nortif' });
      for (const e of entries) await hass.callApi('POST', `config/config_entries/entry/${e.entry_id}/reload`);
    }, lang);
    await sleep(6000);
    for (const theme of themesCsv.split(',')) {
      await page.emulateMedia({ colorScheme: theme });
      for (const [name, take] of Object.entries(shots)) {
        const file = `${out}/${name}.${lang}.${theme}.png`;
        try {
          const target = await take();
          if (explore) await page.screenshot({ path: `${out}/page-${name}.${lang}.${theme}.png` });
          if (target?.clip) await page.screenshot({ path: file, clip: target.clip });
          if (target?.restore) await page.setViewportSize({ width: 1280, height: 860 });
          else if (target) await target.screenshot({ path: file });
          else await page.screenshot({ path: file });
          console.log('ok', file.split('/').pop());
        } catch (err) {
          await page.screenshot({ path: `${out}/fail-${name}.${lang}.${theme}.png` });
          console.log('FAIL', name, lang, theme, err.message.split('\n')[0]);
        }
        await page.keyboard.press('Escape').catch(() => {});
      }
    }
  }
  await browser.close();
})();

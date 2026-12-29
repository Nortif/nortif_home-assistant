// PNG screenshots (1.5x) to WebP for the docs and README, with sizes.json in 1x pixels. Dialog pictures (names in
// DIALOGS) lose 2 px on each edge and get transparent rounded corners. Usage: node webp.js <playwright> <in> <out>
const fs = require('node:fs');
const path = require('node:path');
const [pw, src, out] = process.argv.slice(2);
const { chromium } = require(pw);
const DIALOGS = ['setup', 'editor'];
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const sizes = {};
  for (const file of fs
    .readdirSync(src)
    .filter((f) => /^(setup|device|card|editor)\..+\.png$/.test(f))
    .sort()) {
    const name = file.replace(/\.png$/, '');
    const dialog = DIALOGS.includes(name.split('.')[0]);
    const data = await page.evaluate(
      async ({ png, dialog }) => {
        const img = new Image();
        img.src = `data:image/png;base64,${png}`;
        await img.decode();
        const t = dialog ? 2 : 0;
        const w = img.naturalWidth - 2 * t;
        const h = img.naturalHeight - 2 * t;
        const c = document.createElement('canvas');
        c.width = w;
        c.height = h;
        const g = c.getContext('2d');
        if (dialog) {
          g.beginPath();
          g.roundRect(0, 0, w, h, 40);
          g.clip();
        }
        g.drawImage(img, t, t, w, h, 0, 0, w, h);
        return { url: c.toDataURL('image/webp', 0.9), w, h };
      },
      { png: fs.readFileSync(path.join(src, file)).toString('base64'), dialog },
    );
    fs.writeFileSync(path.join(out, `${name}.webp`), Buffer.from(data.url.split(',')[1], 'base64'));
    // sizes.json keys drop the theme, as for the Control shots: "<picture>.<lang>"
    const key = name.replace(/\.(light|dark)$/, '');
    sizes[key] = [Math.round(data.w / 1.5), Math.round(data.h / 1.5)];
  }
  fs.writeFileSync(path.join(out, 'sizes.json'), `${JSON.stringify(sizes, null, 2)}\n`);
  console.log(Object.keys(sizes).length, 'keys');
  await browser.close();
})();

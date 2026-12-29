// Brand images for a Home Assistant custom integration (custom_components/<domain>/brand/) from the style guide SVGs:
// rendered large in Chromium, trimmed to the artwork, then fitted: icons square 256/512 px, logos 128/256 px high.
// Usage: node brand.js <playwright package> <style guide dir> <out dir>
const fs = require('node:fs');
const path = require('node:path');
const [pw, guide, out] = process.argv.slice(2);
const { chromium } = require(pw);
const JOBS = [
  { svg: 'Icon light.svg', name: 'icon', square: true },
  { svg: 'Icon dark.svg', name: 'dark_icon', square: true },
  { svg: 'Logo_horizontal dark.svg', name: 'logo', square: false },
  { svg: 'Logo_horizontal light.svg', name: 'dark_logo', square: false },
];
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage();
  for (const job of JOBS) {
    const svg = fs.readFileSync(path.join(guide, job.svg), 'utf8');
    for (const [suffix, size] of [
      ['', 1],
      ['@2x', 2],
    ]) {
      const data = await page.evaluate(
        async ({ svg, square, size }) => {
          const img = new Image();
          img.src = `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(svg)))}`;
          await img.decode();
          const scale = 4096 / Math.max(img.naturalWidth, img.naturalHeight);
          const big = document.createElement('canvas');
          big.width = Math.round(img.naturalWidth * scale);
          big.height = Math.round(img.naturalHeight * scale);
          const g = big.getContext('2d');
          g.drawImage(img, 0, 0, big.width, big.height);
          const px = g.getImageData(0, 0, big.width, big.height).data;
          let x0 = big.width,
            y0 = big.height,
            x1 = -1,
            y1 = -1;
          for (let y = 0; y < big.height; y++)
            for (let x = 0; x < big.width; x++)
              if (px[(y * big.width + x) * 4 + 3] > 8) {
                if (x < x0) x0 = x;
                if (x > x1) x1 = x;
                if (y < y0) y0 = y;
                if (y > y1) y1 = y;
              }
          const w = x1 - x0 + 1,
            h = y1 - y0 + 1;
          let cw, ch, dw, dh;
          if (square) {
            cw = ch = 256 * size;
            const f = cw / Math.max(w, h);
            dw = w * f;
            dh = h * f;
          } else {
            ch = 128 * size;
            dh = ch;
            dw = (w * ch) / h;
            cw = Math.round(dw);
          }
          const c = document.createElement('canvas');
          c.width = cw;
          c.height = ch;
          const cg = c.getContext('2d');
          cg.imageSmoothingQuality = 'high';
          cg.drawImage(big, x0, y0, w, h, (cw - dw) / 2, (ch - dh) / 2, dw, dh);
          return { url: c.toDataURL('image/png'), cw, ch, trim: [x0, y0, w, h, big.width, big.height] };
        },
        { svg, square: job.square, size },
      );
      const file = path.join(out, `${job.name}${suffix}.png`);
      fs.writeFileSync(file, Buffer.from(data.url.split(',')[1], 'base64'));
      console.log(path.basename(file), `${data.cw}x${data.ch}`, 'trim', data.trim.join(','));
    }
  }
  await browser.close();
})();

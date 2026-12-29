# Screenshots and brand images

The pictures in the README and in the Home Assistant guide on docs.nortif.com come from a real Home Assistant signed in to the repository's fake Nortif Control (`tests/fake_control.py`): station Home (N0CALL), Drive Tower, a made-up token. They never show a real station, callsign or token. Retake them when the setup dialog, an entity or the card changes.

You need Docker, Node.js and the [Playwright](https://playwright.dev) package (pass the path of its folder as `<playwright>`).

1. Build the card: `pnpm build`.
2. Start Home Assistant with an empty configuration folder `<config>`, pointed at the fake through `NORTIF_API_URL` (development only):

   ```sh
   docker run -d --name nortif-ha-shots -p 127.0.0.1:18124:8123 -e NORTIF_API_URL=http://127.0.0.1:8765 \
     -v <config>:/config -v "$PWD/custom_components/nortif:/config/custom_components/nortif:ro" \
     -v "$PWD/tests:/fake:ro" -v "$PWD/tools/screenshots:/tools:ro" \
     ghcr.io/home-assistant/home-assistant:2026.12.4
   docker exec -d nortif-ha-shots sh -c 'python3 /tools/run_fake.py /fake > /tmp/fake.log 2>&1'
   ```

3. Onboard it and add Nortif: `node tools/screenshots/setup.js`.
4. Take the pictures (`setup`, `device`, `card`, `editor`) in each language and theme, as PNG at 1.5x:
   `node tools/screenshots/shots.js <playwright> <png folder> en,es,de,fr,it,pt,ja light,dark`.
5. Convert them to WebP with `sizes.json` (1x pixels) for the guide:
   `node tools/screenshots/webp.js <playwright> <png folder> <webp folder>`.
   The README uses the English ones in `docs/images/` (`card.en.light.webp` → `card-light.webp`).
6. Remove the container: `docker rm -f nortif-ha-shots`.

`brand.js` makes the brand images in `custom_components/nortif/brand/` from the Nortif style guide's SVG files: the icon on light and on dark backgrounds, and the horizontal logo on light and on dark backgrounds, trimmed, icons 256 and 512 px square, logos 128 and 256 px high:
`node tools/screenshots/brand.js <playwright> <style guide folder> custom_components/nortif/brand`.

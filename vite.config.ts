// Builds the antenna card into one ES module that the integration serves to Home Assistant's dashboards.
import { defineConfig } from 'vite';

export default defineConfig({
  build: {
    outDir: 'custom_components/nortif/frontend',
    emptyOutDir: true,
    target: 'es2022',
    lib: {
      entry: 'card/src/index.ts',
      formats: ['es'],
      fileName: () => 'nortif-card.js',
    },
  },
});

import { defineConfig } from 'vite';

export default defineConfig({
  build: { chunkSizeWarningLimit: 1200 }, // maplibre-gl alone is ~800 kB
  test: { include: ['src/**/*.test.js'] },
});

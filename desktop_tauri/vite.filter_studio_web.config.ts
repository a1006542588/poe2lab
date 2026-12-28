import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';
import path from 'node:path';

export default defineConfig({
  plugins: [preact()],
  build: {
    outDir: path.resolve(__dirname, '../web/static/dist'),
    emptyOutDir: false,
    target: 'es2020',
    minify: 'esbuild',
    cssCodeSplit: false,
    lib: {
      entry: path.resolve(__dirname, 'src/filter_studio/webEntry.tsx'),
      name: 'PoE2FilterStudioWebBundle',
      formats: ['iife'],
      fileName: () => 'filter_studio.js',
    },
    rollupOptions: {
      output: {
        assetFileNames: (assetInfo) => {
          if (assetInfo.name && assetInfo.name.endsWith('.css')) {
            return 'filter_studio.css';
          }
          return assetInfo.name || '[name][extname]';
        },
      },
    },
  },
});

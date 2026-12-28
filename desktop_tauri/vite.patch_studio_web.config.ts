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
      entry: path.resolve(__dirname, 'src/patch_studio/webEntry.tsx'),
      name: 'PoE2PatchStudioWebBundle',
      formats: ['iife'],
      fileName: () => 'patch_studio.js',
    },
    rollupOptions: {
      output: {
        assetFileNames: (assetInfo) => {
          if (assetInfo.name && assetInfo.name.endsWith('.css')) {
            return 'patch_studio.css';
          }
          return assetInfo.name || '[name][extname]';
        },
      },
    },
  },
});

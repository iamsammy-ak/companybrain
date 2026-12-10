/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backend = 'http://127.0.0.1:8810'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5184,
    strictPort: true,
    host: '127.0.0.1',
    // The backend only accepts loopback Host names, so the proxy keeps the original host.
    proxy: { '/api': { target: backend, changeOrigin: false } },
  },
  preview: { port: 5184, strictPort: true },
  build: {
    outDir: '../src/companybrain/web',
    emptyOutDir: true,
    target: 'es2020',
    sourcemap: false,
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: {
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom', '@tanstack/react-query'],
          markdown: ['react-markdown', 'remark-gfm'],
          graph: ['d3-force'],
          icons: ['lucide-react'],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
    pool: 'threads',
    poolOptions: { threads: { maxThreads: 2, minThreads: 1 } },
    testTimeout: 15000,
  },
})

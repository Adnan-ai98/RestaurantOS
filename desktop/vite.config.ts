/// <reference types="vitest" />
import { defineConfig } from 'vite'; import react from '@vitejs/plugin-react'; import path from 'node:path'
export default defineConfig({ base: './', plugins: [react()], resolve: { alias: { '@': path.resolve(__dirname, 'src') } },
  test: { environment: 'jsdom', globals: true, setupFiles: ['./src/test-setup.ts'], exclude: ['e2e/**', 'node_modules/**', 'test/**'] } })

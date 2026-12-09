import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { '@': path.resolve(import.meta.dirname, 'src') } },
  server: {
    proxy: { '/api': 'http://127.0.0.1:8000' },
    // the demo is opened from other machines on the LAN (.local) and over Tailscale (.ts.net)
    allowedHosts: ['.local', '.ts.net', 'desktop', 'air'],
    // the mock reads the real cases from ../data
    fs: { allow: ['..'] },
  },
})

import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import basicSsl from '@vitejs/plugin-basic-ssl'

// HTTPS=1 npm run dev -- --host   -> serves over HTTPS on your LAN so phones can use
// the camera and GPS (browsers only allow them on https:// or localhost).
const backend = process.env.BACKEND_URL || 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss(), ...(process.env.HTTPS === '1' ? [basicSsl()] : [])],
  // Separate dependency cache per mode so the HTTPS (phone) and HTTP (PC) dev servers can run side by side.
  cacheDir: process.env.HTTPS === '1' ? 'node_modules/.vite-https' : 'node_modules/.vite',
  server: {
    port: 5173,
    proxy: {
      '/api': backend,
      '/media': backend,
    },
  },
})

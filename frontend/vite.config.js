import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3032,
    host: '0.0.0.0',
    allowedHosts: ['chatailuat.hcm.it.com', 'chatbotluat.hcm.it.com', 'aichatbot.hcm.it.com'],
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8032',
        changeOrigin: true,
      }
    }
  },
  build: {
    outDir: '../app/static',
    emptyOutDir: true
  }
})

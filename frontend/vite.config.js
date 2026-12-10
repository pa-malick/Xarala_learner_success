import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.js',
  },
  server: {
    // Ecoute sur toutes les interfaces : necessaire pour etre joint depuis
    // l'exterieur d'un conteneur, sans effet genant sur un poste.
    host: true,
    proxy: {
      '/api': {
        // En local l'API tourne sur la machine ; sous Docker Compose, dans le
        // conteneur `api`. La variable evite deux configurations.
        target: process.env.VITE_PROXY_CIBLE || 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})

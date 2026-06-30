import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  // Load .env from the project root (one level up from react-frontend/)
  const env = loadEnv(mode, '../', '')
  const apiKey = env.API_KEY || ''

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: 'http://localhost:8000',
          changeOrigin: true,
          headers: {
            ...(apiKey && { Authorization: `Bearer ${apiKey}` }),
          },
        },
      },
    },
  }
})

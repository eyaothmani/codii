import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // En développement, l'API tourne à part : uvicorn code_assistant.api:app
  server: { proxy: { '/web': 'http://127.0.0.1:8000' } },
  // Polices servies en fichiers : la politique de sécurité (CSP) refuse les polices « data: ».
  build: { assetsInlineLimit: 0 },
})

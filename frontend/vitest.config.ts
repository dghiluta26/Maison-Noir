import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    environmentOptions: { jsdom: { url: 'http://localhost:5173/' } },
    include: ['tests/unit/**/*.test.{ts,tsx}'],
    setupFiles: ['tests/unit/setup.ts'],
    env: { VITE_API_BASE_URL: 'http://api.test', VITE_STRIPE_PUBLISHABLE_KEY: '' },
    restoreMocks: true,
    unstubGlobals: true,
  },
})

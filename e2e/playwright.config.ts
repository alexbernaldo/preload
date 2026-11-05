import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './',
  // La comprobación visual crea proyectos y necesita el servidor falso de OpenRouter: solo con VISUAL=1 (make e2e-visual).
  testIgnore: process.env.VISUAL ? [] : ['comprobacion-visual.spec.ts'],
  timeout: 45000,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: process.env.BASE_URL || 'http://127.0.0.1:8000',
    trace: 'on-first-retry',
    // Las capturas no se toman a mitad de una animación de entrada: movimiento reducido (la app lo respeta) y animaciones desactivadas al capturar
    reducedMotion: 'reduce',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
})

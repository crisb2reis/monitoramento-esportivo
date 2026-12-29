import { randomBytes } from 'node:crypto';
import { defineConfig } from '@playwright/test';

// npx playwright test -c medicoes --trace off
// O banco precisa existir. Ele é apagado e recebe 5 anos de dados inventados.
const BACKEND = 8111;
const FRONTEND = 3111;
const BANCO = process.env.DATABASE_URL ?? 'postgresql+psycopg://painel:painel-local@localhost:5434/painel_medida';
const CIFRAGEM = randomBytes(32).toString('base64').replaceAll('+', '-').replaceAll('/', '_');

export default defineConfig({
  testDir: '.',
  outputDir: '../test-results',
  workers: 1,
  timeout: 300_000,
  reporter: 'line',
  // Celular intermediário: a mesma tela que o Lighthouse simula.
  use: { baseURL: `http://localhost:${FRONTEND}`, channel: 'chrome', locale: 'pt-BR', viewport: { width: 412, height: 823 }, deviceScaleFactor: 1.75, isMobile: true, hasTouch: true },
  webServer: [
    {
      command: `uv run python -m medicoes.volume && uv run uvicorn app.main:app --port ${BACKEND}`,
      cwd: '../../backend',
      env: { DATABASE_URL: BANCO, CHAVE_DE_CIFRAGEM: CIFRAGEM },
      url: `http://localhost:${BACKEND}/saude`,
      timeout: 120_000,
    },
    {
      command: 'npm run build && node testes/telas/servidor.mjs',
      cwd: '..',
      env: { BACKEND_URL: `http://localhost:${BACKEND}`, PORT: String(FRONTEND), NEXT_TELEMETRY_DISABLED: '1' },
      url: `http://localhost:${FRONTEND}/configurar`,
      timeout: 180_000,
    },
  ],
});

import { randomBytes } from 'node:crypto';
import { existsSync, readFileSync } from 'node:fs';
import { parseEnv } from 'node:util';
import { defineConfig, devices } from '@playwright/test';

// Portas e banco próprios: os testes não tocam no painel que você usa.
const BACKEND = 8100;
const FRONTEND = 3100;
const GARMIN = 8101;
const DESVIO = 8102;
const GOOGLE = 8103;
const MERCADO = 8104;
// Chave de cifragem descartável, no formato do Fernet.
const CIFRAGEM = randomBytes(32).toString('base64').replaceAll('+', '-').replaceAll('/', '_');
// Este banco é apagado e recriado a cada execução.
const BANCO = process.env.DATABASE_URL_TELAS ?? 'postgresql+psycopg://painel:painel-local@localhost:5434/painel_telas';
if (!BANCO.endsWith('_telas')) throw new Error('Use um banco terminado em _telas');
// O teste do painel vazio também precisa saber qual é o banco.
process.env.DATABASE_URL_TELAS = BANCO;
// As migrações usam o administrador. A API e a sincronização entram com o usuário delas, como no Docker.
// A senha segue a regra do docker-compose.yml: ela vale para o servidor inteiro, e outra tiraria o acesso do seu painel.
const DO_ENV = existsSync('../.env') ? parseEnv(readFileSync('../.env', 'utf8')).POSTGRES_PASSWORD_API : '';
const SENHA_DA_API = process.env.POSTGRES_PASSWORD_API || DO_ENV || decodeURIComponent(new URL(BANCO).password);
const BANCO_DA_API = BANCO.replace(/\/\/[^@]*@/, `//painel_api:${encodeURIComponent(SENHA_DA_API)}@`);
const AMBIENTE = { DATABASE_URL: BANCO_DA_API, CHAVE_DE_CIFRAGEM: CIFRAGEM, GARMIN_PERSONAL_API_BASE_URL: `http://localhost:${GARMIN}` };
// Desfazer as migrações só funciona com até uma conta, e uma execução interrompida pode deixar duas.
const LIMPAR = "from sqlalchemy import inspect, text; from app.banco import motor; c = motor.connect(); inspect(c).has_table('usuario') and c.execute(text('DELETE FROM usuario')); c.commit()";
// Um cliente inventado, para o do seu .env não ser usado.
const CLIENTE = 'cliente-de-teste';
const SEGREDO = 'segredo-de-teste';
const DO_GOOGLE = {
  GOOGLE_CLIENT_ID: CLIENTE,
  GOOGLE_CLIENT_SECRET: SEGREDO,
  GOOGLE_URL_DE_ENTRADA: `http://127.0.0.1:${GOOGLE}/entrada`,
  GOOGLE_URL_DO_TOKEN: `http://127.0.0.1:${GOOGLE}/token`,
  ENDERECO_DO_PAINEL: `http://localhost:${FRONTEND}`,
};

const TOKEN = 'token-do-mercado-pago';
const DO_MERCADO = { MERCADO_PAGO_ACCESS_TOKEN: TOKEN, MERCADO_PAGO_ASSINATURA_SECRETA: 'segredo-dos-avisos', MERCADO_PAGO_URL: `http://127.0.0.1:${MERCADO}` };

// NAVEGADOR=firefox ou NAVEGADOR=webkit, o motor do Safari. O Edge usa o mesmo motor do Chrome.
const NAVEGADORES = { chrome: { ...devices['Desktop Chrome'], channel: 'chrome' }, firefox: devices['Desktop Firefox'], webkit: devices['Desktop Safari'] };
const navegador = NAVEGADORES[(process.env.NAVEGADOR ?? 'chrome') as keyof typeof NAVEGADORES];

const sessao = 'test-results/sessao.json';

export default defineConfig({
  testDir: 'testes/telas',
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: `http://localhost:${FRONTEND}`, locale: 'pt-BR', trace: 'retain-on-failure' },
  projects: [
    { name: 'primeiro acesso', testMatch: 'primeiro-acesso.ts', use: navegador },
    { name: 'computador', testMatch: '*.spec.ts', testIgnore: ['garmin.spec.ts', 'metas.spec.ts', 'planilha.spec.ts', 'assinatura.spec.ts', 'paleta.spec.ts', 'envio.spec.ts', 'ligar.spec.ts', 'clientes.spec.ts'], dependencies: ['primeiro acesso'], use: { ...navegador, storageState: sessao } },
    // Fusos distantes no celular e no servidor: as datas das telas não podem mudar.
    { name: 'celular', testMatch: ['telas.spec.ts', 'acessibilidade.spec.ts'], dependencies: ['primeiro acesso'], use: { ...navegador, timezoneId: 'Pacific/Kiritimati', viewport: { width: 360, height: 800 }, hasTouch: true, storageState: sessao } },
    // Depois das telas, que esperam Metas e Planilha ainda sem cadastro.
    { name: 'metas', testMatch: ['metas.spec.ts', 'planilha.spec.ts', 'assinatura.spec.ts'], dependencies: ['computador', 'celular'], use: { ...navegador, storageState: sessao } },
    // Muda as cores de toda a conta, então não roda junto com as outras telas.
    { name: 'paleta', testMatch: 'paleta.spec.ts', dependencies: ['metas'], use: { ...navegador, storageState: sessao } },
    // Este sincroniza e muda o banco que os outros leem. No fim, apaga a conta.
    { name: 'garmin', testMatch: 'garmin.spec.ts', dependencies: ['paleta'], use: { ...navegador, storageState: sessao } },
    // Começa do painel vazio que o anterior deixa.
    { name: 'envio', testMatch: 'envio.spec.ts', dependencies: ['garmin'], use: navegador },
    // Volta a conta para a senha e muda a conta Google dela.
    { name: 'ligar', testMatch: 'ligar.spec.ts', dependencies: ['envio'], use: navegador },
    // Por último: cria uma segunda conta. A administradora é a que o anterior deixa, "Outra pessoa".
    { name: 'clientes', testMatch: 'clientes.spec.ts', dependencies: ['ligar'], use: navegador },
  ],
  webServer: [
    { command: 'node testes/telas/garmin-falso.mjs', env: { PORT: String(GARMIN) }, port: GARMIN },
    { command: 'node testes/telas/google-falso.mjs', env: { PORT: String(GOOGLE), CLIENTE, SEGREDO }, port: GOOGLE },
    { command: 'node testes/telas/mercado-pago-falso.mjs', env: { PORT: String(MERCADO), TOKEN, PAINEL: `http://localhost:${FRONTEND}` }, port: MERCADO },
    {
      command: `DATABASE_URL=$BANCO uv run sh -c "python -c \\"$LIMPAR\\" && alembic downgrade base && alembic upgrade head && python -m app.acesso" && uv run python -m app.ficticios.carregar && uv run uvicorn app.main:app --port ${BACKEND}`,
      cwd: '../backend',
      env: { ...AMBIENTE, ...DO_GOOGLE, ...DO_MERCADO, BANCO, LIMPAR, POSTGRES_PASSWORD_API: SENHA_DA_API },
      url: `http://localhost:${BACKEND}/saude`,
    },
    { command: 'node testes/telas/desvio.mjs', env: { PORT: String(DESVIO), BACKEND_URL: `http://localhost:${BACKEND}` }, port: DESVIO },
    // A sincronização de verdade, sem a pausa entre os pedidos e com pouco histórico.
    {
      command: `uv run python -c "from app.garmin import cliente, sincronizar as s; cliente.INTERVALO_S = 0; s.HISTORICO = 60; s.VERIFICAR_A_CADA_S = 1; s.principal()"`,
      cwd: '../backend',
      env: AMBIENTE,
    },
    {
      command: 'npm run build && node testes/telas/servidor.mjs',
      env: { BACKEND_URL: `http://localhost:${DESVIO}`, PORT: String(FRONTEND), TZ: 'Pacific/Pago_Pago', NEXT_TELEMETRY_DISABLED: '1' },
      url: `http://localhost:${FRONTEND}/configurar`,
      timeout: 180_000,
    },
  ],
});

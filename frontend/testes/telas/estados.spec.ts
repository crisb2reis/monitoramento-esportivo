import { expect, test, type Page } from '@playwright/test';
import { entrar, TELAS } from './comum.ts';

// Uma sessão por teste: as falhas pedidas aqui não atingem os outros.
test.use({ storageState: { cookies: [], origins: [] } });

type Desvio = { codigo?: number; corpo?: object; espera?: number };
async function desviar(page: Page, desvios: Record<string, Desvio>) {
  const [{ value: token }] = await page.context().cookies();
  const r = await page.request.put('http://localhost:8102/desvios', { data: { token, desvios } });
  expect(r.status()).toBe(204);
}
const h1 = (page: Page) => page.getByRole('heading', { level: 1 });
const menu = (page: Page) => page.getByRole('navigation', { name: 'Telas' });
const COM_DADOS = TELAS.filter((t) => t.consulta);

test.beforeEach(async ({ page }) => {
  await entrar(page);
  await expect(page).toHaveURL('/');
});

test('com o backend falhando, cada tela explica o erro, mantém o menu e se recupera', async ({ page }) => {
  for (const { rota, consulta, titulo } of COM_DADOS) {
    await desviar(page, { [consulta!]: { codigo: 500 } });
    await page.goto(rota);
    await expect(h1(page)).toHaveText('Não deu para carregar esta tela');
    await expect(menu(page).getByRole('link')).toHaveCount(8);
    await desviar(page, {});
    await page.getByRole('button', { name: 'Tentar de novo' }).click();
    await expect(h1(page)).toHaveText(titulo);
  }
});

test('uma falha no topo ou no detalhe não derruba o restante', async ({ page }) => {
  await desviar(page, { '/api/garmin': { codigo: 500 }, '/api/sincronizacao': { codigo: 500 } });
  for (const { rota, titulo } of TELAS) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText(titulo);
  }
  await desviar(page, { '/api/situacao': { codigo: 500 } });
  for (const { rota, titulo } of TELAS) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText(titulo);
  }
  await page.goto('/atividades');
  const linha = page.locator('tbody tr').nth(2).getByRole('link');
  const id = new URL((await linha.getAttribute('href'))!, 'http://localhost').searchParams.get('id');
  await desviar(page, { [`/api/atividades/${id}`]: { codigo: 500 } });
  await page.goto(`/atividades?id=${id}`);
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' }).getByRole('alert')).toContainText('Não deu para mostrar esta parte');
  await expect(page.locator('tbody tr')).toHaveCount(12);
});

test('um dado inesperado em um bloco não derruba os outros', async ({ page }) => {
  // Um HRV absurdo em um dos dias impede só o gráfico de HRV de ser montado.
  const dias = Array.from({ length: 14 }, (_, i) => ({ data: `2026-12-${15 + i}`, sono_min: 400, hrv: i ? 60 : 1e15, fc_repouso: 50 }));
  await desviar(page, { '/api/hoje': { corpo: { dias } } });
  await page.goto('/');
  await expect(h1(page)).toHaveText(TELAS[0].titulo);
  await expect(page.locator('.secao').filter({ has: page.getByRole('heading', { name: 'HRV' }) }).getByRole('alert')).toBeVisible();
  await expect(page.locator('main').getByRole('alert')).toHaveCount(1);
  await expect(page.getByRole('figure', { name: 'Duração do sono' })).toBeVisible();
});

test('a carga absurda de um dia não derruba o restante de Treino', async ({ page }) => {
  const carga = Array.from({ length: 84 }, (_, i) => ({ data: '2026-12-28', curta: i ? 50 : 1e15, longa: 50 }));
  await desviar(page, { '/api/treino': { corpo: { carga } } });
  await page.goto('/treino');
  await expect(h1(page)).toHaveText(TELAS[1].titulo);
  await expect(page.locator('main').getByRole('alert')).toHaveCount(1);
});

test('sem nenhum dado, as telas explicam como conectar o Garmin', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { origem: null, ultimo_dia: null } }, '/api/garmin': { corpo: { estado: 'desconectado', vence_em: null } } });
  for (const { rota } of TELAS) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText('Conecte o Garmin para começar');
  }
  await page.getByRole('link', { name: 'Conectar o Garmin' }).click();
  await expect(h1(page)).toHaveText('Conexão com o Garmin');
});

test('com a chave salva e sem dados, as telas avisam que eles ainda vão chegar', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { origem: null, ultimo_dia: null } }, '/api/garmin': { corpo: { estado: 'ativa' } } });
  await page.goto('/treino');
  await expect(h1(page)).toHaveText('Seus dados ainda não chegaram');
  for (const estado of ['vencida', 'recusada', 'ilegivel']) {
    await desviar(page, { '/api/situacao': { corpo: { origem: null, ultimo_dia: null } }, '/api/garmin': { corpo: { estado } } });
    await page.goto('/treino');
    await expect(h1(page)).toHaveText('Troque a chave para trazer os seus dados');
  }
});

test('com dados parciais, o que falta aparece como sem dado', async ({ page }) => {
  const noite = { sono_min: null, pontuacao: null, hrv: null, fc_repouso: null, body_battery: null, inicio: null, fim: null, fases: [], fases_em_ordem: true };
  await desviar(page, { '/api/hoje': { corpo: { noite, faixa_hrv: null, posicao_hrv: null, ultimo_treino: null } } });
  await page.goto('/');
  await expect(h1(page)).toHaveText('Ainda não há dados de sono desta noite');
  await expect(page.locator('.numero').filter({ hasText: 'Body Battery' }).locator('.valor')).toHaveText('sem dado');
});

test('enquanto os dados não chegam, a tela mostra que está carregando', async ({ page }) => {
  await desviar(page, { '/api/treino': { espera: 2_000 } });
  await menu(page).getByRole('link', { name: 'Treino' }).click();
  await expect(page.getByText('Carregando os seus dados…')).toBeVisible();
  await expect(h1(page)).toHaveText(TELAS[0].titulo);
  await expect(h1(page)).toHaveText(TELAS[1].titulo);
  await expect(page.getByText('Carregando os seus dados…')).toHaveCount(0);
  await page.goto('/comparar');
  await desviar(page, { '/api/comparar': { espera: 2_000 } });
  await page.getByLabel('Treino B').selectOption({ index: 5 });
  await expect(page.getByText('Carregando os seus dados…')).toBeVisible();
  await expect(page).toHaveURL(/b=\d+/);
});

test('sem sessão, o servidor nega a tela antes de enviar qualquer parte dela', async ({ page }) => {
  await page.context().clearCookies();
  const r = await page.request.get('/treino', { maxRedirects: 0 });
  expect(r.status()).toBe(307);
});

test('um endereço com valor que não existe mostra o aviso com o menu', async ({ page }) => {
  for (const rota of ['/calendario?mes=2020-01', '/comparar?a=999999', '/calendario?mes=ontem']) {
    await page.goto(rota);
    await expect(h1(page)).toHaveText('Não há dados aqui');
    await expect(menu(page)).toBeVisible();
  }
});

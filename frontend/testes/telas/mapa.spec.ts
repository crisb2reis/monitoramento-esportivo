import { expect, test } from '@playwright/test';
import { semFalhasDeAcesso } from './comum.ts';

const RUAS = 'https://tile.openstreetmap.org/**';
const QUADRADO = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mPMqK//DwAFSAKTfLn1VAAAAABJRU5ErkJggg==', 'base64');

test('o mapa mostra o percurso, e as ruas só são pedidas pelo botão', async ({ page }) => {
  const pedidos: { url: string; referer?: string }[] = [];
  await page.route(RUAS, async (rota) => {
    pedidos.push({ url: rota.request().url(), referer: (await rota.request().allHeaders()).referer });
    await rota.fulfill({ contentType: 'image/png', body: QUADRADO });
  });
  await page.goto('/atividades');
  const mapa = page.getByRole('img', { name: /^Percurso de Longão, \d+,\d km$/ });
  await expect(mapa).toBeVisible();
  expect(pedidos).toEqual([]);
  await page.getByRole('button', { name: 'Mostrar ruas' }).press('Enter');
  await expect(page.getByRole('link', { name: '© colaboradores do OpenStreetMap' })).toBeVisible();
  await expect.poll(() => page.locator('.mapa img').evaluateAll((i) => i.length > 3 && i.every((x) => (x as HTMLImageElement).naturalWidth > 0))).toBe(true);
  // Vai o endereço do painel, como o OpenStreetMap pede, sem dizer qual treino.
  expect(new Set(pedidos.map((p) => p.referer))).toEqual(new Set(['http://localhost:3100/']));
  for (const { url } of pedidos) expect(url).toMatch(/^https:\/\/tile\.openstreetmap\.org\/\d+\/\d+\/\d+\.png$/);
  await semFalhasDeAcesso(page);
  await page.getByRole('button', { name: 'Esconder ruas' }).click();
  await expect(page.locator('.mapa img')).toHaveCount(0);
  await expect(mapa).toBeVisible();
});

test('sem internet, o percurso continua e o painel avisa', async ({ page }) => {
  await page.route(RUAS, (rota) => rota.abort());
  await page.goto('/atividades?modalidade=pedal');
  await page.getByRole('button', { name: 'Mostrar ruas' }).click();
  await expect(page.getByText('Algumas ruas não carregaram.')).toBeVisible();
  await expect(page.getByRole('img', { name: /^Percurso de Pedal/ })).toBeVisible();
});

test('no tema escuro, o mapa escurece, mas sobre as ruas usa as cores claras', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark' });
  await page.route(RUAS, (rota) => rota.fulfill({ contentType: 'image/png', body: QUADRADO }));
  await page.goto('/atividades?modalidade=corrida');
  const linha = page.locator('.mapa path').last();
  await expect(page.locator('.mapa')).toHaveCSS('background-color', 'rgb(14, 20, 27)');
  await expect(linha).toHaveCSS('stroke', 'rgb(79, 155, 240)');
  await page.getByRole('button', { name: 'Mostrar ruas' }).click();
  await expect(linha).toHaveCSS('stroke', 'rgb(37, 125, 224)');
  await expect(page.locator('.credito')).toHaveCSS('background-color', 'rgb(255, 255, 255)');
  await semFalhasDeAcesso(page);
});

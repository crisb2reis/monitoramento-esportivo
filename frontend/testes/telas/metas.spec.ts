import { expect, test, type Page } from '@playwright/test';
import { somarDias } from '../../lib/datas.ts';
import { semFalhasDeAcesso } from './comum.ts';

const HOJE = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format();
const h1 = (page: Page) => page.getByRole('heading', { level: 1 });

// Um depende do banco vazio que o outro deixa.
test.describe.configure({ mode: 'serial' });

test('cadastra, corrige e exclui uma prova', async ({ page }) => {
  await page.goto('/metas');
  const [nome, data, distancia, tempo] = ['Nome da prova', 'Data', 'Distância em km', 'Tempo desejado'].map((r) => page.getByLabel(r, { exact: true }));
  const cadastrar = page.getByRole('button', { name: 'Cadastrar prova' });
  await nome.fill('Meia da cidade');
  await data.fill(somarDias(HOJE, -1));
  await distancia.fill('vinte');
  await tempo.fill('1:75:00');
  await cadastrar.click();
  await expect(distancia).toHaveAttribute('aria-invalid', 'true');
  await expect(tempo).toHaveAttribute('aria-invalid', 'true');
  await semFalhasDeAcesso(page);
  // O que foi digitado continua nos campos.
  await expect(nome).toHaveValue('Meia da cidade');
  await expect(distancia).toHaveValue('vinte');
  await distancia.fill('21,1');
  await tempo.fill('1:45:00');
  await cadastrar.click();
  await expect(data).toHaveAttribute('aria-invalid', 'true');
  await expect(distancia).toHaveValue('21,1');
  await data.fill(somarDias(HOJE, 45));
  await cadastrar.click();
  await expect(h1(page)).toHaveText(/^Meia da cidade em 45 dias/);

  const edicao = page.locator('details').filter({ hasText: 'Editar ou excluir Meia da cidade' });
  await edicao.locator('summary').click();
  await expect(edicao.getByLabel('Tempo desejado')).toHaveValue('1:45:00');
  await edicao.getByLabel('Nome da prova').fill('Meia do parque');
  await page.getByRole('button', { name: 'Salvar mudanças' }).click();
  await expect(h1(page)).toHaveText(/^Meia do parque em 45 dias/);
  await expect(page.getByRole('button', { name: 'Salvar mudanças' })).toBeFocused();

  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Excluir' }).click();
  await page.getByRole('button', { name: 'Sim, excluir' }).click();
  await expect(h1(page)).toHaveText('Cadastre a sua primeira prova ou meta');
  await expect(h1(page)).toBeFocused();
});

test('excluir uma prova não deixa a confirmação aberta na seguinte', async ({ page }) => {
  await page.goto('/metas');
  for (const [nome, dias] of [['Prova A', 10], ['Prova B', 20]] as const) {
    if (nome === 'Prova B') await page.getByText('Cadastrar outra prova').click();
    await page.getByLabel('Nome da prova').last().fill(nome);
    await page.getByLabel('Data', { exact: true }).last().fill(somarDias(HOJE, dias));
    await page.getByLabel('Distância em km').last().fill('10');
    await page.getByLabel('Tempo desejado').last().fill('50:00');
    await page.getByRole('button', { name: 'Cadastrar prova' }).click();
    await expect(page.getByText(`Editar ou excluir ${nome}`)).toBeVisible();
  }
  const sim = page.getByRole('button', { name: 'Sim, excluir' });
  for (const [nome, depois] of [['Prova A', /^Prova B em 20 dias/], ['Prova B', /^Cadastre a sua primeira/]] as const) {
    await page.getByText(`Editar ou excluir ${nome}`).click();
    await page.getByRole('button', { name: 'Excluir' }).click();
    await sim.click();
    await expect(h1(page)).toHaveText(depois);
    await expect(sim).toHaveCount(0);
  }
});

test('cadastra metas do ano e recusa a repetida', async ({ page }) => {
  const ano = HOJE.slice(0, 4);
  await page.goto('/metas');
  const medida = page.getByLabel('O que acompanhar').last();
  const distancia = page.getByLabel('Distância no ano, em km').last();
  const cadastrar = page.getByRole('button', { name: 'Cadastrar meta' });
  await distancia.fill('1.200');
  await cadastrar.click();
  await expect(page.getByRole('region', { name: `Corrida em ${ano}` })).toContainText('de 1.200,0 km');

  await page.getByText('Cadastrar outra meta').click();
  await distancia.fill('500');
  await cadastrar.click();
  await expect(medida).toHaveAttribute('aria-invalid', 'true');
  await expect(distancia).toHaveValue('500');
  await medida.selectOption('Noites bem dormidas');
  await page.getByLabel('Quantas noites no ano').fill('200');
  await cadastrar.click();
  const minimo = page.getByLabel('Mínimo de sono por noite, em horas');
  await expect(minimo).toHaveAttribute('aria-invalid', 'true');
  await expect(medida).toHaveValue('noites_de_sono');
  await minimo.fill('7,5');
  await cadastrar.click();
  const sono = page.getByRole('region', { name: `Noites bem dormidas em ${ano}` });
  await expect(sono).toContainText('Com pelo menos 7 h 30 min de sono');
  await expect(sono).toContainText('de 200 noites');
  await semFalhasDeAcesso(page);

  for (const nome of ['Noites bem dormidas', 'Corrida']) {
    const meta = page.getByRole('region', { name: `${nome} em ${ano}` });
    await meta.getByText('Editar ou excluir').click();
    await meta.getByRole('button', { name: 'Excluir' }).click();
    await meta.getByRole('button', { name: 'Sim, excluir' }).click();
    await expect(meta).toHaveCount(0);
  }
  await expect(h1(page)).toHaveText('Cadastre a sua primeira prova ou meta');
});

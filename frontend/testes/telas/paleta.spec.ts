import { expect, test, type Page } from '@playwright/test';
import { desviar, semFalhasDeAcesso, TELAS } from './comum.ts';

// Estes mudam a conta que os arquivos usam, então rodam depois das telas e em ordem.
test.describe.configure({ mode: 'serial' });

const TOPO = { azul: 'rgb(15, 74, 150)', rosa: 'rgb(181, 23, 106)', rosaEscuro: 'rgb(74, 18, 51)' };
const topo = (page: Page) => expect(page.locator('header.topo'));
const barra = (page: Page) => page.locator('meta[name=theme-color]').evaluateAll((m) => m.map((x) => x.getAttribute('content')));

async function informar(page: Page, sexo: string) {
  await page.goto('/garmin');
  await page.getByLabel('Sexo').selectOption(sexo);
  await page.getByRole('button', { name: 'Salvar', exact: true }).click();
  await expect(page.getByText('Salvo.')).toBeVisible();
  await expect(page.getByLabel('Sexo').locator('option:checked')).toHaveText(sexo);
}

test.beforeEach(({ page }) => page.emulateMedia({ colorScheme: 'light' }));

test('sem resposta o painel é azul, e informar "Feminino" muda as cores na hora', async ({ page }) => {
  await page.goto('/garmin');
  await expect(page.getByLabel('Sexo').locator('option:checked')).toHaveText('Prefiro não informar');
  await topo(page).toHaveCSS('background-color', TOPO.azul);
  await informar(page, 'Feminino');
  await topo(page).toHaveCSS('background-color', TOPO.rosa);
  await page.getByRole('link', { name: 'Treino', exact: true }).click();
  await expect(page).toHaveURL('/treino');
  await topo(page).toHaveCSS('background-color', TOPO.rosa);
});

test('a página já chega rosa do servidor, com a barra do navegador na mesma cor', async ({ page }) => {
  expect(await (await page.request.get('/')).text()).toContain('data-paleta="rosa"');
  await page.goto('/');
  expect(await barra(page)).toEqual(['#b5176a', '#4a1233']);
});

test('uma tela com erro também fica rosa', async ({ page }) => {
  await desviar(page, { '/api/treino': { codigo: 500 } });
  await page.goto('/treino');
  await topo(page).toHaveCSS('background-color', TOPO.rosa);
  await desviar(page, {});
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`no tema ${colorScheme === 'dark' ? 'escuro' : 'claro'}, as telas em rosa passam na verificação automática`, async ({ page }) => {
    test.slow();
    await page.emulateMedia({ colorScheme });
    for (const { rota } of [...TELAS, { rota: '/garmin' }]) {
      await page.goto(rota);
      await topo(page).toHaveCSS('background-color', colorScheme === 'dark' ? TOPO.rosaEscuro : TOPO.rosa);
      for (const s of await page.locator('summary').all()) await s.click();
      await semFalhasDeAcesso(page);
    }
  });
}

test('as outras respostas voltam ao azul', async ({ page }) => {
  for (const sexo of ['Masculino', 'Outro', 'Prefiro não informar']) {
    await informar(page, 'Feminino');
    await informar(page, sexo);
    await topo(page).toHaveCSS('background-color', TOPO.azul);
  }
});

test('se não der para salvar, as cores ficam como estavam, com um aviso', async ({ page }) => {
  await page.goto('/garmin');
  await desviar(page, { '/api/eu': { codigo: 500 } });
  await page.getByLabel('Sexo').selectOption('Feminino');
  await page.getByRole('button', { name: 'Salvar', exact: true }).click();
  await expect(page.getByText('Não deu para salvar. Tente de novo.')).toBeVisible();
  await topo(page).toHaveCSS('background-color', TOPO.azul);
  await desviar(page, {});
});

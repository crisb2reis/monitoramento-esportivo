import { expect, test, type Page } from '@playwright/test';
import { semFalhasDeAcesso, TELAS } from './comum.ts';

const FUNDO = { claro: 'rgb(255, 255, 255)', escuro: 'rgb(14, 20, 27)' };
const fundo = (page: Page) => expect(page.locator('body'));
const tema = (page: Page) => page.getByLabel('Tema', { exact: true });

async function escolher(page: Page, valor: string) {
  const salvo = page.waitForResponse((r) => r.request().method() === 'POST');
  await tema(page).selectOption(valor);
  await salvo;
}

test('no automático, o painel acompanha o tema do aparelho', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  await expect(tema(page)).toHaveValue('automatico');
  await fundo(page).toHaveCSS('background-color', FUNDO.claro);
  await page.emulateMedia({ colorScheme: 'dark' });
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
});

test('a escolha vale mais que o aparelho, em todas as telas, e continua depois de recarregar', async ({ page, request }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  await escolher(page, 'Tema escuro');
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
  await page.reload();
  await expect(tema(page)).toHaveValue('escuro');
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
  await page.goto('/treino');
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
  // O tema já vem na página, então ela não pisca ao abrir.
  expect(await (await request.get('/entrar', { headers: { Cookie: 'tema=escuro' } })).text()).toMatch(/<html[^>]* data-tema="escuro"/);

  await page.emulateMedia({ colorScheme: 'dark' });
  await escolher(page, 'Tema claro');
  await page.reload();
  await fundo(page).toHaveCSS('background-color', FUNDO.claro);
  await escolher(page, 'Tema auto');
  await page.reload();
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
});

test('se não der para guardar, o tema anterior volta com um aviso', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  await page.route('**/*', (rota) => (rota.request().method() === 'POST' ? rota.abort() : rota.continue()));
  await tema(page).selectOption('Tema escuro');
  await expect(page.getByText('Não deu para guardar o tema.')).toBeVisible();
  await expect(tema(page)).toHaveValue('automatico');
  await fundo(page).toHaveCSS('background-color', FUNDO.claro);
});

test('em escolhas seguidas, o seletor e a tela ficam com o que foi guardado', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  // Só a primeira falha.
  let pedidos = 0;
  await page.route('**/*', (rota) => (rota.request().method() === 'POST' && ++pedidos === 1 ? rota.abort() : rota.continue()));
  await tema(page).selectOption('Tema claro');
  await tema(page).selectOption('Tema escuro');
  await expect.poll(async () => (await page.context().cookies()).find((c) => c.name === 'tema')?.value).toBe('escuro');
  await expect(tema(page)).toHaveValue('escuro');
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
  // As duas falham: volta ao que estava salvo.
  pedidos = 0;
  await page.unroute('**/*');
  await page.route('**/*', (rota) => (rota.request().method() === 'POST' ? (pedidos++, rota.abort()) : rota.continue()));
  await tema(page).selectOption('Tema claro');
  await tema(page).selectOption('Tema auto');
  await expect.poll(() => pedidos).toBe(2);
  await expect(tema(page)).toHaveValue('escuro');
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
});

test('o tema escolhido em outra aba vale ao trocar de tela', async ({ page, context }) => {
  await page.emulateMedia({ colorScheme: 'light' });
  await page.goto('/');
  const outra = await context.newPage();
  await outra.goto('/');
  await escolher(outra, 'Tema escuro');
  await page.getByRole('link', { name: 'Treino', exact: true }).click();
  await expect(tema(page)).toHaveValue('escuro');
  await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
});

test('no papel, o painel sai sempre claro', async ({ page }) => {
  await page.context().addCookies([{ name: 'tema', value: 'escuro', url: 'http://localhost:3100' }]);
  await page.goto('/');
  await page.emulateMedia({ media: 'print', colorScheme: 'dark' });
  await fundo(page).toHaveCSS('background-color', FUNDO.claro);
});

test.describe('no tema escuro', () => {
  test.use({ colorScheme: 'dark' });

  for (const { rota, nome } of [...TELAS, { rota: '/garmin', nome: 'Garmin' }]) {
    test(`${nome} passa na verificação automática`, async ({ page }) => {
      await page.goto(rota);
      await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
      for (const s of await page.locator('summary').all()) await s.click();
      await semFalhasDeAcesso(page);
    });
  }

  test('a entrada, com erro, passa na verificação automática', async ({ page }) => {
    await page.context().clearCookies();
    await page.goto('/entrar');
    await fundo(page).toHaveCSS('background-color', FUNDO.escuro);
    await page.getByLabel('Usuário').fill('outra-pessoa');
    await page.getByLabel('Senha').fill('senha-que-nao-existe');
    await page.getByRole('button', { name: 'Entrar' }).click();
    await expect(page.getByText('Usuário ou senha incorretos.')).toBeVisible();
    await semFalhasDeAcesso(page);
  });

  test('os erros de um formulário passam na verificação automática', async ({ page }) => {
    await page.goto('/metas');
    await page.getByLabel('Nome da prova').fill('Prova');
    await page.keyboard.press('Enter');
    await expect(page.getByText('Escolha a data da prova')).toBeVisible();
    await semFalhasDeAcesso(page);
  });
});

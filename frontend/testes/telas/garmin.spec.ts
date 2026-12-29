import { expect, test, type Page } from '@playwright/test';
import { somarDias } from '../../lib/datas.ts';

// "Hoje" do backend, no FUSO_HORARIO padrão.
const em = (dias: number) => somarDias(new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(), dias);
const aviso = (page: Page) => page.getByRole('complementary', { name: 'Aviso sobre a chave do Garmin' });

async function salvar(page: Page, chave: string, dias: number) {
  await page.getByLabel('Chave do Garmin', { exact: true }).fill(chave);
  await page.getByLabel('Vence em').fill(em(dias));
  await page.getByRole('button', { name: 'Testar e salvar' }).click();
}

test('cadastra, avisa, troca e desconecta', async ({ page }) => {
  const erros: string[] = [];
  page.on('pageerror', (e) => erros.push(e.message));
  page.on('console', (m) => m.type() === 'error' && erros.push(m.text()));

  await page.goto('/');
  await expect(aviso(page)).toHaveCount(0);
  await page.getByRole('link', { name: 'Garmin' }).click();
  await expect(page.getByText('Desconectado')).toBeVisible();

  await salvar(page, 'chave-errada', 90);
  await expect(page.getByText('O Garmin recusou a chave.')).toBeVisible();
  await expect(page.getByLabel('Vence em')).toHaveValue(em(90));
  await expect(page.getByLabel('Chave do Garmin', { exact: true })).toHaveValue('');

  await salvar(page, 'chave-de-teste', 400);
  await expect(page.getByText('O vencimento precisa estar entre hoje e daqui a 1 ano.')).toBeVisible();

  await salvar(page, 'chave-de-teste', 90);
  await expect(page.getByText('A chave funcionou e foi salva.')).toBeVisible();
  await expect(page.getByText('Conectado', { exact: true })).toBeVisible();
  await expect(aviso(page)).toHaveCount(0);
  expect(await page.content()).not.toContain('chave-de-teste');

  // A sincronização começa sozinha, e a página mostra o resultado sem recarregar.
  const feita = page.getByText(/^Última sincronização completa: \d+ \S+, \d\d:\d\d$/);
  const sincronizar = page.getByRole('button', { name: 'Sincronizar agora' });
  await expect(feita).toBeVisible({ timeout: 30_000 });
  await sincronizar.click();
  await expect(sincronizar).toBeDisabled();
  await expect(sincronizar).toBeEnabled({ timeout: 30_000 });
  await expect(feita).toBeVisible();

  // Com 30 dias o aviso aparece; com 7 ele muda de destaque. Vale para todas as telas.
  await salvar(page, 'chave-de-teste', 30);
  await expect(aviso(page)).toContainText('vence em 30 dias');
  await expect(aviso(page)).not.toHaveClass(/urgente/);
  await salvar(page, 'chave-de-teste', 7);
  await expect(aviso(page)).toHaveClass(/urgente/);
  await page.goto('/treino');
  await expect(aviso(page)).toContainText('vence em 7 dias');

  await page.setViewportSize({ width: 360, height: 800 });
  await aviso(page).getByRole('link', { name: 'Trocar a chave' }).click();
  await expect(page).toHaveURL('/garmin');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  // Apagar só funciona com a confirmação marcada.
  const apagar = page.getByLabel('Apagar os dados e a chave');
  const confirmar = page.getByLabel(/^Entendo que/);
  await apagar.check();
  await page.getByRole('button', { name: 'Desconectar e apagar' }).click();
  await expect(page.getByText('Conectado', { exact: true })).toBeVisible();
  // Mesmo sem a trava do navegador, o servidor recusa.
  await confirmar.evaluate((c: HTMLInputElement) => { c.required = false; });
  await page.getByRole('button', { name: 'Desconectar e apagar' }).click();
  await expect(page.getByText('Marque a confirmação para apagar os dados.')).toBeVisible();
  // Depois do erro, botão e escolha voltam juntos ao início.
  await expect(page.getByLabel('Manter os dados e remover só a chave')).toBeChecked();
  await expect(page.getByRole('button', { name: 'Desconectar', exact: true })).toBeVisible();
  await apagar.check();
  await confirmar.check();
  const pedido = page.waitForRequest((r) => r.method() === 'POST');
  await page.getByRole('button', { name: 'Desconectar e apagar' }).click();
  expect((await pedido).postData()).toMatch(/dados"\s+apagar\s/);
  await expect(page.getByText('Desconectado')).toBeVisible();
  await expect(page.getByText('A chave funcionou e foi salva.')).toHaveCount(0);
  await expect(sincronizar).toHaveCount(0);
  await expect(aviso(page)).toHaveCount(0);
  await page.goto('/');
  await expect(page.getByText('Dados fictícios')).toBeVisible();
  expect(erros).toEqual([]);
});

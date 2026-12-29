import { expect, test } from '@playwright/test';
import { TELAS } from './comum.ts';

const titulo = { level: 1 } as const;

for (const { rota, nome, titulo: texto } of TELAS) {
  test(`${nome} abre com dados, sem erros e sem rolagem lateral`, async ({ page }) => {
    const erros: string[] = [];
    page.on('pageerror', (e) => erros.push(e.message));
    page.on('console', (m) => m.type() === 'error' && erros.push(m.text()));
    await page.goto(rota);
    await expect(page.getByRole('heading', titulo)).toHaveText(texto);
    await expect(page.getByText('Dados fictícios')).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Telas' }).getByRole('link', { name: nome })).toHaveAttribute('aria-current', 'page');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect(erros).toEqual([]);
  });
}

test('o menu leva a todas as telas', async ({ page }) => {
  await page.goto('/');
  for (const { nome, titulo: texto } of [...TELAS.slice(1), TELAS[0]]) {
    await page.getByRole('navigation', { name: 'Telas' }).getByRole('link', { name: nome }).click();
    await expect(page.getByRole('heading', titulo)).toHaveText(texto);
  }
});

test('Hoje abre o detalhe do último treino', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('link', { name: 'Ver atividade' }).click();
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' })).toContainText('dom, 27 dez');
});

test('Treino guarda o filtro no endereço', async ({ page }) => {
  await page.goto('/treino');
  const corrida = page.getByRole('navigation', { name: 'Modalidade' }).getByRole('link', { name: 'Corrida' });
  await corrida.click();
  await expect(page).toHaveURL('/treino?modalidade=corrida');
  await page.reload();
  await expect(corrida).toHaveAttribute('aria-current', 'true');
});

test('Atividades filtra, mostra mais e abre o detalhe', async ({ page }) => {
  await page.goto('/atividades');
  const linhas = page.locator('tbody tr');
  const detalhe = page.getByRole('region', { name: 'Detalhe da atividade' });
  await expect(linhas).toHaveCount(12);
  await page.getByRole('link', { name: 'Mostrar mais' }).click();
  await expect(linhas).toHaveCount(24);
  await linhas.nth(19).getByRole('link').click();
  await expect(detalhe).toContainText('Longão');
  await expect(detalhe).toContainText('dom, 29 nov');
  await page.getByRole('link', { name: 'Pedal', exact: true }).click();
  await expect(detalhe).toContainText('Potência média a cada');
});

test('Calendário troca de mês e mostra o dia escolhido', async ({ page }) => {
  await page.goto('/calendario');
  await page.getByRole('link', { name: 'Outubro' }).click();
  await expect(page.getByRole('heading', titulo)).toHaveText(/^Outubro: 21 treinos/);
  await page.getByRole('link', { name: /^sexta-feira, 2 out/ }).click();
  const dia = page.getByRole('region', { name: 'Dia escolhido' });
  await expect(dia).toContainText('Sexta-feira, 2 out');
  await expect(dia).toContainText('Dia sem treino.');
});

test('Comparar pede treinos diferentes e guarda a escolha', async ({ page }) => {
  await page.goto('/comparar');
  const a = await page.getByLabel('Treino A').inputValue();
  await page.getByLabel('Treino B').selectOption(a);
  await expect(page.getByRole('heading', titulo)).toHaveText('Escolha dois treinos diferentes');
  await expect(page).toHaveURL(`/comparar?a=${a}&b=${a}`);
});

test('endereço sem dados mostra um aviso', async ({ page }) => {
  expect((await page.goto('/calendario?mes=2020-01'))?.status()).toBe(404);
  await expect(page.getByText('Não há dados aqui')).toBeVisible();
});

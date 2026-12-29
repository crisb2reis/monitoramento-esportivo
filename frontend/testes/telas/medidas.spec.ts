import { expect, test, type Page } from '@playwright/test';

const detalhe = (page: Page) => page.getByRole('region', { name: 'Detalhe da atividade' });
const medida = (page: Page, nome: string) => detalhe(page).locator('.medidas > div').filter({ has: page.getByText(nome, { exact: true }) });

test('a corrida mostra passos, curvas em tabela e voltas', async ({ page }) => {
  await page.goto('/atividades?modalidade=corrida');
  await expect(medida(page, 'Cadência média')).toContainText(/1\d\d passos\/min/);
  await expect(medida(page, 'Deriva cardíaca')).toContainText('%');
  await expect(detalhe(page).getByRole('heading', { name: 'Potência', exact: true })).toHaveCount(0);
  for (const nome of ['Frequência cardíaca', 'Altitude', 'Cadência']) await expect(page.getByRole('figure', { name: `${nome} ao longo do treino` })).toBeVisible();
  await expect(page.getByRole('figure', { name: 'Potência ao longo do treino' })).toHaveCount(0);
  await detalhe(page).getByText('Ver em tabela').press('Enter');
  const tabela = page.getByRole('region', { name: 'Valores ao longo do treino' });
  await expect(tabela.getByRole('columnheader')).toHaveText(['Tempo', 'Frequência cardíaca', 'Altitude', 'Cadência']);
  await expect(tabela.getByRole('row').nth(1)).toContainText(/^0:00\d+ bpm/);
  await detalhe(page).getByText(/^Voltas \(\d+\)$/).press('Enter');
  const voltas = page.getByRole('region', { name: 'Voltas' });
  await expect(voltas.getByRole('columnheader')).toHaveText(['Volta', 'Distância', 'Tempo', 'Ritmo', 'FC média', 'FC máx.', 'Cadência', 'Subida']);
  await expect(voltas.getByRole('row').nth(1)).toContainText('1,0 km');
});

test('o pedal mostra rotações, potência e velocidade', async ({ page }) => {
  await page.goto('/atividades?modalidade=pedal');
  await expect(medida(page, 'Cadência média')).toContainText(/\d\d rpm/);
  await expect(medida(page, 'Potência normalizada')).toContainText(' W');
  await expect(medida(page, 'TSS')).toBeVisible();
  await expect(medida(page, 'Passada')).toHaveCount(0);
  for (const nome of ['Potência', 'Velocidade']) await expect(page.getByRole('figure', { name: `${nome} ao longo do treino` })).toBeVisible();
});

test('Comparar mostra cadência, subida e deriva', async ({ page }) => {
  await page.goto('/comparar');
  await expect(page.getByRole('row', { name: /^Passos por min/ })).toContainText(/1\d\d/);
  await expect(page.getByRole('row', { name: /^Subida/ })).toContainText(' m');
  await expect(page.getByRole('row', { name: /^Deriva cardíaca/ })).toContainText('%');
});

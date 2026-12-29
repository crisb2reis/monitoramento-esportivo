import { expect, test, type Page } from '@playwright/test';

const analise = (page: Page) => page.getByRole('region', { name: 'Gráficos e medidas' });
const medida = (page: Page, nome: string) => analise(page).locator('.medidas > div').filter({ has: page.getByText(nome, { exact: true }) });

test('a corrida mostra passos, curvas em tabela e voltas', async ({ page }) => {
  await page.goto('/atividades?modalidade=corrida');
  await expect(medida(page, 'Cadência média')).toContainText(/1\d\d passos\/min/);
  await expect(medida(page, 'Deriva cardíaca')).toContainText('%');
  await expect(analise(page).getByRole('heading', { name: 'Potência', exact: true })).toHaveCount(0);
  for (const nome of ['Frequência cardíaca', 'Altitude', 'Cadência']) await expect(page.getByRole('figure', { name: `${nome} ao longo do treino` })).toBeVisible();
  await expect(page.getByRole('figure', { name: 'Potência ao longo do treino' })).toHaveCount(0);
  await analise(page).getByText('Ver em tabela').press('Enter');
  const tabela = page.getByRole('region', { name: 'Valores ao longo do treino' });
  await expect(tabela.getByRole('columnheader')).toHaveText(['Tempo', 'Frequência cardíaca', 'Altitude', 'Cadência']);
  await expect(tabela.getByRole('row').nth(1)).toContainText(/^0:00\d+ bpm/);
  await analise(page).getByText(/^Voltas \(\d+\)$/).press('Enter');
  const voltas = page.getByRole('region', { name: 'Voltas' });
  await expect(voltas.getByRole('columnheader')).toHaveText(['Volta', 'Distância', 'Tempo', 'Ritmo', 'FC média', 'FC máx.', 'Cadência', 'Subida']);
  await expect(voltas.getByRole('row').nth(1)).toContainText('1,0 km');
});

test('as medidas têm uma explicação, que abre pelo teclado', async ({ page }) => {
  await page.goto('/atividades?modalidade=corrida');
  const passada = analise(page).getByText('Distância média entre um passo e o outro.');
  await expect(passada).toBeHidden();
  await analise(page).getByText('O que cada medida quer dizer').press('Enter');
  await expect(passada).toBeVisible();
});

test('o resumo do treino fica ao lado da lista, sem virar uma coluna comprida', async ({ page }) => {
  for (const modalidade of ['corrida', 'pedal']) {
    await page.goto(`/atividades?modalidade=${modalidade}`);
    // 1005: uma janela de 1024 com a barra de rolagem do navegador.
    for (const width of [1005, 1024, 1280, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      const [lista, resumo, graficos] = await Promise.all([
        page.locator('.lado > .secao'), page.getByRole('region', { name: 'Detalhe da atividade' }), analise(page),
      ].map(async (l) => (await l.boundingBox())!));
      expect(resumo.x, `${modalidade} em ${width}`).toBeGreaterThanOrEqual(lista.x + lista.width);
      expect(resumo.height, `${modalidade} em ${width}`).toBeLessThanOrEqual(lista.height * 1.5);
      expect(graficos.width, `${modalidade} em ${width}`).toBeGreaterThan(resumo.width * 2);
    }
  }
  await page.getByRole('link', { name: 'Ver gráficos e medidas' }).click();
  await expect(analise(page)).toBeFocused();
  await expect(analise(page)).toBeInViewport();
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

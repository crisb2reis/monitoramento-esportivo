import { expect, test, type Page } from '@playwright/test';
import { semFalhasDeAcesso, TELAS } from './comum.ts';

const foco = (page: Page) => page.evaluate(() => {
  const e = document.activeElement as HTMLElement;
  if (e === document.body) return null;
  // O navegador divide a data em partes e marca cada uma do jeito dele.
  const data = e.matches('input[type=date]');
  const { outlineStyle, outlineWidth } = getComputedStyle(e);
  const r = e.getBoundingClientRect();
  const visivel = r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
  return { nome: (e.getAttribute('aria-label') ?? e.innerText).slice(0, 40), onde: `${e.tagName} em ${Math.round(r.left)}, ${Math.round(r.top)}, contorno ${outlineStyle} ${outlineWidth}`, certo: visivel && (data || outlineStyle !== 'none' && parseFloat(outlineWidth) >= 2) };
});

for (const { rota, nome } of [...TELAS, { rota: '/garmin', nome: 'Garmin' }, { rota: '/perfil', nome: 'Perfil' }]) {
  test(`${nome} passa na verificação automática, com as tabelas abertas também`, async ({ page }) => {
    await page.goto(rota);
    await semFalhasDeAcesso(page);
    for (const s of await page.locator('summary').all()) await s.click();
    await semFalhasDeAcesso(page);
    // Com zoom de 200%, sobra metade da largura.
    await page.setViewportSize({ width: 640, height: 450 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });

  test(`${nome} percorrida só com o teclado mostra sempre onde está o foco`, async ({ page }) => {
    await page.goto(rota);
    const controles = await page.locator('a[href], button:enabled, input, select, summary, [tabindex="0"]').filter({ visible: true }).count();
    const partesDaData = 3 * (await page.locator('input[type=date]').filter({ visible: true }).count());
    for (let i = 0; i < controles + partesDaData; i++) {
      await page.keyboard.press('Tab');
      // Cada navegador divide a data do seu jeito. Depois do último controle, o foco sai da página ou recomeça.
      const agora = await foco(page);
      if (i >= controles && (!agora || agora.nome === 'Pular o menu')) break;
      // A rolagem até o controle pode terminar um instante depois.
      await expect.poll(() => foco(page), { message: `parada ${i + 1}`, timeout: 2000 }).toMatchObject({ certo: true });
    }
  });
}

test('o teclado pula o menu e abre os valores de um gráfico', async ({ page }) => {
  await page.goto('/');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Pular o menu' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.locator('summary').first()).toBeFocused();
  await page.keyboard.press('Enter');
  const tabela = page.getByRole('region', { name: 'Duração do sono nas últimas 14 noites' });
  await expect(tabela.getByRole('row')).toHaveCount(15);
  await expect(tabela.getByRole('row').last()).toContainText('7 h 24 min');
});

test('gráfico com duas linhas vira uma tabela com uma coluna para cada', async ({ page }) => {
  await page.goto('/treino');
  await page.getByText('Ver em tabela').last().click();
  const tabela = page.getByRole('region', { name: 'Carga média diária de 7 e de 42 dias' });
  await expect(tabela.getByRole('columnheader')).toHaveText(['Data', '7 dias', '42 dias']);
});

test('o leitor de tela é avisado quando um filtro ou uma escolha muda a tela', async ({ page }) => {
  const aviso = page.getByRole('status').filter({ hasText: 'Tela atualizada' });
  await page.goto('/');
  // Pelo menu, como no uso comum. A troca de tela em si é anunciada pelo Next.js.
  await page.getByRole('link', { name: 'Atividades', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/^19 treinos/);
  await expect(aviso).toHaveCount(0);
  await page.getByRole('link', { name: 'Pedal', exact: true }).click();
  await expect(aviso).toHaveText('Tela atualizada. 19 treinos nas últimas 4 semanas');
  await page.getByRole('link', { name: 'Calendário', exact: true }).click();
  await page.getByRole('link', { name: /^sexta-feira, 4 dez/ }).click();
  await expect(aviso).toHaveText('Tela atualizada. Sexta-feira, 4 dez');
});

test('depois de um erro, o foco vai para o primeiro campo errado', async ({ page }) => {
  await page.goto('/metas');
  await page.getByLabel('Nome da prova').fill('Prova');
  await page.keyboard.press('Enter');
  await expect(page.getByLabel('Data', { exact: true })).toBeFocused();
  await page.getByRole('button', { name: 'Cadastrar meta' }).press('Enter');
  await expect(page.getByLabel('Distância no ano, em km')).toBeFocused();
});

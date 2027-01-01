import { expect, test } from '@playwright/test';
import { TELAS } from './comum.ts';

const titulo = { level: 1 } as const;

for (const { rota, nome, titulo: texto } of TELAS) {
  test(`${nome} abre com dados, sem erros e sem rolagem lateral`, async ({ page }) => {
    const erros: string[] = [];
    const fora: string[] = [];
    page.on('request', (r) => { if (!['localhost', ''].includes(new URL(r.url()).hostname)) fora.push(r.url()); });
    page.on('pageerror', (e) => erros.push(e.message));
    page.on('console', (m) => m.type() === 'error' && erros.push(m.text()));
    await page.goto(rota);
    await expect(page.getByRole('heading', titulo)).toHaveText(texto);
    await expect(page.getByText('Dados fictícios')).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Telas' }).getByRole('link', { name: nome })).toHaveAttribute('aria-current', 'page');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect(erros).toEqual([]);
    // Nada sai do painel, nem para ferramentas de análise.
    expect(fora).toEqual([]);
  });
}

test('as telas cabem do celular ao computador, com controles fáceis de tocar', async ({ page }) => {
  for (const { rota, titulo: texto } of [...TELAS, { rota: '/garmin', titulo: /^Conexão com o Garmin$/ }, { rota: '/perfil', titulo: /^Seu perfil$/ }]) {
    await page.goto(rota);
    await expect(page.getByRole('heading', titulo)).toHaveText(texto);
    for (const width of [360, 390, 768, 1280, 1440]) {
      await page.setViewportSize({ width, height: 800 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${rota} em ${width}`).toBe(true);
      const pequenos = await page.locator('nav a, button, .botao, select, summary, input:not([type=radio]), .abrir, .dia').evaluateAll((todos) =>
        todos.map((e) => ({ texto: e.textContent!.slice(0, 30), r: e.getBoundingClientRect() }))
          .filter(({ r }) => r.width && (r.height < 44 || r.width < 40)).map(({ texto, r }) => `${texto}: ${r.width} x ${r.height}`));
      expect(pequenos, `${rota} em ${width}`).toEqual([]);
    }
  }
});

test('em 360 px, a comparação e os recordes aparecem inteiros', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  for (const rota of ['/comparar', '/recordes']) {
    await page.goto(rota);
    for (const t of await page.locator('.rolagem:visible').all()) expect(await t.evaluate((e) => e.scrollWidth <= e.clientWidth), rota).toBe(true);
  }
});

test('sem a fonte do painel, as telas continuam sem rolagem lateral', async ({ page }) => {
  await page.route('**/*.woff2', (rota) => rota.abort());
  for (const { rota, titulo: texto } of TELAS) {
    await page.goto(rota);
    await expect(page.getByRole('heading', titulo)).toHaveText(texto);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), rota).toBe(true);
  }
});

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
  const linhas = page.getByRole('region', { name: 'Lista de atividades' }).locator('tbody tr');
  const detalhe = page.getByRole('region', { name: 'Detalhe da atividade' });
  const analise = page.getByRole('region', { name: 'Gráficos e medidas' });
  await expect(linhas).toHaveCount(12);
  await page.getByRole('link', { name: 'Mostrar mais' }).click();
  await expect(linhas).toHaveCount(24);
  await linhas.nth(19).getByRole('link').click();
  await expect(detalhe).toContainText('Longão');
  await expect(detalhe).toContainText('dom, 29 nov');
  const corrida = new URL(page.url()).searchParams.get('id');
  await page.getByRole('link', { name: 'Pedal', exact: true }).click();
  await expect(analise).toContainText('Potência média a cada');
  // O filtro vale mais que um treino de outra modalidade no endereço.
  await page.goto(`/atividades?modalidade=pedal&id=${corrida}`);
  await expect(analise).toContainText('Potência média a cada');
  await expect(page.locator('tr.escolhida')).toHaveCount(1);
  // Dá para chegar à atividade mais antiga.
  await page.goto('/atividades');
  const mais = page.getByRole('link', { name: 'Mostrar mais' });
  const total = Number((await page.getByText(/^Mostrando 12 de/).innerText()).match(/de (\d+)/)![1]);
  for (let n = 24; n / 2 < total; n *= 2) {
    await mais.click();
    await expect(linhas).toHaveCount(Math.min(n, total));
  }
  await expect(mais).toHaveCount(0);
});

test('Recordes leva à atividade de cada marca', async ({ page }) => {
  await page.goto('/recordes');
  await expect(page.getByRole('row', { name: /^20 min/ })).toContainText('+');
  const marca = page.getByRole('row', { name: /^10 km/ }).getByRole('link');
  const data = await marca.innerText();
  await marca.click();
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' })).toContainText(data);
});

test('o tipo do treino pode ser corrigido e desfeito', async ({ page }, info) => {
  // Cada projeto usa uma atividade: os dois rodam ao mesmo tempo, no mesmo banco.
  await page.goto('/atividades?modalidade=corrida');
  const treino = page.locator('tbody tr').nth(info.project.name === 'celular' ? 4 : 5).getByRole('link');
  // Abre pelo endereço: a tela já mostra outro treino antes de o escolhido chegar.
  await page.goto((await treino.getAttribute('href'))!);
  const tipo = page.getByLabel('Tipo de treino');
  const calculado = tipo.getByRole('option', { name: /\(calculado\)$/ });
  await expect(calculado).toHaveCount(1);
  for (const escolha of ['Intervalado', 'Calculado pelo painel']) {
    const salvo = page.waitForResponse((r) => r.request().method() === 'POST');
    await tipo.selectOption(escolha);
    await page.getByRole('button', { name: 'Salvar tipo' }).click();
    await salvo;
    await expect(page.getByText('Tipo salvo.')).toBeVisible();
    await expect(tipo).toHaveValue(escolha === 'Intervalado' ? 'intervalado' : '');
    await page.reload();
    await expect(tipo).toHaveValue(escolha === 'Intervalado' ? 'intervalado' : '');
    await expect(calculado).toHaveCount(escolha === 'Intervalado' ? 0 : 1);
  }
  // Um valor que o painel recusa mostra o erro e mantém a escolha no campo.
  await page.route('**/atividades*', (rota) =>
    rota.request().method() === 'POST' ? rota.continue({ postData: rota.request().postData()!.replace('longao', 'outro!') }) : rota.continue());
  await tipo.selectOption('Longão');
  await page.getByRole('button', { name: 'Salvar tipo' }).click();
  await expect(page.getByText('Não deu para salvar o tipo.')).toBeVisible();
  await expect(tipo).toHaveValue('longao');
});

test('o mesmo treino tem os mesmos números em todas as telas', async ({ page }) => {
  await page.goto('/');
  const numeros = page.locator('main .painel .minis');
  const naTelaHoje = await numeros.innerText();
  expect(naTelaHoje).toMatch(/\d,\d km[\s\S]*\d h \d\d min[\s\S]*\d:[0-5]\d \/km[\s\S]*\d bpm/);
  await page.getByRole('link', { name: 'Ver atividade' }).click();
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' })).toBeVisible();
  expect(await numeros.innerText()).toBe(naTelaHoje);
  const distancia = naTelaHoje.match(/[\d.]+,\d km/)![0];
  await expect(page.locator('tr.escolhida')).toContainText(distancia);
  await page.goto('/calendario?dia=2026-12-27');
  await expect(page.getByRole('region', { name: 'Dia escolhido' })).toContainText(distancia);
  await expect(page.getByRole('link', { name: /^domingo, 27 dez/ }).getByText(distancia, { exact: true })).toBeVisible();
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

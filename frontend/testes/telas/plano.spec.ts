import { expect, test } from '@playwright/test';
import { desviar, entrar, semFalhasDeAcesso, TELAS } from './comum.ts';

// Uma sessão por teste. Aqui só a resposta sobre o plano muda: os dados sem o outro esporte são testados no backend.
test.use({ storageState: { cookies: [], origins: [] } });

test.beforeEach(async ({ page }) => {
  await entrar(page);
  await expect(page).toHaveURL('/');
});

test('com só a corrida no plano, as telas avisam e escondem o pedal', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { esporte: 'corrida' } } });
  for (const { rota } of TELAS) {
    await page.goto(rota);
    await expect(page.getByText('O seu plano mostra só a corrida. Os treinos de pedal continuam guardados.')).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Modalidade' })).toHaveCount(0);
    await semFalhasDeAcesso(page);
  }
  await page.goto('/calendario');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/ sem corrida$/);
  await page.goto('/treino?modalidade=pedal');
  const numeros = page.locator('.numeros .rotulo');
  await expect(numeros).toHaveText(['Corrida', 'Atividades', 'Média anterior']);
  await page.goto('/evolucao');
  await expect(numeros).toHaveText(['Corrida']);
  await expect(page.getByRole('heading', { level: 2, name: /^Pedal/ })).toHaveCount(0);
  await page.goto('/recordes');
  await expect(page.getByRole('heading', { level: 2 })).toHaveText([/^Corrida em/]);
  await page.goto('/planilha');
  await expect(page.getByLabel('Modalidade').getByRole('option')).toHaveText(['Corrida']);
  await page.goto('/metas');
  await expect(page.getByLabel('O que acompanhar').getByRole('option')).toHaveText(['Distância na corrida', 'Noites bem dormidas']);
});

test('com só o pedal no plano, as partes de corrida saem das telas', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { esporte: 'pedal' } } });
  await page.goto('/comparar');
  await expect(page.getByText('A corrida não faz parte do seu plano.')).toBeVisible();
  await page.goto('/recordes');
  await expect(page.getByRole('heading', { level: 2 })).toHaveText(['Curva de potência no pedal']);
  await page.goto('/evolucao');
  await expect(page.locator('.numeros .rotulo')).toHaveText(['Pedal']);
  await page.goto('/metas');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Cadastre a sua primeira meta');
  await expect(page.getByLabel('Nome da prova')).toHaveCount(0);
  await expect(page.getByLabel('O que acompanhar').getByRole('option')).toHaveText(['Distância no pedal', 'Noites bem dormidas']);
  await page.goto('/planilha');
  await expect(page.getByLabel('Modalidade').getByRole('option')).toHaveText(['Pedal']);
});

test('sem nenhum dado do esporte do plano, a tela não diz que o painel está vazio', async ({ page }) => {
  await desviar(page, { '/api/situacao': { corpo: { esporte: 'pedal', ultimo_dia: null, origem: null } } });
  await page.goto('/treino');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Ainda não há treinos de pedal');
  await expect(page.getByText('Um treino de pedal por vez')).toBeVisible();
  await expect(page.getByText('O painel ainda não tem nenhum dado seu')).toHaveCount(0);
  await semFalhasDeAcesso(page);
});

test('sem limite no plano, nada muda', async ({ page }) => {
  await page.goto('/treino');
  await expect(page.getByText('O seu plano mostra só')).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Modalidade' }).getByRole('link')).toHaveText(['Tudo', 'Corrida', 'Pedal']);
});

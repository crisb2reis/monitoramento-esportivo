import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { diaDaSemana, somarDias } from '../../lib/datas.ts';
import { desviar, semFalhasDeAcesso } from './comum.ts';

const HOJE = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format();
const PROXIMA = somarDias(HOJE, 7 - diaDaSemana(HOJE));
const brasileira = (d: string) => d.split('-').reverse().join('/');
const h1 = (page: Page) => page.getByRole('heading', { level: 1 });
const enviar = async (page: Page, conteudo: string | Buffer, nome = 'plano.csv') => {
  await page.getByLabel('Arquivo .xlsx ou .csv').setInputFiles({ name: nome, mimeType: 'text/csv', buffer: Buffer.from(conteudo) });
  await page.getByRole('button', { name: 'Conferir antes de importar' }).click();
};
const cabe = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

// Todos mexem na mesma planilha.
test.describe.configure({ mode: 'serial' });

test('o modelo baixado é aceito, com prévia, e importar de novo não duplica', async ({ page }) => {
  await page.goto('/planilha');
  const [baixado] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name: 'baixe o modelo' }).click()]);
  expect(baixado.suggestedFilename()).toBe('modelo-planilha-de-treino.csv');
  const modelo = readFileSync(await baixado.path());
  await enviar(page, modelo);
  const previa = page.getByRole('heading', { name: 'Prévia: 4 treinos certos' });
  await expect(previa).toBeFocused();
  await expect(page.getByText('1 dia de descanso pulado.')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Treinos que serão importados' }).getByRole('row', { name: /Longão/ })).toContainText('14,5 km');
  await semFalhasDeAcesso(page);
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await cabe(page)).toBe(true);
  // Nada foi gravado até aqui.
  await expect(h1(page)).toHaveText('Monte a sua planilha de treino');

  await page.getByRole('button', { name: 'Importar 4 treinos' }).click();
  await expect(page.getByText('4 treinos importados')).toBeFocused();
  await page.getByRole('link', { name: 'Ver a primeira semana do arquivo' }).click();
  await expect(h1(page)).toHaveText(/^4 treinos de .*, 0 feitos$/);
  await expect(page.locator('.semana > li').nth(6)).toContainText('Longão: 14,5 km em 1 h 30 min');
  await semFalhasDeAcesso(page);
  expect(await cabe(page)).toBe(true);

  await page.getByRole('button', { name: 'Importar outro arquivo' }).click();
  await enviar(page, modelo);
  await page.getByRole('button', { name: 'Importar 4 treinos' }).click();
  await expect(page.getByText('Nenhum treino novo. 4 já estavam na planilha.')).toBeVisible();
});

test('mostra as linhas com erro, importa as certas e substitui o período', async ({ page }) => {
  await page.goto(`/planilha?semana=${PROXIMA}`);
  await enviar(page, 'isto não é uma planilha');
  const arquivo = page.getByLabel('Arquivo .xlsx ou .csv');
  await expect(page.getByText('Não achei o cabeçalho.')).toBeVisible();
  await expect(arquivo).toBeFocused();
  await enviar(page, Buffer.alloc(2 * 1024 * 1024 + 1, 'x'));
  await expect(page.getByText('O arquivo passa de 2 MB.')).toBeVisible();
  await expect(arquivo).toBeFocused();

  await enviar(page, `Data;Treino;Distância\n${brasileira(PROXIMA)};Tiros;6\n31/02/2027;Errado;5\n${brasileira(somarDias(PROXIMA, 6))};Prova;10\n`);
  await expect(page.getByText('Linha 3: A data 31/02/2027 não existe.')).toBeVisible();
  await expect(page.getByText('Sem a coluna Modalidade')).toBeVisible();
  await semFalhasDeAcesso(page);
  const substituir = page.getByLabel('Substituir o que já estiver planejado');
  await substituir.check();
  // Uma falha no envio não pode desmarcar a escolha.
  await desviar(page, { '/api/planilha/importar': { codigo: 500 } });
  await page.getByRole('button', { name: 'Importar 2 treinos' }).click();
  await expect(page.getByText('Não deu para importar.')).toBeVisible();
  await expect(substituir).toBeChecked();
  await expect(page.getByRole('button', { name: 'Importar 2 treinos' })).toBeFocused();
  await desviar(page, {});
  await page.getByRole('button', { name: 'Importar 2 treinos' }).click();
  await expect(page.getByText('2 treinos importados')).toBeVisible();
  await expect(page.locator('.semana .item')).toHaveCount(2);
});

test('cria do zero com repetição, corrige um campo errado, edita e exclui', async ({ page }) => {
  await page.goto('/planilha');
  const apagarTudo = async () => {
    await page.locator('.secao', { has: page.getByRole('heading', { name: 'Começar de novo' }) }).getByRole('button', { name: 'Excluir' }).click();
    await page.getByRole('button', { name: 'Sim, excluir' }).click();
    await expect(h1(page)).toHaveText('Monte a sua planilha de treino');
  };
  await apagarTudo();
  const campo = (nome: string) => page.getByLabel(nome).last();
  await campo('Data').fill(HOJE);
  await campo('Modalidade').selectOption('Pedal');
  await campo('Nome do treino').fill('Giro leve');
  await campo('Distância em km').fill('trinta');
  await campo('Duração em minutos').fill('75');
  await campo('Repetir por quantas semanas').fill('3');
  const adicionar = page.getByRole('button', { name: 'Adicionar treino' });
  await adicionar.click();
  await expect(campo('Distância em km')).toBeFocused();
  await expect(campo('Modalidade')).toHaveValue('pedal');
  await campo('Distância em km').fill('30');
  await adicionar.click();
  await expect(h1(page)).toHaveText('1 treino nesta semana, 0 feitos');
  await expect(page.getByText('A sua planilha tem 3 treinos')).toBeVisible();
  await expect(page.locator('.semana .hoje')).toContainText('Giro leve: 30,0 km em 1 h 15 min');

  await page.getByRole('link', { name: 'Próxima semana' }).click();
  await expect(h1(page)).toHaveText(/^1 treino de /);
  await page.getByText('Editar ou excluir').click();
  const treino = page.locator('.semana .item');
  await expect(treino.getByLabel('Duração em minutos')).toHaveValue('75');
  await treino.getByLabel('Nome do treino').fill('Giro longo');
  await treino.getByRole('button', { name: 'Salvar mudanças' }).click();
  await expect(treino.locator('strong')).toHaveText('Giro longo');
  await semFalhasDeAcesso(page);
  await treino.getByRole('button', { name: 'Excluir' }).click();
  await treino.getByRole('button', { name: 'Sim, excluir' }).click();
  await expect(h1(page)).toHaveText(/^Nenhum treino planejado de /);
  await expect(h1(page)).toBeFocused();
  await apagarTudo();
});

test('o treino feito leva à atividade', async ({ page }) => {
  // Os dados fictícios têm uma corrida em 27 de dezembro de 2026.
  await page.goto('/planilha');
  await enviar(page, 'Data;Modalidade;Treino;Distância\n27/12/2026;corrida;Longão;16\n26/12/2026;pedal;Pedal inventado;999\n');
  await expect(page.getByText('A distância precisa estar entre 0,1 e 500 km')).toBeVisible();
  await page.getByRole('button', { name: 'Importar 1 treino' }).click();
  await page.getByRole('link', { name: 'Ver a primeira semana do arquivo' }).click();
  await expect(h1(page)).toHaveText('1 treino de 21 dez a 27 dez, 1 feito');
  await page.locator('.semana .item').getByRole('link').click();
  await expect(page.getByRole('region', { name: 'Detalhe da atividade' })).toContainText('dom, 27 dez');
  await page.goto('/planilha');
  await page.getByRole('button', { name: 'Excluir' }).last().click();
  await page.getByRole('button', { name: 'Sim, excluir' }).click();
  await expect(h1(page)).toHaveText('Monte a sua planilha de treino');
});

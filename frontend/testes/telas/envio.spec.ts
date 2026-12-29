import { expect, test, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { semFalhasDeAcesso, SENHA, USUARIO } from './comum.ts';

/** Um treino inventado, criado pelo mesmo gerador dos testes do backend. */
function treino(expressao: string): Buffer {
  const codigo = `import sys; sys.path.insert(0, "testes"); from garmin_falso import *; sys.stdout.buffer.write(${expressao})`;
  return execFileSync('uv', ['run', 'python', '-c', codigo], { cwd: '../backend', maxBuffer: 32 * 1024 * 1024 });
}
function tirarExemplos() {
  const codigo = 'from sqlalchemy import select; from sqlalchemy.orm import Session; from app.banco import identificar, motor; from app.gravacao import tirar_ficticios; from app.modelos import Usuario; s = Session(motor); identificar(s, s.scalars(select(Usuario.id)).one()); tirar_ficticios(s); s.commit()';
  execFileSync('uv', ['run', 'python', '-c', codigo], { cwd: '../backend', env: { ...process.env, DATABASE_URL: process.env.DATABASE_URL_TELAS } });
}
const arquivo = (name: string, buffer: Buffer) => ({ name, mimeType: 'application/octet-stream', buffer });
const h1 = (page: Page) => page.getByRole('heading', { level: 1 });

test('envia, recusa e exclui treinos a partir do painel vazio', async ({ page }) => {
  const corrida = treino('treino_fit()');
  const erros: string[] = [];
  page.on('pageerror', (e) => erros.push(e.message));

  await page.goto('/configurar');
  await page.getByLabel('Usuário').fill(USUARIO);
  await page.getByLabel('Senha', { exact: true }).fill(SENHA);
  await page.getByLabel('Repita a senha').fill(SENHA);
  await page.getByRole('button', { name: 'Criar conta' }).click();

  // Uma conta nova começa com os dados de exemplo. Sem eles, é o painel de quem usa DADOS_FICTICIOS=false.
  await expect(h1(page)).toContainText('Você dormiu');
  tirarExemplos();
  await page.reload();

  // Sem nenhum dado, o envio já aparece ao lado do convite para conectar o Garmin.
  await expect(h1(page)).toHaveText('Conecte o Garmin para começar');
  await semFalhasDeAcesso(page);
  const campo = page.getByLabel('Arquivo do treino');
  const enviar = page.getByRole('button', { name: 'Enviar treino' });
  const alerta = page.locator('form', { has: campo }).locator('.erro');
  await enviar.click();
  await expect(alerta).toHaveText('Escolha um arquivo .fit ou .zip.');
  await campo.setInputFiles(arquivo('grande.fit', Buffer.alloc(10 * 1024 * 1024 + 1)));
  await enviar.click();
  await expect(alerta).toContainText('passa de 10 MB');
  // Perto do limite, o arquivo inteiro chega ao backend, que confere o conteúdo.
  await campo.setInputFiles(arquivo('foto.fit', Buffer.alloc(10 * 1024 * 1024, 1)));
  await enviar.click();
  await expect(alerta).toContainText('Este arquivo não é um FIT.');
  await expect(campo).toHaveAttribute('aria-invalid', 'true');
  await expect(campo).toBeFocused();

  await campo.setInputFiles(arquivo('treino.fit', corrida));
  await enviar.click();
  await expect(page).toHaveURL(/\/atividades\?id=\d+&enviado=sim$/);
  await expect(page.getByRole('status').filter({ hasText: 'Treino enviado: Trilha inventada' })).toBeVisible();
  await expect(h1(page)).toBeFocused();
  const detalhe = page.locator('[data-detalhe]');
  const linhas = page.getByRole('region', { name: 'Lista de atividades' }).locator('tbody tr');
  await expect(detalhe).toContainText('4,2 km');
  await expect(detalhe).toContainText('Fonte: arquivo enviado por você');
  await expect(detalhe.getByRole('img', { name: /^Percurso de Trilha inventada/ })).toBeVisible();

  // Na tela com dados, o formulário fica recolhido e funciona só com o teclado.
  const abrir = page.locator('summary').filter({ hasText: 'Enviar arquivo .FIT' });
  await abrir.focus();
  await page.keyboard.press('Enter');
  await campo.setInputFiles(arquivo('treino.fit', corrida));
  await enviar.press('Enter');
  await expect(alerta).toHaveText('Este treino já está no painel.');
  await page.setViewportSize({ width: 360, height: 800 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await semFalhasDeAcesso(page);
  }
  await campo.setInputFiles(arquivo('pedal.zip', treino('pacote(treino_fit(PEDAL))')));
  await enviar.click();
  await expect(detalhe).toContainText('11,2 km');
  await expect(h1(page)).toBeFocused();
  await expect(linhas).toHaveCount(2);

  await page.getByRole('button', { name: 'Excluir' }).click();
  await page.getByRole('button', { name: 'Sim, excluir' }).click();
  await expect(linhas).toHaveCount(1);
  await expect(detalhe).toContainText('4,2 km');
  expect(erros).toEqual([]);
});

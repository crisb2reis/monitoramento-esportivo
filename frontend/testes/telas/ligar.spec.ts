import { execFileSync } from 'node:child_process';
import { expect, test, type Page } from '@playwright/test';
import { cancelarNoGoogle, entrar, semFalhasDeAcesso } from './comum.ts';

const SENHA = 'senha-provisoria-123';

/** O mesmo comando de quem perde o acesso à conta Google. Deixa a conta como as criadas antes do Google. */
function definirSenha(): string {
  const codigo = `from sqlalchemy.orm import Session; from app.banco import motor; from app.redefinir_senha import redefinir; print(redefinir(Session(motor), "${SENHA}"))`;
  return execFileSync('uv', ['run', 'python', '-c', codigo], { cwd: '../backend', encoding: 'utf8', env: { ...process.env, DATABASE_URL: process.env.DATABASE_URL_TELAS } }).trim();
}
async function comSenha(page: Page, usuario: string, senha: string) {
  await page.getByLabel('Usuário').fill(usuario);
  await page.getByLabel('Senha').fill(senha);
  await page.getByRole('button', { name: 'Entrar com a senha' }).click();
}
async function semFalhasNosDoisTemas(page: Page) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await semFalhasDeAcesso(page);
  }
}

test('uma conta com senha é ligada ao Google e perde a senha', async ({ page, browser }) => {
  const usuario = definirSenha();
  await page.goto('/entrar');
  await expect(page.getByRole('link', { name: 'Entrar com o Google' })).toHaveCount(0);
  await comSenha(page, usuario, 'senha-errada-1');
  await expect(page.getByText('Usuário ou senha incorretos.')).toBeVisible();
  await semFalhasNosDoisTemas(page);

  // Pelo endereço direto, sem a senha, a conta Google não pega a conta do painel.
  await page.goto('/entrar/google');
  await page.getByRole('link', { name: 'Atleta de teste' }).click();
  await expect(page.getByText('Esta conta do painel ainda usa senha.')).toBeVisible();

  await comSenha(page, usuario, SENHA);
  await expect(page).toHaveURL('/ligar');
  await semFalhasNosDoisTemas(page);
  const continuar = page.getByRole('link', { name: 'Continuar com o Google' });
  await continuar.click();
  await cancelarNoGoogle(page);
  await expect(page).toHaveURL('/ligar?aviso=cancelado');
  await expect(page.getByText('A entrada com o Google foi cancelada.')).toBeVisible();
  await page.getByRole('link', { name: 'Agora não' }).click();
  await expect(page).toHaveURL('/');
  await page.goto('/ligar');
  const [antigo] = await page.context().cookies();
  await continuar.click();
  await page.getByRole('link', { name: 'Outra pessoa' }).click();
  await expect(page).toHaveURL('/');
  // Já ligada, esta etapa não aparece mais.
  await page.goto('/ligar');
  await expect(page).toHaveURL('/');

  // Outro navegador, com o cookie da sessão que terminou, também vê o aviso.
  const contexto = await browser.newContext();
  await contexto.addCookies([antigo]);
  const outro = await contexto.newPage();
  await outro.goto('/entrar/google');
  await cancelarNoGoogle(outro);
  await expect(outro.getByText('A entrada com o Google foi cancelada.')).toBeVisible();
  await contexto.close();

  await page.getByRole('button', { name: 'Sair' }).click();
  await expect(page).toHaveURL('/entrar');
  await expect(page.getByLabel('Senha')).toHaveCount(0);
  await entrar(page);
  await expect(page.getByText('Este painel é de outra conta Google.')).toBeVisible();
  await entrar(page, 'Outra pessoa');
  await expect(page).toHaveURL('/');
});

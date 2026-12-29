import { expect, test } from '@playwright/test';
import { entrar, TELAS } from './comum.ts';

test.use({ storageState: { cookies: [], origins: [] } });

test('sem sessão, qualquer tela leva à entrada', async ({ page }) => {
  for (const { rota } of [...TELAS, { rota: '/configurar' }]) {
    await page.goto(rota);
    await expect(page).toHaveURL('/entrar');
  }
});

test('o erro é o mesmo com usuário certo ou inexistente', async ({ page }) => {
  for (const usuario of ['atleta', 'ninguem']) {
    await entrar(page, usuario, 'senha-errada-1');
    await expect(page.getByText('Usuário ou senha incorretos.')).toBeVisible();
  }
});

test('depois de sair, o cookie antigo não serve mais', async ({ page, context }) => {
  await entrar(page);
  await expect(page).toHaveURL('/');
  const [cookie] = await context.cookies();
  expect(cookie).toMatchObject({ name: 'sessao', httpOnly: true, sameSite: 'Lax' });
  await page.getByRole('button', { name: 'Sair' }).click();
  await expect(page).toHaveURL('/entrar');
  await context.addCookies([cookie]);
  await page.goto('/');
  await expect(page).toHaveURL('/entrar');
});

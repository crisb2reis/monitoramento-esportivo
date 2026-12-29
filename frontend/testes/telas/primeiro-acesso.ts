import { expect, test } from '@playwright/test';
import { semFalhasDeAcesso, SENHA, TELAS, USUARIO } from './comum.ts';

test('sem conta, qualquer tela leva à configuração inicial, que cria a conta', async ({ page }) => {
  for (const { rota } of TELAS) {
    await page.goto(rota);
    await expect(page).toHaveURL('/configurar');
  }
  const preencher = async (repetir: string) => {
    await page.getByLabel('Usuário').fill(USUARIO);
    await page.getByLabel('Senha', { exact: true }).fill(SENHA);
    await page.getByLabel('Repita a senha').fill(repetir);
    await page.getByRole('button', { name: 'Criar conta' }).click();
  };
  await preencher('outra-senha-456');
  await expect(page.getByText('As senhas não são iguais.')).toBeVisible();
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await semFalhasDeAcesso(page);
  }
  await preencher(SENHA);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(TELAS[0].titulo);
  await page.context().storageState({ path: 'test-results/sessao.json' });
});

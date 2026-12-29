import { expect, test } from '@playwright/test';
import { cancelarNoGoogle, CONTA, semFalhasDeAcesso, TELAS } from './comum.ts';

test('sem conta, qualquer tela leva à configuração inicial, e o Google cria a conta', async ({ page }) => {
  for (const { rota } of TELAS) {
    await page.goto(rota);
    await expect(page).toHaveURL('/configurar');
  }
  const google = page.getByRole('link', { name: 'Entrar com o Google' });
  await google.click();
  await cancelarNoGoogle(page);
  await expect(page).toHaveURL('/configurar?aviso=cancelado');
  await expect(page.getByText('A entrada com o Google foi cancelada.')).toBeVisible();
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await semFalhasDeAcesso(page);
  }
  await google.click();
  await page.getByRole('link', { name: CONTA }).click();
  await expect(page).toHaveURL('/');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(TELAS[0].titulo);
  // O pedido vale uma vez e some depois de usado.
  expect((await page.context().cookies()).map((c) => c.name)).toEqual(['sessao']);
  await page.context().storageState({ path: 'test-results/sessao.json' });
});

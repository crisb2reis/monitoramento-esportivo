import { createHmac } from 'node:crypto';
import { expect, test, type Page } from '@playwright/test';
import { desviar, semFalhasDeAcesso } from './comum.ts';

const titulo = (page: Page) => page.getByRole('heading', { level: 1 });
const pagarPlano = async (page: Page, plano: RegExp) => {
  await page.getByRole('radio', { name: plano }).check();
  await page.getByRole('button', { name: 'Ir para o pagamento' }).click();
};

test('escolhe o plano, paga no Mercado Pago e volta com a assinatura valendo', async ({ page, request }) => {
  await page.goto('/');
  await page.getByRole('link', { name: 'Assinatura' }).click();
  await expect(titulo(page)).toHaveText('Escolha um plano para assinar');
  await expect(page.getByRole('radio')).toHaveCount(4);
  await page.setViewportSize({ width: 360, height: 800 });
  // Dois esportes: com um só, o limite continuaria na conta depois da devolução e mudaria os próximos testes.
  await expect(page.getByRole('radio', { name: /^Um esporte, corrida: R\$\s19,90 por mês$/ })).toBeVisible();
  await pagarPlano(page, /^Dois esportes: R\$\s24,90 por mês$/);
  await expect(titulo(page)).toHaveText('Dois esportes, 1 mês: 24.90 (created)');

  // Voltou sem pagar: nada é liberado, e dá para continuar de onde parou.
  await page.getByRole('link', { name: 'Voltar ao painel' }).click();
  await expect(page.getByRole('heading', { name: 'Pagamento em andamento' })).toBeVisible();
  await expect(titulo(page)).toHaveText('Escolha um plano para assinar');
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme });
    await semFalhasDeAcesso(page);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('link', { name: 'Continuar o pagamento' }).click();
  await page.getByRole('link', { name: 'Pagar', exact: true }).click();
  await page.getByRole('link', { name: 'Voltar ao painel' }).click();
  await expect(titulo(page)).toHaveText(/^Sua assinatura vai até \d+ \S+ \d{4}$/);
  await expect(page.getByRole('cell', { name: 'Pago', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Pagamento em andamento' })).toHaveCount(0);

  // A devolução chega só pelo aviso, que vem de fora e sem sessão.
  await page.goto('http://127.0.0.1:8104/pagar?ordem=ORD1ABC&status=refunded');
  const avisar = (segredo: string) => {
    const v1 = createHmac('sha256', segredo).update('id:ord1abc;request-id:pedido-1;ts:1798629425;').digest('hex');
    return request.post('/avisos/mercado-pago?data.id=ORD1ABC&type=order', {
      headers: { 'x-signature': `ts=1798629425,v1=${v1}`, 'x-request-id': 'pedido-1' }, data: { action: 'order.refunded' },
    });
  };
  expect((await avisar('outro-segredo')).status()).toBe(401);
  await page.goto('/assinatura');
  await expect(titulo(page)).toHaveText(/^Sua assinatura vai até/);
  expect((await avisar('segredo-dos-avisos')).status()).toBe(200);
  expect((await request.post('/avisos/mercado-pago?data.id=1&type=payment')).status()).toBe(200);
  await page.reload();
  await expect(titulo(page)).toHaveText('Sua assinatura não está mais valendo');
  await expect(page.getByRole('cell', { name: 'Devolvido' })).toBeVisible();
});

test('com o Mercado Pago fora do ar, a tela avisa e nada é cobrado', async ({ page }) => {
  await page.goto('/assinatura');
  await desviar(page, { '/api/pagamentos': { codigo: 502 } });
  await pagarPlano(page, /anual/);
  await expect(page.getByRole('alert').filter({ hasText: 'não respondeu' })).toBeVisible();
  await expect(page).toHaveURL('/assinatura');
});

test('com a cobrança desligada, não há botão de pagar nem link no topo', async ({ page }) => {
  await page.goto('/');
  await desviar(page, { '/api/assinatura': { corpo: { cobranca: false, plano: null, pagamentos: [] } } });
  await page.goto('/assinatura');
  await expect(titulo(page)).toHaveText('As assinaturas ainda não abriram');
  await expect(page.getByRole('button', { name: 'Ir para o pagamento' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Assinatura' })).toHaveCount(0);
});

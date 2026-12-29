import { readdirSync, readFileSync } from 'node:fs';
import { request as pedir } from 'node:http';
import { expect, test } from '@playwright/test';
import { cancelarNoGoogle, entrar, TELAS } from './comum.ts';

test.use({ storageState: { cookies: [], origins: [] } });

test('sem sessão, qualquer tela leva à entrada', async ({ page }) => {
  for (const { rota } of [...TELAS, { rota: '/configurar' }, { rota: '/garmin' }]) {
    await page.goto(rota);
    await expect(page).toHaveURL('/entrar');
  }
});

test('outra conta Google, desistência e volta inventada não abrem o painel', async ({ page, context }) => {
  await entrar(page, 'Outra pessoa');
  await expect(page.getByText('Este painel é de outra conta Google.')).toBeVisible();
  await page.getByRole('link', { name: 'Entrar com o Google' }).click();
  await cancelarNoGoogle(page);
  await expect(page.getByText('A entrada com o Google foi cancelada.')).toBeVisible();

  // Um link pronto, com o código de outra pessoa, não vale em um navegador que não começou a entrada.
  await page.goto('/entrar/google/retorno?code=codigo-0&state=inventado');
  await expect(page.getByText('A entrada com o Google não foi concluída.')).toBeVisible();
  await page.goto('/entrar/google');
  const [pedido] = await context.cookies('http://localhost:3100/entrar/google');
  expect(pedido).toMatchObject({ name: 'google', httpOnly: true, sameSite: 'Lax', path: '/entrar/google' });
  await page.goto('/entrar/google/retorno?code=codigo-0&state=inventado');
  await expect(page.getByText('A entrada com o Google não foi concluída.')).toBeVisible();

  // O aviso vem de uma lista: ninguém escreve na tela pelo endereço.
  for (const aviso of ['Clique em exemplo.invalid', 'constructor']) {
    await page.goto(`/entrar?aviso=${aviso}`);
    await expect(page.locator('#entrar .erro')).toHaveText('');
  }
  expect(await context.cookies()).toEqual([]);
});

/** Pedido direto, sem navegador, para escolher os cabeçalhos. */
const responder = (caminho: string, headers: Record<string, string>, method = 'GET') =>
  new Promise<{ codigo?: number; cabecalhos: Record<string, unknown> }>((ok, erro) => {
    const p = pedir({ host: '127.0.0.1', port: 3100, path: caminho, method, headers }, (r) => {
      r.resume();
      ok({ codigo: r.statusCode, cabecalhos: r.headers });
    });
    p.on('error', erro);
    p.end();
  });

test('fora deste computador, só abre por HTTPS', async () => {
  expect((await responder('/entrar', { host: 'painel.exemplo' })).codigo).toBe(403);
  const seguro = await responder('/entrar', { host: 'painel.exemplo', 'x-forwarded-proto': 'https' });
  expect(seguro.codigo).toBe(200);
  expect(seguro.cabecalhos).toMatchObject({ 'strict-transport-security': 'max-age=31536000', 'x-content-type-options': 'nosniff' });
  expect(seguro.cabecalhos['content-security-policy']).toContain("frame-ancestors 'none'");
});

test('os scripts da página levam o nonce, inclusive em um endereço que não existe', async ({ request }) => {
  for (const rota of ['/entrar', '/nao-existe']) {
    const r = await request.get(rota);
    const nonce = r.headers()['content-security-policy'].match(/'nonce-([^']+)'/)![1];
    const scripts = (await r.text()).match(/<script\b[^>]*>/g)!;
    expect(scripts.length).toBeGreaterThan(0);
    for (const s of scripts) expect(s).toContain(`nonce="${nonce}"`);
  }
});

test('ações pedidas por outro site são recusadas', async () => {
  for (const origem of [{ origin: 'https://outro.exemplo' }, { origin: 'null' }, {}] as Record<string, string>[]) {
    expect((await responder('/entrar', { host: 'localhost:3100', ...origem }, 'POST')).codigo).toBe(403);
  }
});

test('o código enviado ao navegador não tem segredos nem o endereço do backend', () => {
  const pasta = '.next/static';
  const arquivos = readdirSync(pasta, { recursive: true, encoding: 'utf8' }).filter((a) => a.endsWith('.js'));
  expect(arquivos.length).toBeGreaterThan(5);
  for (const arquivo of arquivos) {
    const codigo = readFileSync(`${pasta}/${arquivo}`, 'utf8');
    for (const proibido of ['BACKEND_URL', 'localhost:8', 'Bearer', 'GARMIN', 'CHAVE_DE_CIFRAGEM', 'DATABASE_URL', 'painel-local', 'GOOGLE_CLIENT', 'segredo-de-teste']) {
      expect(codigo.includes(proibido), `${proibido} em ${arquivo}`).toBe(false);
    }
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

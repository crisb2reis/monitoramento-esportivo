import { expect, test } from '@playwright/test';
import { semFalhasDeAcesso } from './comum.ts';

test.use({ storageState: { cookies: [], origins: [] } });

test('a apresentação cabe do celular ao computador, com controles fáceis de tocar', async ({ page }) => {
  await page.goto('/entrar');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Seu corpo fala. Treine ouvindo.');
  for (const width of [360, 390, 640, 768, 1099, 1100, 1280, 1440]) {
    await page.setViewportSize({ width, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${width}`).toBe(true);
    // O título não quebra linha, então não pode passar por baixo do formulário nem sair da tela.
    const caixas = await page.evaluate(() => {
      const direita = Math.max(...[...document.querySelectorAll('h1 span')].map((e) => {
        const r = document.createRange();
        r.selectNodeContents(e);
        return r.getBoundingClientRect().right;
      }));
      const baixos = [...document.querySelectorAll('.botao, input:not([type=hidden])')].filter((e) => e.getBoundingClientRect().height < 44).map((e) => e.textContent);
      const formulario = document.querySelector('#entrar')!.getBoundingClientRect();
      const titulo = document.querySelector('h1')!.getBoundingClientRect();
      return { limite: formulario.top < titulo.bottom ? formulario.left : innerWidth, direita, baixos };
    });
    expect(caixas.direita, `título em ${width}`).toBeLessThanOrEqual(caixas.limite);
    expect(caixas.baixos, `${width}`).toEqual([]);
  }
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`a apresentação passa na verificação automática, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme });
    await page.goto('/entrar');
    await semFalhasDeAcesso(page);
  });
}

test('os planos mostram os preços e como assinar, e o teste grátis leva à entrada', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.goto('/entrar');
  await page.getByRole('link', { name: 'Planos', exact: true }).click();
  const planos = page.locator('#planos');
  await expect(planos.getByRole('heading', { level: 2 })).toBeInViewport();
  await expect(planos.getByRole('heading', { level: 3 })).toHaveText(['Teste', 'Um esporte', 'Dois esportes', 'Dois esportes, anual']);
  await expect(planos.locator('.preco')).toHaveText(['Grátis por 7 dias', 'R$ 19,90 por mês', 'R$ 24,90 por mês', 'R$ 199,90 por ano']);
  // Os testes rodam com a cobrança ligada.
  await expect(planos.getByText('pague por Pix ou cartão de crédito')).toBeVisible();
  await expect(planos.getByRole('button')).toHaveCount(0);
  await planos.getByRole('link').click();
  await expect(page.locator('#entrar')).toBeInViewport();
  await expect(page.getByText('A conta é criada na hora, com 7 dias grátis.')).toBeVisible();
});

test('sem mouse, o primeiro Tab leva direto ao formulário', async ({ page, browserName }) => {
  test.skip(browserName === 'webkit', 'O Safari só passa pelos links com Option + Tab.');
  await page.goto('/entrar');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Ir para a entrada' })).toBeFocused();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Entrar com o Google' })).toBeFocused();
});

test('com menos movimento, nada se mexe', async ({ page }) => {
  const animacoes = () => page.locator('.estrada, .sol').evaluateAll((e) => e.map((x) => getComputedStyle(x).animationName));
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/entrar');
  expect(await animacoes()).toEqual(['nascer', 'percorrer']);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  expect(await animacoes()).toEqual(['none', 'none']);
});

test('a apresentação não busca nada fora do painel e avisa que os números são inventados', async ({ page }) => {
  const fora: string[] = [];
  page.on('request', (r) => { if (!/^(http:\/\/localhost:3100\/|data:)/.test(r.url())) fora.push(r.url()); });
  await page.goto('/entrar', { waitUntil: 'networkidle' });
  expect(fora).toEqual([]);
  const exemplos = page.getByRole('img', { name: /^Exemplo: / });
  await expect(exemplos).toHaveCount(5);
  await expect(page.getByText('Exemplo com dados inventados')).toHaveCount(5);
  await expect(page.getByRole('link', { name: 'Ver como instalar no seu computador' })).toHaveAttribute('href', /#como-rodar$/);
});

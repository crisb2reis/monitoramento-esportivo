import { expect, test } from '@playwright/test';
import { TELAS } from '../testes/telas/comum.ts';

const VEZES = 3;
const META = { lcp: 2500, inp: 200, cls: 0.1 };

type Medida = { lcp: number; inp: number; cls: number };

/** Roda antes da página e guarda o que o navegador mede. */
function observar() {
  const m: Medida = { lcp: 0, inp: 0, cls: 0 };
  let tocou = false;
  addEventListener('pointerdown', () => { tocou = true; }, { capture: true });
  Object.assign(window, { medida: m });
  const ver = (type: string, somar: (e: PerformanceEntry) => void, outros = {}) =>
    new PerformanceObserver((l) => l.getEntries().forEach(somar)).observe({ type, buffered: true, ...outros });
  ver('largest-contentful-paint', (e) => { m.lcp = e.startTime; });
  ver('layout-shift', (e) => {
    const s = e as PerformanceEntry & { value: number; hadRecentInput: boolean };
    // Antes do primeiro toque conta tudo: o navegador toma o ajuste inicial da tela de celular por uma interação.
    if (!tocou || !s.hadRecentInput) m.cls += s.value;
  });
  // Soma tudo e fica com a pior interação, o que é mais rígido que a conta oficial.
  ver('event', (e) => { m.inp = Math.max(m.inp, e.duration); }, { durationThreshold: 16 });
}

test('mede as oito telas em um celular intermediário', async ({ page, context }) => {
  // A conta de backend/medicoes/volume.py, que entra com senha e dispensa o Google.
  await page.goto('/entrar');
  await page.getByLabel('Usuário').fill('medida');
  await page.getByLabel('Senha').fill('senha-de-medida-123');
  await page.getByRole('button', { name: 'Entrar com a senha' }).click();
  await expect(page).toHaveURL(/\/(ligar)?$/);
  const estado = await context.storageState();

  const linhas: string[] = [];
  const ruins: string[] = [];
  for (const { nome, rota } of TELAS) {
    const medidas: Medida[] = [];
    for (let i = 0; i < VEZES; i++) {
      // Sem nada guardado de antes, como na primeira visita.
      const limpo = await page.context().browser()!.newContext({ ...test.info().project.use, storageState: estado });
      const aba = await limpo.newPage();
      await aba.addInitScript(observar);
      const cdp = await limpo.newCDPSession(aba);
      await cdp.send('Network.enable');
      // Rede e processador do perfil de celular do Lighthouse.
      await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: (1638.4 * 1024) / 8, uploadThroughput: (750 * 1024) / 8 });
      await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
      await aba.goto(rota, { waitUntil: 'networkidle' });
      await expect(aba.getByRole('heading', { level: 1 })).toBeVisible();
      const antes = await aba.evaluate(() => (window as unknown as { medida: Medida }).medida);
      // Toques em um gráfico, em algo que abre ou filtra, e no menu.
      for (const alvo of ['.coluna', 'summary', 'main button']) {
        const primeiro = aba.locator(alvo).filter({ visible: true }).first();
        if (await primeiro.count()) await primeiro.tap();
        await aba.waitForTimeout(300);
      }
      const outra = nome === 'Hoje' ? 'Treino' : 'Hoje';
      await aba.getByRole('navigation').getByRole('link', { name: outra, exact: true }).tap();
      await expect(aba.getByRole('navigation').getByRole('link', { name: outra, exact: true })).toHaveAttribute('aria-current', 'page');
      await aba.waitForTimeout(300);
      const depois = await aba.evaluate(() => (window as unknown as { medida: Medida }).medida);
      medidas.push({ lcp: antes.lcp, cls: Math.max(antes.cls, depois.cls), inp: depois.inp });
      await limpo.close();
    }
    const pior = (c: keyof Medida) => Math.max(...medidas.map((m) => m[c]));
    const [lcp, inp, cls] = [pior('lcp'), pior('inp'), pior('cls')];
    linhas.push(`| ${nome} | ${(lcp / 1000).toFixed(2).replace('.', ',')} s | ${Math.round(inp)} ms | ${cls.toFixed(3).replace('.', ',')} |`);
    if (!lcp || !inp || lcp > META.lcp || inp > META.inp || cls > META.cls) ruins.push(nome);
  }
  console.log(['', '| Tela | LCP | INP | CLS |', '| --- | --- | --- | --- |', ...linhas].join('\n'));
  expect(ruins, 'telas fora da meta').toEqual([]);
});

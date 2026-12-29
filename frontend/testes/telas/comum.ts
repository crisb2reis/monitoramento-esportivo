import { AxeBuilder } from '@axe-core/playwright';
import { expect, type Page } from '@playwright/test';

/** Uma das contas do google-falso.mjs. */
export const CONTA = 'Atleta de teste';
export const TELAS: { rota: string; nome: string; titulo: RegExp; consulta?: string }[] = [
  { rota: '/', nome: 'Hoje', consulta: '/api/hoje', titulo: /^Você dormiu 7 h 24 min e o HRV está na sua faixa$/ },
  { rota: '/treino', nome: 'Treino', consulta: '/api/treino', titulo: /^6 h 42 min de treino, 57 min acima/ },
  { rota: '/evolucao', nome: 'Evolução', consulta: '/api/evolucao', titulo: /^Seu VO2 máx\. subiu 4 pontos/ },
  { rota: '/atividades', nome: 'Atividades', consulta: '/api/atividades', titulo: /^19 treinos nas últimas 4 semanas$/ },
  { rota: '/calendario', nome: 'Calendário', consulta: '/api/calendario', titulo: /^Dezembro: 19 treinos/ },
  { rota: '/planilha', nome: 'Planilha', consulta: '/api/planilha', titulo: /^Monte a sua planilha de treino$/ },
  { rota: '/metas', nome: 'Metas', consulta: '/api/metas', titulo: /^Cadastre a sua primeira prova ou meta$/ },
  { rota: '/comparar', nome: 'Comparar', consulta: '/api/comparar', titulo: /^3 s\/km mais lento/ },
  { rota: '/recordes', nome: 'Recordes', consulta: '/api/recordes', titulo: /^Recorde/ },
];

export async function entrar(page: Page, conta = CONTA) {
  await page.goto('/entrar');
  await page.getByRole('link', { name: 'Entrar com o Google' }).click();
  await page.getByRole('link', { name: conta }).click();
}

export const cancelarNoGoogle = (page: Page) => page.getByRole('link', { name: 'Cancelar' }).click();

/** As regras da WCAG 2.2 AA que dá para conferir sozinho. */
export async function semFalhasDeAcesso(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice']).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`), page.url()).toEqual([]);
}

export type Desvio = { codigo?: number; corpo?: object; espera?: number };
/** Troca a resposta do backend só para esta sessão. */
export async function desviar(page: Page, desvios: Record<string, Desvio>) {
  const [{ value: token }] = await page.context().cookies();
  const r = await page.request.put('http://localhost:8102/desvios', { data: { token, desvios } });
  expect(r.status()).toBe(204);
}

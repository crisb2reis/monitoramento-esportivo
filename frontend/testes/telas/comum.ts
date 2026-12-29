import type { Page } from '@playwright/test';

export const USUARIO = 'atleta';
export const SENHA = 'senha-de-teste-123';
export const TELAS = [
  { rota: '/', nome: 'Hoje', titulo: /^Você dormiu 7 h 24 min e o HRV está na sua faixa$/ },
  { rota: '/treino', nome: 'Treino', titulo: /^6 h 42 min de treino, 57 min acima/ },
  { rota: '/evolucao', nome: 'Evolução', titulo: /^Seu VO2 máx\. subiu 4 pontos/ },
  { rota: '/atividades', nome: 'Atividades', titulo: /^Atividades$/ },
  { rota: '/calendario', nome: 'Calendário', titulo: /^Dezembro: 19 treinos/ },
  { rota: '/comparar', nome: 'Comparar', titulo: /^3 s\/km mais lento/ },
];

export async function entrar(page: Page, usuario = USUARIO, senha = SENHA) {
  await page.goto('/entrar');
  await page.getByLabel('Usuário').fill(usuario);
  await page.getByLabel('Senha').fill(senha);
  await page.getByRole('button', { name: 'Entrar' }).click();
}

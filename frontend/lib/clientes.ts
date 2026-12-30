import type { Cliente, Clientes } from './tipos.ts';

export const NOME_DO_ESTADO: Record<Cliente['estado'], string> = {
  ativo: 'Ativo',
  teste: 'Em teste',
  pendente: 'Pagamento pendente',
  vencido: 'Vencido',
  cancelado: 'Cancelado',
  suspenso: 'Suspenso',
  sem_plano: 'Sem plano',
};

export const NOME_DO_PLANO: Record<NonNullable<Cliente['plano']>, string> = {
  teste: 'Teste grátis',
  um_esporte: 'Um esporte',
  dois_esportes: 'Dois esportes',
  dois_esportes_anual: 'Dois esportes, anual',
};

export const NOME_DA_SITUACAO: Record<NonNullable<Cliente['situacao']>, string> = {
  ativa: 'Ativa',
  pendente: 'Pagamento pendente',
  cancelada: 'Cancelada',
};

/** Contas de antes de o painel guardar o e-mail ficam só com o número até a pessoa entrar de novo. */
export const nomeDoCliente = (c: Pick<Cliente, 'id' | 'email'>) => c.email ?? `Conta ${c.id}`;

export const planoDoCliente = (c: Pick<Cliente, 'plano' | 'modalidade'>) =>
  c.plano ? NOME_DO_PLANO[c.plano] + (c.modalidade ? ` (${c.modalidade})` : '') : 'Sem plano';

export const quantosEm = (c: Clientes, ...estados: Cliente['estado'][]) => estados.reduce((n, e) => n + (c.por_estado[e] ?? 0), 0);

/** Um valor do endereço só vale se estiver na lista. O resto conta como sem filtro. */
export const lerFiltro = <T extends string>(valor: string | undefined, nomes: Record<T, string>): T | undefined =>
  valor !== undefined && Object.hasOwn(nomes, valor) ? (valor as T) : undefined;

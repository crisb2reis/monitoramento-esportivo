import { reais } from './formato.ts';

export const DIAS_DE_TESTE = 7;

export type Plano = { codigo: string; nome: string; centavos: number; periodo: 'mês' | 'ano'; esportes: 1 | 2 };

/** Os planos de assinatura. O código de cada um é o mesmo no backend. */
export const PLANOS: Plano[] = [
  { codigo: 'um_esporte', nome: 'Um esporte', centavos: 1990, periodo: 'mês', esportes: 1 },
  { codigo: 'dois_esportes', nome: 'Dois esportes', centavos: 2490, periodo: 'mês', esportes: 2 },
  { codigo: 'dois_esportes_anual', nome: 'Dois esportes, anual', centavos: 19990, periodo: 'ano', esportes: 2 },
];

/** Quanto o plano anual custa a menos que 12 meses do mensal com os mesmos esportes. Nos mensais, null. */
export function economia(plano: Plano): string | null {
  const mensal = PLANOS.find((p) => p.periodo === 'mês' && p.esportes === plano.esportes);
  return plano.periodo === 'ano' && mensal ? reais(12 * mensal.centavos - plano.centavos) : null;
}

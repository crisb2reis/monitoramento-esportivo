import 'server-only';
import { api } from './api.ts';
import { tentar } from './tentar.ts';
import type { Modalidade } from './tipos.ts';

/** Os esportes que o plano mostra. Sem resposta, os dois: o backend já não entrega os dados do outro. */
export async function esportesDoPlano(): Promise<Modalidade[]> {
  const situacao = await tentar(api.situacao());
  return situacao?.esporte ? [situacao.esporte] : ['corrida', 'pedal'];
}

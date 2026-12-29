import type { SituacaoDoGarmin } from '../lib/tipos.ts';
import { diaMesAno, plural } from '../lib/formato.ts';

type Estado = SituacaoDoGarmin['estado'];

export const NOME_DO_ESTADO: Record<Estado, string> = {
  desconectado: 'Desconectado',
  ativa: 'Conectado',
  vence_em_breve: 'Conectado',
  ultimos_dias: 'Conectado',
  vencida: 'Chave vencida',
  recusada: 'Chave recusada',
  ilegivel: 'Chave ilegível',
};

const quando = (dias: number) => (dias === 0 ? 'hoje' : dias === 1 ? 'amanhã' : `em ${plural(dias, 'dia')}`);

/** O aviso mostrado em todas as telas, ou null quando não há o que avisar. */
export function avisoDoGarmin(g: SituacaoDoGarmin): { texto: string; urgente: boolean } | null {
  if (g.vence_em === null || g.dias_restantes === null) return null;
  const dia = diaMesAno(g.vence_em);
  switch (g.estado) {
    case 'vence_em_breve':
      return { urgente: false, texto: `Sua chave do Garmin vence ${quando(g.dias_restantes)}, em ${dia}.` };
    case 'ultimos_dias':
      return { urgente: true, texto: `Sua chave do Garmin vence ${quando(g.dias_restantes)}, em ${dia}. Depois disso, os dados param de chegar.` };
    case 'vencida':
      return { urgente: true, texto: `Sua chave do Garmin venceu em ${dia}. As telas mostram só os dados já salvos.` };
    case 'recusada':
      return { urgente: true, texto: 'O Garmin não aceita mais a sua chave. As telas mostram só os dados já salvos.' };
    case 'ilegivel':
      return { urgente: true, texto: 'O painel não consegue ler a chave do Garmin, porque a chave de cifragem do .env falta ou mudou. As telas mostram só os dados já salvos.' };
    default:
      return null;
  }
}

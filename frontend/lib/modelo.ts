import { diaDaSemana, somarDias } from './datas.ts';
import type { Modalidade } from './tipos.ts';

const EXEMPLOS: [dia: number, linha: string][] = [
  [1, 'corrida;Rodagem leve;8;50 min;Ritmo de conversa'],
  [3, 'corrida;Intervalado;;1h00;6 x 800 m com 2 min de descanso'],
  [4, 'descanso;;;;'],
  [5, 'pedal;Pedal leve;30;1h15;'],
  [6, 'corrida;Longão;14,5;1h30;Levar água'],
];

/** O começo com \uFEFF e o ponto e vírgula fazem o Excel em português abrir com acentos e colunas certas. */
export function modeloDaPlanilha(hoje: string, esportes: Modalidade[] = ['corrida', 'pedal']): string {
  const segunda = somarDias(hoje, 7 - diaDaSemana(hoje));
  const doPlano = EXEMPLOS.filter(([, resto]) => ['descanso', ...esportes].some((e) => resto.startsWith(e)));
  const linhas = doPlano.map(([dia, resto]) => `${somarDias(segunda, dia).split('-').reverse().join('/')};${resto}`);
  return `\uFEFF${['Data;Modalidade;Treino;Distância (km);Duração;Observações', ...linhas].join('\r\n')}\r\n`;
}

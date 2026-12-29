/** Números inventados da página de entrada. Ela abre sem sessão, então não pode ler nada da conta. */
import type { Noite } from '../../lib/tipos.ts';

export const NOITE: Pick<Noite, 'inicio' | 'fim' | 'fases' | 'fases_em_ordem'> = {
  inicio: '22:41',
  fim: '06:10',
  fases_em_ordem: true,
  fases: (
    [
      ['leve', 20], ['profundo', 38], ['leve', 28], ['rem', 14], ['leve', 40], ['profundo', 26], ['leve', 26], ['rem', 26], ['acordado', 6],
      ['leve', 34], ['profundo', 16], ['leve', 34], ['rem', 34], ['leve', 38], ['acordado', 5], ['rem', 36], ['leve', 28],
    ] as const
  ).map(([fase, minutos]) => ({ fase, minutos })),
};

/** Segundos em cada quilômetro de um treino de 10 km que acelera no fim. */
export const RITMOS = [341, 336, 334, 330, 331, 325, 322, 318, 311, 298];
/** Minutos em cada zona no mesmo treino. */
export const ZONAS_MIN = [4, 19, 18, 10, 3];

/** Minutos de corrida e de pedal por semana. */
export const SEMANAS: [corrida: number, pedal: number][] = [
  [142, 95], [155, 120], [168, 110], [120, 80], [172, 135], [180, 150], [188, 145], [130, 90], [190, 160], [204, 172], [212, 180], [225, 214],
];

export const MARCAS: [distancia: string, atual: string, anterior: string][] = [
  ['1 km', '4:21', '4:29'],
  ['5 km', '23:48', '24:31'],
  ['10 km', '49:52', '51:10'],
  ['21,1 km', '1:52:36', '1:56:04'],
];
/** Maior potência média, em watts, para cada duração em segundos. */
export const POTENCIA: [segundos: number, atual: number, anterior: number][] = [
  [5, 742, 668], [30, 508, 452], [60, 412, 366], [300, 296, 264], [1200, 248, 228], [3600, 221, 203],
];

/** Uma volta inventada, sem lugar no mundo, em um quadro de 400 por 300. */
export const PERCURSO = `M${Array.from({ length: 181 }, (_, i) => {
  const t = (i / 180) * Math.PI * 2;
  const raio = 1 + 0.16 * Math.sin(2 * t + 0.6) + 0.13 * Math.sin(3 * t + 2) + 0.05 * Math.sin(7 * t);
  return `${Math.round(200 + 140 * raio * Math.cos(t))} ${Math.round(150 + 100 * raio * Math.sin(t))}`;
}).join('L')}`;

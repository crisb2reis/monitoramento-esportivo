import { diaDaSemana } from './datas.ts';

const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const MESES_LONGOS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const DIAS = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'];
const DIAS_LONGOS = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo'];

const indiceMes = (d: string) => Number(d.slice(5, 7)) - 1;

export const maiuscula = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const formatos = [0, 1].map((casas) => new Intl.NumberFormat('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas, signDisplay: 'negative' }));
/** 1234.56 → "1.234,6" */
export const decimal = (n: number) => formatos[1].format(n);
/** 1234.56 → "1.235" */
export const inteiro = (n: number) => formatos[0].format(n);

export const km = (n: number) => `${decimal(n)} km`;
export const kmh = (n: number) => `${decimal(n)} km/h`;
export const bpm = (n: number) => `${inteiro(n)} bpm`;
export const watts = (n: number) => `${inteiro(n)} W`;
export const metros = (n: number) => `${inteiro(n)} m`;
export const graus = (n: number) => `${inteiro(n)} °C`;
export const porcento = (n: number) => `${inteiro(n)}%`;
/** Uma medida do corpo, com uma casa: 87 → "8,7 cm" */
export const centimetros = (mm: number) => `${decimal(mm / 10)} cm`;
export const milissegundos = (n: number) => `${inteiro(n)} ms`;
export const horas = (minutos: number) => `${inteiro(minutos / 60)} h`;
const moeda = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
/** 1990 → "R$ 19,90" */
export const reais = (centavos: number) => moeda.format(centavos / 100);
/** Distância de um trecho, sem casa decimal quando é redonda: "5 km" ou "0,5 km" */
export const trecho = (n: number) => (Number.isInteger(n) ? `${inteiro(n)} km` : km(n));
/** plural(1, 'treino') → "1 treino" */
export const plural = (n: number, um: string, varios = `${um}s`) => `${inteiro(n)} ${n === 1 ? um : varios}`;
export const diaMes = (d: string) => `${Number(d.slice(8))} ${MESES[indiceMes(d)]}`;
export const diaMesLongo = (d: string) => `${Number(d.slice(8))} de ${MESES_LONGOS[indiceMes(d)]}`;
/** "29 dez 2026", para datas que podem ser de outro ano */
export const diaMesAno = (d: string) => `${diaMes(d)} ${d.slice(0, 4)}`;
export const semanaDiaMes = (d: string) => `${DIAS[diaDaSemana(d)]}, ${diaMes(d)}`;
export const nomeDoDia = (d: string) => DIAS_LONGOS[diaDaSemana(d)];
export const mesCurto = (d: string) => MESES[indiceMes(d)];
export const mesLongo = (d: string) => MESES_LONGOS[indiceMes(d)];
export const nomesDosDias = DIAS;

/** ["5 km", "10 km", "15 km"] → "5 km, 10 km e 15 km" */
export const listar = (itens: string[]) => (itens.length < 2 ? itens.join('') : `${itens.slice(0, -1).join(', ')} e ${itens.at(-1)}`);

/** 444 → "7 h 24 min" */
export function duracao(minutos: number): string {
  const m = Math.round(minutos);
  return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min` : `${m} min`;
}

/** 324 → "5:24" */
export function ritmo(segundos: number): string {
  const s = Math.round(segundos);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/** Tempo de prova: 754 → "12:34" e 4100 → "1:08:20" */
export function tempo(segundos: number): string {
  const s = Math.round(segundos);
  const resto = `${String(Math.floor((s % 3600) / 60)).padStart(s >= 3600 ? 2 : 1, '0')}:${String(s % 60).padStart(2, '0')}`;
  return s >= 3600 ? `${Math.floor(s / 3600)}:${resto}` : resto;
}

/** Duração de um esforço: 30 → "30 s" e 1200 → "20 min" */
export const esforco = (segundos: number) => (segundos < 60 ? `${segundos} s` : `${inteiro(segundos / 60)} min`);

/** Como a pessoa digitaria: 21.1 → "21,1" e 1200 → "1200" */
export const numeroDigitavel = (n: number) => String(Math.round(n * 1000) / 1000).replace('.', ',');

/** 324 → "5:24 /km" */
export const ritmoPorKm = (segundos: number) => `${ritmo(segundos)} /km`;

/** Diferença de ritmo: "10 s/km" */
export const segundosPorKm = (segundos: number) => `${inteiro(segundos)} s/km`;

/** Diferença com sinal: "+3 bpm", "−3 bpm" ou "igual" */
export function comSinal(valor: number, formatar: (v: number) => string): string {
  if (valor === 0) return 'igual';
  return (valor > 0 ? '+' : '−') + formatar(Math.abs(valor));
}

export const SEM_DADO = 'sem dado';
/** Formata o valor ou diz que não há dado. */
export const ou = <T,>(valor: T | null, formatar: (v: T) => string): string => (valor === null ? SEM_DADO : formatar(valor));

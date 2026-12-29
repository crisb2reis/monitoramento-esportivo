export interface Eixo {
  min: number;
  max: number;
  marcas: number[];
}

/** O menor passo redondo, de pelo menos 5, que divide os valores em até quatro partes. */
export function passoRedondo(valores: (number | null)[]): number {
  const v = valores.filter((x) => x !== null);
  const cabe = (passo: number) => Math.ceil(Math.max(...v) / passo) - Math.floor(Math.min(...v) / passo) <= 4;
  let passo = 5;
  // 5, 10, 20, 50, 100, 200, 500...
  while (v.length && !cabe(passo)) passo *= String(passo).startsWith('2') ? 2.5 : 2;
  return passo;
}

/** Escala redonda que cobre todos os valores existentes. */
export function escala(valores: (number | null)[], passo: number): Eixo {
  const v = valores.filter((x) => x !== null);
  if (!v.length) return { min: 0, max: passo, marcas: [0, passo] };
  const min = Math.floor(Math.min(...v) / passo) * passo;
  let max = Math.ceil(Math.max(...v) / passo) * passo;
  if (max === min) max += passo;
  return { min, max, marcas: Array.from({ length: Math.round((max - min) / passo) + 1 }, (_, i) => min + i * passo) };
}

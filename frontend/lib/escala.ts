export interface Eixo {
  min: number;
  max: number;
  marcas: number[];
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

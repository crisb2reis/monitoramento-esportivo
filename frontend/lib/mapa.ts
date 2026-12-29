/** Medidas do mapa em pixels do OpenStreetMap. Na tela, ele se ajusta à largura que houver. */
export const LARGURA = 480;
export const ALTURA = 360;
const MARGEM = 24;
const LADO = 256;
const ZOOM_MAXIMO = 17;

type Ponto = [x: number, y: number];
export interface Quadro {
  linha: Ponto[];
  /** Quadrados do mapa de ruas que cobrem o quadro */
  ruas: { z: number; x: number; y: number; esquerda: number; topo: number }[];
}

/** Posição no mapa inteiro, de 0 a 1, na projeção de Mercator que os mapas da web usam. */
function projetar([lat, lon]: [number, number]): Ponto {
  return [(lon + 180) / 360, (1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2];
}

/** Centraliza o percurso no maior zoom em que ele cabe inteiro. Precisa de pelo menos um ponto. */
export function enquadrar(percurso: [number, number][]): Quadro {
  const pontos = percurso.map(projetar);
  const [xs, ys] = [pontos.map((p) => p[0]), pontos.map((p) => p[1])];
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const escala = Math.min((LARGURA - 2 * MARGEM) / (x1 - x0), (ALTURA - 2 * MARGEM) / (y1 - y0));
  const z = Math.max(0, Math.min(ZOOM_MAXIMO, Math.floor(Math.log2(escala / LADO))));
  const mundo = LADO * 2 ** z;
  const esquerda = ((x0 + x1) / 2) * mundo - LARGURA / 2;
  const topo = ((y0 + y1) / 2) * mundo - ALTURA / 2;
  const ruas: Quadro['ruas'] = [];
  for (let x = Math.floor(esquerda / LADO); x * LADO < esquerda + LARGURA; x++) {
    for (let y = Math.floor(topo / LADO); y * LADO < topo + ALTURA; y++) {
      if (x >= 0 && y >= 0 && x < 2 ** z && y < 2 ** z) ruas.push({ z, x, y, esquerda: x * LADO - esquerda, topo: y * LADO - topo });
    }
  }
  return { linha: pontos.map(([x, y]) => [x * mundo - esquerda, y * mundo - topo]), ruas };
}

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { ALTURA, enquadrar, LARGURA } from '../lib/mapa.ts';

test('mapa: o percurso cabe no quadro, no centro e com o norte para cima', () => {
  for (const tamanho of [0.0005, 0.01, 0.3, 5]) {
    const { linha: [sul, norte] } = enquadrar([[-15.8, -47.9], [-15.8 + tamanho, -47.9 + tamanho]]);
    assert.ok(norte[1] < sul[1] && norte[0] > sul[0]);
    for (const [x, y] of [sul, norte]) assert.ok(x > 0 && x < LARGURA && y > 0 && y < ALTURA);
    assert.ok(Math.abs(sul[0] + norte[0] - LARGURA) < 0.01 && Math.abs(sul[1] + norte[1] - ALTURA) < 0.01);
  }
});

test('mapa: os quadrados de ruas são os do lugar e cobrem o quadro', () => {
  const { ruas, linha } = enquadrar([[-15.79, -47.92], [-15.81, -47.88]]);
  assert.ok(ruas.length >= 4 && ruas.length <= 12);
  assert.ok(Math.min(...ruas.map((r) => r.esquerda)) <= 0 && Math.max(...ruas.map((r) => r.esquerda + 256)) >= LARGURA);
  assert.ok(Math.min(...ruas.map((r) => r.topo)) <= 0 && Math.max(...ruas.map((r) => r.topo + 256)) >= ALTURA);
  // A conta da documentação do OpenStreetMap, feita à parte para o primeiro ponto.
  const n = 2 ** ruas[0].z;
  const rad = (-15.79 * Math.PI) / 180;
  const [tx, ty] = [((-47.92 + 180) / 360) * n, ((1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2) * n];
  const quadrado = ruas.find((r) => r.x === Math.floor(tx) && r.y === Math.floor(ty))!;
  assert.ok(Math.abs(quadrado.esquerda + (tx % 1) * 256 - linha[0][0]) < 0.01);
  assert.ok(Math.abs(quadrado.topo + (ty % 1) * 256 - linha[0][1]) < 0.01);
});

test('mapa: um percurso parado no mesmo lugar não quebra', () => {
  const { linha, ruas } = enquadrar([[-15.8, -47.9], [-15.8, -47.9]]);
  assert.ok(linha.flat().every(Number.isFinite) && ruas.length > 0);
});

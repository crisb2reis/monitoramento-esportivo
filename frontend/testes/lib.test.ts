import assert from 'node:assert/strict';
import { test } from 'node:test';
import { diaDaSemana, diasEntre, somarDias } from '../lib/datas.ts';
import { endereco, parametro } from '../lib/endereco.ts';
import { escala } from '../lib/escala.ts';
import { comSinal, decimal, duracao, ou, ritmo } from '../lib/formato.ts';

test('datas: viradas de mês e de ano', () => {
  assert.equal(somarDias('2026-12-31', 1), '2027-01-01');
  assert.equal(diaDaSemana('2026-12-28'), 0);
  assert.equal(diasEntre('2026-12-27', '2027-01-01'), 5);
});

test('formatos não produzem 60 minutos nem 60 segundos', () => {
  assert.equal(duracao(444), '7 h 24 min');
  assert.equal(duracao(59.7), '1 h 00 min');
  assert.equal(ritmo(359.6), '6:00');
  assert.equal(decimal(5.25), '5,3');
  assert.equal(comSinal(-3, String), '−3');
  assert.equal(comSinal(0, String), 'igual');
});

test('zero é um valor; null é falta de dado', () => {
  assert.equal(ou(0, String), '0');
  assert.equal(ou(null, String), 'sem dado');
});

test('escala cobre os valores, inclusive negativos, iguais e ausentes', () => {
  assert.deepEqual(escala([-348, null, -324], 15), { min: -360, max: -315, marcas: [-360, -345, -330, -315] });
  assert.deepEqual(escala([10, 10], 10).marcas, [10, 20]);
  assert.deepEqual(escala([null], 5).marcas, [0, 5]);
});

test('endereço guarda só o que foi escolhido', async () => {
  assert.equal(endereco('/atividades', { modalidade: undefined, id: 3 }), '/atividades?id=3');
  assert.equal(await parametro(Promise.resolve({ a: ['1', '2'] }), 'a'), '1');
  assert.equal(await parametro(Promise.resolve({ a: '' }), 'a'), undefined);
});

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { economia, PLANOS } from '../lib/planos.ts';

test('só o plano anual mostra a economia, comparada com 12 meses do mensal de dois esportes', () => {
  // 12 x 24,90 = 298,80. O Intl separa o R$ com um espaço que não quebra.
  assert.deepEqual(PLANOS.map((p) => economia(p)?.replace('\u00a0', ' ') ?? null), [null, null, 'R$ 98,90']);
});

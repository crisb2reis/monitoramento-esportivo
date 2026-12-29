import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { COR_DO_TOPO, lerOpcao } from '../lib/tema.ts';

const css = readFileSync(new URL('../app/estilo.css', import.meta.url), 'utf8');
const cores: Record<string, [claro: string, escuro: string]> = {};
for (const [, nome, valor] of css.matchAll(/^ {2}--([\w-]+): (.*);$/gm)) {
  const achadas = valor.match(/#[0-9a-f]{6}/g);
  if (achadas) cores[nome] = [achadas[0], achadas[1] ?? achadas[0]];
}

const luz = (cor: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(cor.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contraste = (a: string, b: string) => {
  const [maior, menor] = [luz(a), luz(b)].sort((x, y) => y - x);
  return (maior + 0.05) / (menor + 0.05);
};
function conferir(modo: 0 | 1, minimo: number, pares: Record<string, string[]>) {
  for (const [fundo, sobre] of Object.entries(pares)) {
    for (const nome of sobre) {
      const c = contraste(cores[nome][modo], cores[fundo][modo]);
      assert.ok(c >= minimo, `--${nome} sobre --${fundo}, ${modo ? 'escuro' : 'claro'}: ${c.toFixed(2)}`);
    }
  }
}

test('os textos têm contraste de 4,5:1 nos dois temas', () => {
  for (const modo of [0, 1] as const) {
    conferir(modo, 4.5, {
      fundo: ['texto', 'suave', 'marinho', 'erro', 'certo', 'referencia'],
      painel: ['texto', 'suave', 'marinho', 'erro', 'certo'],
      marinho: ['sobre-marinho'],
      topo: ['claro'],
      noite: ['claro', 'pedal-escuro'],
      'pedal-escuro': ['noite'],
      alerta: ['sobre-alerta'],
      dica: ['sobre-dica'],
      'nivel-0': ['texto'], 'nivel-1': ['texto'], 'nivel-2': ['texto'], 'nivel-3': ['texto'],
    });
  }
});

test('no tema escuro, os gráficos têm contraste de 3:1', () => {
  const graficos = ['corrida', 'pedal', 'noites', 'carga', 'referencia', 'borda', 'z1', 'z2', 'z3', 'z4', 'z5'];
  conferir(1, 3, { fundo: graficos, painel: graficos, topo: ['corrida-escuro', 'pedal-escuro'] });
});

test('as telas não têm cores fixas, que não mudariam com o tema', () => {
  // Estas ficam sobre o topo, que é escuro nos dois temas.
  const doTopo = ['#ffc9a8', '#9dc8f7', '#519ced', '#ffffff', '#f7b955'];
  for (const pasta of ['../app/', '../ui/']) {
    const raiz = new URL(pasta, import.meta.url);
    for (const nome of readdirSync(raiz, { recursive: true, encoding: 'utf8' }).filter((n) => /\.tsx?$/.test(n))) {
      for (const [cor] of readFileSync(new URL(nome, raiz), 'utf8').matchAll(/#[0-9a-f]{3,8}\b/gi)) assert.ok(doTopo.includes(cor), `${cor} em ${nome}`);
    }
  }
  for (const cor of doTopo) assert.ok(contraste(cor, cores.topo[1]) >= 3, cor);
});

test('a barra do navegador usa a cor do topo, e um tema desconhecido vira automático', () => {
  assert.deepEqual([COR_DO_TOPO.claro, COR_DO_TOPO.escuro], cores.topo);
  assert.equal(lerOpcao('escuro'), 'escuro');
  assert.equal(lerOpcao('roxo'), 'automatico');
  assert.equal(lerOpcao(undefined), 'automatico');
});

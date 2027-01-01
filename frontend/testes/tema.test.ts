import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { test } from 'node:test';
import { COR_DO_TOPO, corDaBarra, lerOpcao, paletaDe } from '../lib/tema.ts';

const css = readFileSync(new URL('../app/estilo.css', import.meta.url), 'utf8');
type Cores = Record<string, [claro: string, escuro: string]>;
function ler(bloco: string): Cores {
  const cores: Cores = {};
  for (const [, nome, valor] of bloco.matchAll(/^ {2}--([\w-]+): (.*);$/gm)) {
    const achadas = valor.match(/#[0-9a-f]{6}/g);
    if (achadas) cores[nome] = [achadas[0], achadas[1] ?? achadas[0]];
  }
  return cores;
}
const [antes, depois] = css.split(/^:root:has\(\[data-paleta=rosa\]\) \{$/m);
const azul = ler(antes);
const trocadas = ler(depois.slice(0, depois.indexOf('\n}')));
const PALETAS = { azul, rosa: { ...azul, ...trocadas } };

const luz = (cor: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(cor.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contraste = (a: string, b: string) => {
  const [maior, menor] = [luz(a), luz(b)].sort((x, y) => y - x);
  return (maior + 0.05) / (menor + 0.05);
};
function conferir(paleta: keyof typeof PALETAS, modo: 0 | 1, minimo: number, pares: Record<string, string[]>) {
  const cores = PALETAS[paleta];
  for (const [fundo, sobre] of Object.entries(pares)) {
    for (const nome of sobre) {
      const c = contraste(cores[nome][modo], cores[fundo][modo]);
      assert.ok(c >= minimo, `--${nome} sobre --${fundo}, ${paleta} ${modo ? 'escuro' : 'claro'}: ${c.toFixed(2)}`);
    }
  }
}

test('os textos têm contraste de 4,5:1 nos dois temas e nas duas paletas', () => {
  for (const [paleta, modo] of [['azul', 0], ['azul', 1], ['rosa', 0], ['rosa', 1]] as const) {
    conferir(paleta, modo, 4.5, {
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

const DO_TOPO = ['corrida-escuro', 'pedal-escuro', 'contorno', 'acordado', 'rem', 'leve', 'profundo'];

test('no tema escuro, os gráficos têm contraste de 3:1', () => {
  const graficos = ['corrida', 'pedal', 'noites', 'carga', 'referencia', 'borda', 'z1', 'z2', 'z3', 'z4', 'z5'];
  for (const paleta of ['azul', 'rosa'] as const) conferir(paleta, 1, 3, { fundo: graficos, painel: graficos, topo: DO_TOPO });
});

test('no tema claro da paleta rosa, os gráficos também têm contraste de 3:1', () => {
  // As zonas 1 e 2 são claras de propósito, como no azul, e têm nome e valor ao lado.
  const graficos = ['corrida', 'pedal', 'noites', 'carga', 'referencia', 'borda', 'z3', 'z4', 'z5'];
  conferir('rosa', 0, 3, { fundo: graficos, painel: graficos, topo: DO_TOPO });
});

const azulada = (cor: string) => parseInt(cor.slice(5), 16) > parseInt(cor.slice(1, 3), 16);

test('a paleta rosa só troca cores que existem, e o azul do painel não sobra nela', () => {
  for (const [nome, pares] of Object.entries(trocadas)) {
    assert.ok(azul[nome], nome);
    for (const cor of pares) assert.ok(!azulada(cor), `--${nome}: ${cor}`);
  }
  // Ficam de propósito: a carga é roxa, o aviso de sucesso é verde, a entrada e o botão do Google não mudam.
  const ficam = ['carga', 'certo', 'noite', 'aurora', 'morro'];
  const esquecidas = Object.keys(azul).filter((n) => azul[n].some(azulada) && !trocadas[n] && !ficam.includes(n) && !n.startsWith('google-'));
  assert.deepEqual(esquecidas, []);
});

test('só quem informou o sexo feminino vê o rosa', () => {
  assert.equal(paletaDe('feminino'), 'rosa');
  for (const sexo of ['masculino', 'outro', null, undefined]) assert.equal(paletaDe(sexo), 'azul');
});

test('as telas não têm cores fixas, que não mudariam com o tema', () => {
  // Estas ficam sobre o topo, que é escuro nos dois temas.
  const doTopo = ['#ffffff', '#f7b955'];
  for (const pasta of ['../app/', '../ui/']) {
    const raiz = new URL(pasta, import.meta.url);
    for (const nome of readdirSync(raiz, { recursive: true, encoding: 'utf8' }).filter((n) => /\.tsx?$/.test(n))) {
      for (const [cor] of readFileSync(new URL(nome, raiz), 'utf8').matchAll(/#[0-9a-f]{3,8}\b/gi)) assert.ok(doTopo.includes(cor), `${cor} em ${nome}`);
    }
  }
  for (const { topo } of Object.values(PALETAS)) {
    for (const cor of doTopo) for (const fundo of topo) assert.ok(contraste(cor, fundo) >= 3, `${cor} sobre ${fundo}`);
  }
});

test('a barra do navegador usa a cor do topo, e um tema desconhecido vira automático', () => {
  for (const paleta of ['azul', 'rosa'] as const) assert.deepEqual(Object.values(COR_DO_TOPO[paleta]), PALETAS[paleta].topo);
  assert.equal(corDaBarra('escuro', 'rosa'), COR_DO_TOPO.rosa.escuro);
  assert.deepEqual(corDaBarra('automatico', 'azul'), [
    { media: '(prefers-color-scheme: light)', color: COR_DO_TOPO.azul.claro },
    { media: '(prefers-color-scheme: dark)', color: COR_DO_TOPO.azul.escuro },
  ]);
  assert.equal(lerOpcao('escuro'), 'escuro');
  assert.equal(lerOpcao('roxo'), 'automatico');
  assert.equal(lerOpcao(undefined), 'automatico');
});

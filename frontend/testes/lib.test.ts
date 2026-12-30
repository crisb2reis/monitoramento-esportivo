import assert from 'node:assert/strict';
import { test } from 'node:test';
import { diaDaSemana, diasEntre, somarDias } from '../lib/datas.ts';
import { endereco, parametro } from '../lib/endereco.ts';
import { ARQUIVO_MAXIMO, lerNumero, lerTempo, recusarArquivo } from '../lib/entrada.ts';
import { escala, passoRedondo } from '../lib/escala.ts';
import { avisoDaResposta, irPara, textoDoAviso } from '../lib/google.ts';
import { modeloDaPlanilha } from '../lib/modelo.ts';
import { cabecalhos, recusar } from '../lib/protecao.ts';
import { bpm, comSinal, decimal, diaMes, diaMesAno, duracao, inteiro, km, kmh, milissegundos, ou, plural, ritmo, ritmoPorKm, semanaDiaMes, trecho, watts } from '../lib/formato.ts';

test('datas: viradas de mês e de ano', () => {
  assert.equal(somarDias('2026-12-31', 1), '2027-01-01');
  assert.equal(diaDaSemana('2026-12-28'), 0);
  assert.equal(diasEntre('2026-12-27', '2027-01-01'), 5);
  assert.equal(diaDaSemana('2027-01-03'), 6);
  assert.equal(somarDias('2027-01-01', -1), '2026-12-31');
  assert.equal(somarDias('2028-02-28', 1), '2028-02-29');
  assert.equal(somarDias('2027-02-28', 1), '2027-03-01');
  assert.equal(diaMes('2027-01-01'), '1 jan');
  assert.equal(diaMesAno('2027-01-01'), '1 jan 2027');
  assert.equal(semanaDiaMes('2026-12-31'), 'qui, 31 dez');
});

test('formatos não produzem 60 minutos nem 60 segundos', () => {
  assert.equal(duracao(444), '7 h 24 min');
  assert.equal(duracao(59.7), '1 h 00 min');
  assert.equal(ritmo(359.6), '6:00');
  assert.equal(ritmo(330), '5:30');
  assert.equal(ritmoPorKm(359.5), '6:00 /km');
  assert.equal(duracao(96), '1 h 36 min');
  assert.equal(decimal(5.25), '5,3');
  assert.equal(comSinal(-3, String), '−3');
  assert.equal(comSinal(0, String), 'igual');
});

test('unidades e números em português do Brasil', () => {
  assert.deepEqual([km(10), kmh(28.44), bpm(142), watts(205.6), milissegundos(61)], ['10,0 km', '28,4 km/h', '142 bpm', '206 W', '61 ms']);
  assert.equal(km(1234.56), '1.234,6 km');
  assert.equal(inteiro(1999.5), '2.000');
  assert.equal(decimal(-0.04), '0,0');
  assert.deepEqual([trecho(5), trecho(0.5)], ['5 km', '0,5 km']);
  assert.deepEqual([plural(0, 'dia'), plural(1, 'dia'), plural(2, 'dia')], ['0 dias', '1 dia', '2 dias']);
});

test('proteção: HTTPS fora do computador e ações só do próprio painel', () => {
  const h = (o: Record<string, string>) => new Headers(o);
  for (const host of ['localhost:3003', '127.0.0.1', '[::1]:3003']) assert.equal(recusar('GET', h({ host })), null);
  for (const host of ['painel.exemplo', '192.168.0.5:3003', 'localhost.exemplo', '']) assert.match(recusar('GET', h({ host }))!, /HTTPS/);
  const fora = { host: 'painel.exemplo', 'x-forwarded-proto': 'https' };
  assert.equal(recusar('POST', h({ ...fora, origin: 'https://painel.exemplo' })), null);
  assert.match(recusar('POST', h({ ...fora, origin: 'https://painel.exemplo.outro' }))!, /outro site/);
  assert.match(recusar('POST', h({ ...fora, origin: 'null' }))!, /outro site/);
  // O Mercado Pago não manda a origem. Só a rota dos avisos aceita isso, e só por HTTPS.
  assert.equal(recusar('POST', h(fora), '/avisos/mercado-pago'), null);
  assert.match(recusar('POST', h(fora), '/avisos/mercado-pago/outra')!, /outro site/);
  assert.match(recusar('POST', h({ host: 'painel.exemplo' }), '/avisos/mercado-pago')!, /HTTPS/);
});

test('proteção: só rodam os scripts do próprio painel', () => {
  const regras = cabecalhos('abc', new Headers())['Content-Security-Policy'].split('; ');
  assert.ok(regras.includes("script-src 'self' 'nonce-abc' 'strict-dynamic'"));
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

test('o passo do eixo é redondo e divide os valores em até quatro partes', () => {
  assert.equal(passoRedondo([140, 141]), 5);
  assert.equal(passoRedondo([108, null, 153]), 20);
  assert.equal(passoRedondo([0, 725]), 200);
  assert.equal(passoRedondo([0, 1900]), 500);
  assert.equal(passoRedondo([-12, 30]), 20);
  assert.equal(passoRedondo([null]), 5);
});

test('endereço guarda só o que foi escolhido', async () => {
  assert.equal(endereco('/atividades', { modalidade: undefined, id: 3 }), '/atividades?id=3');
  assert.equal(await parametro(Promise.resolve({ a: ['1', '2'] }), 'a'), '1');
  assert.equal(await parametro(Promise.resolve({ a: '' }), 'a'), undefined);
});

test('lê os números e tempos que a pessoa digita', () => {
  const numeros = [['21,1', 21.1], ['21.1', 21.1], ['1.200', 1200], ['1.200,5', 1200.5], ['1200', 1200], [' 10 ', 10], ['', null], ['dez', null], ['-5', null], ['1,2,3', null], ['1e5', null]] as const;
  for (const [texto, valor] of numeros) assert.equal(lerNumero(texto), valor, texto);
  const tempos = [['1:45:00', 6300], ['50:00', 3000], ['100:00', 6000], ['1:75:00', null], ['50:60', null], ['45', null], ['1:5', null], ['', null]] as const;
  for (const [texto, valor] of tempos) assert.equal(lerTempo(texto), valor, texto);
});

test('arquivo: vazio ou grande demais nem sai do navegador', () => {
  assert.match(recusarArquivo(null), /Escolha/);
  assert.match(recusarArquivo({ size: 0 }), /Escolha/);
  assert.equal(recusarArquivo({ size: ARQUIVO_MAXIMO }), '');
  assert.match(recusarArquivo({ size: ARQUIVO_MAXIMO + 1 }), /10 MB/);
});

test('o modelo da planilha começa na próxima semana e abre no Excel em português', () => {
  const linhas = modeloDaPlanilha('2026-12-30').split('\r\n');
  assert.equal(linhas[0], '\uFEFFData;Modalidade;Treino;Distância (km);Duração;Observações');
  assert.equal(linhas[1], '05/01/2027;corrida;Rodagem leve;8;50 min;Ritmo de conversa');
  for (const l of linhas.slice(0, -1)) assert.equal(l.split(';').length, 6, l);
  // No plano de um esporte, o modelo não traz linhas que a importação recusaria.
  const soPedal = modeloDaPlanilha('2026-12-30', ['pedal']);
  assert.match(soPedal, /;pedal;/);
  assert.doesNotMatch(soPedal, /;corrida;/);
});

test('entrada com o Google: cada falha tem o seu aviso, e o endereço não escreve na tela', () => {
  assert.match(textoDoAviso(avisoDaResposta(403)), /outra conta Google/);
  assert.match(textoDoAviso(avisoDaResposta(423)), /suspenso/);
  assert.match(textoDoAviso(avisoDaResposta(503)), /configuração/);
  assert.match(textoDoAviso(avisoDaResposta(500)), /não respondeu/);
  for (const codigo of [undefined, '', 'inventado', 'toString']) assert.equal(textoDoAviso(codigo), '');
  const r = irPara('/entrar', 'cancelado');
  assert.deepEqual([r.status, r.headers.get('location'), r.headers.get('cache-control')], [303, '/entrar?aviso=cancelado', 'no-store']);
});

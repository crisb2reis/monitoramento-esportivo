// Mercado Pago de mentira para os testes: cria a ordem, mostra a página de pagamento e responde às consultas.
import { createServer } from 'node:http';

const PORTA = Number(process.env.PORT);
const ordens = new Map();

createServer(async (pedido, resposta) => {
  const url = new URL(pedido.url, `http://127.0.0.1:${PORTA}`);
  const [, area, , numero] = url.pathname.split('/');
  if (area === 'pagar') {
    const ordem = ordens.get(url.searchParams.get('ordem'));
    const status = url.searchParams.get('status');
    if (status) ordem.status = status;
    const ligar = (nome, novo) => `<p><a href="/pagar?ordem=${ordem.id}&amp;status=${novo}">${nome}</a></p>`;
    resposta.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    resposta.end(`<!doctype html><title>Mercado Pago de mentira</title><h1>${ordem.description}: ${ordem.total_amount} (${ordem.status})</h1>`
      + `${ligar('Pagar', 'processed')}${ligar('Devolver', 'refunded')}<p><a href="${process.env.PAINEL}/assinatura">Voltar ao painel</a></p>`);
    return;
  }
  const responder = (codigo, corpo) => {
    resposta.writeHead(codigo, { 'Content-Type': 'application/json' });
    resposta.end(JSON.stringify(corpo));
  };
  if (pedido.headers.authorization !== `Bearer ${process.env.TOKEN}`) return responder(401, {});
  if (pedido.method === 'POST') {
    const id = `ORD${ordens.size + 1}ABC`;
    const corpo = JSON.parse(Buffer.concat(await pedido.toArray()).toString());
    ordens.set(id, { ...corpo, id, status: 'created', checkout_url: `http://127.0.0.1:${PORTA}/pagar?ordem=${id}` });
    return responder(201, ordens.get(id));
  }
  return ordens.has(numero) ? responder(200, ordens.get(numero)) : responder(404, {});
}).listen(PORTA, '127.0.0.1');

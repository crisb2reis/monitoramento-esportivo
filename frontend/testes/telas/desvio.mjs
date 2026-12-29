// Fica entre o frontend e o backend. Cada teste pode pedir falhas só para a própria sessão:
// PUT /desvios com { token, desvios: { "/api/treino": { codigo, corpo, espera } } }.
import { createServer } from 'node:http';

const desvios = new Map();
const ler = async (pedido) => Buffer.concat(await pedido.toArray());
const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));

createServer(async (pedido, resposta) => {
  try {
    const corpo = await ler(pedido);
    if (pedido.url === '/desvios') {
      const { token, desvios: novos } = JSON.parse(corpo);
      desvios.set(`Bearer ${token}`, novos);
      resposta.writeHead(204).end();
      return;
    }
    const d = desvios.get(pedido.headers.authorization)?.[pedido.url.split('?')[0]] ?? {};
    if (d.espera) await dormir(d.espera);
    if (d.codigo) {
      resposta.writeHead(d.codigo).end('{}');
      return;
    }
    const headers = Object.fromEntries(['authorization', 'content-type'].flatMap((n) => (pedido.headers[n] ? [[n, pedido.headers[n]]] : [])));
    const r = await fetch(new URL(pedido.url, process.env.BACKEND_URL), { method: pedido.method, headers, body: corpo.length ? corpo : undefined });
    const texto = await r.text();
    resposta.writeHead(r.status, { 'Content-Type': r.headers.get('content-type') ?? 'text/plain' });
    resposta.end(d.corpo ? JSON.stringify({ ...JSON.parse(texto), ...d.corpo }) : texto);
  } catch (erro) {
    console.error(erro);
    if (!resposta.headersSent) resposta.writeHead(502);
    resposta.end();
  }
}).listen(Number(process.env.PORT), 'localhost');

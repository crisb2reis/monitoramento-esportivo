// Google de mentira para os testes: a tela de escolher a conta e a troca do código pela identidade.
// Fica em 127.0.0.1, que para o navegador é outro site: os cookies precisam voltar como na vida real.
import { createHash } from 'node:crypto';
import { createServer } from 'node:http';

const CONTAS = { 'Atleta de teste': 'sub-do-atleta', 'Outra pessoa': 'sub-de-outra-pessoa' };
const codigos = new Map();
let proximo = 0;
const b64 = (texto) => Buffer.from(texto).toString('base64url');

createServer(async (pedido, resposta) => {
  const url = new URL(pedido.url, 'http://localhost');
  if (pedido.method === 'GET' && url.pathname === '/entrada') {
    const ida = Object.fromEntries(url.searchParams);
    const voltar = (dados) => `${ida.redirect_uri}?${new URLSearchParams({ state: ida.state, ...dados })}`.replaceAll('&', '&amp;');
    const links = Object.entries(CONTAS).map(([nome, sub]) => {
      const code = `codigo-${proximo++}`;
      codigos.set(code, { ...ida, sub });
      return `<p><a href="${voltar({ code })}">${nome}</a></p>`;
    });
    resposta.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    resposta.end(`<!doctype html><title>Google de mentira</title>${links.join('')}<p><a href="${voltar({ error: 'access_denied' })}">Cancelar</a></p>`);
    return;
  }
  if (pedido.method === 'POST' && url.pathname === '/token') {
    const p = Object.fromEntries(new URLSearchParams(Buffer.concat(await pedido.toArray()).toString()));
    const ida = codigos.get(p.code);
    codigos.delete(p.code);
    const certo = ida && p.client_id === process.env.CLIENTE && p.client_secret === process.env.SEGREDO && p.redirect_uri === ida.redirect_uri
      && createHash('sha256').update(p.code_verifier).digest('base64url') === ida.code_challenge;
    const dados = ida && { iss: 'https://accounts.google.com', aud: ida.client_id, exp: Math.floor(Date.now() / 1000) + 3600, nonce: ida.nonce, sub: ida.sub, email: `${ida.sub}@exemplo.invalid`, email_verified: true };
    resposta.writeHead(certo ? 200 : 400, { 'Content-Type': 'application/json' });
    resposta.end(JSON.stringify(certo ? { id_token: `${b64('{}')}.${b64(JSON.stringify(dados))}.x` } : { error: 'invalid_grant' }));
    return;
  }
  resposta.writeHead(404).end();
}).listen(Number(process.env.PORT), '127.0.0.1');

// Garmin de mentira para os testes: aceita só a "chave-de-teste".
import { createServer } from 'node:http';

const token = `a.${Buffer.from(JSON.stringify({ exp: 4102444800 })).toString('base64url')}.b`;

createServer((pedido, resposta) => {
  const troca = pedido.method === 'POST';
  const certo = pedido.headers.authorization === (troca ? 'ApiKey chave-de-teste' : `Bearer ${token}`);
  resposta.writeHead(certo ? 200 : 401).end(certo ? (troca ? token : '{}') : 'chave desconhecida');
}).listen(Number(process.env.PORT), 'localhost');

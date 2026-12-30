import { NextResponse, type NextRequest } from 'next/server';
import { cabecalhos, recusar } from './lib/protecao.ts';

/** Roda antes de cada página e ação. As regras ficam em lib/protecao.ts. */
export function proxy(pedido: NextRequest) {
  const recusa = recusar(pedido.method, pedido.headers, pedido.nextUrl.pathname);
  if (recusa) return new NextResponse(recusa, { status: 403, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });

  const nonce = btoa(crypto.randomUUID());
  const extras = cabecalhos(nonce, pedido.headers, process.env.NODE_ENV === 'development');
  const doPedido = new Headers(pedido.headers);
  // O Next.js lê o nonce daqui e o põe nos próprios scripts.
  doPedido.set('Content-Security-Policy', extras['Content-Security-Policy']);
  const resposta = NextResponse.next({ request: { headers: doPedido } });
  for (const [nome, valor] of Object.entries(extras)) resposta.headers.set(nome, valor);
  return resposta;
}

export const config = { matcher: '/((?!_next/static/).*)' };

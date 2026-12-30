import { enviar } from '../../../lib/api.ts';

const responder = (codigo: number) => new Response(null, { status: codigo, headers: { 'Cache-Control': 'no-store' } });

/**
 * O Mercado Pago avisa aqui que uma ordem mudou. O corpo não é usado: o backend confere a assinatura e
 * pergunta ao Mercado Pago o que mudou. Sem uma resposta 200, ele avisa de novo mais tarde.
 */
export async function POST(pedido: Request) {
  const busca = new URL(pedido.url).searchParams;
  const ordem = busca.get('data.id');
  // Avisos de outros assuntos, que o painel não acompanha
  if (busca.get('type') !== 'order' || !ordem) return responder(200);
  try {
    const r = await enviar('POST', '/api/pagamentos/avisos', {
      ordem,
      assinatura: pedido.headers.get('x-signature') ?? '',
      pedido: pedido.headers.get('x-request-id') ?? '',
    }, 20_000);
    return responder(r.ok ? 200 : r.status);
  } catch {
    return responder(502);
  }
}
